from datetime import datetime, timezone


def get_clock() -> datetime:
    """Return the current UTC timestamp; tests override this FastAPI dependency."""
    return datetime.now(timezone.utc)
