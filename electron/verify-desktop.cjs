const { spawn } = require('child_process')
const fs = require('fs')
const path = require('path')

const electronPath = require('electron')
const root = path.resolve(__dirname, '..')
const timeoutMs = 90000
const backendPython =
  process.env.PP_BACKEND_PYTHON || path.join(root, 'backend', '.venv', 'Scripts', 'python.exe')

console.log(`verify:desktop  timeout=${timeoutMs / 1000}s`)
console.log(`  backend python : ${backendPython}`)

if (!fs.existsSync(backendPython)) {
  console.error(`verify:desktop preflight FAIL: backend Python not found`)
  console.error(`  expected : ${backendPython}`)
  console.error(`  fix      : cd backend && python -m venv .venv && .venv\\Scripts\\pip install -r requirements.txt`)
  process.exit(1)
}

console.log(`  electron       : ${electronPath}`)
console.log(`  mode           : ELECTRON_VERIFY=1 (backend + static frontend boot, auto-quit on success)`)

const inheritedEnv = { ...process.env }
delete inheritedEnv.ELECTRON_RUN_AS_NODE

const child = spawn(electronPath, ['.'], {
  cwd: root,
  env: {
    ...inheritedEnv,
    ELECTRON_VERIFY: '1',
  },
  stdio: 'inherit',
})

const timer = setTimeout(() => {
  console.error(`verify:desktop FAIL: timeout after ${timeoutMs / 1000}s`)
  console.error(`  check backend startup logs: %APPDATA%\\product-parliament\\logs\\`)
  child.kill()
  process.exit(1)
}, timeoutMs)

child.on('exit', (code) => {
  clearTimeout(timer)
  if (code === 0) {
    console.log('verify:desktop PASS')
  } else {
    console.error(`verify:desktop FAIL: Electron exited with code ${code}`)
    console.error(`  check startup report: %APPDATA%\\product-parliament\\logs\\startup-last.json`)
  }
  process.exit(code ?? 0)
})

child.on('error', (error) => {
  clearTimeout(timer)
  console.error(`verify:desktop FAIL: could not spawn Electron`)
  console.error(error)
  process.exit(1)
})
