# V.I.C.T.O.R.

**Voice Intelligence for Contextual Tasks & OS Reasoning**

V.I.C.T.O.R. is an extensible, privacy-focused voice assistant engineered natively for Linux and modern Wayland compositors. It combines local neural speech synthesis, offline acoustic transcription, active workspace context awareness via AT-SPI, and pluggable language reasoning engines.

---

## Architectural Principles

* **Native Compositor Integration**: Built from the ground up for Wayland environments (Hyprland), featuring inter-process communication with overlay panels (Dynamic Island via Quickshell).
* **Deterministic Tool Routing**: Prioritizes instant, zero-latency local regex and intent matching before delegating complex requests to language models.
* **Semantic Screen Context**: Queries the Linux AT-SPI accessibility bus directly to extract structured application context, preserving context windows without requiring token-heavy screenshot loops.
* **Proactive Watchdogs**: Continuously monitors power topology, thermal metrics, external displays, audio sinks, and Bluetooth devices.
* **Pluggable Architecture**: Modular plugin interface allowing extensions to register custom voice triggers, background hooks, and IPC handlers independently.

---

## System Requirements

* **Operating System**: Linux (Arch Linux, Fedora, Ubuntu 24.04+)
* **Compositor**: Wayland (Hyprland recommended) or X11
* **Audio Server**: PipeWire with `wireplumber` and `pactl` compatibility
* **Python Runtime**: Python 3.11–3.14
* **System Tools**: `uv`, `curl`, `sha256sum`, `ffmpeg`, `parec`, `pactl` and `pw-play`
* **Optional Integrations**: `hyprctl`, `hyprshot`, `loginctl`, `playerctl`, `at-spi2-core` and `kdeconnect`

---

## Quick Start

On Linux, install `uv`, Python 3.11–3.14, `curl`, `sha256sum`, `ffmpeg`, `parec`, `pactl` and `pw-play`.
Use a PipeWire session with PulseAudio compatibility. Hyprland actions use `hyprctl`,
`hyprshot` and `loginctl`. Media controls use `playerctl`. Random wallpaper selection
uses the `ii` Quickshell configuration. Dynamic Island IPC is off by default.

Clone the repository and run the installer from the checkout you intend to keep. The
launcher in `~/.local/bin` points back to that checkout.

```bash
git clone https://github.com/FelixStillLearning/victor.git
cd victor
./install.sh
~/.local/bin/victor say "All systems are operational, sir."
~/.local/bin/victor listen
```

The installer creates a project-local `.venv` and downloads about 580 MiB of verified
models on first use. It installs Whisper small, the jarvis-high Piper voice, Hey Jarvis
and Silero VAD. It preserves an existing `~/.config/victor/config.toml`. Rerun the
installer after recreating the virtual environment to restore the wake and VAD models.

### Microphone check

1. Say “Hey Jarvis”, pause briefly, then ask “Sekarang jam berapa?” Expect an English reply.
2. Within six seconds of the reply, say “What time is it?” without the wake word.
   Wait another six seconds in silence and verify that the wake word is needed again.
3. Run `victor ask` in a second terminal. Try a sentence longer than three seconds with
   a short pause. Verify that Victor does not respond to its own voice.
4. Start a call or another recorder. Victor should release the mic within about one second
   and resume after the other recorder stops.

Input language defaults to automatic detection. Set `language` under
`[engines.faster_whisper]` to `"id"` or `"en"` to override it. Notes go to
`~/Documents/Obsidian/Daily/YYYY-MM-DD.md` by default. Plugin changes persist in TOML and take effect
when the listener restarts. The configured language model receives unmatched commands
and recent conversation context. Speech recognition and synthesis run locally.

### Optional user service

`./scripts/install-user-service.sh` runs the installer and registers the unit without
starting or enabling it. Stop any foreground listener before starting the service manually.

```bash
systemctl --user start victor.service
systemctl --user status victor.service
systemctl --user stop victor.service
```

For development, run `uv sync --frozen`, `uv run pre-commit install` and `./check`.
Tests use isolated data paths and simulated desktop commands.

---

## Command Line Interface

```bash
# Speech and interaction
victor say "All systems are operational, sir."
victor greet                      # Execute morning login greeting and briefings
victor brief                      # Report current time, weather, battery, and media
victor listen                     # Start continuous wake-word and voice recognition daemon
victor ask                        # Trigger single-shot listening without wake word
victor toggle                     # Toggle wake-word listening on or off

# Background monitoring
victor watch                      # Launch hardware, power, and notification monitor daemon
victor done 0 1234 "make build"   # Terminal completion notification handler

# Plugin management
victor plugin list                # Display status of all bundled and installed plugins
victor plugin enable <name>       # Enable a specific plugin
victor plugin disable <name>      # Disable a specific plugin
```

---

## Core Plugin Architecture

V.I.C.T.O.R. isolates functional capabilities into modular plugins located in `src/victor/plugins/`:

| Plugin | Responsibility | Triggers / Function |
| :--- | :--- | :--- |
| `hyprland` | Window management, workspace switching, dynamic island IPC | "workspace 3", "close window" |
| `media` | MPRIS media controller and Spotify catalog lookups | "play Bohemian Rhapsody", "pause" |
| `tasks` | Task orchestration with Todoist API synchronization | "add task finish dissertation tomorrow" |
| `notes` | Rapid daily note appending for Obsidian vaults | "note investigate attention mechanisms" |
| `phone` | KDE Connect device tracking and remote telephony alert | "find my phone", incoming call hooks |
| `vision` | Semantic accessibility tree extraction and bounded screenshots | "read this screen", "summarize open document" |
| `clipboard` | Wayland clipboard text transformations | "format clipboard as markdown" |
| `history` | Command audit logging and contextual query retrieval | "what did I ask earlier?" |

Refer to [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md) and [docs/architecture/plugin-specification.md](docs/architecture/plugin-specification.md) for detailed architectural blueprints.

---

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for complete details.
