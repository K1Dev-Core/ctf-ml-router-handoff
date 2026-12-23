const list = document.querySelector('#plugin-list')
const detail = document.querySelector('#plugin-detail')
const errors = document.querySelector('#plugin-errors')
const refreshButton = document.querySelector('#refresh')
let state
let selectedId

function createIcon(plugin, extraClass = '') {
  const icon = document.createElement('div')
  icon.className = `manager-icon ${extraClass}`.trim()
  if (plugin.iconDataUrl) {
    const image = document.createElement('img')
    image.src = plugin.iconDataUrl
    image.alt = ''
    icon.append(image)
  } else {
    icon.textContent = plugin.iconGlyph || plugin.name.slice(0, 1)
  }
  return icon
}

function addText(parent, tag, className, text) {
  const node = document.createElement(tag)
  if (className) node.className = className
  node.textContent = text
  parent.append(node)
  return node
}

function renderList() {
  list.replaceChildren()
  document.querySelector('#plugin-total').textContent = String(state?.plugins.length || 0)
  for (const plugin of state?.plugins || []) {
    const button = document.createElement('button')
    button.type = 'button'
    button.className = `manager-plugin-card${plugin.id === selectedId ? ' selected' : ''}`
    button.addEventListener('click', () => { selectedId = plugin.id; render() })
    button.append(createIcon(plugin))
    const text = document.createElement('div')
    addText(text, 'div', 'manager-plugin-name', plugin.name)
    addText(text, 'div', 'manager-plugin-version', `v${plugin.version}`)
    addText(text, 'div', 'manager-plugin-state', 'ทำงานอยู่')
    button.append(text)
    list.append(button)
  }

  errors.replaceChildren()
  for (const issue of state?.pluginErrors || []) {
    const card = document.createElement('div')
    card.className = 'error-card'
    card.textContent = `${issue.entry}: ${issue.message}`
    errors.append(card)
  }
}

