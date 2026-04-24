# Local Whisper Server

Runs Whisper locally on your machine (with GPU acceleration) and serves transcriptions over HTTP to the Chrome extension.

**Why use this?** The in-browser Whisper (Transformers.js) is limited by browser memory. Running locally uses your GPU directly — enabling `medium` or `large` models with real-time transcription.

## Setup

```bash
# Install dependencies
pip install openai-whisper

# Install ffmpeg (macOS)
brew install ffmpeg
# Linux: sudo apt install ffmpeg

# Run the server
python server/server.py
```

## Usage

1. Start the server: `python server/server.py`
2. The server will download the Whisper model on first run (one-time)
3. In the Chrome extension, check **Local Server Mode**
4. Click **Start** — captions now come from your local GPU

## Options

```bash
# Use a different model (default: base)
python server/server.py --model small
python server/server.py --model medium

# Change port (default: 9000)
python server/server.py --port 9000
```

## Available Models

| Model | Size | Notes |
|---|---|---|
| `tiny` | ~75MB | Fastest, lower accuracy |
| `base` | ~150MB | Good balance |
| `small` | ~500MB | Much better accuracy |
| `medium` | ~1.5GB | High accuracy |
| `large` | ~3GB | Best accuracy |

## M5 Max / Apple Silicon

The server automatically uses **Metal GPU acceleration** (MPS) on Apple Silicon — no extra setup needed. `medium` runs 5-10x faster than real-time.
