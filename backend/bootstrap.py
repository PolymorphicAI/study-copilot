"""Process setup shared by every backend variant. Call init() before reading any API key."""

import sys
from pathlib import Path

from dotenv import load_dotenv


def init() -> None:
    # Real environment variables take precedence over backend/.env.
    load_dotenv(Path(__file__).resolve().parent / ".env")

    # Startup messages contain emoji, which crash on Windows when output is
    # redirected and Python falls back to a legacy code page.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
