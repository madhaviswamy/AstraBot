import pytest

from bot.container_manager import ContainerManager

CONTAINER_NAME = "pabot-opencode-test"
POLL_INTERVAL = 1.0
TIMEOUT = 30.0


class FakeContainer:
    """Stands in for a docker-py Container, scripting its health status."""

    def __init__(self, health_states):
        self.name = CONTAINER_NAME
        self._states = list(health_states)
        self._index = -1
        self.attrs = {}

    def reload(self):
        self._index = min(self._index + 1, len(self._states) - 1)
        self.attrs = {"State": {"Health": {"Status": self._states[self._index]}}}


def _manager_without_docker():
    # Build the instance without running ContainerManager.__init__ (which would
    # reach for a real Docker daemon); we only exercise the pure wait logic.
    return ContainerManager.__new__(ContainerManager)


class _Clock:
    def __init__(self, step):
        self.now = 0.0
        self.step = step

    def __call__(self):
        value = self.now
        self.now += self.step
        return value


def test_returns_once_container_reports_healthy():
    manager = _manager_without_docker()
    container = FakeContainer(["starting", "starting", "healthy"])
    sleeps = []

    manager._wait_for_ready(
        container,
        timeout=TIMEOUT,
        interval=POLL_INTERVAL,
        sleep=sleeps.append,
        now=_Clock(step=POLL_INTERVAL),
    )

    # Polled through the two "starting" reads before "healthy", so it slept
    # between polls rather than returning on the first check.
    assert sleeps == [POLL_INTERVAL, POLL_INTERVAL]


def test_raises_when_never_healthy():
    manager = _manager_without_docker()
    container = FakeContainer(["starting"])

    with pytest.raises(TimeoutError):
        manager._wait_for_ready(
            container,
            timeout=TIMEOUT,
            interval=POLL_INTERVAL,
            sleep=lambda _interval: None,
            now=_Clock(step=POLL_INTERVAL),
        )
