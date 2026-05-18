from fastapi import APIRouter, File, HTTPException, UploadFile

from app.config import get_settings
from app.voice.service import transcribe

router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/transcribe")
async def transcribe_voice(file: UploadFile = File(...)) -> dict:
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file is empty")

    transcript = transcribe(
        audio_bytes=audio_bytes,
        filename=file.filename,
        provider=get_settings().voice_provider,
    )
    payload = transcript.model_dump(mode="json")
    if payload["provider"] == "mock_stt":
        payload["provider"] = "mock"
    return payload
