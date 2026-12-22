# Audio Pipeline Specification

## Audio Architecture Overview
The V.I.C.T.O.R. audio subsystem is built to operate under strict low-latency constraints while conserving CPU and battery resources during idle states.

```mermaid
flowchart LR
    A[Microphone Stream] --> B[PulseAudio / PipeWire Capture]
    B --> C[16kHz Mono Resampler]
    C --> D[Hey Jarvis or manual request]
    D --> E[Silero speech detection]
    E --> F[Close capture stream]
    F --> G[Faster-Whisper subprocess]
    G --> H[Route and speak]
    H -->|Six-second follow-up| E
    E -->|Timeout| D
```

## 1. Input processing

`parec` supplies 80 ms frames of signed 16-bit mono PCM at 16 kHz. The listener checks
PulseAudio source outputs once per second, ignoring its own process and speaker monitors.
Another active recorder, a manual pause or playback in another Victor process interrupts
capture and discards the partial utterance.

The ONNX wake model listens for “Hey Jarvis” at a default threshold of 0.5.
`victor ask` bypasses wake detection via SIGUSR1. Silero waits four seconds for speech
on the first turn and six seconds on follow-up turns. It keeps a short lead-in and ends
the recording after 720 ms of silence or eight seconds of buffered speech.

Capture closes before transcription and stays closed through playback. Each utterance
runs in a short-lived Whisper small process using INT8, eight CPU threads and beam size
one. Process exit releases native memory at the cost of reloading the model on each turn.
Automatic detection retries uncertain English and other unsupported languages in Indonesian.

---

## 2. Output Synthesis (Voice)

### Neural Text-to-Speech
* Engine: `piper-tts` utilizing the high-quality ONNX checkpoint (`jarvis-high.onnx`).
* Pre-loading: The neural model weights are held in memory by the daemon to eliminate cold-start synthesis overhead.

### Audio Post-Processing Filter Graph
Synthesized output is processed through an FFmpeg audio filter graph to create an authoritative, resonant acoustic presence:
```
highpass=f=120, aecho=0.8:0.6:40|70:0.25|0.15, volume=1.2
```
* Highpass Filter: Cuts sub-120Hz rumble for clarity.
* Multi-tap Echo: Dual delays at 40ms and 70ms simulating an executive acoustic hall.
* Volume Gain: Boosts normalized amplitudes by 20%.

### Envelope Calculation for Dynamic Island
Audio output is downsampled into 50ms Root-Mean-Square (RMS) amplitude buckets normalized between 0.0 and 1.0. This array is emitted over IPC to the Quickshell UI to render real-time fluid waveform visualizers.
