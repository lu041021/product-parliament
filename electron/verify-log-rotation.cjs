/**
 * Standalone check for the log-rotation policy used by the desktop shell.
 * Mirrors main.cjs rotateLogsIfNeeded(): rotate a log file to ".1" once it
 * exceeds 5 MB, dropping any prior ".1"; startup-last.json is never rotated.
 *
 * Runs in an isolated temp dir; touches no real userData.
 */
const fs = require('fs')
const os = require('os')
const path = require('path')

const MAX_BYTES = 5 * 1024 * 1024
const ROTATABLE = [
  'backend-stdout.log',
  'backend-stderr.log',
  'frontend-stdout.log',
  'frontend-stderr.log',
  'startup.log',
]

function rotate(logDir) {
  for (const name of ROTATABLE) {
    const filePath = path.join(logDir, name)
    try {
      if (!fs.existsSync(filePath)) continue
      if (fs.statSync(filePath).size <= MAX_BYTES) continue
      const rotated = `${filePath}.1`
      if (fs.existsSync(rotated)) fs.rmSync(rotated, { force: true })
      fs.renameSync(filePath, rotated)
    } catch {}
  }
}

function assert(cond, msg) {
  if (!cond) {
    console.error(`verify:log-rotation FAIL: ${msg}`)
    process.exit(1)
  }
}

function main() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'pp-logrotate-'))
  try {
    const big = path.join(dir, 'backend-stderr.log')
    const small = path.join(dir, 'frontend-stdout.log')
    const startup = path.join(dir, 'startup-last.json')

    fs.writeFileSync(big, Buffer.alloc(MAX_BYTES + 1024, 'x'))
    fs.writeFileSync(small, 'small content')
    fs.writeFileSync(startup, '{"startupStage":"ready"}')

    // pre-existing .1 should be replaced
    fs.writeFileSync(`${big}.1`, 'old rotated content')

    rotate(dir)

    assert(!fs.existsSync(big) || fs.statSync(big).size === 0, 'oversized log should have been rotated away')
    assert(fs.existsSync(`${big}.1`), 'rotated .1 should exist')
    assert(
      fs.readFileSync(`${big}.1`, 'utf-8').startsWith('x'),
      'rotated .1 should hold the previous oversized content, not the stale .1',
    )
    assert(fs.existsSync(small) && fs.readFileSync(small, 'utf-8') === 'small content', 'small log must be untouched')
    assert(fs.existsSync(startup), 'startup-last.json must never be rotated')

    console.log('verify:log-rotation PASS')
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
}

main()
