import { Context } from 'cordis'
import { createHash } from 'node:crypto'
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const defaultPluginsDir = fileURLToPath(new URL('../plugins/', import.meta.url))
const defaultConfigFile = path.join(path.dirname(defaultPluginsDir), 'plugin-config.json')
const demoRecords = [
  { title: 'Crypto basics', category: 'crypto', summary: 'ตัวอย่างข้อมูลสำหรับสาธิตการค้นผ่าน service' },
  { title: 'Web input validation', category: 'web', summary: 'ข้อมูลจำลองเกี่ยวกับการตรวจ input ในเว็บแอป' },
  { title: 'Binary reversing', category: 'rev', summary: 'ข้อมูลจำลองสำหรับทดสอบการดึงข้อมูลจาก host service' },
]

async function readManifest(entry) {
  const isFolderPlugin = path.basename(entry) === 'plugin.mjs'
  const manifestPath = isFolderPlugin
    ? path.join(path.dirname(entry), 'plugin.json')
    : entry.replace(/\.mjs$/i, '.json')
  try {
    const parsed = JSON.parse(await readFile(manifestPath, 'utf8'))
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('manifest ต้องเป็น JSON object')
    return parsed
  } catch (error) {
    if (error.code === 'ENOENT') return {}
    throw new Error(`อ่าน ${path.basename(manifestPath)} ไม่ได้: ${error.message}`)
  }
}

function normalizeConfig(schema = [], values = {}) {
  const output = {}
  for (const field of schema) {
    if (!field || typeof field.key !== 'string') continue
    const candidate = Object.hasOwn(values, field.key) ? values[field.key] : field.default
    if (field.type === 'boolean') {
      output[field.key] = Boolean(candidate)
    } else if (field.type === 'number') {
      const number = Number(candidate)
      const fallback = Number(field.default ?? 0)
      output[field.key] = Number.isFinite(number) ? number : fallback
      if (Number.isFinite(field.min)) output[field.key] = Math.max(field.min, output[field.key])
      if (Number.isFinite(field.max)) output[field.key] = Math.min(field.max, output[field.key])
    } else if (field.type === 'select') {
      const options = (field.options || []).map((option) => typeof option === 'object' ? option.value : option)
      output[field.key] = options.includes(candidate) ? candidate : (field.default ?? options[0] ?? '')
    } else {
      output[field.key] = String(candidate ?? '')
    }
  }
  return output
}

async function readIcon(entry, manifest) {
  const relative = manifest.icon
  if (typeof relative !== 'string' || !relative) return null
  const pluginRoot = path.dirname(entry)
  const iconPath = path.resolve(pluginRoot, relative)
  const rel = path.relative(pluginRoot, iconPath)
  if (!rel || rel.startsWith('..') || path.isAbsolute(rel)) return null
  const mime = ({ '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp' })[path.extname(iconPath).toLowerCase()]
  if (!mime) return null
  try {
    const buffer = await readFile(iconPath)
    if (buffer.length > 256_000) return null
    return `data:${mime};base64,${buffer.toString('base64')}`
  } catch {
    return null
  }
}

const AgentCore = {
  name: 'agent-core',
  apply(ctx) {
    ctx.provide('agent', {
      async respond(request) {
        request.trace.push('agent-core: รับข้อความและสร้างคำตอบตัวอย่าง')
        await sleep(100)
        return { text: `ได้รับข้อความ: “${request.text}”\n\nนี่คือคำตอบจำลองจาก core ของเดโม` }
      },
    })
    ctx.provide('demoData', {
      search(query = '') {
        const term = String(query).trim().toLowerCase()
        return demoRecords.filter((row) => `${row.title} ${row.category} ${row.summary}`.toLowerCase().includes(term))
      },
      all() { return [...demoRecords] },
    })
    ctx.emit('host:log', { source: 'Cordis', message: 'ติดตั้ง agent และ demoData services แล้ว' })
  },
}

