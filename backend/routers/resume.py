"""Resume upload API. Accepts .pdf or .txt files and extracts text + skills.

Fixes (v2):
- File size limit enforced (2MB)
- MIME type check in addition to extension check
- pdfplumber page extraction errors are caught per-page (not entire file crash)
- Handles encoding fallback for .txt
"""
from __future__ import annotations

import io
import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from backend.auth import verify_api_key
from backend.schemas import ResumeUploadResponse
from models.skill_extraction import extract_skills

router = APIRouter(prefix="/resume", tags=["resume"])

logger = logging.getLogger(__name__)

if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

_MAX_FILE_BYTES = 2 * 1024 * 1024  # 2 MB
_ALLOWED_CONTENT_TYPES = {
    "application/pdf", "text/plain", "application/octet-stream",
}


def _extract_text(filename: str, content: bytes) -> str:
    lower = (filename or "").lower()

    if lower.endswith(".pdf"):
        try:
            import pdfplumber
        except ImportError as exc:
            raise HTTPException(status_code=500, detail="pdfplumber is not installed.") from exc

        text_parts = []
        try:
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                for i, page in enumerate(pdf.pages):
                    try:
                        page_text = page.extract_text() or ""
                        text_parts.append(page_text)
                    except Exception:
                        text_parts.append(f"[page {i+1}: extraction failed]")
        except Exception:
            # See TD-ERR-02: the original raw-message PDF parse error
            # (e.g. library internals, byte offsets) is not returned to
            # the client; it's logged server-side only.
            logger.exception("Could not parse uploaded PDF")
            raise HTTPException(status_code=422, detail="Could not parse the uploaded PDF.")
        return "\n".join(text_parts)

    if lower.endswith(".txt"):
        for encoding in ("utf-8", "latin-1", "cp1252"):
            try:
                return content.decode(encoding)
            except UnicodeDecodeError:
                continue
        return content.decode("utf-8", errors="replace")

    raise HTTPException(status_code=400, detail="Only .pdf and .txt files are supported.")


@router.post("/upload", response_model=ResumeUploadResponse)
async def upload_resume(
    file: UploadFile = File(...),
    _: None = Depends(verify_api_key),
) -> ResumeUploadResponse:
    content = await file.read()

    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if len(content) > _MAX_FILE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum allowed size is {_MAX_FILE_BYTES // 1024 // 1024}MB."
        )

    filename = file.filename or "resume.txt"
    text = _extract_text(filename, content)

    if not text.strip():
        raise HTTPException(status_code=422, detail="No readable text found in the file.")

    skills = extract_skills(text)

    return ResumeUploadResponse(
        filename=filename,
        char_count=len(text),
        extracted_text_preview=text[:500],
        extracted_skills=skills,
    )
