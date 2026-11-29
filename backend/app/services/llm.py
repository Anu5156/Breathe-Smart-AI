"""LLM client with two providers and automatic failover. No SDKs needed (plain REST).

Order: Gemini (GEMINI_API_KEY) -> Groq (GROQ_API_KEY, OpenAI-compatible).
- A provider that rejects its key is skipped for 15 minutes (circuit breaker), so a broken key
  never slows the app down: one failed call, then instant fallback.
- Same interface for both: generate(), run_tools() (function calling), vision(), ping().
"""

import base64
import json
import re
import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import httpx

from ..config import GEMINI_API_KEY, GEMINI_MODEL, GROQ_API_KEY, GROQ_MODEL, GROQ_VISION_MODEL

if TYPE_CHECKING:  # only for type hints; a real import would be circular
    from .agents import Toolbox

LANG_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "kn": "Kannada",
    "ta": "Tamil",
    "te": "Telugu",
    "mr": "Marathi",
    "bn": "Bengali",
}
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
LABEL = {"gemini": "Gemini", "groq": "Groq"}

_breaker: dict = {}  # provider -> (skip_until_ts, reason)
_local = threading.local()  # which provider answered the last call in this thread


class LLMUnavailable(Exception):
    fatal = False  # True = key/permission problem; trip the breaker for this provider


# ------------------------------------------------------------------ provider selection
def _configured() -> list:
    out = []
    if GEMINI_API_KEY:
        out.append("gemini")
    if GROQ_API_KEY:
        out.append("groq")
    return out


def _active() -> list:
    now = time.time()
    return [p for p in _configured() if _breaker.get(p, (0, ""))[0] < now]


def available() -> bool:
    """True when at least one AI provider can be used right now."""
    return bool(_active())


def provider_name() -> str | None:
    """Name of the AI provider in use, or None."""
    a = _active()
    return LABEL[a[0]] if a else None


def last_provider() -> str:
    """'gemini' / 'groq' for the call that just succeeded in this thread (used as the UI's mode tag)."""
    return getattr(_local, "provider", "gemini")


def _trip(p: str, e: LLMUnavailable) -> None:
    if getattr(e, "fatal", False):
        _breaker[p] = (time.time() + 900, str(e))
    elif "Could not reach" in str(e):
        _breaker[p] = (time.time() + 120, str(e))


def _with_failover(fn_by_provider: dict) -> Any:
    errors = []
    for p in _active():
        try:
            out = fn_by_provider[p]()
            _local.provider = p
            return out
        except LLMUnavailable as e:
            errors.append(f"[{LABEL[p]}] {e}")
            _trip(p, e)
    if not errors:
        paused = [f"[{LABEL[p]}] {_breaker[p][1]}" for p in _configured() if p in _breaker]
        if paused:
            raise LLMUnavailable("AI keys were rejected recently, retrying in a few minutes: " + " | ".join(paused))
        raise LLMUnavailable("No AI key configured (set GEMINI_API_KEY or GROQ_API_KEY in backend/.env)")
    raise LLMUnavailable(" | ".join(errors))


# ------------------------------------------------------------------ HTTP helpers
def _err(provider: str, status: int, text: str) -> LLMUnavailable:
    try:
        err = json.loads(text).get("error", {})
        msg = err.get("message", "") if isinstance(err, dict) else str(err)
        reason = ",".join(
            d.get("reason", "")
            for d in (err.get("details", []) if isinstance(err, dict) else [])
            if isinstance(d, dict) and d.get("reason")
        )
    except Exception:
        msg, reason = text[:220], ""
    if status == 429:
        e = LLMUnavailable(f"{LABEL[provider]} rate limit reached; wait a minute.")
    else:
        e = LLMUnavailable(f"error {status}: {msg[:220]}" + (f" (reason: {reason})" if reason else ""))
    e.fatal = status in (400, 401, 403) and any(
        w in (msg + reason).lower() for w in ("key", "auth", "credential", "permission", "denied", "token")
    )
    if status == 404:
        e.fatal = True
    return e


