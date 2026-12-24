import asyncio
import logging
from dataclasses import dataclass, field

from fastapi import WebSocket
from sqlalchemy import select

from .database import AsyncSessionLocal
from .models import Ball
from .simulator import serialize_ball

logger = logging.getLogger(__name__)


@dataclass(eq=False)
class _ClientState:
    websocket: WebSocket
    last_sent_seq: int
    buffering: bool = True
    buffer: list[dict] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class MatchHub:
    def __init__(self) -> None:
        self._rooms: dict[str, set[_ClientState]] = {}

    async def connect(self, websocket: WebSocket, match_id: str, since: int = 0) -> _ClientState:
        await websocket.accept()
        client = _ClientState(websocket=websocket, last_sent_seq=since, buffering=True)
        self._rooms.setdefault(match_id, set()).add(client)

        try:
            # 1. Fetch missed balls from DB while live balls are buffered
            missed: list[dict] = []
            if AsyncSessionLocal is not None:
                async with AsyncSessionLocal() as db:
                    res = await db.execute(
                        select(Ball)
                        .where(Ball.match_id == match_id, Ball.seq > since)
                        .order_by(Ball.seq.asc())
                    )
                    missed = [serialize_ball(b) for b in res.scalars().all()]

            # 2. Send missed balls from DB in order
            async with client.lock:
                for msg in missed:
                    seq = int(msg["seq"])
                    if seq > client.last_sent_seq:
                        await websocket.send_json(msg)
                        client.last_sent_seq = seq

                # 3. Flush buffered live balls without duplicates or gaps
                buffered = sorted(client.buffer, key=lambda m: int(m["seq"]))
                client.buffer.clear()
                for msg in buffered:
                    seq = int(msg["seq"])
                    if seq > client.last_sent_seq:
                        await websocket.send_json(msg)
                        client.last_sent_seq = seq

                client.buffering = False
        except Exception:
            self.disconnect(match_id, client)
            raise

        return client

    def disconnect(self, match_id: str, client: _ClientState) -> None:
        room = self._rooms.get(match_id)
        if room is None:
            return
        room.discard(client)
        if not room:
            self._rooms.pop(match_id, None)

    async def broadcast(self, match_id: str, message: dict) -> None:
        room = list(self._rooms.get(match_id, ()))
        if not room:
            return

        seq = int(message["seq"])
        dead: list[_ClientState] = []

        for client in room:
            try:
                async with client.lock:
                    if client.buffering:
                        client.buffer.append(message)
                        continue
                    if seq > client.last_sent_seq:
                        await client.websocket.send_json(message)
                        client.last_sent_seq = seq
            except Exception:
                logger.debug("Removing disconnected WS client for match %s", match_id)
                dead.append(client)

        for client in dead:
            self.disconnect(match_id, client)


hub = MatchHub()
