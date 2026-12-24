import asyncio
import logging
import random
from typing import Awaitable, Callable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import settings
from .database import AsyncSessionLocal
from .models import Ball, Match

logger = logging.getLogger(__name__)

DEMO_MATCH_ID = "demo"
BALLS_PER_INNINGS = 12  # 2 overs per innings so innings roll over quickly in demo
MAX_WICKETS = 10

BATTERS = [
    "Aarav Sharma",
    "Rohan Verma",
    "Vikram Nair",
    "Kabir Patel",
    "Dev Malhotra",
    "Arjun Rao",
]
BOWLERS = [
    "Karan Singh",
    "Siddharth Joshi",
    "Nikhil Gupta",
    "Pranav Iyer",
]
WICKET_TYPES = ["bowled", "caught", "lbw", "run out"]

OnBallCallback = Callable[[dict], Awaitable[None]]


async def ensure_demo_match(db: AsyncSession) -> Match:
    result = await db.execute(select(Match).where(Match.id == DEMO_MATCH_ID))
    match = result.scalar_one_or_none()
    if match is None:
        match = Match(
            id=DEMO_MATCH_ID,
            title="Crimson Lions vs Golden Hawks",
            team_a="Crimson Lions",
            team_b="Golden Hawks",
            status="live",
        )
        db.add(match)
        await db.commit()
        await db.refresh(match)
    return match


def serialize_ball(ball: Ball) -> dict:
    return {
        "type": "ball",
        "id": ball.id,
        "matchId": ball.match_id,
        "seq": ball.seq,
        "innings": ball.innings,
        "over": ball.over,
        "ballInOver": ball.ball_in_over,
        "runs": ball.runs,
        "batterRuns": ball.batter_runs,
        "extras": ball.extras,
        "extraType": ball.extra_type,
        "isLegal": ball.is_legal,
        "isWicket": ball.is_wicket,
        "wicketType": ball.wicket_type,
        "batter": ball.batter,
        "bowler": ball.bowler,
        "commentary": ball.commentary,
        "createdAt": ball.created_at.isoformat() if ball.created_at else None,
    }


def _generate_delivery_outcome() -> dict:
    roll = random.random()
    if roll < 0.08:
        # Wide: 1 extra, not legal
        return {
            "runs": 1,
            "batter_runs": 0,
            "extras": 1,
            "extra_type": "wide",
            "is_legal": False,
            "is_wicket": False,
            "wicket_type": None,
        }
    if roll < 0.14:
        # No-ball: 1 extra + random batter runs, not legal
        batter_runs = random.choice([0, 1, 2, 4])
        return {
            "runs": 1 + batter_runs,
            "batter_runs": batter_runs,
            "extras": 1,
            "extra_type": "noball",
            "is_legal": False,
            "is_wicket": False,
            "wicket_type": None,
        }
    if roll < 0.22:
        # Wicket
        wtype = random.choice(WICKET_TYPES)
        return {
            "runs": 0,
            "batter_runs": 0,
            "extras": 0,
            "extra_type": None,
            "is_legal": True,
            "is_wicket": True,
            "wicket_type": wtype,
        }
    # Normal legal scoring delivery
    batter_runs = random.choices([0, 1, 2, 3, 4, 6], weights=[28, 30, 15, 3, 15, 9], k=1)[0]
    return {
        "runs": batter_runs,
        "batter_runs": batter_runs,
        "extras": 0,
        "extra_type": None,
        "is_legal": True,
        "is_wicket": False,
        "wicket_type": None,
    }


