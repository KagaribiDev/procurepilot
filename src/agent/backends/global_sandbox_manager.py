"""Legacy process-shared OpenSandbox warm-up utility.

Formal async user tasks no longer use this sandbox: they receive a signed
binding to the authenticated user's private sandbox. This module remains only
for explicit pre-warm/maintenance commands and backward compatibility.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from opensandbox import SandboxSync
from opensandbox.config import ConnectionConfigSync

from agent.backends.custom_opensandbox import OpenSandboxBackend
from agent.backends.sandbox_proxy import SandboxBackendProxy

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = PROJECT_ROOT / "src"
STATE_DIR = PROJECT_ROOT / ".langgraph_api"
STATE_FILE = STATE_DIR / "global_sandbox.json"

LOCAL_SKILLS_DIR = SRC_DIR / "skills"
LOCAL_AGENTS_MD = SRC_DIR / "agent" / "memory" / "AGENTS.md"
AGENTS_MD_FILENAME = "/AGENTS.md"
SANDBOX_SKILLS_ROOT = "/skills"

SANDBOX_IMAGE = os.environ.get("SANDBOX_IMAGE", "erp-openclaw-sandbox:v1")

SANDBOX_CONFIG = ConnectionConfigSync(
    domain="http://127.0.0.1:8100",
    use_server_proxy=True,
    request_timeout=timedelta(seconds=60),
    transport=httpx.HTTPTransport(limits=httpx.Limits(max_connections=20)),
)

_lock = threading.RLock()
_proxy: SandboxBackendProxy | None = None


def _read_state() -> dict:
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        logger.warning("Failed to read global sandbox state", exc_info=True)
        return {}


def _write_state(sandbox_id: str) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "sandbox_id": sandbox_id,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)


def _connect_sandbox(sandbox_id: str) -> OpenSandboxBackend:
    sandbox = SandboxSync.connect(sandbox_id, connection_config=SANDBOX_CONFIG)
    backend = OpenSandboxBackend(sandbox=sandbox)
    _ping_backend(backend)
    _ensure_sandbox_ready(backend)
    return backend


def _create_sandbox() -> OpenSandboxBackend:
    sandbox = SandboxSync.create(
        SANDBOX_IMAGE,
        entrypoint=["/opt/opensandbox/code-interpreter.sh"],
        env={"PYTHON_VERSION": "3.11"},
        resource={"cpu": "2", "memory": "4Gi"},
        timeout=timedelta(minutes=10),
        connection_config=SANDBOX_CONFIG,
    )
    backend = OpenSandboxBackend(sandbox=sandbox)
    _ensure_sandbox_ready(backend)
    _write_state(backend.id)
    return backend


def _ping_backend(backend: OpenSandboxBackend | SandboxBackendProxy) -> None:
    result = backend.execute("echo ok", timeout=30)
    if result.exit_code != 0:
        raise RuntimeError(f"Sandbox health check failed: {result.output[:500]}")


def _ensure_sandbox_ready(backend: OpenSandboxBackend | SandboxBackendProxy) -> None:
    backend.execute("mkdir -p /analysis/temp /analysis/tasks /data")
    result = backend.execute(
        "test -f /opt/skills-venv/.erp-openclaw-image-v1 && "
        "/opt/skills-venv/bin/python -c \"import bs4, lxml, markdownify, "
        "matplotlib, numpy, pandas, requests\"",
        timeout=30,
    )
    if result.exit_code != 0:
        raise RuntimeError(
            f"Global sandbox prebuilt environment check failed: {result.output[:300]}"
        )
    _seed_files(backend)


def _seed_files(backend: OpenSandboxBackend | SandboxBackendProxy) -> None:
    uploads: list[tuple[str, bytes]] = []
    if LOCAL_AGENTS_MD.exists():
        uploads.append((AGENTS_MD_FILENAME, LOCAL_AGENTS_MD.read_bytes()))

    if LOCAL_SKILLS_DIR.exists():
        for local_file in LOCAL_SKILLS_DIR.rglob("*"):
            if local_file.is_file():
                rel = local_file.relative_to(LOCAL_SKILLS_DIR).as_posix()
                uploads.append(
                    (f"{SANDBOX_SKILLS_ROOT}/{rel}", local_file.read_bytes())
                )

    if uploads:
        backend.upload_files(uploads)


def get_global_sandbox_sync() -> SandboxBackendProxy:
    """Return the shared global sandbox, reconnecting or recreating if needed."""
    global _proxy
    with _lock:
        if _proxy is not None:
            try:
                _ping_backend(_proxy)
                return _proxy
            except Exception:
                logger.warning(
                    "Cached global sandbox is unhealthy; recreating",
                    exc_info=True,
                )

        state = _read_state()
        sandbox_id = state.get("sandbox_id")
        if sandbox_id:
            try:
                backend = _connect_sandbox(sandbox_id)
                _proxy = SandboxBackendProxy(backend)
                return _proxy
            except Exception:
                logger.warning(
                    "Failed to reconnect global sandbox %s",
                    sandbox_id,
                    exc_info=True,
                )

        backend = _create_sandbox()
        _proxy = SandboxBackendProxy(backend)
        return _proxy


async def ensure_global_sandbox() -> SandboxBackendProxy:
    """Async wrapper for FastAPI startup/request paths."""
    return await asyncio.to_thread(get_global_sandbox_sync)


async def ping_global_sandbox() -> bool:
    try:
        backend = await ensure_global_sandbox()
        await asyncio.to_thread(_ping_backend, backend)
        return True
    except Exception:
        return False


async def recreate_global_sandbox() -> SandboxBackendProxy:
    global _proxy
    def _recreate() -> SandboxBackendProxy:
        global _proxy
        with _lock:
            backend = _create_sandbox()
            if _proxy is None:
                _proxy = SandboxBackendProxy(backend)
            else:
                _proxy.replace_backend(backend)
            return _proxy

    return await asyncio.to_thread(_recreate)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--ensure",
        action="store_true",
        help="Create or reconnect the global sandbox.",
    )
    args = parser.parse_args()
    if args.ensure:
        backend = get_global_sandbox_sync()
        print(f"Global sandbox ready: {backend.id}")


if __name__ == "__main__":
    main()
