from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from .config import get_settings
from .agent_parliament_protocol import DEFAULT_ROLE_PRESET_NAME
from .health import build_health_payload
from .history_store import HistoryStore
from .llm_client import LLMClient
from .providers import build_provider_clients
from .routes.agent_parliament import router as agent_parliament_router
from .routes.generation import router as generation_router
from .routes.parliament import router as parliament_router
from .routes.product_memory import router as product_memory_router
from .routes.prompt_tools import router as prompt_tools_router
from .routes.settings import router as settings_router
from .routes.workspace_records import router as workspace_records_router
from .service import ParliamentService

_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_logger = logging.getLogger(__name__)


def _check_remote_exposure(bound_host: str) -> None:
    # Enforce non-loopback guard at the app layer so direct `uvicorn app.main:app`
    # invocations are also protected, not just the backend_server.py entry point.
    if bound_host not in _LOOPBACK and os.environ.get("PP_ALLOW_REMOTE") != "1":
        _logger.error(
            "STARTUP BLOCKED: PP_BOUND_HOST=%s is not a loopback address. "
            "settings endpoints read/write API Keys with no auth. "
            "Set PP_ALLOW_REMOTE=1 to explicitly allow remote exposure.",
            bound_host,
        )
        sys.exit(1)
    if bound_host not in _LOOPBACK:
        _logger.warning(
            "PP_ALLOW_REMOTE=1: backend bound to %s — settings endpoints accessible from network.",
            bound_host,
        )


def create_app(
    parliament_service: ParliamentService | None = None,
    history_store: HistoryStore | None = None,
) -> FastAPI:
    _check_remote_exposure(os.environ.get("PP_BOUND_HOST", "127.0.0.1"))
    settings = get_settings()
    app = FastAPI(title="Product Parliament", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins) or ["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    client = LLMClient(
        api_key=settings.api_key,
        base_url=settings.base_url,
        model=settings.model,
        timeout_seconds=settings.timeout_seconds,
    )
    provider_clients = build_provider_clients(settings.timeout_seconds)
    app.state.parliament_service = parliament_service or ParliamentService(
        client,
        provider_clients=provider_clients,
        role_preset=DEFAULT_ROLE_PRESET_NAME,
        transcript_root=settings.runs_path or settings.storage_path.parent / "runs",
    )
    app.state.history_store = history_store or HistoryStore(settings.storage_path)
    app.include_router(parliament_router)
    app.include_router(agent_parliament_router)
    app.include_router(generation_router)
    app.include_router(workspace_records_router)
    app.include_router(product_memory_router)
    app.include_router(prompt_tools_router)
    app.include_router(settings_router)

    @app.get("/health")
    def health() -> dict[str, object]:
        return build_health_payload(settings)

    @app.get("/")
    def root() -> dict[str, str]:
        return {"name": "Product Parliament", "status": "ok"}

    return app


app = create_app()
