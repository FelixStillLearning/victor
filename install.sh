#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

for tool in uv curl sha256sum parec pactl pw-play ffmpeg; do
    command -v "$tool" >/dev/null || { echo "Missing required command: $tool" >&2; exit 1; }
done

bin="$HOME/.local/bin/victor"
config="$HOME/.config/victor/config.toml"
if [[ -e "$bin" && ! "$bin" -ef "$PWD/victor" ]]; then
    echo "Refusing to replace unrelated executable: $bin" >&2
    exit 1
fi

uv sync --frozen --no-dev --inexact
wake=$(.venv/bin/python -c 'from pathlib import Path; import openwakeword; print(Path(openwakeword.__file__).parent / "resources/models")')
voice="$HOME/.local/share/piper/voices"
whisper="$HOME/.local/share/victor/whisper-small"
mkdir -p "$wake" "$voice" "$whisper" "$(dirname "$bin")" "$(dirname "$config")"

download() {
    local url="$1" dest="$2" hash="$3"
    if [[ -f "$dest" ]] && echo "$hash  $dest" | sha256sum --check --status; then
        return
    fi
    echo "Downloading ${dest##*/}"
    curl -fsSL --retry 3 "$url" -o "$dest.part"
    echo "$hash  $dest.part" | sha256sum --check
    mv "$dest.part" "$dest"
}

oww=https://github.com/dscripka/openWakeWord/releases/download/v0.5.1
tts=https://huggingface.co/jgkawell/jarvis/resolve/37f8763122312665f091d1fc760abaf1f79b02cc/en/en_GB/jarvis/high
stt=https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120
download "$stt/config.json" "$whisper/config.json" b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828
download "$oww/embedding_model.onnx" "$wake/embedding_model.onnx" 70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f
download "$oww/hey_jarvis_v0.1.onnx" "$wake/hey_jarvis_v0.1.onnx" 94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb
download "$tts/jarvis-high.onnx" "$voice/jarvis-high.onnx" 9791877d9c099fabbf30be2825e011451c39b3431e21e81e866f5b6507e72993
download "$tts/jarvis-high.onnx.json" "$voice/jarvis-high.onnx.json" d0b8772d81c1da2fcdfd79e90bff027f46f040450e1deb89b43a9f6b1946c5a7
download "$oww/melspectrogram.onnx" "$wake/melspectrogram.onnx" ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f
download "$stt/model.bin" "$whisper/model.bin" 3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671
download "$oww/silero_vad.onnx" "$wake/silero_vad.onnx" a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28
download "$stt/tokenizer.json" "$whisper/tokenizer.json" fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab
download "$stt/vocabulary.txt" "$whisper/vocabulary.txt" 34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913

[[ -f "$config" ]] || install -m600 config/config.example.toml "$config"
ln -sfn "$PWD/victor" "$bin"
"$bin" --version
echo "Run $bin listen to start. No service has been started or enabled."
