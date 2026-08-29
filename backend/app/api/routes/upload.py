import asyncio
import os
import tempfile
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.ingest_agent import run_ingest
from app.api.routes.admin import require_admin
from app.core.database import AsyncSessionLocal, get_db
from app.core.security import get_current_user
from app.models.document import Document
from app.models.user import User
from app.schemas.document import DocumentResponse

router = APIRouter()

UPLOAD_DIR = os.path.join(tempfile.gettempdir(), "ek_uploads")
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv"}


async def _async_ingest_worker(document_id: int):
    """Run document ingest in background session."""
    try:
        async with AsyncSessionLocal() as db:
            await run_ingest(document_id, db)
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception("Background ingestion failed for doc %d: %s", document_id, e)


@router.post("", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    category: str = Form(default="general"),
    replace: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """
    Upload a document (PDF/DOCX/TXT/CSV).

    1. Validates file extension.
    2. Reads file and computes content_hash.
    3. Checks for duplicate filename + category. Warns (HTTP 409) if exists and replace=False.
    4. Saves file to disk and either replaces existing doc/embeddings or creates new record.
    5. Dispatches ingest_document_task to Celery.
    """
    ext = os.path.splitext(file.filename or "")[-1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    content = await file.read()
    import hashlib

    content_hash = hashlib.sha256(content).hexdigest()

    filename = file.filename or "unknown"
    result = await db.execute(
        select(Document).where(Document.filename == filename, Document.category == category)
    )
    existing_doc = result.scalars().first()

    if existing_doc:
        if not replace:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A document with this name already exists — replace it?",
            )
        # Delete old ChromaDB embeddings and invalidate BM25 cache
        try:
            from app.agents.ingest_agent import _collection_name, get_chroma_client
            from app.agents.query_agent import invalidate_bm25_cache

            client = get_chroma_client()
            for coll_info in client.list_collections():
                try:
                    coll = client.get_collection(name=coll_info.name)
                    coll.delete(where={"doc_id": existing_doc.id})
                    coll.delete(where={"doc_id": str(existing_doc.id)})
                    invalidate_bm25_cache(coll_info.name)
                except Exception:
                    pass
            if existing_doc.category:
                invalidate_bm25_cache(_collection_name(existing_doc.category))
        except Exception as exc:
            import logging

            logging.getLogger(__name__).warning(
                "Failed to clear old ChromaDB chunks on replace for doc %s: %s",
                existing_doc.id,
                exc,
            )

        os.makedirs(UPLOAD_DIR, exist_ok=True)
        timestamp = int(datetime.now(timezone.utc).timestamp())
        safe_name = os.path.basename(filename)
        dest = os.path.join(UPLOAD_DIR, f"{timestamp}_{safe_name}")
        with open(dest, "wb") as fh:
            fh.write(content)

        if (
            existing_doc.file_path
            and os.path.exists(existing_doc.file_path)
            and existing_doc.file_path != dest
        ):
            try:
                os.remove(existing_doc.file_path)
            except OSError:
                pass

        existing_doc.file_path = dest
        existing_doc.content_hash = content_hash
        existing_doc.status = "processing"
        existing_doc.uploaded_by = current_user.id
        existing_doc.uploaded_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(existing_doc)
        asyncio.create_task(_async_ingest_worker(existing_doc.id))
        return existing_doc

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    timestamp = int(datetime.now(timezone.utc).timestamp())
    safe_name = os.path.basename(filename)
    dest = os.path.join(UPLOAD_DIR, f"{timestamp}_{safe_name}")

    with open(dest, "wb") as fh:
        fh.write(content)

    doc = Document(
        filename=filename,
        status="processing",
        category=category,
        file_path=dest,
        content_hash=content_hash,
        uploaded_by=current_user.id,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    # Dispatch background ingest task
    asyncio.create_task(_async_ingest_worker(doc.id))

    return doc


@router.get("/{doc_id}", response_model=DocumentResponse)
async def get_document_status(
    doc_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Poll the processing status of an uploaded document."""
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalars().first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc
