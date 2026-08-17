const fs = require("fs");
const fsp = require("fs/promises");
const crypto = require("crypto");
const http = require("http");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

const workspaceRoot = path.resolve(__dirname, "..");
const cacheRoot = path.join(workspaceRoot, ".electron-builder-cache");
const packageJson = require(path.join(workspaceRoot, "package.json"));
const productName = packageJson.build?.productName || "Product Parliament";
const artifactName = `${productName} ${packageJson.version}.exe`;
const localAppData = process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local");
const sourceCacheRoot = path.join(localAppData, "electron-builder", "Cache");
const nsisDir = path.join(cacheRoot, "nsis-3.0.4.1", "nsis-3.0.4.1-1mx3n");
const electronBuilderCli = path.join(workspaceRoot, "node_modules", "electron-builder", "cli.js");
const outputRoot = path.join(os.tmpdir(), "product-parliament-electron", `portable-${Date.now()}`);

async function pathExists(targetPath) {
  try {
    await fsp.access(targetPath);
    return true;
  } catch {
    return false;
  }
}

async function sha256File(filePath) {
  const hash = crypto.createHash("sha256");
  const stream = fs.createReadStream(filePath);
  await new Promise((resolve, reject) => {
    stream.on("data", (chunk) => hash.update(chunk));
    stream.on("end", resolve);
    stream.on("error", reject);
  });
  return hash.digest("hex");
}

async function describeArtifact(filePath) {
  if (!(await pathExists(filePath))) {
    return null;
  }
  const stat = await fsp.stat(filePath);
  return { size: stat.size, mtimeMs: stat.mtimeMs, hash: await sha256File(filePath) };
}

async function copyFileIfMissing(source, target) {
  if (!(await pathExists(source)) || (await pathExists(target))) {
    return;
  }
  await fsp.mkdir(path.dirname(target), { recursive: true });
  await fsp.copyFile(source, target);
}

async function copyDirIfMissing(source, target) {
  if (!(await pathExists(source)) || (await pathExists(target))) {
    return;
  }
  await fsp.cp(source, target, { recursive: true });
}

async function primeCache() {
  await fsp.mkdir(cacheRoot, { recursive: true });

  await copyDirIfMissing(path.join(sourceCacheRoot, "nsis-3.0.4.1"), path.join(cacheRoot, "nsis-3.0.4.1"));
  await copyDirIfMissing(path.join(sourceCacheRoot, "nsis-resources-3.4.1"), path.join(cacheRoot, "nsis-resources-3.4.1"));
  await copyDirIfMissing(path.join(sourceCacheRoot, "7zip@1.0.0"), path.join(cacheRoot, "7zip@1.0.0"));

  await copyFileIfMissing(path.join(sourceCacheRoot, "nsis-3.0.4.1", "nsis-3.0.4.1.7z"), path.join(cacheRoot, "nsis-3.0.4.1.7z"));
  await copyFileIfMissing(path.join(sourceCacheRoot, "nsis-resources-3.4.1", "nsis-resources-3.4.1.7z"), path.join(cacheRoot, "nsis-resources-3.4.1.7z"));
  await copyFileIfMissing(path.join(sourceCacheRoot, "7zip@1.0.0", "7zip-win-x64.tar.gz"), path.join(cacheRoot, "7zip-win-x64.tar.gz"));
}

function serveCache(rootDir) {
  return http.createServer((req, res) => {
    const rawPath = decodeURIComponent((req.url || "/").split("?")[0]);
    const safePath = rawPath === "/" ? "/" : rawPath.replace(/^\/+/, "");
    const targetPath = path.normalize(path.join(rootDir, safePath));
    if (!targetPath.startsWith(rootDir)) {
      res.statusCode = 403;
      res.end("forbidden");
      return;
    }

    fs.stat(targetPath, (error, stat) => {
      if (error || !stat.isFile()) {
        res.statusCode = 404;
        res.end("not found");
        return;
      }

      res.statusCode = 200;
      res.setHeader("Content-Length", stat.size);
      fs.createReadStream(targetPath).pipe(res);
    });
  });
}

