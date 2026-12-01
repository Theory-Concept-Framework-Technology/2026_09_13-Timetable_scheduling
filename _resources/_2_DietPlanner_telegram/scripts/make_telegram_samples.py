"""Regenerate telegram/samples/: every card type drawn by the real code (plan Day 2) + one contact sheet.
   python scripts/make_telegram_samples.py
The trend and Today images use SAMPLE data and say so on the image."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "roster"))

from PIL import Image, ImageDraw  # noqa: E402

from roster import cards  # noqa: E402
from roster.model import load  # noqa: E402

OUT = ROOT / "telegram" / "samples"


def main() -> None:
    r = load()
    for old in OUT.glob("*.png"):
        old.unlink()
    paths = cards.render_all(r, date(2026, 12, 2), OUT)
    show = [p for p in paths if "grocery" not in p.name or p.name.endswith("p1.png")]
    thumbs = []
    for p in show:
        im = Image.open(p).convert("RGB")
        im = im.resize((340, int(im.height * 340 / im.width)), Image.LANCZOS)
        thumbs.append((p.stem, im))
    cols, gap, label_h = 4, 24, 34
    colw = 340 + gap
    rows = [thumbs[i:i + cols] for i in range(0, len(thumbs), cols)]
    heights = [max(t[1].height for t in row) + label_h + gap for row in rows]
    sheet = Image.new("RGB", (cols * colw + gap, sum(heights) + gap), (238, 240, 243))
    d = ImageDraw.Draw(sheet)
    y = gap
    for row, h in zip(rows, heights):
        for i, (name, im) in enumerate(row):
            x = gap + i * colw
            d.text((x, y), name.replace("_", " "), fill=(60, 60, 60), font=cards.font(11, True).font_variant(size=22))
            sheet.paste(im, (x, y + label_h))
        y += h
    sheet.save(OUT / "00_contact_sheet.png", optimize=True)
    print(f"{len(paths)} cards + contact sheet -> {OUT}")


if __name__ == "__main__":
    main()
