/// <reference types="vite/client" />

type DesktopShellConfig = {
  isDev: boolean
  version: string
  backendUrl: string
  frontendUrl: string
  backendPort: number
  frontendPort: number
  usingManagedBackend: boolean
}

type DesktopShellApi = {
  config: DesktopShellConfig
  getAppInfo: () => Promise<DesktopShellConfig>
  retryStartup: () => Promise<{ ok: true }>
  openExternal: (url: string) => Promise<void>
}

declare global {
  interface Window {
    desktopShell?: DesktopShellApi
  }
}

export {}
