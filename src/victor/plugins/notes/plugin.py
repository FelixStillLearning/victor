"""Notes and Obsidian plugin implementation."""

import re
import time
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional

from victor.plugins.base import VictorPlugin


class NotesPlugin(VictorPlugin):
    """Appends quick notes into Obsidian daily notes vault."""

    name = "notes"
    description = "Obsidian daily note writer"
    keywords = ["catat", "catet", "note", "take a note", "tulis catatan"]

    def setup(self, config: Dict[str, Any]) -> bool:
        self.config = config
        obsidian_cfg = config.get("obsidian", {})
        self.vault_path = obsidian_cfg.get("vault_path") or config.get("vault_path", "~/Documents/Obsidian")
        self.daily_dir = obsidian_cfg.get("daily_notes_dir", "Daily")
        return True

    def handle(self, intent: str, context: Dict[str, Any]) -> Optional[str]:
        t = intent.lower().strip(" .!?")

        m = re.match(r"(?:catat|catet|tulis catatan|take a note|note that|note)\b[:,]?\s*(.*)", t)
        if m:
            content = m.group(1).strip()
            if not content:
                return "What shall I note, sir?"
            try:
                self._write_note(content)
            except OSError:
                return "I could not save the note, sir."
            return "Noted, sir."

        return None

    def _write_note(self, text: str) -> None:
        """Append timestamped note into today's markdown file."""
        target_dir = Path(self.vault_path).expanduser() / self.daily_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        today_file = target_dir / f"{date.today().isoformat()}.md"
        with today_file.open("a", encoding="utf-8") as f:
            f.write(f"- {time.strftime('%H:%M')} {text}\n")