function renderDetail() {
  detail.replaceChildren()
  const plugin = state?.plugins.find((item) => item.id === selectedId) || state?.plugins[0]
  if (!plugin) {
    addText(detail, 'div', 'placeholder', 'ยังไม่พบปลั๊กอินที่โหลดได้ · วางไฟล์ไว้ในโฟลเดอร์ plugins แล้วกดตรวจและรีเฟรช')
    selectedId = undefined
    return
  }
  selectedId = plugin.id
  const hero = document.createElement('section')
  hero.className = 'plugin-hero'
  hero.append(createIcon(plugin))
  const intro = document.createElement('div')
  addText(intro, 'h2', '', plugin.name)
  addText(intro, 'p', '', plugin.description)
  addText(intro, 'div', 'plugin-version-line', `เวอร์ชัน ${plugin.version} · ${plugin.entry}`)
  hero.append(intro)
  const actions = document.createElement('div')
  actions.className = 'plugin-actions'
  if (plugin.hasUi) {
    const open = document.createElement('button')
    open.type = 'button'
    open.className = 'plain-button'
    open.textContent = 'เปิดหน้า UI'
    open.addEventListener('click', () => window.cordisDemo.openPluginWindow(plugin.id))
    actions.append(open)
  }
  hero.append(actions)
  detail.append(hero)

  const grid = document.createElement('div')
  grid.className = 'detail-grid'
  const configCard = document.createElement('section')
  configCard.className = 'detail-card'
  addText(configCard, 'div', 'detail-heading', 'ตั้งค่าปลั๊กอิน')
  const form = document.createElement('form')
  const fields = document.createElement('div')
  fields.className = 'config-fields'
  for (const field of plugin.configSchema || []) {
    const wrapper = document.createElement('div')
    wrapper.className = 'config-field'
    const label = addText(wrapper, 'label', '', field.label || field.key)
    label.htmlFor = `config-${field.key}`
    let control
    const value = plugin.config?.[field.key] ?? field.default ?? ''
    if (field.type === 'boolean') {
      control = document.createElement('input')
      control.type = 'checkbox'
      control.checked = Boolean(value)
    } else if (field.type === 'select') {
      control = document.createElement('select')
      for (const option of field.options || []) {
        const item = typeof option === 'object' ? option : { value: option, label: option }
        const optionNode = document.createElement('option')
        optionNode.value = String(item.value)
        optionNode.textContent = String(item.label ?? item.value)
        control.append(optionNode)
      }
      control.value = String(value)
    } else {
      control = document.createElement('input')
      control.type = field.type === 'number' ? 'number' : 'text'
      if (field.type === 'number') {
        if (Number.isFinite(field.min)) control.min = String(field.min)
        if (Number.isFinite(field.max)) control.max = String(field.max)
        if (Number.isFinite(field.step)) control.step = String(field.step)
      }
      control.value = String(value)
    }
    control.id = `config-${field.key}`
    control.name = field.key
    fields.append(wrapper)
    wrapper.append(control)
    if (field.description) addText(wrapper, 'p', '', field.description)
  }
  form.append(fields)
  const saveRow = document.createElement('div')
  saveRow.className = 'save-row'
  const save = document.createElement('button')
  save.type = 'submit'
  save.className = 'save-button'
  save.textContent = 'บันทึกและโหลดใหม่'
  const saveStatus = document.createElement('span')
  saveStatus.className = 'save-status'
  saveRow.append(save, saveStatus)
  form.append(saveRow)
  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    save.disabled = true
    saveStatus.textContent = 'กำลังบันทึก…'
    const config = {}
    for (const field of plugin.configSchema || []) {
      const control = form.elements.namedItem(field.key)
      config[field.key] = field.type === 'boolean' ? control.checked : field.type === 'number' ? Number(control.value) : control.value
    }
    try {
      const result = await window.cordisDemo.savePluginConfig(plugin.id, config)
      state = result.state
      saveStatus.textContent = 'บันทึกและโหลดปลั๊กอินใหม่แล้ว'
      render()
    } catch (error) {
      saveStatus.textContent = error.message
    } finally {
      save.disabled = false
    }
  })
  configCard.append(form)
  grid.append(configCard)

  const permissionCard = document.createElement('section')
  permissionCard.className = 'detail-card'
  addText(permissionCard, 'div', 'detail-heading', `สิทธิ์ที่ manifest ระบุ · ${(plugin.permissions || []).length}`)
  const permissionList = document.createElement('div')
  permissionList.className = 'permission-list'
  for (const permission of plugin.permissions || []) {
    const item = document.createElement('div')
    item.className = 'permission-item'
    addText(item, 'div', 'permission-name', permission.name || permission.id)
    addText(item, 'div', 'permission-id', permission.id || '')
    addText(item, 'div', 'permission-description', permission.description || '')
    permissionList.append(item)
  }
  if (!plugin.permissions?.length) addText(permissionList, 'div', 'placeholder', 'manifest ไม่ได้ระบุสิทธิ์')
  permissionCard.append(permissionList)
  grid.append(permissionCard)

  const capabilityCard = document.createElement('section')
  capabilityCard.className = 'detail-card wide'
  addText(capabilityCard, 'div', 'detail-heading', 'ขอบเขตการทำงานที่ตรวจพบ')
  const capabilities = document.createElement('div')
  capabilities.className = 'capability-list'
  for (const [label, value] of [['Service ที่ขอใช้', plugin.service], ['Event/Hook ที่แจ้งไว้', plugin.event], ['UI ในแอป', plugin.hasUi ? 'มี' : 'ไม่มี']]) {
    const row = document.createElement('div')
    row.className = 'capability-row'
    addText(row, 'span', '', label)
    addText(row, 'strong', '', value)
    capabilities.append(row)
  }
  capabilityCard.append(capabilities)
  grid.append(capabilityCard)
  detail.append(grid)
}

function render() {
  renderList()
  renderDetail()
}

refreshButton.addEventListener('click', async () => {
  refreshButton.disabled = true
  refreshButton.textContent = 'กำลังตรวจ…'
  try {
    const result = await window.cordisDemo.refreshPlugins()
    state = result.state
    render()
  } catch (error) {
    const message = document.createElement('div')
    message.className = 'error-card'
    message.textContent = error.message
    errors.prepend(message)
  } finally {
    refreshButton.disabled = false
    refreshButton.textContent = 'ตรวจและรีเฟรช'
  }
})

window.cordisDemo.onState((next) => {
  state = next
  if (!selectedId || !state.plugins.some((plugin) => plugin.id === selectedId)) selectedId = state.plugins[0]?.id
  render()
})
window.cordisDemo.getState().then((initial) => {
  state = initial
  selectedId = state.plugins[0]?.id
  document.querySelector('#plugin-folder').textContent = state.pluginsDir
  render()
})
