const { app, BrowserWindow, Menu, clipboard, ipcMain, shell } = require('electron')
const fs = require('fs')
const http = require('http')
const net = require('net')
const path = require('path')
const { spawn } = require('child_process')

const REPO_ROOT = path.resolve(__dirname, '..')
const APP_TITLE = 'Product Parliament'
const DEFAULT_BACKEND_PORT = 8000
const DEFAULT_FRONTEND_PORTS = [4173, 5173]
const PORT_SCAN_LIMIT = 30
const STARTUP_TIMEOUT_MS = 45000

const isDev = process.env.ELECTRON_DEV === '1' && !app.isPackaged
const isVerify = process.env.ELECTRON_VERIFY === '1'
const verifyRunId = process.env.ELECTRON_VERIFY_RUN_ID || ''
const verifyExitDelayMs = (() => {
  const raw = Number(process.env.ELECTRON_VERIFY_EXIT_DELAY_MS)
  return Number.isFinite(raw) && raw > 0 ? raw : 1200
})()

// In verify mode only, allow overriding userData to an isolated directory so the
// packaged-app verification never reads or mutates the real %APPDATA%\product-parliament.
if (isVerify && process.env.ELECTRON_VERIFY_USER_DATA) {
  try {
    app.setPath('userData', process.env.ELECTRON_VERIFY_USER_DATA)
  } catch (error) {
    console.error('[electron-main] failed to override userData for verify')
    console.error(error)
  }
}

let mainWindow = null
let backendProcess = null
let frontendProcess = null
let staticServer = null
let bootInFlight = null
let shuttingDown = false

let backendUrl = `http://127.0.0.1:${DEFAULT_BACKEND_PORT}`
let frontendUrl = `http://127.0.0.1:${DEFAULT_FRONTEND_PORTS[0]}`
let backendPort = DEFAULT_BACKEND_PORT
let frontendPort = DEFAULT_FRONTEND_PORTS[0]
let usingManagedBackend = false
let startupStage = 'idle'
let lastStartupReportPath = ''
let frontendLaunchConfig = null

process.on('uncaughtException', (error) => {
  console.error('[electron-main] uncaughtException')
  console.error(error)
})

process.on('unhandledRejection', (error) => {
  console.error('[electron-main] unhandledRejection')
  console.error(error)
})

function getWindowStatePath() {
  return path.join(app.getPath('userData'), 'window-state.json')
}

function getLogsDir() {
  return path.join(app.getPath('userData'), 'logs')
}

function getStartupReportPath() {
  return path.join(getLogsDir(), 'startup-last.json')
}

function loadWindowState() {
  const fallback = {
    width: 1520,
    height: 980,
    x: undefined,
    y: undefined,
    isMaximized: false,
  }

  try {
    return {
      ...fallback,
      ...JSON.parse(fs.readFileSync(getWindowStatePath(), 'utf-8')),
    }
  } catch {
    return fallback
  }
}

function saveWindowState(win) {
  if (!win || win.isDestroyed()) {
    return
  }

  const bounds = win.getBounds()
  const state = {
    ...bounds,
    isMaximized: win.isMaximized(),
  }

  fs.mkdirSync(path.dirname(getWindowStatePath()), { recursive: true })
  fs.writeFileSync(getWindowStatePath(), JSON.stringify(state, null, 2), 'utf-8')
}

function setAppMenu() {
  const template = [
    {
      label: 'File',
      submenu: [{ role: 'quit', label: 'Exit' }],
    },
    {
      label: 'View',
      submenu: [{ role: 'reload' }, { role: 'forceReload' }, { role: 'toggleDevTools' }],
    },
    {
      label: 'Window',
      submenu: [{ role: 'minimize' }, { role: 'zoom' }],
    },
    {
      label: 'Help',
      submenu: [
        {
          label: 'Project README',
          click: () => shell.openPath(path.join(REPO_ROOT, 'README.md')),
        },
      ],
    },
  ]

  Menu.setApplicationMenu(Menu.buildFromTemplate(template))
}

function registerWindowSecurity(win) {
  win.webContents.setWindowOpenHandler(({ url }) => {
    void shell.openExternal(url)
    return { action: 'deny' }
  })

  win.webContents.on('will-navigate', (event, url) => {
    if (url.startsWith(frontendUrl) || url.startsWith('data:text/html')) {
      return
    }
    event.preventDefault()
    void shell.openExternal(url)
  })
}

function createMainWindow() {
  const state = loadWindowState()
  const win = new BrowserWindow({
    title: APP_TITLE,
    width: state.width,
    height: state.height,
    x: state.x,
    y: state.y,
    minWidth: 1200,
    minHeight: 760,
    backgroundColor: '#f7f1e6',
    autoHideMenuBar: false,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  })

  if (state.isMaximized) {
    win.maximize()
  }

  win.on('ready-to-show', () => {
    win.show()
  })

  win.on('close', () => {
    saveWindowState(win)
  })

  win.on('closed', () => {
    if (mainWindow === win) {
      mainWindow = null
    }
  })

  registerWindowSecurity(win)
  return win
}

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

