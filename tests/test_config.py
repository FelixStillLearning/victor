"""Unit tests for configuration management."""

from pathlib import Path

import pytest

from victor.core.config import ConfigManager


def test_config_defaults(tmp_path: Path) -> None:
    cfg_file = tmp_path / "test_config.toml"
    cfg_file.write_text("""
[user]
name = "Tester"
honorific = "sir"

[engines]
llm = "ollama"
    """)

    cfg = ConfigManager(explicit_path=cfg_file)
    assert cfg.get("user.name") == "Tester"
    assert cfg.get("user.honorific") == "sir"
    assert cfg.get("engines.llm") == "ollama"
    assert cfg.get("nonexistent.key", "default_val") == "default_val"


def test_legacy_migration() -> None:
    legacy = {
        "city": "Surabaya",
        "todoist_token": "example-token",
        "thesis_dir": "/tmp/example-vault",
    }
    migrated = ConfigManager._migrate_legacy_config(legacy)

    assert migrated["location"]["city"] == "Surabaya"
    assert migrated["plugins"]["tasks"]["todoist"]["api_token"] == "example-token"
    assert migrated["plugins"]["notes"]["obsidian"]["vault_path"] == "/tmp/example-vault"
    assert migrated["user"]["honorific"] == "sir"


def test_plugin_cli_persists_only_enabled_and_lists_disabled(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from unittest.mock import patch

    from victor.cli.app import main
    from victor.cli.commands import setup_runtime
    from victor.core import config

    path = tmp_path / "config.toml"
    path.write_text('# keep\n[plugins]\nenabled = ["notes"]\n[plugins.media]\nkey = "test"\n')
    with patch.object(config, "_instance", ConfigManager(path)), patch("victor.cli.commands.PiperTTSEngine"):
        assert main(["plugin", "disable", "notes"]) == 0
        assert ConfigManager(path).get("plugins.enabled") == []
        assert setup_runtime()[0].registry.plugins == {}
        assert main(["plugin", "list"]) == 0
        assert any(line.split()[:2] == ["notes", "no"] for line in capsys.readouterr().out.splitlines())
        assert main(["plugin", "enable", "media"]) == 0
        assert set(setup_runtime()[0].registry.plugins) == {"media"}
        assert main(["plugin", "enable", "unknown"]) != 0
        assert ConfigManager(path).get("plugins.enabled") == ["media"]
        assert ConfigManager(path).get("plugins.media.key") == "test"
        assert "# keep" in path.read_text()
        assert path.stat().st_mode & 0o777 == 0o600
