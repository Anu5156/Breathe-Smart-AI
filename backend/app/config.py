import os
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
TESTING = os.getenv("BREATHESMART_TESTING") == "1"  # set by the test suite: ignore your .env and its keys
if not TESTING:
    load_dotenv(BASE_DIR / ".env", override=True)  # .env wins over any Windows environment variable

# On your computer, AI keys are read ONLY from backend/.env (never from Windows environment variables),
# so deleting or commenting a key in .env really turns that AI service off.
# On a hosting service (Render) there is no .env file: keys come from the service's environment settings.
_HAS_ENV_FILE = (BASE_DIR / ".env").exists() and not TESTING
_ENV_FILE = (
    dotenv_values(BASE_DIR / ".env")
    if _HAS_ENV_FILE
    else {k: os.environ.get(k, "") for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "WAQI_TOKEN")}
)
GEMINI_API_KEY = (_ENV_FILE.get("GEMINI_API_KEY") or "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
# Backup AI provider (free key: https://console.groq.com/keys). Used automatically if Gemini fails.
GROQ_API_KEY = (_ENV_FILE.get("GROQ_API_KEY") or "").strip()
WAQI_TOKEN = (_ENV_FILE.get("WAQI_TOKEN") or "").strip()  # free token: aqicn.org/data-platform/token
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct").strip()


def _num(name: str) -> float | None:
    v = os.getenv(name, "").strip()
    try:
        return float(v) if v else None
    except ValueError:
        return None


# Optional fixed start location. Leave empty (recommended): the app then detects where you are
# (browser GPS/Wi-Fi when allowed, otherwise your internet connection's city).
DEFAULT_LAT = _num("DEFAULT_LAT")
DEFAULT_LON = _num("DEFAULT_LON")
DEFAULT_CITY = os.getenv("DEFAULT_CITY", "").strip()
FORCE_SIMULATED = os.getenv("FORCE_SIMULATED", "0") == "1"

# BREATHESMART_DB lets the test suite use a throw-away database instead of your real one
DB_PATH = Path(os.getenv("BREATHESMART_DB") or BASE_DIR / "breathesmart.db")
KB_DIR = Path(__file__).resolve().parent / "kb"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
