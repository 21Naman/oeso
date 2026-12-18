import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env_file():
    """Read KEY=value lines from backend/.env or the repo-root .env (real environment variables win)."""
    for p in (ROOT / ".env", ROOT.parent / ".env"):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


_load_env_file()

GNANI_API_KEY = os.getenv("GNANI_API_KEY", "")
GNANI_BASE = os.getenv("GNANI_BASE_URL", "https://api.vachana.ai").rstrip("/")
GNANI_VOICE = os.getenv("GNANI_VOICE", "Shivani")

# The agent brain speaks the OpenAI Chat Completions dialect. It defaults to Gnani Evon
# (same key as speech) but any OpenAI-compatible endpoint (Gemini, Groq...) can be swapped in.
LLM_BASE = os.getenv("LLM_BASE_URL", f"{GNANI_BASE}/v1").rstrip("/")
LLM_KEY = os.getenv("LLM_API_KEY", GNANI_API_KEY)
LLM_MODEL = os.getenv("LLM_MODEL", "evon-v3.5")

STATIC_DIR = Path(os.getenv("STATIC_DIR", ROOT.parent / "frontend" / "dist"))
OIL_WALKTHROUGH = os.getenv("GAON_MANDI_OIL_WALKTHROUGH") == "1"
CORPUS_DIR = ROOT / "corpus"
DOCS_DIR = Path(os.getenv("DOCS_DIR", ROOT.parent / "docs"))

LANG_CODES = {"kn": "kn-IN", "hi": "hi-IN", "en": "en-IN"}