async function main() {
  await primeCache();
  await fsp.mkdir(outputRoot, { recursive: true });

  const stableArtifact = path.join(workspaceRoot, "dist-electron", artifactName);
  const previousArtifact = await describeArtifact(stableArtifact);
  const buildStartMs = Date.now();

  const server = serveCache(cacheRoot);
  const port = await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      if (!address || typeof address === "string") {
        reject(new Error("Unable to start local cache server"));
        return;
      }
      resolve(address.port);
    });
  });

  const env = {
    ...process.env,
    ELECTRON_BUILDER_CACHE: cacheRoot,
    ELECTRON_BUILDER_NSIS_DIR: nsisDir,
    ELECTRON_BUILDER_BINARIES_DOWNLOAD_OVERRIDE_URL: `http://127.0.0.1:${port}`,
  };

  const child = spawn(process.execPath, [electronBuilderCli, "--win", "portable", `--config.directories.output=${outputRoot}`], {
    cwd: workspaceRoot,
    env,
    stdio: "inherit",
    windowsHide: true,
  });

  const exitCode = await new Promise((resolve, reject) => {
    child.once("error", reject);
    child.once("exit", (code) => resolve(code ?? 1));
  });

  await new Promise((resolve) => server.close(() => resolve()));

  if (exitCode !== 0) {
    console.error(`portable-dist FAIL: electron-builder exited with code ${exitCode}`);
    process.exit(exitCode);
  }

  // electron-builder succeeded — the fresh artifact MUST exist in outputRoot.
  // Never silently keep a stale dist-electron EXE and report success.
  const sourceArtifact = path.join(outputRoot, artifactName);
  if (!(await pathExists(sourceArtifact))) {
    console.error(`portable-dist FAIL: electron-builder reported success but expected artifact is missing:`);
    console.error(`  ${sourceArtifact}`);
    console.error(`  (refusing to keep any stale ${stableArtifact})`);
    process.exit(1);
  }

  // Atomic-ish replace: copy to a temp file alongside the stable path, then rename.
  await fsp.mkdir(path.dirname(stableArtifact), { recursive: true });
  const tempArtifact = `${stableArtifact}.tmp-${process.pid}-${buildStartMs}`;
  try {
    await fsp.copyFile(sourceArtifact, tempArtifact);
    await fsp.rename(tempArtifact, stableArtifact);
  } catch (copyError) {
    // Copy failed: leave the previous stable artifact intact, but fail the command.
    try {
      await fsp.rm(tempArtifact, { force: true });
    } catch {}
    console.error(`portable-dist FAIL: could not place new artifact into dist-electron: ${copyError.message}`);
    process.exit(1);
  }

  // Verify the placed artifact: exists, non-empty, modified by this build.
  const placed = await describeArtifact(stableArtifact);
  if (!placed) {
    console.error(`portable-dist FAIL: artifact missing after copy: ${stableArtifact}`);
    process.exit(1);
  }
  if (placed.size <= 0) {
    console.error(`portable-dist FAIL: artifact is empty: ${stableArtifact}`);
    process.exit(1);
  }
  if (placed.mtimeMs < buildStartMs) {
    console.error(`portable-dist FAIL: artifact mtime predates this build — likely a stale file.`);
    console.error(`  mtime=${new Date(placed.mtimeMs).toISOString()} buildStart=${new Date(buildStartMs).toISOString()}`);
    process.exit(1);
  }
  if (previousArtifact && previousArtifact.hash === placed.hash) {
    console.warn(`portable-dist WARN: new artifact hash matches the previous build (identical inputs?).`);
  }

  console.log("\nportable-dist PASS");
  console.log(`  path:      ${stableArtifact}`);
  console.log(`  size:      ${placed.size} bytes`);
  console.log(`  sha256:    ${placed.hash}`);
  console.log(`  buildTime: ${new Date(placed.mtimeMs).toISOString()}`);

  process.exit(0);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
