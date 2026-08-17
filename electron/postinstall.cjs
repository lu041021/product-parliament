const fs = require('fs')
const path = require('path')
const { execFile } = require('child_process')
const { promisify } = require('util')

const execFileAsync = promisify(execFile)

async function ensureElectronBinary() {
  const electronPackagePath = path.join(process.cwd(), 'node_modules', 'electron', 'package.json')
  if (!fs.existsSync(electronPackagePath)) {
    return
  }

  const electronRoot = path.dirname(electronPackagePath)
  const electronBinary = path.join(electronRoot, 'dist', 'electron.exe')
  const pathFile = path.join(electronRoot, 'path.txt')

  if (fs.existsSync(electronBinary) && fs.existsSync(pathFile)) {
    return
  }

  const { version } = require(electronPackagePath)
  const { downloadArtifact } = require('@electron/get')

  const zipPath = await downloadArtifact({
    version,
    artifactName: 'electron',
    platform: process.platform,
    arch: process.arch,
  })

  const distPath = path.join(electronRoot, 'dist')
  fs.rmSync(distPath, { recursive: true, force: true })
  fs.mkdirSync(distPath, { recursive: true })
  await execFileAsync('tar', ['-xf', zipPath, '-C', distPath], { windowsHide: true })
  if (!fs.existsSync(electronBinary)) {
    throw new Error(`Electron archive extracted without ${path.basename(electronBinary)}`)
  }
  fs.writeFileSync(pathFile, process.platform === 'win32' ? 'electron.exe' : 'electron', 'utf-8')
}

ensureElectronBinary()
  .then(() => process.exit(0))
  .catch((error) => {
    console.error(error)
    process.exit(1)
  })