function getRuntimeConfig() {
  return {
    isDev,
    version: app.getVersion(),
    backendUrl,
    frontendUrl,
    backendPort,
    frontendPort,
    usingManagedBackend,
    reusingExistingBackend: !usingManagedBackend,
    logsDir: getLogsDir(),
    startupReportPath: lastStartupReportPath || getStartupReportPath(),
    startupStage,
  }
}

function buildStartupDiagnostics(error) {
  return {
    appName: APP_TITLE,
    appTitle: APP_TITLE,
    timestamp: new Date().toISOString(),
    startupStage,
    isDev,
    isVerify,
    verifyRunId,
    backendUrl,
    frontendUrl,
    backendPort,
    frontendPort,
    usingManagedBackend,
    reusingExistingBackend: !usingManagedBackend,
    logsDir: getLogsDir(),
    startupReportPath: lastStartupReportPath || getStartupReportPath(),
    windowStatePath: getWindowStatePath(),
    backendRuntime: (() => { try { return resolveBackendRuntime() } catch { return null } })(),
    cwd: REPO_ROOT,
    platform: process.platform,
    arch: process.arch,
    versions: {
      chrome: process.versions.chrome,
      electron: process.versions.electron,
      node: process.versions.node,
    },
    frontendLaunchConfig,
    error: error == null ? null : {
      message: error instanceof Error ? error.message : String(error),
      stack: error instanceof Error ? error.stack || error.message : String(error),
    },
  }
}

function saveStartupDiagnostics(error) {
  try {
    const reportPath = getStartupReportPath()
    fs.mkdirSync(getLogsDir(), { recursive: true })
    fs.writeFileSync(reportPath, JSON.stringify(buildStartupDiagnostics(error), null, 2), 'utf-8')
    lastStartupReportPath = reportPath
  } catch (diagnosticError) {
    console.error('[electron-main] failed to write startup diagnostics')
    console.error(diagnosticError)
  }
}

function explainStartupError(error) {
  const message = error instanceof Error ? error.message : String(error)

  if (message.includes('frontend build artifact not found')) {
    return '未找到前端构建产物。请先执行 `npm run electron:build`，再重新启动桌面壳。'
  }

  if (message.includes('backend python not found')) {
    return '没有找到后端 Python 环境。请确认 `backend/.venv/Scripts/python.exe` 存在。'
  }

  if (message.includes('occupied')) {
    return '本地端口被占用。请先关闭占用端口的程序，或查看日志确认是哪一个服务冲突。'
  }

  if (message.includes('backend health check timeout')) {
    return '后端已经尝试启动，但健康检查超时。优先查看 backend stderr 日志。'
  }

  if (message.includes('frontend page timeout')) {
    return '前端页面没有按预期就绪。优先查看 frontend 日志确认 dev server 或静态页面服务状态。'
  }

  return '桌面壳没有成功启动。你可以先查看日志目录和诊断文件，再尝试重试启动。'
}

function getStartupSummaryText() {
  const reportPath = lastStartupReportPath || getStartupReportPath()
  if (fs.existsSync(reportPath)) {
    try {
      const report = JSON.parse(fs.readFileSync(reportPath, 'utf-8'))
      return [
        `app: ${report.appName || report.appTitle || APP_TITLE}`,
        `timestamp: ${report.timestamp || ''}`,
        `stage: ${report.startupStage || ''}`,
        `backend: ${report.backendUrl || ''}`,
        `frontend: ${report.frontendUrl || ''}`,
        `reuseExistingBackend: ${String(report.reusingExistingBackend ?? false)}`,
        `frontendCommand: ${report.frontendLaunchConfig?.command || ''}`,
        `runtime: ${JSON.stringify(report.backendRuntime) || ''}`,
        `logs: ${report.logsDir || ''}`,
        `error: ${report.error?.message || ''}`,
      ].join('\n')
    } catch {}
  }

  return [
    `app: ${APP_TITLE}`,
    `stage: ${startupStage}`,
    `backend: ${backendUrl}`,
    `frontend: ${frontendUrl}`,
    `logs: ${getLogsDir()}`,
  ].join('\n')
}

