"""Render the profile SVGs and README.md from data/*.json. No network access.

Style: plain GitHub look. Transparent card backgrounds so GitHub's own theme
shows through, GitHub's font stack, colorful technology badges in each
brand's own color. Animations play once and start from a visible frame; with
animations disabled every element shows its final state.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
# Statistics images live on the `output` branch, written by scripts/refresh.py,
# so automated updates never add commits to main.
GEN = Path(os.environ.get("PROFILE_OUTPUT_DIR", ROOT / ".output"))
OUTPUT_URL = "https://raw.githubusercontent.com/CUFFCL/CUFFCL/output"
BADGES = ROOT / "assets" / "badges"

PROFILE = json.loads((DATA / "profile.json").read_text(encoding="utf-8"))
STATS = json.loads((GEN / "stats.json").read_text(encoding="utf-8"))
ICONS = json.loads((DATA / "icons.json").read_text(encoding="utf-8"))["icons"]
LANG_COLORS = json.loads((DATA / "linguist-colors.json").read_text(encoding="utf-8"))["colors"]
USER = PROFILE["user"]

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
BADGE_FONT = "Verdana, 'DejaVu Sans', Geneva, sans-serif"

# Colors follow GitHub's own light and dark themes; sky blue is the only accent.
THEMES = {
    "light": {
        "border": "#d1d9e0", "text": "#1f2328", "muted": "#59636e", "track": "#eaeef2",
        "accent": "#0969da", "icon": "#59636e",
        "empty": "#eff2f5", "levels": ["#c6e6fb", "#8ccdf5", "#4aa8e6", "#1f7fc4"],
    },
    "dark": {
        "border": "#3d444d", "text": "#f0f6fc", "muted": "#9198a1", "track": "#262c36",
        "accent": "#79c0ff", "icon": "#9198a1",
        "empty": "#1c2129", "levels": ["#163650", "#1f5f8f", "#3c94d4", "#8fd0ff"],
    },
}

EASE = "cubic-bezier(.22,1,.36,1)"
REDUCED = "@media (prefers-reduced-motion: reduce){*{animation:none!important}}"


# --------------------------------------------------------------------------- helpers

def x(s) -> str:
    return escape(str(s), quote=True)


_W = {**{c: 0.28 for c in "il.,:;|!'`"}, **{c: 0.36 for c in "fjrt()[]-/"}, **{c: 0.84 for c in "mw"},
      **{c: 0.9 for c in "MW"}, " ": 0.3, "&": 0.7, "+": 0.6, "#": 0.62, "·": 0.3, "≈": 0.6}


def text_width(s: str, size: float, bold: bool = False) -> float:
    w = 0.0
    for ch in s:
        if ch in _W:
            w += _W[ch]
        elif ch.isdigit():
            w += 0.56
        elif ch.isupper():
            w += 0.68
        else:
            w += 0.53
    return w * size * (1.07 if bold else 1.0)


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def lang_color(name: str, t: dict) -> str:
    c = LANG_COLORS.get(name, "#8b949e")
    if t is THEMES["dark"] and luminance(c) < 0.03:
        return "#8b949e"  # e.g. PowerShell's navy would vanish on a dark page
    return c


def fmt(n) -> str:
    if n is None:
        return "—"
    return f"{int(n):,}"


def svg(w: int, h: int, body: str, css: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-labelledby="t">\n<title id="t">{x(title)}</title>\n'
        f"<style>{css}{REDUCED}</style>\n{body}\n</svg>\n"
    )


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# --------------------------------------------------------------------------- badges

MONOGRAMS = {"SQL": "SQL", "PowerShell": ">_", "Paper API": "P", "pgvector": "pg", "Valkey": "V", "Playwright": "PW"}


def badge(label: str, slug: str | None, color: str | None) -> str:
    """Flat, square badge in the brand's own color (same file for light and dark pages)."""
    H, size, spacing = 28, 10.5, 1.1
    text = label.upper()
    tw = text_width(text, size, bold=True) + spacing * (len(text) - 1)
    bg = "#" + (ICONS[slug]["hex"] if slug in ICONS else (color or "555555"))
    fg = "#ffffff" if contrast("#ffffff", bg) >= contrast("#1f2328", bg) else "#1f2328"
    icon_w = 14
    W = round(10 + icon_w + 7 + tw + 11)
    if slug in ICONS:
        icon = f'<g transform="translate(10 7) scale({icon_w / 24})"><path fill="{fg}" d="{ICONS[slug]["path"]}"/></g>'
    else:
        mono = MONOGRAMS.get(label, label[:1])
        fs = 6.5 if len(mono) > 2 else 8
        icon = (f'<rect x="10.6" y="7.6" width="12.8" height="12.8" rx="2.5" fill="none" stroke="{fg}" '
                f'stroke-width="1.3"/><text x="17" y="16.9" text-anchor="middle" '
                f'style="font:700 {fs}px {BADGE_FONT};fill:{fg}">{x(mono)}</text>')
    body = (f'<rect width="{W}" height="{H}" rx="4" fill="{bg}"/>{icon}'
            f'<text x="{10 + icon_w + 7}" y="18.2" textLength="{tw:.1f}" lengthAdjust="spacing" '
            f'style="font:700 {size}px {BADGE_FONT};fill:{fg};letter-spacing:{spacing}px">{x(text)}</text>')
    return svg(W, H, body, "", label)


