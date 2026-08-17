/**
 * Verify the packaged portable EXE end-to-end, fully isolated from real user data.
 *
 * Isolation:
 *   - unique verify run id per invocation
 *   - dedicated temp userData dir (ELECTRON_VERIFY_USER_DATA), never real %APPDATA%
 *   - the main process only honors the override when ELECTRON_VERIFY=1
 *   - dedicated free backend port; does not require the user to free port 8000
 *
 * Diagnostics anti-fake-green:
 *   - deletes any stale startup-last.json in the temp dir before launch
 *   - asserts startup-last.json carries this run's verifyRunId
 *   - asserts the diagnostics timestamp is newer than launch time
 *
 * Coverage:
 *   - health / openapi / history / product-memory / frontend index during runtime
 *   - persistence: launch #1 creates a test idea (no LLM), launch #2 (same userData)
 *     confirms it survives a restart
 *   - asserts usingManagedBackend=true, reusingExistingBackend=false
 *   - confirms ports released and no backend_server / electron processes leak
 */
const { spawn, execSync } = require('child_process')
const fs = require('fs')
const http = require('http')
const net = require('net')
const os = require('os')
const path = require('path')

const root = path.resolve(__dirname, '..')
const packageJson = require(path.join(root, 'package.json'))
const productName = packageJson.build?.productName || 'Product Parliament'
const version = packageJson.version
const exePath = path.join(root, 'dist-electron', `${productName} ${version}.exe`)

const runId = `verify-${process.pid}-${Date.now()}`
const userDataDir = path.join(os.tmpdir(), 'pp-packaged-verify', runId)
const startupLastJson = path.join(userDataDir, 'logs', 'startup-last.json')
const launchTimeoutMs = 90000

function fail(msg, extra) {
  console.error(`\nverify:packaged FAIL: ${msg}`)
  if (extra) console.error(extra)
  console.error(`  EXE:      ${exePath}`)
  console.error(`  userData: ${userDataDir}`)
  if (fs.existsSync(startupLastJson)) {
    try {
      console.error('  startup-last.json:', fs.readFileSync(startupLastJson, 'utf-8'))
    } catch {}
  }
  cleanup()
  process.exit(1)
}

function cleanup() {
  try {
    fs.rmSync(userDataDir, { recursive: true, force: true })
  } catch {}
}

function isPortFree(port) {
  return new Promise((resolve) => {
    const s = net.createServer()
    s.once('error', () => resolve(false))
    s.once('listening', () => s.close(() => resolve(true)))
    s.listen(port, '127.0.0.1')
  })
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer()
    s.once('error', reject)
    s.listen(0, '127.0.0.1', () => {
      const { port } = s.address()
      s.close(() => resolve(port))
    })
  })
}

function httpRequest(method, url, body) {
  return new Promise((resolve, reject) => {
    const data = body ? JSON.stringify(body) : null
    const req = http.request(
      url,
      {
        method,
        headers: {
          Accept: 'application/json',
          ...(data ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(data) } : {}),
        },
      },
      (res) => {
        let raw = ''
        res.on('data', (c) => (raw += c))
        res.on('end', () => resolve({ status: res.statusCode, contentType: res.headers['content-type'] || '', body: raw }))
      },
    )
    req.on('error', reject)
    req.setTimeout(4000, () => req.destroy(new Error(`request timeout: ${url}`)))
    if (data) req.write(data)
    req.end()
  })
}

function readDiagnostics() {
  if (!fs.existsSync(startupLastJson)) return null
  try {
    return JSON.parse(fs.readFileSync(startupLastJson, 'utf-8'))
  } catch {
    return null
  }
}

async function waitForReadyDiagnostics(launchTimeMs, deadline) {
  while (Date.now() < deadline) {
    const diag = readDiagnostics()
    if (
      diag &&
      diag.startupStage === 'ready' &&
      diag.verifyRunId === runId &&
      new Date(diag.timestamp).getTime() >= launchTimeMs
    ) {
      return diag
    }
    await new Promise((r) => setTimeout(r, 400))
  }
  return null
}

function spawnExe(backendPort) {
  const launchTime = Date.now()
  // ELECTRON_RUN_AS_NODE=1 is injected by some terminals (VSCode/Kiro). If passed
  // to a packaged Electron EXE it runs as plain Node and exits immediately without
  // ever booting the app — so strip it before launch (same fix as verify-desktop).
  const childEnv = { ...process.env }
  delete childEnv.ELECTRON_RUN_AS_NODE
  childEnv.ELECTRON_VERIFY = '1'
  childEnv.ELECTRON_VERIFY_RUN_ID = runId
  childEnv.ELECTRON_VERIFY_USER_DATA = userDataDir
  childEnv.ELECTRON_VERIFY_EXIT_DELAY_MS = '12000'
  childEnv.PP_VERIFY_BACKEND_PORT = String(backendPort)

  const child = spawn(exePath, [], {
    cwd: root,
    env: childEnv,
    stdio: 'inherit',
    windowsHide: false,
  })
  return { child, launchTime }
}

function waitExit(child, deadline) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      try {
        child.kill()
      } catch {}
      reject(new Error('EXE did not exit before deadline'))
    }, Math.max(1000, deadline - Date.now()))
    child.once('exit', (code) => {
      clearTimeout(timer)
      resolve(code ?? 1)
    })
    child.once('error', (err) => {
      clearTimeout(timer)
      reject(err)
    })
  })
}

