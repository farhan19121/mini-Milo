from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.clock import get_clock
from app.main import create_app


class FakeClock:
    def __init__(self, initial: datetime) -> None:
        self.now = initial

    def advance(self, **kwargs: int) -> datetime:
        self.now += timedelta(**kwargs)
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 1, 15, 10, 0, 0, tzinfo=timezone.utc))


@pytest.fixture
def client(tmp_path: Path, clock: FakeClock) -> TestClient:
    app = create_app(db_path=str(tmp_path / "test.db"))
    app.dependency_overrides[get_clock] = lambda: clock.now
    with TestClient(app) as test_client:
        yield test_client