# --------------------------------------------------------------------------- stat cards

# 16x16 line icons, drawn as simple strokes.
ICON_PATHS = {
    "star": "M8 1.8l1.9 3.9 4.3.6-3.1 3 .7 4.3L8 11.6l-3.8 2 .7-4.3-3.1-3 4.3-.6z",
    "fork": "M4.5 2.5a1.6 1.6 0 1 0 0 3.2 1.6 1.6 0 1 0 0-3.2zM11.5 2.5a1.6 1.6 0 1 0 0 3.2 1.6 1.6 0 1 0 0-3.2z"
            "M8 10.3a1.6 1.6 0 1 0 0 3.2 1.6 1.6 0 1 0 0-3.2zM4.5 5.7v1.1c0 1 .8 1.7 1.7 1.7h3.6c1 0 1.7-.8 1.7-1.7V5.7M8 8.5v1.8",
    "activity": "M1.5 8h3l1.8-4.5 3.4 9 1.8-4.5h3",
    "commit": "M8 5.4a2.6 2.6 0 1 0 0 5.2 2.6 2.6 0 1 0 0-5.2zM1 8h4.4M10.6 8H15",
    "pr": "M4 2.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 1 0 0-3zM4 10.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 1 0 0-3zM12 10.5a1.5 1.5 0 1 0 0 3 "
          "1.5 1.5 0 1 0 0-3zM4 5.5v5M12 10.5V6.2c0-1-.8-1.7-1.7-1.7H8M9.5 3 8 4.5 9.5 6",
    "repo": "M3 2.5h8.5a1 1 0 0 1 1 1v9.5H4.2A1.7 1.7 0 0 1 2.5 11.3V3a.5.5 0 0 1 .5-.5zM2.5 11.3c0-.9.8-1.6 1.7-1.6h8.3",
    "code": "M5.5 4.5 2 8l3.5 3.5M10.5 4.5 14 8l-3.5 3.5",
    "flame": "M8 14.5c2.6 0 4.5-1.8 4.5-4.3 0-2.9-2.3-4.2-2.8-7.2-1.9 1.2-2.6 3-2.4 4.6-1-.6-1.5-1.6-1.6-2.6C4.4 6.4 3.5 8 3.5 "
             "10.2c0 2.5 1.9 4.3 4.5 4.3z",
    "trophy": "M5 2.5h6v3.2a3 3 0 0 1-6 0zM5 3.5H2.8v1a2.3 2.3 0 0 0 2.3 2.3M11 3.5h2.2v1A2.3 2.3 0 0 1 10.9 6.8"
              "M8 8.7v2.8M5.5 13.5h5",
}


