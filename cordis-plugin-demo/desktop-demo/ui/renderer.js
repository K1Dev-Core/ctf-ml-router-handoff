const conversation = document.querySelector('#conversation')
const emptyState = document.querySelector('#empty-state')
const composer = document.querySelector('#composer')
const input = document.querySelector('#message-input')
const sendButton = document.querySelector('#send-button')
const refreshButton = document.querySelector('#refresh-plugins')
const manageButton = document.querySelector('#manage-plugins')
let latestState
const actionOutputs = new Map()

function addMessage(role, text) {
  emptyState?.remove()
  const article = document.createElement('article')
  article.className = `message ${role}`
  const label = document.createElement('div')
  label.className = 'message-label'
  label.textContent = role === 'user' ? 'คุณ' : 'Agent · local demo'
  const body = document.createElement('div')
  body.textContent = text
  article.append(label, body)
  conversation.append(article)
  conversation.scrollTop = conversation.scrollHeight
}

function detailRow(labelText, valueText) {
  const row = document.createElement('div')
  row.className = 'detail-row'
  const label = document.createElement('span')
  label.textContent = labelText
  const value = document.createElement('strong')
  value.textContent = valueText
  row.append(label, value)
  return row
}

function renderPluginUi(state) {
  const area = document.querySelector('#plugin-ui-area')
  area.replaceChildren()
  const contributions = state.pluginUi || []
  if (!contributions.length) {
    const empty = document.createElement('div')
    empty.className = 'muted'
    empty.textContent = 'ปลั๊กอินที่มี UI จะแสดงตรงนี้'
    area.append(empty)
    return
  }

  for (const contribution of contributions) {
    if (!contribution.ui) continue
    const section = document.createElement('div')
    section.className = 'plugin-console'
    const title = document.createElement('div')
    title.className = 'plugin-name'
    title.textContent = contribution.ui.title || contribution.name
    const description = document.createElement('div')
    description.className = 'plugin-description'
    description.textContent = contribution.ui.description || contribution.description
    const openWindow = document.createElement('button')
    openWindow.type = 'button'
    openWindow.className = 'plugin-open-window'
    openWindow.dataset.openPluginId = contribution.id
    openWindow.textContent = 'เปิดหน้าแยก'
    const field = document.createElement('input')
    field.className = 'plugin-console-input'
    field.type = 'text'
    field.maxLength = 500
    field.placeholder = contribution.ui.input?.placeholder || 'ข้อมูลสำหรับ action'
    field.value = contribution.ui.input?.defaultValue || ''
    const actions = document.createElement('div')
    actions.className = 'plugin-actions'
    for (const action of contribution.ui.actions || []) {
      const button = document.createElement('button')
      button.type = 'button'
      button.className = 'plugin-action-button'
      button.dataset.pluginId = contribution.id
      button.dataset.action = action.id
      button.textContent = action.label
      actions.append(button)
    }
    const output = document.createElement('pre')
    output.className = 'plugin-output'
    output.textContent = actionOutputs.get(contribution.id) || 'ผลจาก action จะแสดงตรงนี้'
    section.append(title, description, openWindow, field, actions, output)
    area.append(section)
  }
}

function renderState(state) {
  latestState = state
  document.querySelector('#cordis-version').textContent = state.cordis
  document.querySelector('#core-state').textContent = state.core
  document.querySelector('#plugin-count').textContent = String(state.plugins.length)
  document.querySelector('#refresh-status').textContent = state.refreshMessage || ''
  document.querySelector('#plugins-path').textContent = state.pluginsDir || ''

  const list = document.querySelector('#plugin-list')
  const detail = document.querySelector('#plugin-detail')
  list.replaceChildren()
  detail.replaceChildren()
  if (!state.plugins.length) {
    const empty = document.createElement('div')
    empty.className = 'muted'
    empty.textContent = 'ยังไม่มีปลั๊กอินที่โหลดได้'
    list.append(empty)
    detail.append(empty.cloneNode(true))
  }
  for (const plugin of state.plugins) {
    const card = document.createElement('div')
    card.className = 'plugin-card'
    const name = document.createElement('div')
    name.className = 'plugin-name'
    name.textContent = plugin.name
    const description = document.createElement('div')
    description.className = 'plugin-description'
    description.textContent = plugin.description
    const meta = document.createElement('div')
    meta.className = 'plugin-meta'
    meta.textContent = plugin.entry
    card.append(name, description, meta)
    list.append(card)

    const detailName = document.createElement('div')
    detailName.className = 'plugin-name'
    detailName.textContent = plugin.name
    const detailDescription = document.createElement('div')
    detailDescription.className = 'plugin-description'
    detailDescription.textContent = plugin.description
    detail.append(detailName, detailDescription, detailRow('รับ service', plugin.service), detailRow('Hook/event', plugin.event), detailRow('เพิ่มหน้า UI', plugin.hasUi ? 'ใช่' : 'ไม่มี'))
  }

  const log = document.querySelector('#event-log')
  log.replaceChildren()
  for (const item of state.logs.slice(0, 8)) {
    const row = document.createElement('div')
    row.className = 'log-item'
    const source = document.createElement('div')
    source.className = 'log-source'
    source.textContent = item.source
    const message = document.createElement('div')
    message.className = 'log-message'
    message.textContent = item.message
    const time = document.createElement('div')
    time.className = 'log-time'
    time.textContent = item.time
    row.append(source, message, time)
    log.append(row)
  }

  renderPluginUi(state)
  const errors = document.querySelector('#plugin-errors')
  errors.replaceChildren()
  for (const issue of state.pluginErrors || []) {
    const row = document.createElement('div')
    row.className = 'plugin-error'
    row.textContent = `${issue.entry}: ${issue.message}`
    errors.append(row)
  }
}