async function loadStatusPage(title, message, detail = '', retry = false) {
  if (!mainWindow) {
    return
  }

  const runtimeConfig = getRuntimeConfig()
  const diagnosticsSummary = [
    `startupStage: ${runtimeConfig.startupStage}`,
    `backendUrl: ${runtimeConfig.backendUrl}`,
    `frontendUrl: ${runtimeConfig.frontendUrl}`,
    `logsDir: ${runtimeConfig.logsDir}`,
    `startupReport: ${runtimeConfig.startupReportPath}`,
    `reuseExistingBackend: ${String(runtimeConfig.reusingExistingBackend)}`,
  ].join('\n')

  const actions = retry
    ? `
      <div style="display:flex;flex-wrap:wrap;gap:12px;margin-top:20px;">
        <button id="retry" style="padding:10px 16px;border-radius:999px;border:1px solid #d6c2a8;background:#101318;color:#f8f5ef;cursor:pointer;">重试启动</button>
        <button id="open-logs" style="padding:10px 16px;border-radius:999px;border:1px solid #d6c2a8;background:#ffffff;color:#101318;cursor:pointer;">打开日志目录</button>
        <button id="open-report" style="padding:10px 16px;border-radius:999px;border:1px solid #d6c2a8;background:#ffffff;color:#101318;cursor:pointer;">打开诊断文件</button>
        <button id="copy-report" style="padding:10px 16px;border-radius:999px;border:1px solid #d6c2a8;background:#ffffff;color:#101318;cursor:pointer;">复制诊断摘要</button>
      </div>
    `
    : ''

  const script = retry
    ? `<script>
        document.getElementById('retry')?.addEventListener('click', () => window.desktopShell?.retryStartup?.())
        document.getElementById('open-logs')?.addEventListener('click', () => window.desktopShell?.openLogsFolder?.())
        document.getElementById('open-report')?.addEventListener('click', () => window.desktopShell?.openStartupReport?.())
        document.getElementById('copy-report')?.addEventListener('click', async () => {
          const result = await window.desktopShell?.copyStartupSummary?.()
          if (result?.ok) {
            const tip = document.getElementById('copy-tip')
            if (tip) {
              tip.textContent = '诊断摘要已复制'
            }
          }
        })
      </script>`
    : ''

  const html = `<!doctype html>
  <html lang="zh-CN">
    <body style="margin:0;font-family:'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif;background:#f7f1e6;color:#101318;display:flex;min-height:100vh;align-items:center;justify-content:center;">
      <main style="width:min(760px,calc(100vw - 48px));padding:32px;border:1px solid rgba(255,255,255,0.7);border-radius:24px;background:rgba(255,255,255,0.85);box-shadow:0 20px 60px rgba(17,24,39,0.08);">
        <div style="font-size:11px;font-weight:700;letter-spacing:0.28em;text-transform:uppercase;color:#c46a15;">Product Parliament Desktop</div>
        <h1 style="margin:12px 0 0;font-size:28px;">${escapeHtml(title)}</h1>
        <p style="margin:16px 0 0;line-height:1.8;color:#4b5563;">${escapeHtml(message)}</p>
        ${diagnosticsSummary ? `<pre style="margin-top:16px;padding:16px;border-radius:16px;background:#f3ede3;color:#3f3f46;overflow:auto;font:12px/1.6 'Cascadia Code','Consolas',monospace;">${escapeHtml(diagnosticsSummary)}</pre>` : ''}
        ${detail ? `<pre style="margin-top:16px;padding:16px;border-radius:16px;background:#101318;color:#f8f5ef;overflow:auto;font:13px/1.6 'Cascadia Code','Consolas',monospace;">${escapeHtml(detail)}</pre>` : ''}
        ${actions}
        <p id="copy-tip" style="margin:12px 0 0;color:#6b7280;font-size:12px;"></p>
      </main>
      ${script}
    </body>
  </html>`

  await mainWindow.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(html)}`)
}

async function setStartupStage(stage, message) {
  startupStage = stage
  if (!mainWindow) {
    return
  }
  await loadStatusPage('正在启动桌面工作台', message)
}

const LOG_ROTATE_MAX_BYTES = 5 * 1024 * 1024
const ROTATABLE_LOGS = [
  'backend-stdout.log',
  'backend-stderr.log',
  'frontend-stdout.log',
  'frontend-stderr.log',
  'startup.log',
]

function rotateLogsIfNeeded() {
  // startup-last.json is intentionally NOT rotated. Rotation failure must never block startup.
  try {
    const logDir = getLogsDir()
    if (!fs.existsSync(logDir)) {
      return
    }
    for (const name of ROTATABLE_LOGS) {
      const filePath = path.join(logDir, name)
      try {
        if (!fs.existsSync(filePath)) {
          continue
        }
        const stat = fs.statSync(filePath)
        if (stat.size <= LOG_ROTATE_MAX_BYTES) {
          continue
        }
        const rotated = `${filePath}.1`
        if (fs.existsSync(rotated)) {
          fs.rmSync(rotated, { force: true })
        }
        fs.renameSync(filePath, rotated)
      } catch {}
    }
  } catch {}
}

function logProcessOutput(channel, chunk) {
  const text = chunk.toString()
  process.stdout.write(`[${channel}] ${text}`)

  try {
    const logDir = getLogsDir()
    fs.mkdirSync(logDir, { recursive: true })
    fs.appendFileSync(path.join(logDir, `${channel}.log`), text, 'utf-8')
  } catch {}
}

function resolveNodeExecutable() {
  const candidates = [
    process.env.PP_NODE_EXE,
    process.env.npm_node_execpath,
    process.env.NODE_EXE,
    process.execPath && !path.basename(process.execPath).toLowerCase().startsWith('electron') ? process.execPath : '',
  ]
    .map((item) => (typeof item === 'string' ? item.trim() : ''))
    .filter(Boolean)

  for (const candidate of candidates) {
    if (candidate.toLowerCase() === 'node' || candidate.toLowerCase() === 'node.exe' || fs.existsSync(candidate)) {
      return candidate
    }
  }

  return process.platform === 'win32' ? 'node.exe' : 'node'
}

function validateSpawnValue(label, value) {
  if (typeof value !== 'string' || !value.trim()) {
    throw new Error(`${label} is empty before spawn`)
  }
}

function createSpawnError(error, context) {
  const detail = JSON.stringify(context, null, 2)
  const originalMessage = error instanceof Error ? error.message : String(error)
  const wrapped = new Error(`frontend spawn failed: ${originalMessage}\n${detail}`)
  if (error instanceof Error && error.stack) {
    wrapped.stack = `${wrapped.message}\n${error.stack}`
  }
  return wrapped
}

function trackChildLogs(processName, child) {
  child.stdout.on('data', (chunk) => logProcessOutput(`${processName}-stdout`, chunk))
  child.stderr.on('data', (chunk) => logProcessOutput(`${processName}-stderr`, chunk))
}

function checkPortAvailable(port) {
  return new Promise((resolve) => {
    const server = net.createServer()

    server.once('error', () => resolve(false))
    server.once('listening', () => {
      server.close(() => resolve(true))
    })

    server.listen(port, '127.0.0.1')
  })
}

function waitForUrl(url, timeoutMs, label) {
  const start = Date.now()

  return new Promise((resolve, reject) => {
    const attempt = () => {
      const request = http.get(url, (response) => {
        response.resume()
        if (response.statusCode && response.statusCode >= 200 && response.statusCode < 400) {
          resolve()
          return
        }
        retry()
      })

      request.on('error', retry)
      request.setTimeout(1500, () => {
        request.destroy()
        retry()
      })
    }

    const retry = () => {
      if (Date.now() - start > timeoutMs) {
        reject(new Error(`${label} timeout: ${url}`))
        return
      }
      setTimeout(attempt, 400)
    }

    attempt()
  })
}

function requestJson(url) {
  return new Promise((resolve, reject) => {
    const request = http.get(url, (response) => {
      let raw = ''
      response.setEncoding('utf8')
      response.on('data', (chunk) => {
        raw += chunk
      })
      response.on('end', () => {
        if (!response.statusCode || response.statusCode < 200 || response.statusCode >= 400) {
          reject(new Error(`request failed: ${url} (${response.statusCode || 'unknown'})`))
          return
        }

        try {
          resolve(JSON.parse(raw))
        } catch (error) {
          reject(error)
        }
      })
    })

    request.on('error', reject)
    request.setTimeout(2000, () => {
      request.destroy(new Error(`request timeout: ${url}`))
    })
  })
}

function parseEnvValue(content, key) {
  const pattern = new RegExp(`^${key}\\s*=\\s*(.*)$`, 'm')
  const match = content.match(pattern)
  if (!match) {
    return ''
  }

  return match[1].trim().replace(/^['"]|['"]$/g, '')
}

function readDesktopModelConfig() {
  const envFile = path.join(app.getPath('userData'), '.env')
  if (!fs.existsSync(envFile)) {
    return null
  }

  try {
    const content = fs.readFileSync(envFile, 'utf-8')
    return {
      envFile,
      model: parseEnvValue(content, 'LLM_MODEL'),
      baseUrl: parseEnvValue(content, 'LLM_BASE_URL'),
    }
  } catch {
    return null
  }
}

function normalizeConfigValue(value) {
  return String(value ?? '').trim().replace(/\/+$/, '')
}

async function readBackendModelConfig(port) {
  try {
    return await requestJson(`http://127.0.0.1:${port}/api/v1/product-parliament/settings/model-config`)
  } catch {
    return null
  }
}

