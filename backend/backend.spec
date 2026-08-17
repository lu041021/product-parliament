# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = []
binaries = []
hiddenimports = []

for pkg in ("fastapi", "starlette", "pydantic", "pydantic_core", "uvicorn",
            "anyio", "httptools", "dotenv", "python_dotenv",
            "click", "h11", "httpx", "typing_extensions"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

hiddenimports += collect_submodules("pydantic")
hiddenimports += collect_submodules("pydantic_core")
hiddenimports += collect_submodules("uvicorn")
hiddenimports += collect_submodules("starlette")
hiddenimports += collect_submodules("fastapi")
hiddenimports += collect_submodules("anyio")
hiddenimports += [
    "pydantic._internal._dataclasses",
    "pydantic._internal._decorators",
    "pydantic._internal._generate_schema",
    "pydantic._internal._model_construction",
    "pydantic._internal._repr",
    "pydantic._internal._validators",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "anyio._backends._asyncio",
]

# Include the app package source
app_datas = [("app", "app")]
datas = app_datas + datas

a = Analysis(
    ["backend_server.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "tkinter", "_tkinter", "matplotlib", "numpy",
              "websockets", "watchfiles", "yaml", "setuptools", "email_validator"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="backend_server",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="backend_server",
)
