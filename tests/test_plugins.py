"""Unit tests for plugin lifecycle and bundled plugins."""

from tests.conftest import FakeSystem
from victor.plugins.history import HistoryPlugin
from victor.plugins.hyprland import HyprlandPlugin
from victor.plugins.media import MediaPlugin
from victor.plugins.notes import NotesPlugin
from victor.plugins.phone import PhonePlugin
from victor.plugins.registry import PluginRegistry
from victor.plugins.tasks import TasksPlugin
from victor.plugins.vision import VisionPlugin


def test_registry_registration() -> None:
    reg = PluginRegistry()
    p = HyprlandPlugin()
    assert reg.register(p, {"enable_dynamic_island": False}) is True
    assert "hyprland" in reg.plugins
    assert p.enabled is True

    reg.unregister("hyprland")
    assert "hyprland" not in reg.plugins


def test_hyprland_plugin_workspace() -> None:
    p = HyprlandPlugin()
    p.setup({})
    res = p.handle("pindah ke workspace 3", {})
    assert res == "Workspace 3, sir."

    res_en = p.handle("workspace five", {})
    assert res_en == "Workspace 5, sir."


def test_media_plugin_playback() -> None:
    p = MediaPlugin()
    p.setup({})
    assert p.handle("pause lagu", {}) == "Paused, sir."
    assert p.handle("putar lagu", {}) == "Playing, sir."
    assert p.handle("next track", {}) == "Next track, sir."
    assert p.handle("lagu berikutnya", {}) == "Next track, sir."
    assert p.handle("lagu sebelumnya", {}) == "Previous track, sir."
    assert p.handle("play Bohemian Rhapsody", {}) == "Searching Spotify for bohemian rhapsody, sir."


def test_notes_plugin() -> None:
    p = NotesPlugin()
    p.setup({})
    res = p.handle("catat revisi bab dua", {})
    assert res == "Noted, sir."


def test_tasks_plugin_unconfigured() -> None:
    p = TasksPlugin()
    p.setup({})
    res = p.handle("tambah tugas selesaikan laporan besok", {})
    assert res is not None
    assert "Todoist token is not configured" in res


def test_phone_plugin() -> None:
    p = PhonePlugin()
    p.setup({})
    # If no phone connected, reports unreachable
    res = p.handle("cari hp saya", {})
    assert res is not None
    assert "cannot reach your phone" in res or "Ringing your phone" in res


def test_vision_plugin() -> None:
    p = VisionPlugin()
    p.setup({})
    res = p.handle("baca layar", {})
    assert res is not None
    assert "sir" in res


def test_history_plugin() -> None:
    p = HistoryPlugin()
    p.setup({})
    # Record a command
    p.handle("test intent", {"response": "test response"})
    # Recall inquiry
    recall = p.handle("tadi aku tanya apa?", {})
    assert recall is not None


def test_notes_creates_daily_and_reports_write_failure() -> None:
    from datetime import date
    from pathlib import Path
    from unittest.mock import patch

    notes = NotesPlugin()
    notes.setup({})
    assert notes.handle("note call Alex", {}) == "Noted, sir."
    path = Path.home() / "Documents/Obsidian/Daily" / f"{date.today()}.md"
    assert "call alex" in path.read_text()
    with patch.object(Path, "open", side_effect=PermissionError):
        assert "could not" in str(notes.handle("catat besok", {}))


def test_desktop_actions_without_legacy_shell(system: FakeSystem) -> None:
    desktop = HyprlandPlugin()
    desktop.setup({})
    desktop.handle("buka discord", {})
    desktop.handle("open spotify", {})
    desktop.handle("new wallpaper", {})
    desktop._lock_workstation()
    media = MediaPlugin()
    media.setup({})
    media.handle("jeda", {})
    media._open_spotify_uri("spotify:track:123")
    assert system.calls == [
        ["discord"],
        ["spotify"],
        ["qs", "-c", "ii", "ipc", "call", "wallpaperSelector", "random"],
        ["loginctl", "lock-session"],
        ["playerctl", "pause"],
        ["xdg-open", "spotify:track:123"],
    ]


def test_non_destructive_text_does_not_trigger_desktop_actions(system: FakeSystem) -> None:
    reg = PluginRegistry()
    for plugin_type in (HyprlandPlugin, MediaPlugin, NotesPlugin, TasksPlugin):
        reg.register(plugin_type(), {})

    for text in (
        "catat beli kunci rumah",
        "explain mutex lock",
        "catat latar belakang skripsi bab satu",
        "tambah tugas cek screenshot error",
        "catat buka github besok",
        "tambah tugas baca buku next week",
        "how do I stop nginx",
        "workspace a",
        "catat pindah ke workspace 3",
        "catat naikin berat badan",
    ):
        reg.dispatch(text)

    assert system.calls == []


def test_history_logs_dispatched_commands_without_logging_recall() -> None:
    reg = PluginRegistry()
    reg.register(NotesPlugin(), {})
    history = HistoryPlugin()
    reg.register(history, {})
    history.db_path.unlink(missing_ok=True)
    history._init_database()

    assert reg.dispatch("catat beli kopi") == "Noted, sir."
    first = reg.dispatch("tadi aku tanya apa?")
    second = reg.dispatch("tadi aku tanya apa?")
    assert first == "Earlier you requested: 'catat beli kopi', sir."
    assert second == "Earlier you requested: 'catat beli kopi', sir."