async function isProductParliamentBackend(port, desiredConfig = null) {
  try {
    const [health, openapi] = await Promise.all([
      requestJson(`http://127.0.0.1:${port}/health`),
      requestJson(`http://127.0.0.1:${port}/openapi.json`),
    ])

    if (health?.status !== 'ok' || openapi?.info?.title !== APP_TITLE) {
      return false
    }

    if (!desiredConfig) {
      return true
    }

    const backendConfig = await readBackendModelConfig(port)
    if (!backendConfig) {
      return false
    }

    if (desiredConfig.model && backendConfig.model && backendConfig.model !== desiredConfig.model) {
      return false
    }

    if (
      desiredConfig.baseUrl &&
      backendConfig.baseUrl &&
      normalizeConfigValue(backendConfig.baseUrl) !== normalizeConfigValue(desiredConfig.baseUrl)
    ) {
      return false
    }

    return true
  } catch {
    return false
  }
}

async function findAvailablePort(preferredPort) {
  for (let offset = 0; offset < PORT_SCAN_LIMIT; offset += 1) {
    const port = preferredPort + offset
    if (await checkPortAvailable(port)) {
      return port
    }
  }

  throw new Error(`no available port from ${preferredPort}`)
}

async function resolveFrontendPort() {
  for (const preferredPort of DEFAULT_FRONTEND_PORTS) {
    if (await checkPortAvailable(preferredPort)) {
      return preferredPort
    }
  }

  return findAvailablePort(DEFAULT_FRONTEND_PORTS[0] + 1)
}

