const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('cordisDemo', {
  getState: () => ipcRenderer.invoke('app:get-state'),
  sendMessage: (text) => ipcRenderer.invoke('app:send-message', text),
  refreshPlugins: () => ipcRenderer.invoke('plugins:refresh'),
  runPluginAction: (pluginId, action, payload) => ipcRenderer.invoke('plugins:action', pluginId, action, payload),
  openPluginWindow: (pluginId) => ipcRenderer.invoke('plugins:open-window', pluginId),
  openPluginManager: () => ipcRenderer.invoke('plugins:open-manager'),
  savePluginConfig: (pluginId, config) => ipcRenderer.invoke('plugins:save-config', pluginId, config),
  onState: (callback) => {
    const listener = (_event, state) => callback(state)
    ipcRenderer.on('app:state', listener)
    return () => ipcRenderer.removeListener('app:state', listener)
  },
})