function renderTrace(trace) {
  const list = document.querySelector('#trace-list')
  list.replaceChildren()
  trace.forEach((step, index) => {
    const row = document.createElement('li')
    const number = document.createElement('span')
    number.className = 'trace-number'
    number.textContent = String(index + 1)
    const label = document.createElement('span')
    label.textContent = step
    row.append(number, label)
    list.append(row)
  })
}

refreshButton.addEventListener('click', async () => {
  refreshButton.disabled = true
  refreshButton.textContent = 'กำลังรีเฟรช…'
  try {
    const result = await window.cordisDemo.refreshPlugins()
    renderState(result.state)
    const trace = document.querySelector('#trace-list')
    trace.replaceChildren()
    const note = document.createElement('li')
    note.className = 'muted'
    note.textContent = 'อัปเดตปลั๊กอินแล้ว · ส่งข้อความเพื่อดู hook chain ใหม่'
    trace.append(note)
  } catch (error) {
    addMessage('assistant', `รีเฟรชปลั๊กอินไม่สำเร็จ: ${error.message}`)
  } finally {
    refreshButton.disabled = false
    refreshButton.textContent = 'รีเฟรชปลั๊กอิน'
  }
})

manageButton.addEventListener('click', async () => {
  manageButton.disabled = true
  try {
    await window.cordisDemo.openPluginManager()
  } catch (error) {
    addMessage('assistant', `เปิดหน้าจัดการปลั๊กอินไม่สำเร็จ: ${error.message}`)
  } finally {
    manageButton.disabled = false
  }
})

document.querySelector('#plugin-ui-area').addEventListener('click', async (event) => {
  const openButton = event.target.closest('[data-open-plugin-id]')
  if (openButton) {
    openButton.disabled = true
    try {
      await window.cordisDemo.openPluginWindow(openButton.dataset.openPluginId)
    } catch (error) {
      addMessage('assistant', `เปิดหน้า plugin ไม่สำเร็จ: ${error.message}`)
    } finally {
      openButton.disabled = false
    }
    return
  }
  const button = event.target.closest('[data-plugin-id][data-action]')
  if (!button) return
  button.disabled = true
  const section = button.closest('.plugin-console')
  const output = section.querySelector('.plugin-output')
  const field = section.querySelector('.plugin-console-input')
  output.textContent = 'กำลังทำงาน…'
  try {
    const result = await window.cordisDemo.runPluginAction(button.dataset.pluginId, button.dataset.action, { value: field.value })
    const formatted = JSON.stringify(result, null, 2)
    actionOutputs.set(button.dataset.pluginId, formatted)
    output.textContent = formatted
    renderState(await window.cordisDemo.getState())
  } catch (error) {
    output.textContent = error.message
  } finally {
    button.disabled = false
  }
})

composer.addEventListener('submit', async (event) => {
  event.preventDefault()
  const text = input.value.trim()
  if (!text || sendButton.disabled) return
  addMessage('user', text)
  input.value = ''
  sendButton.disabled = true
  try {
    const result = await window.cordisDemo.sendMessage(text)
    addMessage('assistant', result.text)
    renderTrace(result.trace)
    renderState(await window.cordisDemo.getState())
  } catch (error) {
    addMessage('assistant', `เกิดข้อผิดพลาด: ${error.message}`)
  } finally {
    sendButton.disabled = false
    input.focus()
  }
})

input.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    composer.requestSubmit()
  }
})

window.cordisDemo.onState(renderState)
window.cordisDemo.getState().then(renderState)
