const params = new URLSearchParams(location.search)
const pluginId = params.get('pluginId')
const title = document.querySelector('#window-title')
const description = document.querySelector('#window-description')
const status = document.querySelector('#window-status')
const controls = document.querySelector('#plugin-controls')
const output = document.querySelector('#plugin-output')
const closeButton = document.querySelector('#close-window')
let contribution

function render(state) {
  contribution = (state.pluginUi || []).find((item) => item.id === pluginId && item.ui)
  controls.replaceChildren()
  if (!contribution) {
    title.textContent = 'ปลั๊กอินไม่พร้อมใช้งาน'
    description.textContent = 'ปลั๊กอินนี้ถูกถอดออกหรือไม่มีหน้า UI แล้ว กลับไปที่แอปหลักแล้วกดรีเฟรชได้'
    status.textContent = 'ออฟไลน์'
    status.className = 'status error'
    return
  }

  title.textContent = contribution.ui.title || contribution.name
  description.textContent = contribution.ui.description || contribution.description || ''
  status.textContent = `ปลั๊กอิน ${contribution.name} · เชื่อมกับ Cordis host`
  status.className = 'status'

  const input = document.createElement('input')
  input.className = 'window-plugin-input'
  input.type = 'text'
  input.maxLength = 500
  input.placeholder = contribution.ui.input?.placeholder || 'ข้อมูลสำหรับ action'
  input.value = contribution.ui.input?.defaultValue || ''
  const actions = document.createElement('div')
  actions.className = 'window-plugin-actions'
  for (const action of contribution.ui.actions || []) {
    const button = document.createElement('button')
    button.type = 'button'
    button.dataset.action = action.id
    button.textContent = action.label
    actions.append(button)
  }
  actions.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-action]')
    if (!button) return
    button.disabled = true
    output.textContent = 'กำลังทำงาน…'
    try {
      const result = await window.cordisDemo.runPluginAction(pluginId, button.dataset.action, { value: input.value })
      output.textContent = JSON.stringify(result, null, 2)
    } catch (error) {
      output.textContent = error.message
    } finally {
      button.disabled = false
    }
  })
  controls.append(input, actions)
}

closeButton.addEventListener('click', () => window.close())
window.cordisDemo.onState(render)
window.cordisDemo.getState().then(render)
