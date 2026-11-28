"""Render the profile SVGs and README.md from data/*.json. No network access.

SVGs are self-contained: no scripts, no external fonts or images, CSS
animations only. Every animation starts from a keyframe and ends at the
element's normal state, so a renderer without animation support simply shows
the finished design.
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
GEN = ROOT / "assets" / "generated"
BADGES = ROOT / "assets" / "badges"

PROFILE = json.loads((DATA / "profile.json").read_text(encoding="utf-8"))
STATS = json.loads((DATA / "stats.json").read_text(encoding="utf-8"))
ICONS = json.loads((DATA / "icons.json").read_text(encoding="utf-8"))["icons"]
LANG_COLORS = json.loads((DATA / "linguist-colors.json").read_text(encoding="utf-8"))["colors"]
USER = PROFILE["user"]

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

THEMES = {
    "light": {
        "bg": "#ffffff", "bg2": "#f6f9fc", "border": "#dce4ec", "line": "#e9eff5",
        "text": "#1b2733", "text2": "#3c4b5a", "muted": "#748394",
        "accent": "#3b9ee8", "accent2": "#7cc2f5",
        "empty": "#eef3f8", "levels": ["#cfe7fb", "#9fd0f6", "#5fb0ee", "#2b8bd8"],
        "icon": "#3b9ee8", "sheen": ".55", "wave": ".7",
    },
    "dark": {
        "bg": "#0d1117", "bg2": "#111821", "border": "#232d39", "line": "#1a222c",
        "text": "#e8eef4", "text2": "#c3cdd7", "muted": "#8392a2",
        "accent": "#7cc4fa", "accent2": "#a9d8fc",
        "empty": "#151c25", "levels": ["#15334c", "#1e5a85", "#3d93cf", "#8fcdfb"],
        "icon": "#8ccbfa", "sheen": ".05", "wave": ".55",
    },
}

EASE = "cubic-bezier(.16,1,.3,1)"  # ease-out-expo: quick start, long soft landing
REDUCED = "@media (prefers-reduced-motion: reduce){*{animation:none!important}}"


# --------------------------------------------------------------------------- helpers

def x(s) -> str:
    return escape(str(s), quote=True)


_W = {**{c: 0.28 for c in "il.,:;|!'`"}, **{c: 0.36 for c in "fjrt()[]-/"}, **{c: 0.84 for c in "mw"},
      **{c: 0.9 for c in "MW"}, " ": 0.28, "&": 0.7, "+": 0.6, "#": 0.62, "·": 0.3}


def text_width(s: str, size: float, bold: bool = False) -> float:
    w = 0.0
    for ch in s:
        if ch in _W:
            w += _W[ch]
        elif ch.isdigit():
            w += 0.56
        elif ch.isupper():
            w += 0.66
        else:
            w += 0.53
    return w * size * (1.05 if bold else 1.0)


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def lang_color(name: str, t: dict) -> str:
    """Linguist color, nudged so very dark ones stay visible on dark cards."""
    c = LANG_COLORS.get(name, "#8b949e")
    if t is THEMES["dark"] and luminance(c) < 0.06:
        return "#6e7f91"
    return c


def fmt(n) -> str:
    if n is None:
        return "—"
    n = float(n)
    if n >= 10_000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return f"{int(n):,}"


def svg(w: int, h: int, body: str, css: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-labelledby="t">\n<title id="t">{x(title)}</title>\n'
        f"<style>{css}{REDUCED}</style>\n{body}\n</svg>\n"
    )


# --------------------------------------------------------------------------- header

GLYPHS = {
    "C": "M52 5H17L5 17V55L17 67H52",
    "U": "M5 0V55L17 67H39L51 55V0",
    "F": "M52 5H17L5 17V72M5 36H40",
    "L": "M5 0V67H52",
}


def header(t: dict) -> str:
    W, H = 1200, 190
    advance, scale = 72, 0.82
    glyphs = "".join(f'<path transform="translate({i * advance} 0)" d="{GLYPHS[c]}"/>' for i, c in enumerate(USER))
    word_w = ((len(USER) - 1) * advance + 56) * scale
    gx, gy = 56, (H - 72 * scale) / 2 - 6
    rule = W - 112
    css = f"""