async function resolveBackendPlan(resolvedFrontendPort) {
  const desktopModelConfig = readDesktopModelConfig()

  // In verify mode, honor an explicit isolated backend port so the packaged
  // verification never competes for port 8000 and never reuses any external backend.
  if (isVerify && process.env.PP_VERIFY_BACKEND_PORT) {
    const forcedPort = Number(process.env.PP_VERIFY_BACKEND_PORT)
    if (Number.isFinite(forcedPort) && forcedPort > 0) {
      return { port: forcedPort, reuseExisting: false, message: `verify backend port ${forcedPort}` }
    }
  }

  if (await checkPortAvailable(DEFAULT_BACKEND_PORT)) {
    return {
      port: DEFAULT_BACKEND_PORT,
      reuseExisting: false,
      message: '',
    }
  }

  if (
    !isVerify &&
    (resolvedFrontendPort === 4173 || resolvedFrontendPort === 5173) &&
    (await isProductParliamentBackend(DEFAULT_BACKEND_PORT, desktopModelConfig))
  ) {
    return {
      port: DEFAULT_BACKEND_PORT,
      reuseExisting: true,
      message: `reuse Product Parliament backend on ${DEFAULT_BACKEND_PORT}`,
    }
  }

  if (
    desktopModelConfig &&
    (resolvedFrontendPort === 4173 || resolvedFrontendPort === 5173) &&
    !(await checkPortAvailable(DEFAULT_BACKEND_PORT))
  ) {
    const fallbackPort = await findAvailablePort(DEFAULT_BACKEND_PORT + 1)
    return {
      port: fallbackPort,
      reuseExisting: false,
      message: `existing backend config does not match desktop .env; starting a fresh backend on ${fallbackPort}`,
    }
  }

  const fallbackPort = await findAvailablePort(DEFAULT_BACKEND_PORT + 1)
  return {
    port: fallbackPort,
    reuseExisting: false,
    message: `backend port ${DEFAULT_BACKEND_PORT} is occupied, fallback to ${fallbackPort}`,
  }
}

// Diagnostics-only: instantaneous check, never blocks. Used purely for status reporting,
// so a false negative here (mid-extraction) only affects a JSON field, not startup logic.
function resolveBackendRuntime() {
  if (isDev || !app.isPackaged) {
    const python = process.env.PP_BACKEND_PYTHON || path.join(REPO_ROOT, 'backend', '.venv', 'Scripts', 'python.exe')
    return { type: 'python', python, root: path.join(REPO_ROOT, 'backend') }
  }

  const bundleExe = path.join(process.resourcesPath, 'backend_bundle', 'backend_server', 'backend_server.exe')
  if (fs.existsSync(bundleExe)) {
    return { type: 'bundle', exe: bundleExe }
  }

  const packagedPython = path.join(process.resourcesPath, 'backend', '.venv', 'Scripts', 'python.exe')
  const packagedRoot = path.join(process.resourcesPath, 'backend')
  return { type: 'python', python: packagedPython, root: packagedRoot }
}

// Portable builds self-extract to a Temp dir in the background: the NSIS launcher starts the
// Electron process before the (tens of MB, thousands of files) backend_bundle finishes copying.
// A one-shot existsSync() right after app.whenReady() can therefore see a half-extracted install
// and wrongly decide the bundle "doesn't exist", falling back to a venv path that is never
// packaged in production. Poll with a timeout before concluding the bundle is really missing.
const BUNDLE_EXTRACT_WAIT_MS = 20000
const BUNDLE_EXTRACT_POLL_MS = 300

