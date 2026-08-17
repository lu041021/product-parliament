/**
 * Verify the PyInstaller backend bundle end-to-end, in isolation.
 *  - random free port (never a fixed port)
 *  - temp database (never touches backend/data or real userData)
 *  - validates ok status, content-type, and response shape for every endpoint
 *  - waits for the process to actually exit and force-kills the tree on failure
 *  - confirms the port is released afterwards
 */
const { spawn } = require('child_process')
const fs = require('fs')
const http = require('http')
const net = require('net')
const os = require('os')
const path = require('path')

const root = path.resolve(__dirname, '..')
const bundleExe = path.join(root, 'backend', 'dist', 'backend_server', 'backend_server.exe')
const timeoutMs = 30000

function getFreePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer()
    server.once('error', reject)
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address()
      server.close(() => resolve(port))
    })
  })
}

function isPortFree(port) {
  return new Promise((resolve) => {
    const server = net.createServer()
    server.once('error', () => resolve(false))
    server.once('listening', () => server.close(() => resolve(true)))
    server.listen(port, '127.0.0.1')
  })
}

function httpGet(url, deadline) {
  return new Promise((resolve, reject) => {
    function attempt() {
      if (Date.now() > deadline) {
        reject(new Error(`timeout waiting for ${url}`))
        return
      }
      const req = http.get(url, (res) => {
        let body = ''
        res.on('data', (c) => (body += c))
        res.on('end', () => {
          resolve({
            status: res.statusCode,
            contentType: res.headers['content-type'] || '',
            body,
          })
        })
      })
      req.on('error', () => setTimeout(attempt, 400))
      req.setTimeout(2000, () => {
        req.destroy()
        setTimeout(attempt, 400)
      })
    }
    attempt()
  })
}

async function waitForHealth(port, deadline) {
  while (Date.now() < deadline) {
    try {
      const res = await httpGet(`http://127.0.0.1:${port}/health`, deadline)
      if (res.status === 200) {
        const json = JSON.parse(res.body)
        if (json.status === 'ok') {
          return
        }
      }
    } catch {}
    await new Promise((r) => setTimeout(r, 400))
  }
  throw new Error('health check never returned ok')
}

function killTree(proc) {
  return new Promise((resolve) => {
    if (!proc || proc.killed || proc.exitCode !== null) {
      resolve()
      return
    }
    if (process.platform === 'win32') {
      const force = spawn('taskkill', ['/pid', String(proc.pid), '/T', '/F'], { windowsHide: true })
      force.once('exit', () => resolve())
      force.once('error', () => resolve())
    } else {
      try {
        proc.kill('SIGKILL')
      } catch {}
      resolve()
    }
  })
}

function expectJsonOk(label, res) {
  if (res.status !== 200) {
    throw new Error(`${label}: status ${res.status}, expected 200`)
  }
  if (!res.contentType.includes('application/json')) {
    throw new Error(`${label}: content-type "${res.contentType}", expected application/json`)
  }
  let json
  try {
    json = JSON.parse(res.body)
  } catch {
    throw new Error(`${label}: body is not valid JSON`)
  }
  return json
}

async function main() {
  if (!fs.existsSync(bundleExe)) {
    console.error(`verify:backend-bundle FAIL: bundle not found at ${bundleExe}`)
    console.error('Run: npm run backend:bundle')
    process.exit(1)
  }

  const port = await getFreePort()
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'pp-bundle-verify-'))
  const dbPath = path.join(tmpDir, 'verify.sqlite3')
  const envFile = path.join(root, '.env')
  const args = ['--host', '127.0.0.1', '--port', String(port), '--db-path', dbPath]
  if (fs.existsSync(envFile)) {
    args.push('--env-file', envFile)
  }

  let proc = null
  let stage = 'spawn'
  try {
    proc = spawn(bundleExe, args, {
      cwd: path.dirname(bundleExe),
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    })
    proc.stderr.on('data', (d) => process.stderr.write(d))

    const deadline = Date.now() + timeoutMs

    stage = 'health'
    await waitForHealth(port, deadline)
    console.log(`verify:backend-bundle: health ok on port ${port}`)

    const base = `http://127.0.0.1:${port}`
    const api = `${base}/api/v1/product-parliament`

    stage = 'openapi'
    const openapi = expectJsonOk('openapi', await httpGet(`${base}/openapi.json`, deadline))
    if (openapi?.info?.title !== 'Product Parliament') {
      throw new Error(`openapi.info.title="${openapi?.info?.title}", expected "Product Parliament"`)
    }

    stage = 'history'
    const history = expectJsonOk('history', await httpGet(`${api}/history`, deadline))
    if (!Array.isArray(history.items)) {
      throw new Error('history response missing items array')
    }

    stage = 'product-memory'
    const memory = expectJsonOk('product-memory', await httpGet(`${api}/product-memory`, deadline))
    if (!Array.isArray(memory.items)) {
      throw new Error('product-memory response missing items array')
    }

    console.log('verify:backend-bundle: openapi + history + product-memory shapes ok')
  } catch (err) {
    console.error(`verify:backend-bundle FAIL [stage=${stage}]: ${err.message}`)
    console.error(`  exe:  ${bundleExe}`)
    console.error(`  port: ${port}`)
    console.error(`  db:   ${dbPath}`)
    await killTree(proc)
    try {
      fs.rmSync(tmpDir, { recursive: true, force: true })
    } catch {}
    process.exit(1)
  }

  // Clean shutdown: kill and wait for exit
  await killTree(proc)
  await new Promise((resolve) => {
    if (!proc || proc.exitCode !== null) {
      resolve()
      return
    }
    proc.once('exit', () => resolve())
    setTimeout(resolve, 5000)
  })

  // Confirm port released
  const deadline = Date.now() + 8000
  let released = false
  while (Date.now() < deadline) {
    if (await isPortFree(port)) {
      released = true
      break
    }
    await new Promise((r) => setTimeout(r, 300))
  }

  try {
    fs.rmSync(tmpDir, { recursive: true, force: true })
  } catch {}

  if (!released) {
    console.error(`verify:backend-bundle FAIL: port ${port} not released after shutdown`)
    process.exit(1)
  }

  console.log(`verify:backend-bundle PASS (port ${port} released, temp db cleaned)`)
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
