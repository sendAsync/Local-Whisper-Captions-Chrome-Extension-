#!/usr/bin/env python3
"""
Local Whisper Server
Runs Whisper locally and exposes a simple HTTP API for the Chrome extension.
Usage: python server/server.py [--model MODEL] [--port PORT]
"""

import argparse
import io
import logging
import struct
import threading
import wave
from concurrent.futures import ThreadPoolExecutor

import torch
import whisper

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Global model cache
_model = None
_model_name = None
_model_lock = threading.Lock()


def load_model(name: str):
    """Load (or switch) the Whisper model. Thread-safe."""
    global _model, _model_name
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    logger.info(f"Loading model '{name}' on {device}...")
    model = whisper.load_model(name, device=device)
    _model = model
    _model_name = name
    logger.info(f"Model '{name}' ready on {device}")


def transcribe_audio(audio_bytes: bytes, language: str | None = None) -> str:
    """
    Transcribe raw PCM 16kHz mono Float32 audio.
    Returns the transcribed text.
    """
    if _model is None:
        raise RuntimeError("Model not loaded. Start the server first.")

    # Convert raw Float32 PCM to numpy array
    samples = struct.unpack(f"{len(audio_bytes) // 4}f", audio_bytes)
    audio = torch.tensor(samples, dtype=torch.float32)

    options = whisper.DecodingOptions(language=language if language else None)
    result = _model.transcribe(audio, **options)
    return result["text"].strip()


def pcm_to_wav(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw PCM in a WAV container."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)  # 16-bit
        wav.setframerate(sample_rate)
        # Convert float32 [-1, 1] to int16
        samples = struct.unpack(f"{len(pcm_bytes) // 4}f", pcm_bytes)
        int_samples = [int(s * 32767) for s in samples]
        wav.writeframes(b"".join(struct.pack("<h", x) for x in int_samples))
    return buffer.getvalue()


from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

app = FastAPI(title="Local Whisper Server")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_executor = ThreadPoolExecutor(max_workers=2)


@app.on_event("startup")
async def startup():
    model_name = args.model if args.model else "base"
    _executor.submit(load_model, model_name)


@app.get("/")
async def root():
    return {
        "status": "ok",
        "model": _model_name,
        "device": "mps" if torch.backends.mps.is_available() else "cpu",
    }


@app.get("/models")
async def list_models():
    """Return available models info."""
    return {
        "model": _model_name,
        "device": "mps" if torch.backends.mps.is_available() else "cpu",
        "mps_available": torch.backends.mps.is_available(),
    }


@app.post("/transcribe")
async def transcribe(
    file: bytes = None,
    language: str = "en",
):
    """
    Transcribe audio. Send raw PCM 16kHz mono Float32 bytes.
    Optionally set language param (e.g. ?language=en).
    """
    if not file:
        raise HTTPException(status_code=400, detail="No audio data provided")
    if _model is None:
        raise HTTPException(status_code=503, detail="Model not ready yet")

    loop = __import__("asyncio").get_event_loop()
    try:
        text = await loop.run_in_executor(
            _executor, transcribe_audio, file, language if language else None
        )
    except Exception as e:
        logger.error(f"Transcription error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    return JSONResponse({"text": text, "model": _model_name})


@app.post("/load-model")
async def switch_model(model: str):
    """Switch to a different model."""
    if _model is None:
        raise HTTPException(status_code=503, detail="No model loaded")

    loop = __import__("asyncio").get_event_loop()
    await loop.run_in_executor(_executor, load_model, model)
    return {"status": "ok", "model": _model_name}


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description="Local Whisper Server")
    parser.add_argument("--model", "-m", default="base", help="Whisper model to load (default: base)")
    parser.add_argument("--port", "-p", type=int, default=9000, help="Port to listen on (default: 9000)")
    args = parser.parse_args()

    logger.info(f"Starting server on port {args.port} with model '{args.model}'...")
    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="info")
