from unittest.mock import Mock

import docker
import pytest

import bot.container_manager as container_manager
from bot.container_manager import ContainerManager, SandboxCapacityError
from bot.db import DB

CHAT_ID = 7
MAX_SANDBOXES = 3


def _manager(tmp_path, monkeypatch, *, running_sandboxes):
    monkeypatch.setattr(container_manager, "_WORKSPACE_BASE", str(tmp_path / "workspaces"))
    monkeypatch.setattr(container_manager, "_MAX_SANDBOXES", MAX_SANDBOXES)
    manager = ContainerManager.__new__(ContainerManager)
    manager.db = DB(str(tmp_path / "test.db"))
    manager.db.set_user_provider(CHAT_ID, "anthropic", "secret-key")
    manager._network = "test-network"
    manager.docker = Mock()
    manager.docker.containers.get.side_effect = docker.errors.NotFound("none")
    manager.docker.containers.list.return_value = [Mock()] * running_sandboxes
    manager._wait_for_ready = lambda container: None
    return manager


def test_new_sandbox_is_refused_when_the_server_is_full(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch, running_sandboxes=MAX_SANDBOXES)

    with pytest.raises(SandboxCapacityError):
        manager._start_container(CHAT_ID, "anthropic")

    manager.docker.containers.run.assert_not_called()


def test_new_sandbox_starts_while_there_is_room(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch, running_sandboxes=MAX_SANDBOXES - 1)

    manager._start_container(CHAT_ID, "anthropic")

    manager.docker.containers.run.assert_called_once()


def test_sandboxes_cannot_escalate_privileges_or_exhaust_processes_and_cpu(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch, running_sandboxes=0)

    manager._start_container(CHAT_ID, "anthropic")

    options = manager.docker.containers.run.call_args.kwargs
    assert options["security_opt"] == ["no-new-privileges:true"]
    assert options["pids_limit"] > 0
    assert options["nano_cpus"] > 0