.wm{{fill:none;stroke:{t['text']};stroke-width:8;stroke-linecap:square}}
.in{{animation:in 1.4s {EASE} both .1s}}
.ln{{stroke-dasharray:{rule};animation:draw 2.2s {EASE} both .35s}}
.dot{{animation:fade 1s ease-out both 1.4s}}
.glow{{animation:drift 18s ease-in-out infinite alternate}}
@keyframes in{{from{{opacity:0;transform:translateY(10px)}}}}
@keyframes draw{{from{{stroke-dashoffset:{rule}}}}}
@keyframes fade{{from{{opacity:0}}}}
@keyframes drift{{from{{transform:translateX(-60px)}}to{{transform:translateX(60px)}}}}
"""
    body = f"""
<defs>
  <radialGradient id="glow" cx="80%" cy="20%" r="60%">
    <stop offset="0" stop-color="{t['accent']}" stop-opacity=".16"/>
    <stop offset="1" stop-color="{t['accent']}" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="rule" gradientUnits="userSpaceOnUse" x1="{gx}" x2="{W - 56}" y1="0" y2="0">
    <stop offset="0" stop-color="{t['accent']}"/>
    <stop offset=".5" stop-color="{t['accent2']}" stop-opacity=".6"/>
    <stop offset="1" stop-color="{t['accent2']}" stop-opacity="0"/>
  </linearGradient>
  <clipPath id="frame"><rect width="{W}" height="{H}" rx="14"/></clipPath>
</defs>
<g clip-path="url(#frame)">
  <rect width="{W}" height="{H}" fill="{t['bg']}"/>
  <rect class="glow" x="-80" width="{W + 160}" height="{H}" fill="url(#glow)"/>
  <g class="in"><g transform="translate({gx} {gy:.1f}) scale({scale})"><g class="wm">{glyphs}</g></g></g>
  <rect class="dot" x="{gx + word_w + 16:.0f}" y="{gy + 72 * scale - 14:.0f}" width="8" height="8" fill="{t['accent']}"/>
  <path class="ln" d="M{gx} {H - 36}H{W - 56}" stroke="url(#rule)" stroke-width="1.5" fill="none"/>
</g>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="13.5" fill="none" stroke="{t['border']}"/>"""
    return svg(W, H, body, css, USER)


# --------------------------------------------------------------------------- cards

def card_css(t: dict, direction: str) -> str:
    dx = "-28px" if direction == "left" else "28px"
    delay = ".05s" if direction == "left" else ".2s"
    sheen_delay = "1.1s" if direction == "left" else "1.3s"
    return f"""
.card{{animation:in 1.3s {EASE} both {delay}}}
.h{{font:600 11px {SANS};fill:{t['muted']};letter-spacing:1.8px}}
.v{{font:600 28px {SANS};fill:{t['text']};letter-spacing:-.6px}}
.u{{font:500 14px {SANS};fill:{t['muted']}}}
.k{{font:500 12px {SANS};fill:{t['muted']}}}
.f{{font:500 10.5px {SANS};fill:{t['muted']}}}
.n{{font:600 13px {SANS};fill:{t['text2']}}}
.p{{font:500 12px {MONO};fill:{t['muted']}}}
.rise{{animation:rise 1.1s {EASE} both}}
.grow{{transform-box:fill-box;transform-origin:left center;animation:grow 1.6s {EASE} both}}
.sheen{{animation:sheen 1.8s ease-in-out both {sheen_delay}}}
@keyframes in{{from{{opacity:0;transform:translateX({dx})}}}}
@keyframes rise{{from{{opacity:0;transform:translateY(12px)}}}}
@keyframes grow{{from{{transform:scaleX(0)}}}}
@keyframes sheen{{from{{transform:translateX(-260px)}}to{{transform:translateX(760px)}}}}
"""


def card_base(t: dict, W: int, H: int, title: str) -> str:
    return f"""
