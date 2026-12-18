import time

import pytest

import bot.main as main


class _StopLoop(Exception):
    pass


class _FakeContainerManager:
    def __init__(self):
        self.cleanups = 0

    def cleanup_idle(self):
        self.cleanups += 1


def test_cleanup_loop_removes_idle_containers_each_cycle(monkeypatch):
    manager = _FakeContainerManager()
    monkeypatch.setattr(main, "container_manager", manager)
    sleeps = []

    def fake_sleep(seconds):
        if len(sleeps) == 2:
            raise _StopLoop
        sleeps.append(seconds)

    monkeypatch.setattr(time, "sleep", fake_sleep)

    with pytest.raises(_StopLoop):
        main._cleanup_loop()

    assert manager.cleanups == 2