def card_css(t: dict, direction: str) -> str:
    dx = "-40px" if direction == "left" else "40px"
    delay = "0s" if direction == "left" else ".15s"
    return f"""
.card{{animation:slide .9s {EASE} both {delay}}}
.title{{font:600 15px {SANS};fill:{t['accent']}}}
.lbl{{font:400 13px {SANS};fill:{t['text']}}}
.val{{font:600 13px {SANS};fill:{t['text']}}}
.note{{font:400 10.5px {SANS};fill:{t['muted']}}}
.pct{{font:400 12px {SANS};fill:{t['muted']}}}
.row{{animation:row .6s ease-out both}}
.grow{{transform-box:fill-box;transform-origin:left center;animation:grow 1.2s {EASE} both}}
@keyframes slide{{from{{opacity:.15;transform:translateX({dx})}}}}
@keyframes row{{from{{opacity:.25}}}}
@keyframes grow{{from{{transform:scaleX(.02)}}}}
"""


def frame(t: dict, W: int, H: int) -> str:
    return f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="6" fill="none" stroke="{t["border"]}"/>'


def as_of() -> str:
    return STATS.get("sections", {}).get("totals") or STATS.get("updated", "")


def stats_card(t: dict) -> str:
    W, H = 400, 300
    cal = STATS.get("calendar", {})
    tot = STATS.get("totals", {})
    lines = tot.get("lines_changed")
    rows = [
        ("star", "Stars", fmt(tot.get("stars"))),
        ("fork", "Forks", fmt(tot.get("forks"))),
        ("activity", "All-time contributions", fmt(cal.get("lifetime_contributions"))),
        ("commit", "Commits", fmt(tot.get("commits"))),
        ("pr", "Pull requests", fmt(tot.get("pull_requests"))),
        ("repo", "Repositories contributed to", fmt(tot.get("repos_contributed"))),
        ("code", "Lines of code changed", ("≈ " + fmt(lines)) if lines is not None else "—"),
        ("flame", "Current streak", f"{fmt(cal.get('current_streak'))} days"),
        ("trophy", "Longest streak", f"{fmt(cal.get('longest_streak'))} days"),
    ]
    out = []
    for i, (icon, label, value) in enumerate(rows):
        y = 64 + i * 24
        out.append(
            f'<g class="row" style="animation-delay:{.3 + i * .06:.2f}s">'
            f'<path transform="translate(20 {y - 12})" d="{ICON_PATHS[icon]}" fill="none" stroke="{t["icon"]}" '
            f'stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<text class="lbl" x="44" y="{y}">{x(label)}</text>'
            f'<text class="val" x="{W - 20}" y="{y}" text-anchor="end">{x(value)}</text></g>'
        )
    body = f"""<g class="card">{frame(t, W, H)}
<text class="title" x="20" y="34">GitHub statistics</text>
{''.join(out)}
<text class="note" x="20" y="{H - 16}">Includes private work as totals · ≈ estimate · as of {x(as_of())}</text>
</g>"""
    return svg(W, H, body, card_css(t, "left"), f"{USER} GitHub statistics")


def languages_card(t: dict) -> str:
    W, H = 400, 300
    langs = STATS.get("languages", {})
    total = sum(langs.values()) or 1
    ranked = sorted(langs.items(), key=lambda kv: -kv[1])
    top = ranked[:10]
    bx, bw, by = 20, W - 40, 52
    seg, acc = [], 0.0
    for name, v in ranked:
        w = bw * v / total
        if w < 0.4:
            continue
        seg.append(f'<rect x="{bx + acc:.2f}" y="{by}" width="{w + 0.5:.2f}" height="8" fill="{lang_color(name, t)}"/>')
        acc += w
    items = []
    for i, (name, v) in enumerate(top):
        col, row = i // 5, i % 5
        ix, iy = 20 + col * 186, 94 + row * 36
        pct = 100 * v / total
        c = lang_color(name, t)
        width = max(2.0, 170 * v / top[0][1])
        label = f"{pct:.2f}%" if pct < 1 else f"{pct:.1f}%"
        items.append(
            f'<g class="row" style="animation-delay:{.35 + i * .05:.2f}s">'
            f'<circle cx="{ix + 4}" cy="{iy - 4}" r="4" fill="{c}"/>'
            f'<text class="lbl" x="{ix + 14}" y="{iy}">{x(name)}</text>'
            f'<text class="pct" x="{ix + 170}" y="{iy}" text-anchor="end">{label}</text>'
            f'<rect x="{ix}" y="{iy + 8}" width="170" height="4" rx="2" fill="{t["track"]}"/>'
            f'<rect class="grow" style="animation-delay:{.5 + i * .06:.2f}s" x="{ix}" y="{iy + 8}" '
            f'width="{width:.1f}" height="4" rx="2" fill="{c}"/></g>'
        )
    repos = STATS.get("totals", {}).get("repos_owned", "")
    body = f"""<g class="card">{frame(t, W, H)}
<text class="title" x="20" y="34">Languages used (by code size)</text>
<defs><clipPath id="bar"><rect x="{bx}" y="{by}" width="{bw}" height="8" rx="4"/></clipPath></defs>
<g clip-path="url(#bar)"><rect x="{bx}" y="{by}" width="{bw}" height="8" fill="{t['track']}"/>
<g class="grow" style="animation-delay:.25s">{''.join(seg)}</g></g>
{''.join(items)}
<text class="note" x="20" y="{H - 16}">GitHub Linguist, {repos} owned repositories · as of {x(as_of())}</text>
</g>"""
    return svg(W, H, body, card_css(t, "right"), f"{USER} languages by code size")