def _http(provider: str, url: str, body: dict, headers: dict, timeout: float = 45) -> dict:
    r = None
    for attempt in range(3):
        try:
            r = httpx.post(url, json=body, headers=headers, timeout=timeout)
        except httpx.HTTPError as ex:
            raise LLMUnavailable(f"Could not reach {LABEL[provider]} (internet or firewall): {ex}") from ex
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError as ex:
                raise LLMUnavailable("unreadable response") from ex
        if r.status_code in (429, 500, 502, 503) and attempt < 2:
            try:
                wait = float(r.headers.get("retry-after", 0))
            except (TypeError, ValueError):
                wait = 0
            if r.status_code == 429 and wait > 8:
                break  # too long to keep the user waiting; answer offline instead
            time.sleep(min(max(wait, 2 + 2 * attempt), 8))
            continue
        raise _err(provider, r.status_code, r.text)
    if r is None:
        raise LLMUnavailable("no response")
    raise _err(provider, r.status_code, r.text)


# ------------------------------------------------------------------ Gemini
def _gemini(body: dict) -> dict:
    if "2.5" in GEMINI_MODEL and "flash" in GEMINI_MODEL:
        body.setdefault("generationConfig", {}).setdefault("thinkingConfig", {"thinkingBudget": 0})
    return _http(
        "gemini",
        GEMINI_URL.format(model=GEMINI_MODEL),
        body,
        {"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
    )


def _gemini_text(resp: dict) -> str:
    try:
        parts = resp["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError):
        return ""
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _gemini_generate(prompt: str, system: str | None, temperature: float, json_mode: bool) -> str:
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    return _gemini_text(_gemini(body))


def _gemini_tools(
    system: str,
    history: list[dict],
    tools: list[dict],
    executor: "Toolbox | Callable",
    max_steps: int,
    temperature: float,
) -> tuple[str, list]:
    contents, calls = list(history), []
    base = {"systemInstruction": {"parts": [{"text": system}]}, "generationConfig": {"temperature": temperature}}
    if tools:
        base["tools"] = [{"functionDeclarations": tools}]
    for _ in range(max_steps):
        resp = _gemini({**base, "contents": contents})
        try:
            content = resp["candidates"][0]["content"]
        except (KeyError, IndexError):
            break
        fcs = [p["functionCall"] for p in content.get("parts", []) if "functionCall" in p]
        if not fcs:
            return _gemini_text(resp).strip(), calls
        contents.append(content)
        responses = []
        for fc in fcs:
            args = fc.get("args", {}) or {}
            result = _exec(executor, fc["name"], args, calls)
            responses.append({"functionResponse": {"name": fc["name"], "response": {"result": result}}})
        contents.append({"role": "user", "parts": responses})
    resp = _gemini(
        {
            "systemInstruction": base["systemInstruction"],
            "generationConfig": base["generationConfig"],
            "contents": contents + [{"role": "user", "parts": [{"text": "Give your final answer now."}]}],
        }
    )
    return _gemini_text(resp).strip(), calls


def _gemini_vision(image_bytes: bytes, mime: str, prompt: str) -> dict:
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"inlineData": {"mimeType": mime, "data": base64.b64encode(image_bytes).decode()}},
                    {"text": prompt},
                ],
            }
        ],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }
    return parse_json(_gemini_text(_gemini(body)))


# ------------------------------------------------------------------ Groq (OpenAI-compatible)
def _groq(
    body: dict,
) -> dict:
    body.setdefault("model", GROQ_MODEL)
    if "gpt-oss" in body["model"]:
        body.setdefault("reasoning_effort", "low")  # faster answers
    return _http(
        "groq", GROQ_URL, body, {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    )


def _groq_msg(
    resp: dict,
) -> dict:
    try:
        return resp["choices"][0]["message"]
    except (KeyError, IndexError):
        return {}


def _groq_generate(prompt: str, system: str | None, temperature: float, json_mode: bool) -> str:
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"messages": msgs, "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
        if "json" not in (prompt + (system or "")).lower():
            msgs[-1]["content"] += "\nRespond in JSON."
    return (_groq_msg(_groq(body)).get("content") or "").strip()


def _groq_tools(
    system: str,
    history: list,
    tools: list[dict],
    executor: "Toolbox | Callable",
    max_steps: float,
    temperature: float,
) -> tuple:
    msgs = [{"role": "system", "content": system}]
    for h in history:  # history arrives in Gemini format
        text = "".join(p.get("text", "") for p in h.get("parts", []))
        msgs.append({"role": "assistant" if h.get("role") == "model" else "user", "content": text})
    oa_tools = [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": t.get("parameters", {"type": "object", "properties": {}}),
            },
        }
        for t in tools or []
    ]
    calls = []
    for _ in range(max_steps):
        body = {"messages": msgs, "temperature": temperature}
        if oa_tools:
            body["tools"], body["tool_choice"] = oa_tools, "auto"
        msg = _groq_msg(_groq(body))
        tcs = msg.get("tool_calls") or []
        if not tcs:
            return (msg.get("content") or "").strip(), calls
        msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tcs})
        for tc in tcs:
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except ValueError:
                args = {}
            result = _exec(executor, tc["function"]["name"], args, calls)
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result, default=str)[:6000]})
    msg = _groq_msg(
        _groq(
            {
                "messages": msgs + [{"role": "user", "content": "Give your final answer now."}],
                "temperature": temperature,
            }
        )
    )
    return (msg.get("content") or "").strip(), calls


