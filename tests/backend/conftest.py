"""Shared test setup.

Every test run uses its own temporary database and data cache, simulated air data (no internet needed)
and no AI calls, so tests are fast, repeatable and never touch your real data or API keys.
"""

import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="breathesmart-tests-"))
os.environ["BREATHESMART_TESTING"] = "1"
os.environ["BREATHESMART_DB"] = str(_TMP / "test.db")
os.environ["BREATHESMART_CACHE"] = str(_TMP / "cache")
os.environ["FORCE_SIMULATED"] = "1"
os.environ.setdefault("DEFAULT_LAT", "12.9716")
os.environ.setdefault("DEFAULT_LON", "77.5946")
os.environ.setdefault("DEFAULT_CITY", "Bengaluru")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))  # so "import app" works from any folder

import pytest  # noqa: E402
from app import db  # noqa: E402
from app.services import llm  # noqa: E402

db.init()


@pytest.fixture(autouse=True)
def no_ai(monkeypatch):
    """Tests check our own logic, so the AI is switched off (answers use the offline path)."""
    monkeypatch.setattr(llm, "available", lambda: False)


@pytest.fixture
def client():
    from app.main import app
    from fastapi.testclient import TestClient

    return TestClient(app)


class FakeResponse:
    """Minimal stand-in for an httpx response."""

    def __init__(self, payload=None, status=200, text=None, content=None, headers=None):
        self._payload = payload
        self.status_code = status
        self.text = text if text is not None else (json_dumps(payload) if payload is not None else "")
        self.content = content if content is not None else self.text.encode()
        self.headers = headers or {}

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload

    def raise_for_status(self):
        import httpx

        if self.status_code >= 400:
            raise httpx.HTTPStatusError("error", request=None, response=self)  # type: ignore[arg-type]


def json_dumps(x):
    import json

    return json.dumps(x)


@pytest.fixture
def net(monkeypatch):
    """Fake internet: route each URL (by substring) to a canned answer. Unknown URLs fail like no connection."""
    import httpx

    routes = {"get": [], "post": []}

    def handler(kind):
        def call(url, *args, **kwargs):
            u = str(url)
            for key, resp in routes[kind]:
                if key in u:
                    return resp(u, kwargs) if callable(resp) else resp
            raise httpx.ConnectError(f"no fake route for {u}")

        return call

    monkeypatch.setattr(httpx, "get", handler("get"))
    monkeypatch.setattr(httpx, "post", handler("post"))

    class Net:
        def get(self, key, resp):
            routes["get"].append((key, resp))

        def post(self, key, resp):
            routes["post"].append((key, resp))

    return Net()


@pytest.fixture
def groq(monkeypatch, net):
    """AI switched ON with a fake Groq: queue the replies the model should give, in order."""
    from app.services import llm

    monkeypatch.setattr(llm, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(llm, "GEMINI_API_KEY", "")
    monkeypatch.setattr(llm, "available", lambda: bool(llm._active()))
    llm._breaker.clear()
    replies = []
    sent = []

    def answer(url, kwargs):
        sent.append(kwargs.get("json"))
        msg = replies.pop(0) if replies else {"content": "OK"}
        if isinstance(msg, FakeResponse):
            return msg
        return FakeResponse({"choices": [{"message": msg}]})

    net.post("api.groq.com", answer)

    class G:
        def reply(self, content=None, tool_calls=None):
            replies.append({"content": content, **({"tool_calls": tool_calls} if tool_calls else {})})

        def fail(self, status, payload, retry_after=None):
            headers = {"retry-after": str(retry_after)} if retry_after is not None else {}
            replies.append(FakeResponse(payload, status=status, headers=headers))

        requests = sent

    return G()