function waitForFile(filePath, timeoutMs) {
  return new Promise((resolve) => {
    const start = Date.now()
    const check = () => {
      if (fs.existsSync(filePath)) {
        resolve(true)
        return
      }
      if (Date.now() - start > timeoutMs) {
        resolve(false)
        return
      }
      setTimeout(check, BUNDLE_EXTRACT_POLL_MS)
    }
    check()
  })
}

async function resolveBackendRuntimeAsync() {
  // Dev mode or unpackaged (e.g. verify:desktop): use repo venv python
  if (isDev || !app.isPackaged) {
    const python = process.env.PP_BACKEND_PYTHON || path.join(REPO_ROOT, 'backend', '.venv', 'Scripts', 'python.exe')
    return { type: 'python', python, root: path.join(REPO_ROOT, 'backend') }
  }

  // Production packaged: prefer PyInstaller bundle in resources. Portable self-extraction may
  // still be in progress, so wait for it rather than judging on the first check.
  const bundleExe = path.join(process.resourcesPath, 'backend_bundle', 'backend_server', 'backend_server.exe')
  if (await waitForFile(bundleExe, BUNDLE_EXTRACT_WAIT_MS)) {
    return { type: 'bundle', exe: bundleExe }
  }

  // Fallback: venv in resources (legacy, will warn)
  const packagedPython = path.join(process.resourcesPath, 'backend', '.venv', 'Scripts', 'python.exe')
  const packagedRoot = path.join(process.resourcesPath, 'backend')
  console.warn('[electron-main] bundle not found after waiting, falling back to packaged venv')
  return { type: 'python', python: packagedPython, root: packagedRoot }
}

async function spawnBackend(port, allowedOrigins) {
  const runtime = await resolveBackendRuntimeAsync()
  const userData = app.getPath('userData')
  const dbPath = path.join(userData, 'data', 'product_parliament.sqlite3')
  const envFile = path.join(userData, '.env')

  fs.mkdirSync(path.dirname(dbPath), { recursive: true })

  if (runtime.type === 'bundle') {
    if (!fs.existsSync(runtime.exe)) {
      throw new Error(`backend bundle not found: ${runtime.exe}`)
    }

    const args = [
      '--host', '127.0.0.1',
      '--port', String(port),
      '--allowed-origins', allowedOrigins.join(','),
      '--db-path', dbPath,
    ]
    if (fs.existsSync(envFile)) {
      args.push('--env-file', envFile)
    }

    logProcessOutput('startup', Buffer.from(`backend bundle: ${runtime.exe} ${args.join(' ')}\n`, 'utf-8'))

    return spawn(runtime.exe, args, {
      cwd: path.dirname(runtime.exe),
      env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    })
  }

  // python + uvicorn path (dev or legacy fallback)
  if (!fs.existsSync(runtime.python)) {
    throw new Error(`backend python not found: ${runtime.python}`)
  }

  const spawnEnv = {
    ...process.env,
    PYTHONIOENCODING: 'utf-8',
    FRONTEND_ORIGINS: allowedOrigins.join(','),
  }

  if (!isDev) {
    spawnEnv.PRODUCT_PARLIAMENT_DB_PATH = dbPath
    if (fs.existsSync(envFile)) {
      spawnEnv.PP_ENV_FILE = envFile
    }
  }

  return spawn(
    runtime.python,
    ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(port), '--app-dir', runtime.root],
    {
      cwd: runtime.root,
      env: spawnEnv,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    },
  )
}

function spawnFrontendDevServer(port, apiBaseUrl) {
  const env = {
    ...process.env,
    VITE_API_BASE_URL: apiBaseUrl,
  }

  const nodeExecutable = resolveNodeExecutable()
  const viteCli = path.resolve(REPO_ROOT, 'frontend', 'node_modules', 'vite', 'bin', 'vite.js')
  const cwd = path.resolve(REPO_ROOT, 'frontend')
  const args = [viteCli, '--config', 'vite.build.config.mjs', '--configLoader', 'runner', '--host', '127.0.0.1', '--port', String(port), '--strictPort']

  validateSpawnValue('nodeExecutable', nodeExecutable)
  validateSpawnValue('viteCli', viteCli)
  validateSpawnValue('cwd', cwd)

  if (!fs.existsSync(viteCli)) {
    throw new Error(`vite cli not found: ${viteCli}`)
  }

  frontendLaunchConfig = {
    command: nodeExecutable,
    args,
    cwd,
    apiBaseUrl,
  }

  logProcessOutput(
    'startup',
    Buffer.from(`frontend spawn command=${nodeExecutable} cwd=${cwd} args=${JSON.stringify(args)} api=${apiBaseUrl}\n`, 'utf-8'),
  )

  try {
    return spawn(nodeExecutable, args, {
      cwd,
      env,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
      shell: false,
    })
  } catch (error) {
    throw createSpawnError(error, frontendLaunchConfig)
  }
}

