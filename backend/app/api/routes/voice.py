"""
Voice router — Speech-to-Text ingestion and multi-agent query response.
"""

from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.voice_agent import run_voice_agent
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User

router = APIRouter()


@router.post("/transcribe", status_code=status.HTTP_200_OK)
async def transcribe_voice_query(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Accept audio recording upload (webm, wav, mp3), transcribe to text,
    and process through the multi-agent supervisor graph.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file must have a filename.",
        )

    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file is empty.",
        )

    return await run_voice_agent(
        audio_bytes=audio_bytes,
        filename=file.filename,
        db=db,
        user_id=current_user.id,
    )
