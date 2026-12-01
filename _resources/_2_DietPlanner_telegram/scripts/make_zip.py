"""Build a clean, shareable zip of the project:  python scripts/make_zip.py [--out dist/name.zip]

Leaves out anything private or disposable: real .env files (they hold your ntfy topic / passwords), the virtualenv,
caches, generated output, exported Claude sessions (the chat text can contain your topic) and the original reference zip.
Fails if a secret-looking value from roster/.env is found inside any packaged file.
"""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", ".git", "dist", "output", "logs", "sessions", "_resources",
             "node_modules"}
SKIP_SUFFIX = (".pyc", ".pyo", ".tmp", ".lock", ".egg-info", ".xlsx")
SKIP_NAMES = {".DS_Store", "Thumbs.db", "state.json", ".diet-roster-state.json"}


def skipped(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(p in SKIP_DIRS or p.endswith(".egg-info") for p in rel.parts[:-1]):
        return True
    name = path.name
    if name in SKIP_NAMES or name.endswith(SKIP_SUFFIX):
        return True
    return name == ".env" or (name.startswith(".env.") and name != ".env.example")


def secrets() -> list[str]:
    """Values from any real .env in the project (topic, passwords, keys): must not appear in the zip."""
    vals = []
    for env in ROOT.rglob(".env"):
        if any(p in SKIP_DIRS for p in env.relative_to(ROOT).parts[:-1]):
            continue
        for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                v = v.strip().strip("'\"")
                if len(v) >= 12 and re.search(r"TOPIC|KEY|PASS|TOKEN|SECRET|CHAT_ID|USER_IDS", k, re.I):
                    vals.append(v)
    return vals


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / f"diet-planner-{date.today():%Y-%m-%d}.zip")
    a = ap.parse_args()
    files = sorted(p for p in ROOT.rglob("*") if p.is_file() and not skipped(p))
    bad = secrets()
    leaks = []
    for p in files:
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binary (png): cannot contain a text secret we would care about
        leaks += [f"{p.relative_to(ROOT)} contains a value from a real .env" for v in bad if v in text]
    if leaks:
        print("REFUSING to build:\n  " + "\n  ".join(sorted(set(leaks))), file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    top = ROOT.name
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(p, f"{top}/{p.relative_to(ROOT).as_posix()}")
    print(f"{a.out}  {a.out.stat().st_size / 1024:.0f} KB, {len(files)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