# --------------------------------------------------------------------------- contribution graph

def contributions(t: dict) -> str:
    cal = STATS.get("calendar", {})
    weeks = cal.get("weeks", [])[-53:]
    cell, gap = 11, 3
    pitch = cell + gap
    gx, gy = 36, 34
    W = int(gx + len(weeks) * pitch + 8)
    H = gy + 7 * pitch + 34
    counts = sorted(c for w in weeks for _, c in w if c > 0)

    def level(c: int) -> int:
        if c <= 0 or not counts:
            return 0
        q = [counts[int(len(counts) * f)] for f in (0.25, 0.5, 0.8)]
        return 1 + sum(c > v for v in q)

    cells, months = [], []
    last_month, last_wi = None, -9
    for wi, week in enumerate(weeks):
        x0 = gx + wi * pitch
        if week:
            first = week[0][0]
            if first[:7] != last_month and wi - last_wi >= 3 and (wi == 0 or first[8:10] <= "07"):
                label = dt.date.fromisoformat(first).strftime("%b")
                months.append(f'<text class="m" x="{x0}" y="{gy - 9}">{label}</text>')
                last_month, last_wi = first[:7], wi
        delay = 0.2 + wi * 0.025
        for date, c in week:
            di = dt.date.fromisoformat(date).isoweekday() % 7
            lv = level(c)
            fill = t["levels"][lv - 1] if lv else t["empty"]
            tip = f"<title>{c} contribution{'s' if c != 1 else ''} on {date}</title>" if c else ""
            cells.append(f'<rect class="c" style="animation-delay:{delay:.2f}s" x="{x0}" y="{gy + di * pitch}" '
                         f'width="{cell}" height="{cell}" rx="2" fill="{fill}">{tip}</rect>')
    days = "".join(f'<text class="m" x="{gx - 8}" y="{gy + d * pitch + 9}" text-anchor="end">{n}</text>'
                   for d, n in ((1, "Mon"), (3, "Wed"), (5, "Fri")))
    lx = W - 8 - 5 * pitch - 30
    ly = gy + 7 * pitch + 12
    legend = (f'<text class="m" x="{lx - 6}" y="{ly + 9}" text-anchor="end">Less</text>'
              + "".join(f'<rect x="{lx + i * pitch}" y="{ly}" width="{cell}" height="{cell}" rx="2" fill="{c}"/>'
                        for i, c in enumerate([t["empty"], *t["levels"]]))
              + f'<text class="m" x="{lx + 5 * pitch + 4}" y="{ly + 9}">More</text>')
    total = fmt(cal.get("last_year_contributions"))
    css = f"""
.m{{font:400 10px {SANS};fill:{t['muted']}}}
.s{{font:400 11px {SANS};fill:{t['muted']}}}
.c{{animation:pop .7s {EASE} both;transform-box:fill-box;transform-origin:center}}
@keyframes pop{{from{{opacity:.3;transform:scale(.5)}}}}
"""
    body = f"""{''.join(months)}{days}
<g>{''.join(cells)}</g>
<text class="s" x="{gx}" y="{ly + 9}">{total} contributions in the last year</text>
{legend}"""
    return svg(W, H, body, css, f"{USER}: {total} contributions in the last year")


