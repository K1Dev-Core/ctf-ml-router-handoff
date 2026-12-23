import { app, BrowserWindow, ipcMain } from 'electron'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createRuntime } from '../core/runtime.mjs'

const here = path.dirname(fileURLToPath(import.meta.url))
let mainWindow
let managerWindow
let runtime
const pluginWindows = new Map()

function publishState() {
  if (!runtime) return
  for (const window of BrowserWindow.getAllWindows()) {
    if (!window.isDestroyed() && !window.webContents.isDestroyed()) {
      window.webContents.send('app:state', runtime.snapshot())
    }
  }
}

async function openPluginWindow(pluginId) {
  const contribution = runtime.snapshot().pluginUi.find((item) => item.id === pluginId && item.ui)
  if (!contribution) throw new Error('ปลั๊กอินนี้ไม่มีหน้า UI หรือถูกถอดออกแล้ว')
  const current = pluginWindows.get(pluginId)
  if (current && !current.isDestroyed()) {
    current.show()
    current.focus()
    return true
  }

  const window = new BrowserWindow({
    width: 720,
    height: 760,
    minWidth: 520,
    minHeight: 560,
    parent: mainWindow,
    backgroundColor: '#f5f6f7',
    title: `${contribution.ui.title || contribution.name} · Cordis Plugin`,
    webPreferences: {
      preload: path.join(here, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  })
  pluginWindows.set(pluginId, window)
  window.on('closed', () => pluginWindows.delete(pluginId))
  await window.loadFile(path.join(here, '../ui/plugin-window.html'), { query: { pluginId } })
  return true
}

async function openManagerWindow() {
  if (managerWindow && !managerWindow.isDestroyed()) {
    managerWindow.show()
    managerWindow.focus()
    return true
  }
  managerWindow = new BrowserWindow({
    width: 1360,
    height: 900,
    minWidth: 900,
    minHeight: 640,
    parent: mainWindow,
    backgroundColor: '#f5f6f7',
    title: 'Plugin Manager · Cordis',
    webPreferences: {
      preload: path.join(here, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  })
  managerWindow.on('closed', () => { managerWindow = undefined })
  await managerWindow.loadFile(path.join(here, '../ui/plugins-manager.html'))
  managerWindow.maximize()
  return true
}

async function createWindow() {
  runtime = await createRuntime({
    onChange: publishState,
    configFile: path.join(app.getPath('userData'), 'plugin-config.json'),
  })

  mainWindow = new BrowserWindow({
    width: 1240,
    height: 820,
    minWidth: 960,
    minHeight: 680,
    backgroundColor: '#f5f6f7',
    title: 'Cordis Plugin Lab',
    webPreferences: {
      preload: path.join(here, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  })

  await mainWindow.loadFile(path.join(here, '../ui/index.html'))
  mainWindow.webContents.once('did-finish-load', publishState)
}

ipcMain.handle('app:get-state', () => runtime?.snapshot())
ipcMain.handle('app:send-message', (_event, text) => runtime.sendMessage(text))
ipcMain.handle('plugins:refresh', () => runtime.refreshPlugins())
ipcMain.handle('plugins:action', (_event, pluginId, action, payload) => runtime.runPluginAction(pluginId, action, payload))
ipcMain.handle('plugins:open-window', (_event, pluginId) => openPluginWindow(pluginId))
ipcMain.handle('plugins:open-manager', () => openManagerWindow())
ipcMain.handle('plugins:save-config', (_event, pluginId, config) => runtime.updatePluginConfig(pluginId, config))

app.whenReady().then(createWindow)
app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow()
})
app.on('before-quit', () => {
  void runtime?.close()
})
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})
