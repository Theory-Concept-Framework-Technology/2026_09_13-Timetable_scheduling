"""Copy Claude Code session transcripts for this project into .claude/sessions/<date>_<id>/.

Each session folder gets:
  transcript.jsonl   raw transcript (everything, including tool calls/results)
  conversation.md    readable user/assistant text only

Run again any time (it overwrites):  python .claude/scripts/export_sessions.py
"""
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
SLUG = "".join(c if c.isalnum() else "-" for c in str(PROJECT).replace("\\", "/").rstrip("/"))
SRC = Path(os.environ.get("CLAUDE_SESSIONS_DIR", Path.home() / ".claude" / "projects" / SLUG))
DEST = PROJECT / ".claude" / "sessions"


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block["text"])
    return "\n".join(parts)


def export(path: Path):
    lines = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    stamps = [l.get("timestamp") for l in lines if l.get("timestamp")]
    start = datetime.fromisoformat(stamps[0].replace("Z", "+00:00")) if stamps else datetime.now()
    folder = DEST / f"{start:%Y-%m-%d}_{path.stem[:8]}"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, folder / "transcript.jsonl")

    md = [f"# Session {path.stem}", f"Started: {start:%Y-%m-%d %H:%M} UTC", ""]
    for l in lines:
        msg = l.get("message") or {}
        role = msg.get("role") or l.get("type")
        if role not in ("user", "assistant"):
            continue
        txt = text_of(msg.get("content")).strip()
        # skip harness noise (system reminders, tool plumbing)
        if not txt or txt.startswith("<system-reminder>") or txt.startswith("<local-command"):
            continue
        md += [f"## {'User' if role == 'user' else 'Claude'}  ·  {l.get('timestamp', '')[:16]}", "", txt, ""]
    (folder / "conversation.md").write_text("\n".join(md), encoding="utf-8")
    return folder


if __name__ == "__main__":
    if not SRC.exists():
        raise SystemExit(f"No transcripts found at {SRC}")
    for f in sorted(SRC.glob("*.jsonl")):
        print("exported", export(f).relative_to(PROJECT))
