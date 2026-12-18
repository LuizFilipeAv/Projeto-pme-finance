from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from evals.llm.base import DailyLimitReachedError, ProviderError
from evals.llm.ratelimit import RateLimiter


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class FakeClock:
    def __init__(self, current: datetime) -> None:
        self.current = current
        self.sleeps: list[float] = []

    def __call__(self) -> datetime:
        return self.current

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.current += timedelta(seconds=seconds)


@pytest.mark.anyio
async def test_per_minute_sliding_window_waits_with_fake_clock(tmp_path: Path) -> None:
    start = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    clock = FakeClock(start)
    limiter = RateLimiter(2, None, tmp_path / "rpm.json", clock=clock, sleep=clock.sleep)

    await limiter.acquire()
    await limiter.acquire()
    clock.current = start + timedelta(seconds=10)
    await limiter.acquire()

    assert clock.sleeps == [50.0]


@pytest.mark.anyio
async def test_daily_limit_persists_across_instances(tmp_path: Path) -> None:
    state_path = tmp_path / "nested" / "rpd.json"
    clock = FakeClock(datetime(2026, 12, 1, 20, 0, tzinfo=UTC))
    first = RateLimiter(None, 1, state_path, clock=clock, sleep=clock.sleep)

    await first.acquire()

    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "date": "2026-12-01",
        "count": 1,
    }
    second = RateLimiter(None, 1, state_path, clock=clock, sleep=clock.sleep)
    with pytest.raises(DailyLimitReachedError, match="2026-12-01"):
        await second.acquire()


@pytest.mark.anyio
async def test_daily_counter_resets_at_los_angeles_midnight(tmp_path: Path) -> None:
    state_path = tmp_path / "rpd.json"
    state_path.write_text('{"date":"2026-12-01","count":1}\n', encoding="utf-8")
    clock = FakeClock(datetime(2026, 12, 2, 7, 30, tzinfo=UTC))
    limiter = RateLimiter(None, 1, state_path, clock=clock, sleep=clock.sleep)

    with pytest.raises(DailyLimitReachedError, match="resume tomorrow"):
        await limiter.acquire()

    clock.current = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)
    await limiter.acquire()

    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "date": "2026-12-02",
        "count": 1,
    }


@pytest.mark.anyio
async def test_invalid_state_is_reported(tmp_path: Path) -> None:
    state_path = tmp_path / "rpd.json"
    state_path.write_text('{"date":"2026-12-01","count":"one"}\n', encoding="utf-8")
    clock = FakeClock(datetime(2026, 12, 1, 20, 0, tzinfo=UTC))
    limiter = RateLimiter(None, 1, state_path, clock=clock, sleep=clock.sleep)

    with pytest.raises(ProviderError, match="Invalid rate-limit state"):
        await limiter.acquire()


@pytest.mark.anyio
async def test_tpm_pacing_waits_until_tokens_leave_the_window(tmp_path: Path) -> None:
    start = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    clock = FakeClock(start)
    limiter = RateLimiter(
        None, None, tmp_path / "tpm.json", clock=clock, sleep=clock.sleep, tpm=100
    )

    await limiter.acquire(60)
    clock.current = start + timedelta(seconds=20)
    await limiter.acquire(30)  # 90 <= 100: no wait
    assert clock.sleeps == []
    await limiter.acquire(30)  # 120 > 100: waits for the first call to age out (40 s)

    assert clock.sleeps == [40.0]


@pytest.mark.anyio
async def test_tpm_lets_one_oversized_call_through_alone(tmp_path: Path) -> None:
    clock = FakeClock(datetime(2026, 12, 1, 12, 0, tzinfo=UTC))
    limiter = RateLimiter(None, None, tmp_path / "big.json", clock=clock, sleep=clock.sleep, tpm=10)

    await limiter.acquire(500)

    assert clock.sleeps == []


@pytest.mark.anyio
async def test_counter_stored_by_an_earlier_run_is_kept_and_enforced(tmp_path: Path) -> None:
    clock = FakeClock(datetime(2026, 1, 1, 20, 0, tzinfo=UTC))
    path = tmp_path / "gemini.json"
    first = RateLimiter(None, 3, path, clock=clock, sleep=clock.sleep)
    await first.acquire()
    await first.acquire()

    second = RateLimiter(None, 3, path, clock=clock, sleep=clock.sleep)
    await second.acquire()
    with pytest.raises(DailyLimitReachedError):
        await second.acquire()
    assert json.loads(path.read_text(encoding="utf-8"))["count"] == 3