export async function createRuntime({ onChange = () => {}, pluginsDir = defaultPluginsDir, configFile = defaultConfigFile } = {}) {
  const ctx = new Context()
  const logs = []
  const uiContributions = new Map()
  const pluginRecords = new Map()
  const pluginErrors = new Map()
  let savedConfigs = {}
  let refreshMessage = 'กำลังอ่านโฟลเดอร์ปลั๊กอิน…'

  try {
    savedConfigs = JSON.parse(await readFile(configFile, 'utf8'))
    if (!savedConfigs || typeof savedConfigs !== 'object' || Array.isArray(savedConfigs)) savedConfigs = {}
  } catch (error) {
    if (error.code !== 'ENOENT') logs.push({ source: 'Plugin config', message: `อ่าน config ไม่ได้: ${error.message}`, time: '' })
  }

  ctx.on('host:log', (entry) => {
    logs.push({ ...entry, time: new Date().toLocaleTimeString('th-TH', { hour12: false }) })
    if (logs.length > 40) logs.shift()
    onChange(snapshot())
  })
  ctx.on('host:plugin-ui', (entry) => {
    if (entry.remove) uiContributions.delete(entry.id)
    else uiContributions.set(entry.id, entry)
    onChange(snapshot())
  })

  function snapshot() {
    return {
      cordis: '4.0.0-rc.15',
      core: 'พร้อมใช้งาน',
      pluginsDir,
      refreshMessage,
      plugins: [...pluginRecords.values()].map(({ component, entry, manifest, config, iconDataUrl }) => ({
        id: component.name,
        name: manifest.name || component.name,
        version: manifest.version || '0.0.0',
        description: manifest.description || component.description || 'ปลั๊กอิน Cordis',
        iconGlyph: String(manifest.iconGlyph || (manifest.name || component.name).slice(0, 1)).slice(0, 2),
        iconDataUrl,
        permissions: Array.isArray(manifest.permissions) ? manifest.permissions : [],
        configSchema: Array.isArray(manifest.configSchema) ? manifest.configSchema : [],
        config,
        service: Array.isArray(component.inject) ? component.inject.join(', ') : '—',
        event: component.event || 'Cordis hooks',
        entry: path.relative(pluginsDir, entry),
        hasUi: uiContributions.has(component.name),
      })),
      pluginUi: [...uiContributions.values()],
      pluginErrors: [...pluginErrors.entries()].map(([entry, error]) => ({ entry: path.relative(pluginsDir, entry), message: error })),
      logs: [...logs].reverse(),
    }
  }

  const coreFiber = ctx.use(AgentCore)
  await coreFiber

  async function findPluginEntries() {
    await mkdir(pluginsDir, { recursive: true })
    const found = []
    for (const item of await readdir(pluginsDir, { withFileTypes: true })) {
      if (item.isFile() && item.name.endsWith('.plugin.mjs')) found.push(path.join(pluginsDir, item.name))
      if (item.isDirectory()) {
        const entry = path.join(pluginsDir, item.name, 'plugin.mjs')
        try {
          const children = await readdir(path.dirname(entry), { withFileTypes: true })
          if (children.some((child) => child.isFile() && child.name === 'plugin.mjs')) found.push(entry)
        } catch { /* Ignore folders without plugin.mjs. */ }
      }
    }
    return found.sort()
  }

  async function disposeRecord(entry) {
    const record = pluginRecords.get(entry)
    if (!record) return false
    pluginRecords.delete(entry)
    await record.fiber.dispose()
    return true
  }

  async function refreshPlugins() {
    const entries = await findPluginEntries()
    const entrySet = new Set(entries)
    const result = { added: 0, updated: 0, removed: 0, unchanged: 0, failed: 0 }
    for (const oldErrorEntry of [...pluginErrors.keys()]) {
      if (!entrySet.has(oldErrorEntry)) pluginErrors.delete(oldErrorEntry)
    }
    for (const entry of [...pluginRecords.keys()]) {
      if (!entrySet.has(entry)) {
        await disposeRecord(entry)
        pluginErrors.delete(entry)
        result.removed++
      }
    }
    for (const entry of entries) {
      let source
      let hash
      let manifest
      let iconDataUrl
      try {
        source = await readFile(entry)
        manifest = await readManifest(entry)
        hash = createHash('sha256').update(source).update(JSON.stringify(manifest)).digest('hex')
        iconDataUrl = await readIcon(entry, manifest)
      } catch (error) {
        pluginErrors.set(entry, error.message)
        result.failed++
        continue
      }
      const current = pluginRecords.get(entry)
      if (current?.hash === hash) {
        result.unchanged++
        continue
      }
      const updating = Boolean(current)
      if (current) await disposeRecord(entry)
      try {
        const module = await import(`${pathToFileURL(entry).href}?sha256=${hash}`)
        const component = module.default ?? module.plugin
        if (!component || (typeof component !== 'function' && typeof component.apply !== 'function')) {
          throw new Error('ต้อง export default เป็น Cordis plugin object ที่มี apply(ctx)')
        }
        if (!component.name) throw new Error('ปลั๊กอินต้องกำหนด name ที่ไม่ซ้ำกัน')
        if (manifest.id && manifest.id !== component.name) throw new Error(`manifest id ต้องตรงกับ plugin name (${component.name})`)
        const duplicate = [...pluginRecords.values()].find(({ component: loaded }) => loaded.name === component.name)
        if (duplicate) throw new Error(`ชื่อ plugin ซ้ำกับ ${path.relative(pluginsDir, duplicate.entry)}`)
        const configSchema = Array.isArray(manifest.configSchema) ? manifest.configSchema : []
        const config = normalizeConfig(configSchema, savedConfigs[component.name] ?? module.config ?? {})
        const fiber = ctx.use(component, config)
        await fiber
        pluginRecords.set(entry, { component, fiber, hash, entry, manifest, config, iconDataUrl })
        pluginErrors.delete(entry)
        if (updating) result.updated++
        else result.added++
      } catch (error) {
        pluginErrors.set(entry, error?.message || String(error))
        result.failed++
      }
    }
    refreshMessage = `เพิ่ม ${result.added} · อัปเดต ${result.updated} · ถอด ${result.removed} · ไม่เปลี่ยน ${result.unchanged} · ผิดพลาด ${result.failed}`
    ctx.emit('host:log', { source: 'Plugin loader', message: `รีเฟรชแล้ว · ${refreshMessage}` })
    onChange(snapshot())
    return { ...result, state: snapshot() }
  }

  await refreshPlugins()

  async function sendMessage(text) {
    const clean = String(text ?? '').trim()
    if (!clean) throw new Error('พิมพ์ข้อความก่อนส่ง')
    if (clean.length > 2000) throw new Error('ข้อความยาวเกิน 2,000 ตัวอักษร')
    const request = { id: crypto.randomUUID(), text: clean, trace: [] }
    ctx.emit('chat:sent', { id: request.id, text: clean })
    const response = await ctx.waterfall('agent:reply', request, () => ctx.agent.respond(request))
    ctx.emit('host:log', { source: 'Agent', message: `ส่งคำตอบแล้ว · ${request.trace.length} ขั้นตอน` })
    return { id: request.id, input: clean, text: response.text, trace: [...request.trace] }
  }

  async function runPluginAction(pluginId, action, payload = {}) {
    const result = await ctx.serial('plugin:action', pluginId, action, payload)
    if (result == null) throw new Error(`ไม่มี action “${action}” ในปลั๊กอิน ${pluginId}`)
    return result
  }

  async function updatePluginConfig(pluginId, values) {
    const recordEntry = [...pluginRecords.entries()].find(([, record]) => record.component.name === pluginId)?.[0]
    if (!recordEntry) throw new Error('ไม่พบปลั๊กอินที่กำลังติดตั้ง')
    const record = pluginRecords.get(recordEntry)
    const config = normalizeConfig(record.manifest.configSchema || [], values || {})
    savedConfigs[pluginId] = config
    await mkdir(path.dirname(configFile), { recursive: true })
    await writeFile(configFile, `${JSON.stringify(savedConfigs, null, 2)}\n`, 'utf8')
    pluginRecords.set(recordEntry, { ...record, hash: `config-${Date.now()}` })
    return refreshPlugins()
  }

  async function close() {
    for (const entry of [...pluginRecords.keys()]) await disposeRecord(entry)
    await coreFiber.dispose()
  }

  return { snapshot, refreshPlugins, runPluginAction, updatePluginConfig, sendMessage, close }
}