<defs>
  <linearGradient id="sh" x1="0" x2="1">
    <stop offset="0" stop-color="#ffffff" stop-opacity="0"/>
    <stop offset=".5" stop-color="#ffffff" stop-opacity="{t['sheen']}"/>
    <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>
  </linearGradient>
  <clipPath id="cc"><rect width="{W}" height="{H}" rx="14"/></clipPath>
</defs>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="{t['bg']}" stroke="{t['border']}"/>
<rect x="28" y="0" width="56" height="2" rx="1" fill="{t['accent']}"/>
<text class="h" x="28" y="42">{x(title.upper())}</text>"""


def card_sheen(H: int) -> str:
    # transform lives on a wrapper so the animated transform does not replace the skew
    return (f'<g clip-path="url(#cc)"><g transform="skewX(-18)"><rect class="sheen" x="-220" y="-20" width="180" '
            f'height="{H + 40}" fill="url(#sh)"/></g></g>')


def totals_date() -> str:
    return STATS.get("sections", {}).get("totals") or STATS.get("updated", "")


def activity_card(t: dict) -> str:
    W, H = 480, 250
    cal = STATS.get("calendar", {})
    tot = STATS.get("totals", {})
    cells = [
        (fmt(cal.get("lifetime_contributions")), "", "Contributions"),
        (fmt(tot.get("commits")), "", "Commits"),
        (fmt(tot.get("pull_requests")), "", "Pull requests"),
        (fmt(tot.get("repos_contributed")), "", "Repositories"),
        (fmt(cal.get("current_streak")), "d", "Current streak"),
        (fmt(cal.get("longest_streak")), "d", "Longest streak"),
    ]
    out = []
    for i, (value, unit, label) in enumerate(cells):
        col, row = i % 3, i // 3
        cx, cy = 28 + col * 148, 98 + row * 70
        unit_svg = f'<tspan class="u" dx="2">{unit}</tspan>' if unit else ""
        out.append(
            f'<g class="rise" style="animation-delay:{.45 + i * .07:.2f}s">'
            f'<text class="v" x="{cx}" y="{cy}">{x(value)}{unit_svg}</text>'
            f'<text class="k" x="{cx}" y="{cy + 22}">{x(label)}</text></g>'
        )
    body = f"""<g class="card">{card_base(t, W, H, 'Activity')}
{''.join(out)}
<text class="f" x="28" y="{H - 24}">Includes private work as totals · as of {x(totals_date())}</text>
{card_sheen(H)}
</g>"""
    return svg(W, H, body, card_css(t, "left"), f"{USER} activity")


def language_card(t: dict) -> str:
    W, H = 480, 250
    langs = STATS.get("languages", {})
    total = sum(langs.values()) or 1
    ranked = sorted(langs.items(), key=lambda kv: -kv[1])
    top = ranked[:6]
    bx, bw, by = 28, W - 56, 62
    seg, acc = [], 0.0
    for name, v in ranked:
        w = bw * v / total
        if w < 0.5:
            continue
        seg.append(f'<rect x="{bx + acc:.2f}" y="{by}" width="{w + 0.6:.2f}" height="8" fill="{lang_color(name, t)}"/>')
        acc += w
    items = []
    for i, (name, v) in enumerate(top):
        col, row = i // 3, i % 3
        ix, iy = 28 + col * 228, 112 + row * 38
        pct = 100 * v / total
        c = lang_color(name, t)
        width = max(3.0, 196 * v / top[0][1])
        items.append(
            f'<g class="rise" style="animation-delay:{.5 + i * .07:.2f}s">'
            f'<rect x="{ix}" y="{iy - 9}" width="8" height="8" rx="2" fill="{c}"/>'
            f'<text class="n" x="{ix + 16}" y="{iy}">{x(name)}</text>'
            f'<text class="p" x="{ix + 196}" y="{iy}" text-anchor="end">{pct:.1f}%</text>'
            f'<rect x="{ix}" y="{iy + 9}" width="196" height="2" rx="1" fill="{t["line"]}"/>'
            f'<rect class="grow" style="animation-delay:{.7 + i * .07:.2f}s" x="{ix}" y="{iy + 9}" '
            f'width="{width:.1f}" height="2" rx="1" fill="{c}" opacity=".85"/></g>'
        )
    body = f"""<g class="card">{card_base(t, W, H, 'Languages')}