def _groq_vision(image_bytes: bytes, mime: str, prompt: str) -> dict:
    url = f"data:{mime};base64,{base64.b64encode(image_bytes).decode()}"
    body = {
        "model": GROQ_VISION_MODEL,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt + " Respond in JSON."},
                    {"type": "image_url", "image_url": {"url": url}},
                ],
            }
        ],
    }
    return parse_json(_groq_msg(_groq(body)).get("content") or "")


# ------------------------------------------------------------------ shared
def _exec(executor: "Toolbox | Callable", name: str, args: dict, calls: list) -> dict:
    try:
        result = executor(name, args)
    except Exception as e:  # tool errors go back to the model so it can recover
        result = {"error": str(e)}
    calls.append({"name": name, "args": args, "result": result})
    return result


def parse_json(txt: str) -> Any:
    """Parse a model reply as JSON, also when the JSON is wrapped in extra text."""
    try:
        return json.loads(txt)
    except (TypeError, ValueError):
        pass
    m = re.search(r"(\{.*\}|\[.*\])", txt or "", re.S)
    if m:
        try:
            return json.loads(m.group(1))
        except ValueError as e:
            raise LLMUnavailable("model did not return valid JSON") from e
    raise LLMUnavailable("model did not return valid JSON")


# ------------------------------------------------------------------ public API
def generate(
    prompt: str,
    system: str | None = None,
    temperature: float = 0.4,
    json_mode: bool = False,
    schema_hint: str | None = None,
) -> Any:
    """Generate text (or JSON) with the first working provider."""
    txt = _with_failover(
        {
            "gemini": lambda: _gemini_generate(prompt, system, temperature, json_mode),
            "groq": lambda: _groq_generate(prompt, system, temperature, json_mode),
        }
    )
    return parse_json(txt) if json_mode else txt.strip()


def run_tools(
    system: str,
    history: list,
    tools: list[dict],
    executor: "Toolbox | Callable",
    max_steps: int = 4,
    temperature: float = 0.3,
) -> tuple[str, list]:
    """Function-calling loop. tools: Gemini-style function declarations. Returns (final_text, calls)."""
    return _with_failover(
        {
            "gemini": lambda: _gemini_tools(system, history, tools, executor, max_steps, temperature),
            "groq": lambda: _groq_tools(system, history, tools, executor, max_steps, temperature),
        }
    )


def vision(image_bytes: bytes, mime: str, prompt: str, json_mode: bool = True) -> dict:
    """Describe or classify an image with a vision model."""
    return _with_failover(
        {
            "gemini": lambda: _gemini_vision(image_bytes, mime, prompt),
            "groq": lambda: _groq_vision(image_bytes, mime, prompt),
        }
    )


def ping() -> dict:
    """Live check of every configured provider (ignores the breaker). Used by /api/health/ai."""
    res = {"ok": False, "providers": {}}
    tests = {
        "gemini": lambda: _gemini_generate("Reply with the single word OK.", None, 0, False),
        "groq": lambda: _groq_generate("Reply with the single word OK.", None, 0, False),
    }
    models = {"gemini": GEMINI_MODEL, "groq": GROQ_MODEL}
    for p in _configured():  # only AI services that have a key in .env are listed
        t0 = time.time()
        try:
            reply = tests[p]()
            _breaker.pop(p, None)
            res["providers"][LABEL[p]] = {
                "ok": True,
                "model": models[p],
                "reply": reply[:30],
                "ms": int((time.time() - t0) * 1000),
            }
            res["ok"] = True
        except LLMUnavailable as e:
            _trip(p, e)
            res["providers"][LABEL[p]] = {"ok": False, "model": models[p], "error": str(e)}
    res["using"] = provider_name() if res["ok"] else None
    if not _configured():
        res["error"] = "No AI key set. Add GEMINI_API_KEY or GROQ_API_KEY to backend/.env and restart."
    return res
