"""Pytest fixtures. Every test runs cut off from the real desktop, vault, audio devices and network."""

import atexit
import os
import shutil
import subprocess
import tempfile
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest

# Must happen before victor is imported: its modules resolve these paths at import time.
# PATH stays empty for the whole session, so a stray timer firing after a test still cannot find systemctl.
_sandbox = Path(tempfile.mkdtemp(prefix="victor-tests-"))
atexit.register(shutil.rmtree, _sandbox, True)
for _var, _name in {
    "HOME": "home",
    "XDG_RUNTIME_DIR": "run",
    "XDG_STATE_HOME": "state",
    "XDG_CONFIG_HOME": "config",
    "PATH": "bin",
}.items():
    (_sandbox / _name).mkdir()
    os.environ[_var] = str(_sandbox / _name)

from victor.engines.llm.base import LLMEngine  # noqa: E402
from victor.plugins.base import VictorPlugin  # noqa: E402
from victor.plugins.registry import PluginRegistry  # noqa: E402


class FakeSystem:
    """Records commands instead of running them. `outputs` maps a command prefix to its stdout."""

    def __init__(self) -> None:
        self.calls: List[List[str]] = []
        self.outputs: Dict[str, str] = {}

    def run(self, cmd: Any, **kwargs: Any) -> "subprocess.CompletedProcess[Any]":
        args = [str(c) for c in cmd]
        self.calls.append(args)
        line = " ".join(args)
        out = next((text for prefix, text in self.outputs.items() if line.startswith(prefix)), "")
        text_mode = kwargs.get("text", False)
        return subprocess.CompletedProcess(
            args, 0, out if text_mode else out.encode(), "" if text_mode else b""
        )

    def popen(self, cmd: Any, **kwargs: Any) -> None:
        self.calls.append([str(c) for c in cmd])


@pytest.fixture(autouse=True)
def system(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeSystem]:
    """Replace every route to the host: subprocesses and HTTP."""
    fake = FakeSystem()

    def no_network(*args: Any, **kwargs: Any) -> None:
        raise OSError("network is disabled in tests")

    monkeypatch.chdir(_sandbox)
    monkeypatch.setattr(subprocess, "run", fake.run)
    monkeypatch.setattr(subprocess, "Popen", fake.popen)
    monkeypatch.setattr(urllib.request, "urlopen", no_network)
    yield fake
    assert not any(c[0] == "systemctl" for c in fake.calls), "a test tried to run systemctl"


class MockLLMEngine(LLMEngine):
    """Mock LLM engine for testing fallback routing."""

    def __init__(self, predefined_response: str = "Mock response, sir.") -> None:
        self.predefined_response = predefined_response
        self.last_prompt: str = ""

    def initialize(self, config: Dict[str, Any]) -> bool:
        return True

    def query(self, prompt: str, system_prompt: str, history: Optional[List[Tuple[str, str]]] = None) -> str:
        self.last_prompt = prompt
        return self.predefined_response


class DummyPlugin(VictorPlugin):
    """Simple plugin fixture for testing registration and dispatch."""

    name = "dummy"
    description = "Dummy test plugin"
    keywords = ["ping", "test"]

    def setup(self, config: Dict[str, Any]) -> bool:
        return True

    def handle(self, intent: str, context: Dict[str, Any]) -> Optional[str]:
        if "ping" in intent:
            return "Pong, sir."
        return None


@pytest.fixture
def mock_llm() -> MockLLMEngine:
    return MockLLMEngine()


@pytest.fixture
def dummy_plugin() -> DummyPlugin:
    return DummyPlugin()


@pytest.fixture
def test_registry(dummy_plugin: DummyPlugin) -> PluginRegistry:
    reg = PluginRegistry()
    reg.register(dummy_plugin)
    return reg
