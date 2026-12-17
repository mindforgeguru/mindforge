"""A school's name, logo and board for the documents it hands out.

Reports and offline test papers go out as the school's own documents, so
they carry its name and logo (#28); the AI writes for its board.
"""
import logging
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.board import normalize_board
from app.models.school import School
from app.services import storage_service

logger = logging.getLogger(__name__)


async def school_branding(db: AsyncSession, school_id: Optional[int]) -> Dict[str, Any]:
    """{"name", "logo" (bytes or None), "board"}. A logo that can't be
    fetched is left off rather than failing the document."""
    school = (await db.execute(
        select(School).where(School.id == school_id))).scalar_one_or_none()
    if school is None:
        return {"name": None, "logo": None, "board": normalize_board(None)}
    logo = None
    located = storage_service.parse_media_url(school.logo_url)
    if located:
        try:
            logo = await storage_service.download_file(*located)
        except Exception:  # noqa: BLE001
            logger.warning("School %s logo unavailable for a document", school_id)
    return {"name": school.name, "logo": logo,
            "board": normalize_board(getattr(school, "board", None))}


async def school_board(db: AsyncSession, school_id: Optional[int]) -> str:
    board = (await db.execute(
        select(School.board).where(School.id == school_id))).scalar_one_or_none()
    return normalize_board(board)