<defs><clipPath id="bar"><rect x="{bx}" y="{by}" width="{bw}" height="8" rx="4"/></clipPath></defs>
<g clip-path="url(#bar)"><rect x="{bx}" y="{by}" width="{bw}" height="8" fill="{t['line']}"/>
<g class="grow" style="animation-delay:.4s">{''.join(seg)}</g></g>
{''.join(items)}
<text class="f" x="28" y="{H - 24}">Share of code across owned repositories · as of {x(totals_date())}</text>
{card_sheen(H)}
</g>"""
    return svg(W, H, body, card_css(t, "right"), f"{USER} languages")


# --------------------------------------------------------------------------- contribution graph

def contributions(t: dict) -> str:
    cal = STATS.get("calendar", {})
    weeks = cal.get("weeks", [])[-53:]
    W, H = 1200, 220
    cell, gap = 15, 5
    pitch = cell + gap
    gx = (W - (len(weeks) * pitch - gap)) / 2
    gy = 70
    counts = sorted(c for w in weeks for _, c in w if c > 0)

    def level(c: int) -> int:
        if c <= 0 or not counts:
            return 0
        q = [counts[int(len(counts) * f)] for f in (0.25, 0.5, 0.8)]
        return 1 + sum(c > v for v in q)

    cells, clips, months = [], [], []
    last_month, last_wi = None, -9
    for wi, week in enumerate(weeks):
        x0 = gx + wi * pitch
        if week:
            first = week[0][0]
            if first[:7] != last_month and wi - last_wi >= 3 and (wi == 0 or first[8:10] <= "07"):
                label = dt.date.fromisoformat(first).strftime("%b")
                months.append(f'<text class="m" x="{x0:.1f}" y="{gy - 14}">{label}</text>')
                last_month, last_wi = first[:7], wi
        delay = 0.25 + wi * 0.018
        for date, c in week:
            di = dt.date.fromisoformat(date).isoweekday() % 7
            y0 = gy + di * pitch
            lv = level(c)
            fill = t["levels"][lv - 1] if lv else t["empty"]
            tip = f"<title>{c} contribution{'s' if c != 1 else ''} on {date}</title>" if c else ""
            cells.append(f'<rect class="c" style="animation-delay:{delay:.2f}s" x="{x0:.1f}" y="{y0}" '
                         f'width="{cell}" height="{cell}" rx="3.5" fill="{fill}">{tip}</rect>')
            if lv:
                clips.append(f'<rect x="{x0:.1f}" y="{y0}" width="{cell}" height="{cell}" rx="3.5"/>')
    total = fmt(cal.get("last_year_contributions"))
    css = f"""
.h{{font:600 11px {SANS};fill:{t['muted']};letter-spacing:1.8px}}
.hr{{font:500 12px {SANS};fill:{t['muted']}}}
.m{{font:500 11px {SANS};fill:{t['muted']}}}
.c{{animation:pop .9s {EASE} both;transform-box:fill-box;transform-origin:center}}
.wave{{animation:wave 9s cubic-bezier(.45,0,.55,1) infinite 2.4s}}
@keyframes pop{{from{{opacity:.35;transform:scale(.55)}}}}
@keyframes wave{{0%{{transform:translateX(-200px)}}60%,100%{{transform:translateX({W + 100}px)}}}}
"""
    body = f"""
