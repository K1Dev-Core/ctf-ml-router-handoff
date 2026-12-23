import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { createRuntime } from '../core/runtime.mjs'

test('sample plugin exposes UI, uses app services, searches data, and sends through the hook', async () => {
  const runtime = await createRuntime()
  try {
    const state = runtime.snapshot()
    assert.equal(state.plugins.length, 1)
    assert.equal(state.plugins[0].id, 'echo-addon')
    assert.equal(state.plugins[0].name, 'Echo Enhancer')
    assert.equal(state.plugins[0].version, '1.2.0')
    assert.equal(state.plugins[0].iconGlyph, 'E')
    assert.equal(state.plugins[0].configSchema[0].key, 'suffix')
    assert.ok(state.plugins[0].permissions.length >= 5)
    assert.equal(state.plugins[0].hasUi, true)
    assert.equal(state.pluginUi[0].ui.actions.length, 3)

    const services = await runtime.runPluginAction('echo-addon', 'services')
    assert.equal(services.data.agent, 'พร้อมใช้')
    assert.equal(services.data.demoData, 'พร้อมใช้')
    assert.equal(services.data.echoTools, 'provided')

    const lookup = await runtime.runPluginAction('echo-addon', 'lookup', { value: 'crypto' })
    assert.equal(lookup.data.length, 1)
    assert.equal(lookup.data[0].category, 'crypto')

    const sent = await runtime.runPluginAction('echo-addon', 'send-test', { value: 'ทดสอบ plugin action' })
    assert.match(sent.data.response, /ส่วนเสริม Echo ทำงาน/)
    assert.equal(sent.data.trace.length, 3)
  } finally {
    await runtime.close()
  }
})

test('plugin manifest config is persisted and applied after a Cordis reload', async () => {
  const configDir = await mkdtemp(path.join(os.tmpdir(), 'cordis-plugin-config-'))
  const configFile = path.join(configDir, 'plugin-config.json')
  let runtime = await createRuntime({ configFile })
  try {
    const result = await runtime.updatePluginConfig('echo-addon', { suffix: 'กำหนดจากหน้า manager' })
    assert.equal(result.updated, 1)
    assert.equal(result.state.plugins[0].config.suffix, 'กำหนดจากหน้า manager')
    assert.match((await runtime.sendMessage('config test')).text, /กำหนดจากหน้า manager/)
    await runtime.close()

    runtime = await createRuntime({ configFile })
    assert.equal(runtime.snapshot().plugins[0].config.suffix, 'กำหนดจากหน้า manager')
  } finally {
    await runtime.close()
    await rm(configDir, { recursive: true, force: true })
  }
})

test('refresh installs, updates, and removes file plugins', async () => {
  const pluginsDir = await mkdtemp(path.join(os.tmpdir(), 'cordis-plugin-test-'))
  const entry = path.join(pluginsDir, 'sample.plugin.mjs')
  const runtime = await createRuntime({ pluginsDir })
  const source = (suffix) => `export default { name: 'sample', apply(ctx) { ctx.on('agent:reply', (request, next) => Promise.resolve(next()).then(result => ({...result, text: result.text + ${JSON.stringify(suffix)} }))) } }`
  try {
    await writeFile(entry, source(' version one'))
    assert.equal((await runtime.refreshPlugins()).added, 1)
    assert.match((await runtime.sendMessage('hello')).text, /version one/)
    assert.equal((await runtime.refreshPlugins()).unchanged, 1)

    await writeFile(entry, source(' version two'))
    assert.equal((await runtime.refreshPlugins()).updated, 1)
    assert.doesNotMatch((await runtime.sendMessage('hello')).text, /version one/)
    assert.match((await runtime.sendMessage('hello')).text, /version two/)

    await rm(entry)
    assert.equal((await runtime.refreshPlugins()).removed, 1)
    assert.doesNotMatch((await runtime.sendMessage('hello')).text, /version two/)
  } finally {
    await runtime.close()
    await rm(pluginsDir, { recursive: true, force: true })
  }
})

test('folder bundles load from plugin.mjs and malformed plugins surface an error', async () => {
  const pluginsDir = await mkdtemp(path.join(os.tmpdir(), 'cordis-plugin-folder-'))
  await mkdir(path.join(pluginsDir, 'folder-plugin'))
  await writeFile(path.join(pluginsDir, 'folder-plugin', 'plugin.mjs'), "export default { name: 'folder-plugin', apply() {} }")
  await writeFile(path.join(pluginsDir, 'broken.plugin.mjs'), 'export default { name:')
  const runtime = await createRuntime({ pluginsDir })
  try {
    const state = runtime.snapshot()
    assert.equal(state.plugins.length, 1)
    assert.equal(state.plugins[0].entry, path.join('folder-plugin', 'plugin.mjs'))
    assert.equal(state.pluginErrors.length, 1)
    assert.match(state.pluginErrors[0].entry, /broken\.plugin\.mjs/)
  } finally {
    await runtime.close()
    await rm(pluginsDir, { recursive: true, force: true })
  }
})

test('runtime rejects blank and oversized messages', async () => {
  const runtime = await createRuntime({ pluginsDir: await mkdtemp(path.join(os.tmpdir(), 'cordis-empty-')) })
  try {
    await assert.rejects(runtime.sendMessage('   '), /พิมพ์ข้อความก่อนส่ง/)
    await assert.rejects(runtime.sendMessage('x'.repeat(2001)), /2,000/)
  } finally {
    const folder = runtime.snapshot().pluginsDir
    await runtime.close()
    await rm(folder, { recursive: true, force: true })
  }
})
