const { contextBridge, ipcRenderer } = require('electron')

const runtimeConfig = ipcRenderer.sendSync('desktop:get-runtime-config-sync')

contextBridge.exposeInMainWorld('desktopShell', {
  config: runtimeConfig,
  getAppInfo: () => ipcRenderer.invoke('desktop:get-app-info'),
  retryStartup: () => ipcRenderer.invoke('desktop:retry-startup'),
  openExternal: (url) => ipcRenderer.invoke('desktop:open-external', url),
  openLogsFolder: () => ipcRenderer.invoke('desktop:open-logs-folder'),
  openStartupReport: () => ipcRenderer.invoke('desktop:open-startup-report'),
  copyStartupSummary: () => ipcRenderer.invoke('desktop:copy-startup-summary'),
})