def _simple_commentary(
    batter: str,
    bowler: str,
    outcome: dict,
    over: int,
    ball_in_over: int,
) -> str:
    label = f"{over}.{ball_in_over}"
    if outcome["extra_type"] == "wide":
        return f"{label} Wide ball from {bowler}. 1 extra run."
    if outcome["extra_type"] == "noball":
        extra_note = (
            f"{batter} takes {outcome['batter_runs']} off it."
            if outcome["batter_runs"] > 0
            else "Dot off the bat."
        )
        return f"{label} No-ball by {bowler}! {extra_note}"
    if outcome["is_wicket"]:
        return f"{label} OUT! {batter} dismissed ({outcome['wicket_type']}) by {bowler}."
    runs = outcome["batter_runs"]
    if runs == 0:
        return f"{label} Dot ball. {bowler} keeps it tight to {batter}."
    if runs == 4:
        return f"{label} FOUR! {batter} drives {bowler} cleanly to the boundary."
    if runs == 6:
        return f"{label} SIX! {batter} launches {bowler} over the ropes."
    return f"{label} {batter} picks up {runs} run{'s' if runs != 1 else ''} off {bowler}."


class DemoSimulator:
    def __init__(self, interval_seconds: float | None = None) -> None:
        self.interval_seconds = (
            interval_seconds if interval_seconds is not None else settings.SIMULATOR_INTERVAL_SECONDS
        )
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self._on_ball: OnBallCallback | None = None

    def set_on_ball(self, callback: OnBallCallback | None) -> None:
        self._on_ball = callback

    async def _load_state(self, db: AsyncSession) -> tuple[int, int, int, int]:
        await ensure_demo_match(db)

        last_res = await db.execute(
            select(Ball)
            .where(Ball.match_id == DEMO_MATCH_ID)
            .order_by(Ball.seq.desc())
            .limit(1)
        )
        last_ball = last_res.scalar_one_or_none()
        if last_ball is None:
            return 1, 1, 0, 0

        next_seq = last_ball.seq + 1
        innings = last_ball.innings

        legal_res = await db.execute(
            select(func.count(Ball.id)).where(
                Ball.match_id == DEMO_MATCH_ID,
                Ball.innings == innings,
                Ball.is_legal.is_(True),
            )
        )
        legal_balls = legal_res.scalar_one()

        wicket_res = await db.execute(
            select(func.count(Ball.id)).where(
                Ball.match_id == DEMO_MATCH_ID,
                Ball.innings == innings,
                Ball.is_wicket.is_(True),
            )
        )
        wickets = wicket_res.scalar_one()

        if legal_balls >= BALLS_PER_INNINGS or wickets >= MAX_WICKETS:
            innings += 1
            legal_balls = 0
            wickets = 0

        return next_seq, innings, legal_balls, wickets

    async def step_once(self) -> dict | None:
        if AsyncSessionLocal is None:
            return None

        async with AsyncSessionLocal() as db:
            seq, innings, legal_balls, wickets = await self._load_state(db)
            outcome = _generate_delivery_outcome()
            over = legal_balls // 6
            ball_in_over = (legal_balls % 6) + 1
            batter = random.choice(BATTERS)
            bowler = random.choice(BOWLERS)
            commentary = _simple_commentary(batter, bowler, outcome, over, ball_in_over)

            ball = Ball(
                match_id=DEMO_MATCH_ID,
                seq=seq,
                innings=innings,
                over=over,
                ball_in_over=ball_in_over,
                runs=outcome["runs"],
                batter_runs=outcome["batter_runs"],
                extras=outcome["extras"],
                extra_type=outcome["extra_type"],
                is_legal=outcome["is_legal"],
                is_wicket=outcome["is_wicket"],
                wicket_type=outcome["wicket_type"],
                batter=batter,
                bowler=bowler,
                commentary=commentary,
            )
            db.add(ball)
            await db.commit()
            await db.refresh(ball)
            payload = serialize_ball(ball)

        if self._on_ball is not None:
            await self._on_ball(payload)
        return payload

    async def _run_loop(self) -> None:
        logger.info("Demo simulator started (interval=%ss)", self.interval_seconds)
        while not self._stop_event.is_set():
            try:
                await self.step_once()
            except Exception:
                logger.exception("Error generating simulated ball")
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_seconds)
            except asyncio.TimeoutError:
                pass
        logger.info("Demo simulator stopped")

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5)
            except asyncio.TimeoutError:
                self._task.cancel()
            self._task = None


simulator = DemoSimulator()