# --------------------------------------------------------------------------- README

def picture(name: str, alt: str, attrs: str = "") -> str:
    folder = OUTPUT_URL
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{folder}/{name}-dark.svg">'
            f'<source media="(prefers-color-scheme: light)" srcset="{folder}/{name}-light.svg">'
            f'<img src="{folder}/{name}-light.svg" alt="{x(alt)}" {attrs}></picture>')


def readme() -> str:
    parts = [
        "<!-- Generated by scripts/render.py from data/*.json. Edit those files, not this one. -->",
        '<p align="center">',
        f'<img src="https://komarev.com/ghpvc/?username={USER}&label=Profile%20views&color=0ea5e9&style=for-the-badge" '
        'alt="Profile views (page loads)" height="28">',
        "</p>",
        "",
    ]
    for group in PROFILE["stack"]:
        badges = "\n".join(
            f'<img src="assets/badges/{slugify(item[0])}.svg" alt="{x(item[0])}" height="28">' for item in group["items"]
        )
        parts += [f'<h2 align="center">{x(group["title"])}</h2>', "", f'<p align="center">\n{badges}\n</p>', ""]
    parts += [
        '<h2 align="center">Statistics</h2>',
        "",
        '<p align="center">',
        picture("stats", "GitHub statistics: stars, forks, contributions, commits, pull requests, repositories, "
                "lines changed and streaks", 'width="400"'),
        picture("languages", "Languages used, by code size", 'width="400"'),
        "</p>",
        "",
        '<p align="center">',
        picture("contributions", "Contributions in the last year", 'width="100%"'),
        "</p>",
        "",
    ]
    return "\n".join(parts)


# --------------------------------------------------------------------------- output + checks

WRITTEN: dict[Path, str] = {}


def put(path: Path, content: str) -> None:
    WRITTEN[path] = content


def check(path: Path, content: str, guard: list[str]) -> list[str]:
    problems = []
    low = content.lower()
    if path.suffix == ".svg":
        try:
            ET.fromstring(content)
        except ET.ParseError as err:
            problems.append(f"{path.name}: invalid XML ({err})")
        if "<script" in low or "javascript:" in low or re.search(r"\son\w+=", low):
            problems.append(f"{path.name}: script content")
        if re.search(r'(href|src)="(?!#)', content) or "@import" in low or "url(http" in low:
            problems.append(f"{path.name}: external reference")
    if re.search(r"[\w.+-]+@(?!media)[\w-]+\.[a-z]{2,}", content):
        problems.append(f"{path.name}: email-like text")
    for name in guard:
        n = name.strip("-_").lower()
        if len(n) >= 4 and re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", low):
            problems.append(f"{path.name}: private repository name")
    return problems


def main() -> int:
    for theme, t in THEMES.items():
        put(GEN / f"stats-{theme}.svg", stats_card(t))
        put(GEN / f"languages-{theme}.svg", languages_card(t))
        put(GEN / f"contributions-{theme}.svg", contributions(t))
    for group in PROFILE["stack"]:
        for item in group["items"]:
            label, slug, color = item[0], item[1], (item[2] if len(item) > 2 else None)
            put(BADGES / f"{slugify(label)}.svg", badge(label, slug, color))
    put(ROOT / "README.md", readme())

    guard_env = os.environ.get("PROFILE_GUARD_FILE")
    guard = Path(guard_env).read_text(encoding="utf-8").split() if guard_env and Path(guard_env).exists() else []
    problems = [p for path, c in WRITTEN.items() for p in check(path, c, guard)]
    if problems:
        print("[render] refusing to write:\n  " + "\n  ".join(problems))
        return 2

    keep = set(WRITTEN)
    for folder in (GEN, BADGES):
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.svg"):
            if old not in keep:
                old.unlink()
    changed = 0
    for path, content in WRITTEN.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8", newline="\n")
            changed += 1
    print(f"[render] {len(WRITTEN)} files checked, {changed} changed, guard={len(guard)} names")
    return 0


if __name__ == "__main__":
    sys.exit(main())
