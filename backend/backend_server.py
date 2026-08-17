"""Desktop backend entry point. Accepts runtime config via CLI args and env vars."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Accept --env-file before loading dotenv so packaged build can point to userData
parser = argparse.ArgumentParser()
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=8000)
parser.add_argument("--allowed-origins", default="")
parser.add_argument("--db-path", default="")
parser.add_argument("--env-file", default="")
args = parser.parse_args()

# Load .env from explicit path before importing app (which reads env at import time)
if args.env_file:
    from dotenv import load_dotenv
    load_dotenv(Path(args.env_file), override=False)

if args.allowed_origins:
    os.environ.setdefault("FRONTEND_ORIGINS", args.allowed_origins)

if args.db_path:
    os.environ["PRODUCT_PARLIAMENT_DB_PATH"] = args.db_path

# Ensure the app package directory is importable when running from PyInstaller bundle
_here = Path(__file__).resolve().parent
if str(_here) not in sys.path:
    sys.path.insert(0, str(_here))

import logging

import uvicorn
from app.main import create_app

# Advertise the intended bind host so create_app() can enforce the remote-exposure guard
# even when this module is imported (not run as __main__), e.g. uvicorn backend_server:application.
os.environ.setdefault("PP_BOUND_HOST", args.host)

application = create_app()

_LOOPBACK = {"127.0.0.1", "localhost", "::1"}

if __name__ == "__main__":
    if args.host not in _LOOPBACK:
        # Non-loopback exposes settings endpoints (API Key read/write) to the network.
        # Require explicit opt-in via PP_ALLOW_REMOTE=1 to prevent accidental exposure.
        if os.environ.get("PP_ALLOW_REMOTE") != "1":
            logging.getLogger(__name__).error(
                "STARTUP BLOCKED: host=%s is not a loopback address. "
                "settings/model-config endpoints read and write API Keys with no auth. "
                "Set PP_ALLOW_REMOTE=1 to explicitly allow remote exposure.",
                args.host,
            )
            sys.exit(1)
        if os.environ.get("PP_REMOTE_ADMIN_TOKEN"):
            logging.getLogger(__name__).warning(
                "PP_ALLOW_REMOTE=1: backend bound to %s. "
                "Remote settings endpoints are protected by the remote admin token.",
                args.host,
            )
        else:
            logging.getLogger(__name__).warning(
                "PP_ALLOW_REMOTE=1: backend bound to %s. "
                "Remote settings endpoints remain denied until PP_REMOTE_ADMIN_TOKEN is configured.",
                args.host,
            )
    uvicorn.run(application, host=args.host, port=args.port, log_level="warning")