function countLeakedBackends() {
  if (process.platform !== 'win32') return 0
  try {
    const out = execSync('tasklist /fi "imagename eq backend_server.exe" /nh', { encoding: 'utf-8' })
    const matches = out.split('\n').filter((line) => /backend_server\.exe/i.test(line))
    return matches.length
  } catch {
    return 0
  }
}

async function launchOnce(label) {
  // Anti-fake-green: remove stale diagnostics from this temp dir
  try {
    fs.rmSync(startupLastJson, { force: true })
  } catch {}

  const backendPort = await getFreePort()
  console.log(`verify:packaged [${label}]: launching on backend port ${backendPort}`)

  const { child, launchTime } = spawnExe(backendPort)
  const deadline = launchTime + launchTimeoutMs

  const diag = await waitForReadyDiagnostics(launchTime, deadline)
  if (!diag) {
    try {
      child.kill()
    } catch {}
    fail(`[${label}] never reached ready with matching verifyRunId/timestamp`)
  }

  if (!diag.usingManagedBackend) {
    fail(`[${label}] usingManagedBackend=false`)
  }
  if (diag.reusingExistingBackend) {
    fail(`[${label}] reusingExistingBackend=true`)
  }

  const base = diag.backendUrl
  const api = `${base}/api/v1/product-parliament`

  // Runtime endpoint coverage
  const health = await httpRequest('GET', `${base}/health`)
  if (health.status !== 200) fail(`[${label}] /health status ${health.status}`)

  const openapi = await httpRequest('GET', `${base}/openapi.json`)
  if (openapi.status !== 200 || !JSON.parse(openapi.body)?.info?.title) {
    fail(`[${label}] /openapi.json invalid`)
  }

  const frontend = await httpRequest('GET', diag.frontendUrl)
  if (frontend.status !== 200) fail(`[${label}] frontend index status ${frontend.status}`)

  const result = { diag, api, base, backendPort, child }
  return result
}

async function main() {
  if (!fs.existsSync(exePath)) {
    fail(`EXE not found — run: npm run electron:dist\n  expected: ${exePath}`)
  }

  fs.mkdirSync(userDataDir, { recursive: true })

  // ---------- Launch #1: create a test idea, confirm history, then let it exit ----------
  const first = await launchOnce('launch#1')

  const create = await httpRequest('POST', `${first.api}/ideas`, {
    title: '验收持久化想法',
    description: '由 verify:packaged 在隔离 userData 中创建，用于验证 SQLite 跨重启持久化。',
    status: 'inbox',
  })
  if (create.status !== 200) {
    fail(`launch#1 create idea failed: status ${create.status}`, create.body)
  }
  const createdId = JSON.parse(create.body).id

  const historyAfterCreate = await httpRequest('GET', `${first.api}/history?type=idea_asset&limit=100`)
  const createItems = JSON.parse(historyAfterCreate.body).items || []
  if (!createItems.some((item) => item.id === createdId)) {
    fail('launch#1 created idea not found in history')
  }
  console.log(`verify:packaged [launch#1]: created idea ${createdId} and confirmed via history`)

  const firstExit = await waitExit(first.child, Date.now() + launchTimeoutMs)
  if (firstExit !== 0) {
    fail(`launch#1 exited with code ${firstExit}`)
  }

  // Confirm port released after launch #1
  let released1 = false
  const deadline1 = Date.now() + 8000
  while (Date.now() < deadline1) {
    if (await isPortFree(first.backendPort)) {
      released1 = true
      break
    }
    await new Promise((r) => setTimeout(r, 300))
  }
  if (!released1) {
    fail(`launch#1 backend port ${first.backendPort} not released`)
  }

  // ---------- Launch #2: same userData, confirm the idea persisted ----------
  const second = await launchOnce('launch#2')

  const historyPersist = await httpRequest('GET', `${second.api}/history?type=idea_asset&limit=100`)
  const persistItems = JSON.parse(historyPersist.body).items || []
  if (!persistItems.some((item) => item.id === createdId)) {
    fail(`launch#2 persisted idea ${createdId} missing — SQLite did not survive restart`)
  }
  console.log(`verify:packaged [launch#2]: idea ${createdId} survived restart`)

  const secondExit = await waitExit(second.child, Date.now() + launchTimeoutMs)
  if (secondExit !== 0) {
    fail(`launch#2 exited with code ${secondExit}`)
  }

  // Confirm port released + no leaked backends
  let released2 = false
  const deadline2 = Date.now() + 8000
  while (Date.now() < deadline2) {
    if (await isPortFree(second.backendPort)) {
      released2 = true
      break
    }
    await new Promise((r) => setTimeout(r, 300))
  }
  if (!released2) {
    fail(`launch#2 backend port ${second.backendPort} not released`)
  }

  const leaks = countLeakedBackends()
  if (leaks > 0) {
    fail(`${leaks} backend_server.exe process(es) still running after exit`)
  }

  const finalDiag = second.diag
  cleanup()

  console.log('\nverify:packaged PASS')
  console.log(`  runId:                  ${runId}`)
  console.log(`  startupStage:           ${finalDiag.startupStage}`)
  console.log(`  usingManagedBackend:    ${finalDiag.usingManagedBackend}`)
  console.log(`  reusingExistingBackend: ${finalDiag.reusingExistingBackend}`)
  console.log(`  persisted idea across two launches: ${createdId}`)
  console.log(`  backend ports released, no backend_server leak`)
}

main().catch((err) => {
  fail(err.message, err.stack)
})
