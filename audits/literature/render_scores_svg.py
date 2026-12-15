"""Render the five-paper score ledger as a standalone SVG.

Stdlib only. Reads `scores.csv` next to this file and writes `scores.svg`.
Run: python audits/literature/render_scores_svg.py
"""

from __future__ import annotations

import csv
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
SCORES = HERE / "scores.csv"
OUT = HERE / "scores.svg"

FILL = {0: "#f4c7c3", 1: "#fce8b2", 2: "#b7e1cd"}
BAND_FILL = {
    "rebuildable-clean": "#b7e1cd",
    "rebuildable-partial": "#d9ead3",
    "partially-auditable": "#fce8b2",
    "unauditable": "#f4c7c3",
}
BAND_LABEL = {
    "rebuildable-clean": "rebuildable, clean",
    "rebuildable-partial": "rebuildable, partial",
    "partially-auditable": "partially auditable",
    "unauditable": "unauditable",
}
NAMES = {
    "P1": "P1 Chrono LLMs",
    "P2": "P2 MarketSenseAI",
    "P3": "P3 FinAgent",
    "P4": "P4 FinCon",
    "P5": "P5 FinBen",
}


def render() -> str:
    with SCORES.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    width, height = 900, 430
    label_w, cell_w, total_w, band_w = 170, 62, 70, 180
    x0, y0, rh = 24, 88, 40
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="Chronofence five-paper score heatmap">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="24" y="34" font-family="Segoe UI, Arial, sans-serif" '
        'font-size="20" font-weight="600" fill="#111">Five-paper literature audit — D1–D7</text>',
        '<text x="24" y="56" font-family="Segoe UI, Arial, sans-serif" '
        'font-size="12" fill="#444">D1 boundary · D2 outcome · D3 cost · D4 inference · '
        'D5 pretraining · D6 reproducibility · D7 power. Score 0–2 each; total 0–14.</text>',
    ]

    headers = ["Paper", "D1", "D2", "D3", "D4", "D5", "D6", "D7", "Total", "Band"]
    x = x0
    widths = [label_w] + [cell_w] * 7 + [total_w, band_w]
    for header, w in zip(headers, widths):
        parts.append(
            f'<text x="{x + 6}" y="{y0 - 10}" font-family="Segoe UI, Arial, sans-serif" '
            f'font-size="12" font-weight="600" fill="#333">{escape(header)}</text>'
        )
        x += w

    for r, row in enumerate(rows):
        y = y0 + r * rh
        parts.append(
            f'<text x="{x0 + 6}" y="{y + 25}" font-family="Segoe UI, Arial, sans-serif" '
            f'font-size="13" fill="#111">{escape(NAMES.get(row["paper_id"], row["paper_id"]))}</text>'
        )
        x = x0 + label_w
        for i in range(1, 8):
            value = int(row[f"d{i}"])
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell_w - 4}" height="{rh - 4}" rx="4" '
                f'fill="{FILL[value]}"/>'
            )
            parts.append(
                f'<text x="{x + (cell_w - 4) / 2}" y="{y + 25}" text-anchor="middle" '
                f'font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="#111">{value}</text>'
            )
            x += cell_w
        total = int(row["total"])
        band = row["band"]
        parts.append(
            f'<rect x="{x}" y="{y}" width="{total_w - 4}" height="{rh - 4}" rx="4" fill="#eeeeee"/>'
        )
        parts.append(
            f'<text x="{x + (total_w - 4) / 2}" y="{y + 25}" text-anchor="middle" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="600" '
            f'fill="#111">{total}</text>'
        )
        x += total_w
        parts.append(
            f'<rect x="{x}" y="{y}" width="{band_w - 4}" height="{rh - 4}" rx="4" '
            f'fill="{BAND_FILL[band]}"/>'
        )
        parts.append(
            f'<text x="{x + 8}" y="{y + 25}" font-family="Segoe UI, Arial, sans-serif" '
            f'font-size="12" fill="#111">{escape(BAND_LABEL[band])}</text>'
        )

    ly = y0 + len(rows) * rh + 26
    parts.append(
        f'<text x="{x0}" y="{ly}" font-family="Segoe UI, Arial, sans-serif" '
        f'font-size="12" fill="#333">Headline: 1/5 rebuildable-partial · 3/5 partially '
        f'auditable · 1/5 unauditable · 0/5 clean.</text>'
    )
    parts.append(
        f'<text x="{x0}" y="{ly + 20}" font-family="Segoe UI, Arial, sans-serif" '
        f'font-size="11" fill="#555">Scores: audits/literature/scores.csv. Read: arXiv HTML, '
        f'2026-12-14. No leakage finding.</text>'
    )
    parts.append(
        f'<text x="{x0}" y="{ly + 40}" font-family="Segoe UI, Arial, sans-serif" '
        f'font-size="11" fill="#555">Rebuildability is a reported-status rate, not a '
        f'population estimate; the sample is purposive.</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT}")