function resolveFrontendBuildRoot() {
  const packagedCandidate = path.join(process.resourcesPath, 'app.asar', 'frontend', 'dist')
  const repoCandidate = path.join(REPO_ROOT, 'frontend', 'dist')
  if (fs.existsSync(path.join(repoCandidate, 'index.html'))) {
    return repoCandidate
  }
  return packagedCandidate
}

function sendFile(response, filePath) {
  fs.readFile(filePath, (error, content) => {
    if (error) {
      response.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' })
      response.end('desktop static server error')
      return
    }

    const extension = path.extname(filePath).toLowerCase()
    const contentType =
      {
        '.css': 'text/css; charset=utf-8',
        '.html': 'text/html; charset=utf-8',
        '.ico': 'image/x-icon',
        '.jpeg': 'image/jpeg',
        '.jpg': 'image/jpeg',
        '.js': 'text/javascript; charset=utf-8',
        '.json': 'application/json; charset=utf-8',
        '.png': 'image/png',
        '.svg': 'image/svg+xml',
        '.txt': 'text/plain; charset=utf-8',
        '.woff': 'font/woff',
        '.woff2': 'font/woff2',
      }[extension] || 'application/octet-stream'
    response.writeHead(200, { 'Content-Type': contentType })
    response.end(content)
  })
}

function createStaticServer(rootDir) {
  const resolvedRoot = path.resolve(rootDir)
  return http.createServer((request, response) => {
    const requestPath = decodeURIComponent((request.url || '/').split('?')[0])
    const trimmedPath = requestPath === '/' ? '/index.html' : requestPath
    const safeRelativePath = path.normalize(trimmedPath).replace(/^(\.\.[/\\])+/, '')
    let candidatePath = path.resolve(path.join(rootDir, safeRelativePath))

    // startsWith(resolvedRoot) alone would also match a sibling dir like
    // "<resolvedRoot>-evil"; require an exact match or a path-separator boundary.
    if (candidatePath !== resolvedRoot && !candidatePath.startsWith(resolvedRoot + path.sep)) {
      response.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8' })
      response.end('forbidden')
      return
    }

    if (fs.existsSync(candidatePath) && fs.statSync(candidatePath).isDirectory()) {
      candidatePath = path.join(candidatePath, 'index.html')
    }

    if (!fs.existsSync(candidatePath)) {
      candidatePath = path.join(rootDir, 'index.html')
    }

    sendFile(response, candidatePath)
  })
}

async function startStaticFrontendServer(port) {
  const frontendRoot = resolveFrontendBuildRoot()
  const frontendEntry = path.join(frontendRoot, 'index.html')

  if (!fs.existsSync(frontendEntry)) {
    throw new Error(`frontend build artifact not found: ${frontendEntry}`)
  }

  staticServer = createStaticServer(frontendRoot)

  await new Promise((resolve, reject) => {
    staticServer.once('error', reject)
    staticServer.listen(port, '127.0.0.1', () => resolve())
  })
}

async function stopProcessTree(child) {
  if (!child || child.killed) {
    return
  }

  if (process.platform === 'win32') {
    await new Promise((resolve) => {
      const softKill = spawn('taskkill', ['/pid', String(child.pid), '/T'], { windowsHide: true })
      const timer = setTimeout(() => {
        const forceKill = spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], { windowsHide: true })
        forceKill.once('exit', () => resolve())
        forceKill.once('error', () => resolve())
      }, 2500)

      softKill.once('exit', () => {
        clearTimeout(timer)
        resolve()
      })

      softKill.once('error', () => {
        clearTimeout(timer)
        resolve()
      })
    })
    return
  }

  try {
    child.kill('SIGTERM')
  } catch {}
}

async function closeStaticServer() {
  if (!staticServer) {
    return
  }

  const server = staticServer
  staticServer = null

  await new Promise((resolve) => {
    server.close(() => resolve())
  })
}

async function stopServices() {
  const backend = backendProcess
  const frontend = frontendProcess
  backendProcess = null
  frontendProcess = null
  usingManagedBackend = false

  await Promise.all([closeStaticServer(), stopProcessTree(backend), stopProcessTree(frontend)])
}

