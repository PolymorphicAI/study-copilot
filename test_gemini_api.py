"""
Simple Gemini configuration diagnostic for Study Copilot.
Run from the repository root after adding GOOGLE_API_KEY to backend/.env.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

try:
    import ai
    import bootstrap
except ImportError as exc:
    print(f"{exc}. Run: pip install -r backend/requirements.txt")
    sys.exit(1)


def main() -> int:
    bootstrap.init()
    client, _ = ai.connect(os.environ.get("GOOGLE_API_KEY"))
    if client is None:
        print("Gemini check failed.")
        return 1
    print("Gemini configuration looks okay.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