<defs>
  <clipPath id="active">{''.join(clips)}</clipPath>
  <linearGradient id="band" x1="0" x2="1">
    <stop offset="0" stop-color="#ffffff" stop-opacity="0"/>
    <stop offset=".5" stop-color="#ffffff" stop-opacity="{t['wave']}"/>
    <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>
  </linearGradient>
</defs>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="{t['bg']}" stroke="{t['border']}"/>
<text class="h" x="{gx:.0f}" y="38">CONTRIBUTIONS</text>
<text class="hr" x="{W - gx:.0f}" y="38" text-anchor="end">{total} in the last year</text>
{''.join(months)}
<g>{''.join(cells)}</g>
<g clip-path="url(#active)"><rect class="wave" x="0" y="{gy}" width="140" height="{7 * pitch}" fill="url(#band)"/></g>"""
    return svg(W, H, body, css, f"{USER} contributions in the last year")


# --------------------------------------------------------------------------- badges

MONOGRAMS = {"Paper": "P"}


def badge(t: dict, label: str, slug: str | None) -> str:
    H, size, icon_w = 28, 12.5, 14
    tw = text_width(label, size, bold=True)
    W = round(11 + icon_w + 8 + tw + 12)
    if slug and slug in ICONS:
        icon = (f'<g transform="translate(11 7) scale({icon_w / 24})">'
                f'<path fill="{t["icon"]}" d="{ICONS[slug]["path"]}"/></g>')
    else:
        mono = MONOGRAMS.get(label, label[:1])
        icon = (f'<rect x="11.7" y="7.7" width="12.6" height="12.6" rx="3" fill="none" stroke="{t["icon"]}" '
                f'stroke-width="1.4"/><text x="18" y="17.6" text-anchor="middle" '
                f'style="font:700 8.5px {MONO};fill:{t["icon"]}">{x(mono)}</text>')
    css = f".l{{font:600 {size}px {SANS};fill:{t['text2']}}}"
    body = (f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="7" fill="{t["bg2"]}" stroke="{t["border"]}"/>'
            f'{icon}<text class="l" x="{11 + icon_w + 8}" y="18.4" textLength="{tw:.1f}" '
            f'lengthAdjust="spacing">{x(label)}</text>')
    return svg(W, H, body, css, label)


# --------------------------------------------------------------------------- README

def picture(name: str, alt: str, attrs: str = "", folder: str = "assets/generated") -> str:
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{folder}/{name}-dark.svg">'
            f'<source media="(prefers-color-scheme: light)" srcset="{folder}/{name}-light.svg">'
            f'<img src="{folder}/{name}-light.svg" alt="{x(alt)}" {attrs}></picture>')


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def readme() -> str:
    groups = []
    for group in PROFILE["stack"]:
        pics = "\n".join(picture(slugify(label), label, 'height="28"', "assets/badges") for label, _ in group["items"])
        groups.append(f'<p align="center">\n<sub>{x(group["title"])}</sub><br>\n{pics}\n</p>')
    return f"""<!-- Generated by scripts/render.py from data/*.json. Edit those files, not this one. -->
<p align="center">
{picture('header', USER, 'width="100%"')}
</p>

<p align="center">
{picture('activity', 'Activity: contributions, commits, pull requests, repositories and streaks', 'width="410"')}
{picture('languages', 'Languages by share of code', 'width="410"')}
</p>

<p align="center">
{picture('contributions', 'Contributions in the last year', 'width="100%"')}
</p>

<br>

{chr(10).join(groups)}

<br>

<p align="center">
<img src="https://komarev.com/ghpvc/?username={USER}&label=views&color=7cc4fa&style=flat-square" alt="Profile views (page loads)" height="18">
</p>
"""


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
        put(GEN / f"header-{theme}.svg", header(t))
        put(GEN / f"activity-{theme}.svg", activity_card(t))
        put(GEN / f"languages-{theme}.svg", language_card(t))
        put(GEN / f"contributions-{theme}.svg", contributions(t))
        for group in PROFILE["stack"]:
            for label, slug in group["items"]:
                put(BADGES / f"{slugify(label)}-{theme}.svg", badge(t, label, slug))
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
