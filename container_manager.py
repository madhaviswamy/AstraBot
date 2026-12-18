from __future__ import annotations

import logging
import os
import socket
import time
from pathlib import Path

import docker

from bot.db import DB
from bot.telemetry import get_tracer

logger = logging.getLogger(__name__)

_IDLE_TIMEOUT = int(os.getenv("CONTAINER_IDLE_TIMEOUT", "60"))
_IMAGE = os.getenv("OPENCODE_IMAGE", "ghcr.io/madhaviswamy/pabot-opencode:latest")
_DIRECTORY = os.getenv("OPENCODE_DIRECTORY", "/project")
_WORKSPACE_BASE = os.getenv("WORKSPACE_BASE", "/opt/pabot/workspaces")
_MAX_SANDBOXES = int(os.getenv("MAX_SANDBOXES", "5"))
_SANDBOX_LABEL = "pabot.provider"


class SandboxCapacityError(RuntimeError):
    """Raised when the server is already running its maximum number of sandboxes."""


class ContainerManager:
    def __init__(self, db_or_path: DB | str):
        if isinstance(db_or_path, DB):
            self.db = db_or_path
        else:
            self.db = DB(db_or_path)
        self.docker = docker.from_env()
        self._network = self._detect_network()

    def _detect_network(self) -> str:
        hostname = os.environ.get("HOSTNAME") or socket.gethostname()
        try:
            container = self.docker.containers.get(hostname)
            networks = container.attrs["NetworkSettings"]["Networks"]
            return list(networks.keys())[0]
        except Exception:
            logger.warning("could not detect docker network, falling back to pabot_default")
            return "pabot_default"

    def get_url(self, chat_id: int) -> str | None:
        name = self._container_name(chat_id)
        try:
            c = self.docker.containers.get(name)
            if c.status == "running":
                provider_info = self.db.get_user_provider(chat_id)
                expected = provider_info[0] if provider_info else ""
                actual = c.labels.get(_SANDBOX_LABEL, "")
                if actual != expected:
                    logger.info(
                        "provider mismatch for %s (label=%s, expected=%s), recreating",
                        name, actual, expected,
                    )
                    c.remove(force=True)
                    return None
                self.db.touch_container(chat_id)
                return f"http://{name}:4096"
        except docker.errors.NotFound:
            pass
        return None

    def is_running(self, chat_id: int) -> bool:
        """Whether the user's container exists and is running, without side
        effects. Used to decide whether a cold start (and its wait) is imminent.
        """
        name = self._container_name(chat_id)
        try:
            return self.docker.containers.get(name).status == "running"
        except docker.errors.NotFound:
            return False

    def ensure_running(self, chat_id: int) -> str:
        with get_tracer().start_as_current_span("ensure_running") as span:
            span.set_attribute("chat_id", chat_id)
            url = self.get_url(chat_id)
            if url:
                return url
            provider_info = self.db.get_user_provider(chat_id)
            provider = provider_info[0] if provider_info else None
            span.set_attribute("provider", provider or "none")
            span.set_attribute("container_started", True)
            return self._start_container(chat_id, provider)

    def _container_name(self, chat_id: int) -> str:
        return f"pabot-opencode-{chat_id}"

    def _start_container(self, chat_id: int, provider: str | None = None) -> str:
        name = self._container_name(chat_id)
        workspace = Path(_WORKSPACE_BASE) / str(chat_id)
        workspace.mkdir(parents=True, exist_ok=True)

        logger.info("starting container %s for chat_id=%s", name, chat_id)

        try:
            existing = self.docker.containers.get(name)
            logger.info("removing existing container %s", name)
            existing.remove(force=True)
        except docker.errors.NotFound:
            pass

        if len(self.docker.containers.list(filters={"label": _SANDBOX_LABEL})) >= _MAX_SANDBOXES:
            raise SandboxCapacityError(f"already running {_MAX_SANDBOXES} sandboxes")

        env = {}
        provider_info = self.db.get_user_provider(chat_id)
        if provider_info:
            prov, api_key = provider_info
            env_var = self.db.provider_env_var(prov)
            if env_var:
                env[env_var] = api_key
            label_provider = prov
        else:
            label_provider = ""

        container = self.docker.containers.run(
            image=_IMAGE,
            name=name,
            detach=True,
            network=self._network,
            environment=env,
            labels={_SANDBOX_LABEL: label_provider},
            volumes={
                str(workspace): {"bind": "/project", "mode": "ro"},
                str(workspace / "data"): {"bind": "/data", "mode": "rw"},
            },
            mem_limit="512m",
            nano_cpus=1_000_000_000,
            pids_limit=256,
            security_opt=["no-new-privileges:true"],
            restart_policy={"Name": "unless-stopped"},
            healthcheck={
                "test": ["CMD", "curl", "-sf", "http://localhost:4096/session"],
                "interval": 5_000_000_000,
                "timeout": 5_000_000_000,
                "retries": 5,
                "start_period": 15_000_000_000,
            },
        )

        self._wait_for_ready(container)

        self.db.register_container(chat_id, name)
        url = f"http://{name}:4096"
        logger.info("container %s started on %s", name, url)
        return url

    def _wait_for_ready(self, container, *, timeout=60.0, interval=1.0,
                        sleep=time.sleep, now=time.monotonic):
        """Block until the container's healthcheck reports healthy.

        The healthcheck curls the OpenCode API, so "healthy" means the server
        is accepting requests. Without this, callers would receive the URL
        before the server inside is listening and the first request would be
        refused.
        """
        start = now()
        while now() - start < timeout:
            container.reload()
            status = (
                container.attrs.get("State", {}).get("Health", {}).get("Status")
            )
            if status == "healthy":
                return
            sleep(interval)
        raise TimeoutError(f"container {container.name} not healthy within {timeout}s")

    def stop_container(self, chat_id: int):
        name = self._container_name(chat_id)
        try:
            c = self.docker.containers.get(name)
            logger.info("stopping container %s", name)
            c.stop(timeout=10)
            c.remove()
            self.db.remove_container(chat_id)
        except docker.errors.NotFound:
            pass

    def cleanup_idle(self):
        idle = self.db.idle_containers(_IDLE_TIMEOUT)
        for chat_id in idle:
            logger.info("idle timeout: stopping container for chat_id=%s", chat_id)
            self.stop_container(chat_id)
