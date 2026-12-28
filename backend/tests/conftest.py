import pytest

from ai.clarifications import default_session_store
from app.auth.security import default_user_store
from app.rate_limit import default_rate_limiter

_TEST_JWT_SECRET = "briefready-test-jwt-secret-key-minimum-32-bytes"


@pytest.fixture(autouse=True)
def isolate_session_database(tmp_path, monkeypatch):
    db_file = tmp_path / "test_sessions.db"
    default_session_store.set_db_path(db_file)
    default_user_store.set_db_path(db_file)
    default_rate_limiter.clear()
    monkeypatch.setenv("JWT_SECRET_KEY", _TEST_JWT_SECRET)
    yield
    default_session_store.clear()
    default_user_store.clear()
    default_rate_limiter.clear()