async function startServices() {
  await setStartupStage('resolving-ports', '正在检查前后端端口并决定是否复用已有服务。')
  frontendLaunchConfig = null
  frontendPort = await resolveFrontendPort()
  frontendUrl = `http://127.0.0.1:${frontendPort}`

  const backendPlan = await resolveBackendPlan(frontendPort)
  backendPort = backendPlan.port
  backendUrl = `http://127.0.0.1:${backendPort}`
  usingManagedBackend = !backendPlan.reuseExisting

  if (backendPlan.message) {
    console.log(`[electron-main] ${backendPlan.message}`)
  }

  if (!backendPlan.reuseExisting) {
    await setStartupStage('starting-backend', '正在启动本地 FastAPI 后端。')
    backendProcess = await spawnBackend(backendPort, [
      `http://127.0.0.1:${frontendPort}`,
      `http://localhost:${frontendPort}`,
    ])
    trackChildLogs('backend', backendProcess)
  }

  await setStartupStage('waiting-backend-health', '正在等待后端健康检查通过。')
  await waitForUrl(`${backendUrl}/health`, STARTUP_TIMEOUT_MS, 'backend health check')

  if (isDev) {
    await setStartupStage('starting-frontend-dev', '正在启动前端 Vite dev server。')
    frontendProcess = spawnFrontendDevServer(frontendPort, backendUrl)
    trackChildLogs('frontend', frontendProcess)
  } else {
    await setStartupStage('starting-frontend-static', '正在启动本地静态页面服务。')
    await startStaticFrontendServer(frontendPort)
  }

  await setStartupStage('waiting-frontend', '正在等待前端页面资源就绪。')
  await waitForUrl(frontendUrl, STARTUP_TIMEOUT_MS, 'frontend page')
}

async function loadMainApp() {
  if (!mainWindow) {
    return
  }

  startupStage = 'loading-window'
  await mainWindow.loadURL(frontendUrl)
}

async function bootApplication() {
  if (bootInFlight) {
    return bootInFlight
  }

  bootInFlight = (async () => {
    rotateLogsIfNeeded()
    startupStage = 'showing-status-page'
    await loadStatusPage('正在启动桌面工作台', '正在启动本地后端并检查前端资源，请稍等。')

    try {
      await setStartupStage('stopping-previous-services', '正在清理上一次遗留的本地服务。')
      await stopServices()
      await startServices()
      await setStartupStage('loading-window', '正在把工作台加载到桌面窗口。')
      await loadMainApp()
      startupStage = 'ready'
      saveStartupDiagnostics(null)

      if (isVerify) {
        setTimeout(() => {
          app.quit()
        }, verifyExitDelayMs)
      }
    } catch (error) {
      startupStage = 'failed'
      saveStartupDiagnostics(error)
      await stopServices()
      const detail = error instanceof Error ? error.stack || error.message : String(error)
      await loadStatusPage(
        '桌面工作台启动失败',
        explainStartupError(error),
        detail,
        true,
      )

      if (isVerify) {
        console.error('verify:desktop failed')
        console.error(getStartupSummaryText())
        app.exit(1)
      }
    } finally {
      bootInFlight = null
    }
  })()

  return bootInFlight
}

function focusMainWindow() {
  if (!mainWindow) {
    return
  }

  if (mainWindow.isMinimized()) {
    mainWindow.restore()
  }

  mainWindow.show()
  mainWindow.focus()
}

ipcMain.on('desktop:get-runtime-config-sync', (event) => {
  event.returnValue = getRuntimeConfig()
})

ipcMain.handle('desktop:get-app-info', () => getRuntimeConfig())

ipcMain.handle('desktop:retry-startup', async () => {
  await bootApplication()
  return { ok: startupStage === 'ready', stage: startupStage }
})

ipcMain.handle('desktop:open-external', async (_event, url) => {
  if (typeof url === 'string' && url.trim()) {
    await shell.openExternal(url)
  }
})

ipcMain.handle('desktop:open-logs-folder', async () => {
  const target = getLogsDir()
  fs.mkdirSync(target, { recursive: true })
  return shell.openPath(target)
})

ipcMain.handle('desktop:open-startup-report', async () => {
  const reportPath = lastStartupReportPath || getStartupReportPath()
  if (!fs.existsSync(reportPath)) {
    saveStartupDiagnostics(new Error('startup report generated on demand'))
  }
  return shell.openPath(lastStartupReportPath || getStartupReportPath())
})

ipcMain.handle('desktop:copy-startup-summary', async () => {
  const summary = getStartupSummaryText()
  clipboard.writeText(summary)
  return { ok: true, summary }
})

if (!app.requestSingleInstanceLock()) {
  app.quit()
} else {
  app.on('second-instance', () => {
    focusMainWindow()
  })

  app.whenReady().then(async () => {
    setAppMenu()
    mainWindow = createMainWindow()
    await bootApplication()
  })
}

app.on('activate', async () => {
  if (!mainWindow) {
    mainWindow = createMainWindow()
    await bootApplication()
  }
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit()
  }
})

app.on('before-quit', (event) => {
  if (shuttingDown) {
    return
  }

  shuttingDown = true
  event.preventDefault()

  if (mainWindow) {
    saveWindowState(mainWindow)
  }

  stopServices().finally(() => {
    app.exit(0)
  })
})
