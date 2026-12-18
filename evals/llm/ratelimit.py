"""Per-minute sliding window and persistent per-day limits for eval providers."""

from __future__ import annotations

import asyncio
import json
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from evals.llm.base import DailyLimitReachedError, ProviderError

Clock = Callable[[], datetime]
Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class _DailyState:
    date: str
    count: int


class RateLimiter:
    def __init__(
        self,
        rpm: int | None,
        rpd: int | None,
        state_path: Path,
        *,
        clock: Clock | None = None,
        sleep: Sleep | None = None,
        tz: str = "America/Los_Angeles",
        tpm: int | None = None,
    ) -> None:
        if rpm is not None and rpm < 1:
            raise ValueError("rpm must be at least 1")
        if rpd is not None and rpd < 1:
            raise ValueError("rpd must be at least 1")
        if tpm is not None and tpm < 1:
            raise ValueError("tpm must be at least 1")
        self.rpm = rpm
        self.tpm = tpm
        self.rpd = rpd
        self.state_path = state_path
        self._clock = clock or (lambda: datetime.now(UTC))
        self._sleep = sleep or asyncio.sleep
        self._tz = ZoneInfo(tz)
        self._times: deque[datetime] = deque()
        self._tokens: deque[tuple[datetime, int]] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self, tokens: int = 0) -> None:
        """Wait for a free slot; ``tokens`` is the estimated prompt size for the tpm window."""
        async with self._lock:
            while True:
                now = self._clock()
                today = self._today(now)
                if self._daily_exhausted(today):
                    raise DailyLimitReachedError(
                        f"Daily limit of {self.rpd} requests reached on {today.isoformat()} "
                        f"({self._tz}); resume tomorrow."
                    )
                now = await self._wait_for_minute_slot(now)
                today = self._today(now)
                if self._daily_exhausted(today):
                    continue
                now = await self._wait_for_tokens(now, tokens)
                if self.tpm is not None:
                    self._tokens.append((now, tokens))
                if self.rpm is not None:
                    self._times.append(now)
                if self.rpd is not None:
                    self._store(today, self._daily_count(today) + 1)
                return

    def _daily_exhausted(self, today: date) -> bool:
        return self.rpd is not None and self._daily_count(today) >= self.rpd

    def _today(self, now: datetime) -> date:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ProviderError("Rate limiter clock must return an aware datetime")
        return now.astimezone(self._tz).date()

    def _prune(self, now: datetime) -> None:
        cutoff = now - timedelta(seconds=60)
        while self._times and self._times[0] <= cutoff:
            self._times.popleft()

    async def _wait_for_minute_slot(self, now: datetime) -> datetime:
        if self.rpm is None:
            return now
        while True:
            self._prune(now)
            if len(self._times) < self.rpm:
                return now
            wait_s = (self._times[0] + timedelta(seconds=60) - now).total_seconds()
            await self._sleep(max(0.0, wait_s))
            now = self._clock()

    async def _wait_for_tokens(self, now: datetime, tokens: int) -> datetime:
        if self.tpm is None:
            return now
        while True:
            cutoff = now - timedelta(seconds=60)
            while self._tokens and self._tokens[0][0] <= cutoff:
                self._tokens.popleft()
            used = sum(count for _, count in self._tokens)
            # A single call larger than tpm goes alone: it cannot be split.
            if not self._tokens or used + tokens <= self.tpm:
                return now
            wait_s = (self._tokens[0][0] + timedelta(seconds=60) - now).total_seconds()
            await self._sleep(max(0.0, wait_s))
            now = self._clock()

    def _load_state(self) -> _DailyState:
        if not self.state_path.exists():
            return _DailyState(date="", count=0)
        try:
            payload: object = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProviderError(f"Invalid rate-limit state at {self.state_path}") from exc
        if not isinstance(payload, dict):
            raise ProviderError(f"Invalid rate-limit state at {self.state_path}")
        stored_date = payload.get("date")
        count = payload.get("count")
        if (
            not isinstance(stored_date, str)
            or not isinstance(count, int)
            or isinstance(count, bool)
            or count < 0
        ):
            raise ProviderError(f"Invalid rate-limit state at {self.state_path}")
        return _DailyState(date=stored_date, count=count)

    def _daily_count(self, today: date) -> int:
        state = self._load_state()
        return state.count if state.date == today.isoformat() else 0

    def _store(self, today: date, count: int) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"date": today.isoformat(), "count": count}
        self.state_path.write_text(json.dumps(payload) + "\n", encoding="utf-8", newline="\n")
