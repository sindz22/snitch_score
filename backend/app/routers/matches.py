from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import require_admin
from ..database import get_db
from ..models import Ball, Match, User
from ..simulator import DEMO_MATCH_ID, serialize_ball, simulator

router = APIRouter(prefix="/api/matches", tags=["matches"])


@router.get("")
async def list_matches(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Match).order_by(Match.created_at.asc()))
    matches = res.scalars().all()
    return {
        "matches": [
            {
                "id": m.id,
                "title": m.title,
                "teamA": m.team_a,
                "teamB": m.team_b,
                "status": m.status,
                "createdAt": m.created_at.isoformat() if m.created_at else None,
            }
            for m in matches
        ]
    }


@router.get("/{match_id}/balls")
async def get_balls_since(
    match_id: str,
    since: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    match_res = await db.execute(select(Match.id).where(Match.id == match_id))
    if match_res.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    res = await db.execute(
        select(Ball)
        .where(Ball.match_id == match_id, Ball.seq > since)
        .order_by(Ball.seq.asc())
    )
    balls = [serialize_ball(b) for b in res.scalars().all()]
    return {"balls": balls}


@router.post("/{match_id}/simulate")
async def simulate_ball(
    match_id: str,
    _admin: User = Depends(require_admin),
):
    if match_id != DEMO_MATCH_ID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only the 'demo' match supports simulation",
        )
    ball = await simulator.step_once()
    if ball is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is not configured",
        )
    return {"ball": ball}
