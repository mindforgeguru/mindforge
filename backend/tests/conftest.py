"""
conftest.py — stubs out heavy infrastructure (DB, Redis, MinIO, AI clients)
so the pure-logic unit tests can import app modules without needing a running
Postgres, Redis, or real credentials.
"""

import sys
from types import ModuleType
from unittest.mock import MagicMock, AsyncMock


def _stub(name: str, **attrs) -> ModuleType:
    m = ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules[name] = m
    return m


# ── asyncpg (pulled in by SQLAlchemy asyncpg dialect) ─────────────────────────
_stub("asyncpg")

# ── minio (pulled in via app.services.storage_service, which the auth router
#    imports transitively). Not a test dependency; stubbing keeps the suite
#    runnable without object storage installed.
_stub("minio", Minio=MagicMock())
_stub("minio.error", S3Error=type("S3Error", (Exception,), {}))

# ── The Anthropic SDK, imported by app.services.ai_service (the only AI
#    provider). Only the module needs to exist; nothing here calls a model.
_stub("anthropic", Anthropic=MagicMock())

# ── SQLAlchemy async engine / session ─────────────────────────────────────────
engine_mock = MagicMock()
engine_mock.connect = AsyncMock()
engine_mock.begin = AsyncMock()

session_mock = MagicMock()
session_mock.__aenter__ = AsyncMock(return_value=session_mock)
session_mock.__aexit__ = AsyncMock(return_value=False)

# NOTE: Base and AsyncSession must be real classes, not MagicMock. FastAPI's
# annotation resolver (Python ≥3.12) calls ForwardRef() on each parameter type
# when a router is registered, and ForwardRef rejects non-string MagicMock
# values with a SyntaxError. Real type() classes resolve cleanly.
_Base = type("Base", (), {"__init_subclass__": classmethod(lambda cls, **kw: None)})
_AsyncSession = type("AsyncSession", (), {})

db_module = _stub(
    "app.core.database",
    engine=engine_mock,
    Base=_Base,
    get_db=MagicMock(),
    AsyncSession=_AsyncSession,
    AsyncSessionLocal=MagicMock(),
)

# ── Redis ─────────────────────────────────────────────────────────────────────
redis_module = _stub(
    "app.core.redis_client",
    redis_manager=MagicMock(),
)

# ── Settings — provide minimal defaults so config.py doesn't crash ─────────────
settings_mock = MagicMock()
settings_mock.JWT_SECRET = "test-secret-key-for-unit-tests-only"
settings_mock.JWT_ALGORITHM = "HS256"
settings_mock.JWT_EXPIRE_MINUTES = 30
settings_mock.JWT_REFRESH_EXPIRE_DAYS = 30
settings_mock.DATABASE_URL = "postgresql+asyncpg://x:x@localhost/x"
settings_mock.REDIS_URL = "redis://localhost"
# A real value, not a MagicMock child: monkeypatch.setattr(..., raising=False)
# on a never-read mock attribute *deletes* it on undo, so every later test that
# read settings.ANTHROPIC_MODEL raised AttributeError (order-dependent failures
# in test_ai_claude_only.py).
settings_mock.ANTHROPIC_MODEL = "claude-opus-5-5"
settings_mock.PENDING_SIGNUPS_CAP = 100

_stub("app.core.config", settings=settings_mock)
