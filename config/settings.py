"""Settings. Secrets come only from environment variables (Vercel project settings or a local .env)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REVIEWS_CSV = ROOT / "data" / "reviews_raw.csv"

PRODUCT = "Groww"
APP_STORE_URL = "https://play.google.com/store/apps/details?id=com.nextbillion.groww"

MAX_THEMES = 5
TOP_THEMES = 3
PULSE_MAX_WORDS = 250
EXPLAINER_MAX_BULLETS = 6

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "12"))

APPROVAL_TTL_SECONDS = 10 * 60


def env(name: str, default: str = "") -> str:
    """Read an environment variable at call time (never cached, never logged)."""
    return os.getenv(name, default).strip()


def google_configured() -> bool:
    return all(env(k) for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN", "GOOGLE_DOC_ID"))
