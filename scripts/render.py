"""Render every SVG asset and README.md from data/*.json. No network access.

All SVGs are self-contained: no scripts, no external fonts or images, CSS
animations only. Every animation starts from a keyframe and ends at the
element's normal state, so a renderer without animation support shows the
finished, static design.
"""

from __future__ import annotations

import colorsys
import datetime as dt
import json
import math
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
BRAND = ROOT / "assets" / "brand"

PROFILE = json.loads((DATA / "profile.json").read_text(encoding="utf-8"))
STATS = json.loads((DATA / "stats.json").read_text(encoding="utf-8"))
ICONS = json.loads((DATA / "icons.json").read_text(encoding="utf-8"))["icons"]
LANG_COLORS = json.loads((DATA / "linguist-colors.json").read_text(encoding="utf-8"))["colors"]
USER = PROFILE["user"]
RAW = f"https://github.com/{USER}/{USER}"

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

THEMES = {
    "dark": {
        "bg0": "#07090d", "bg1": "#0d1117", "card": "#0d1117", "card2": "#111720",
        "border": "#212934", "grid": "#ffffff", "grid_op": "0.035",
        "text": "#e6edf3", "text2": "#b3bfcc", "muted": "#7b8898",
        "ice": "#7dd3fc", "ice2": "#38bdf8", "ice3": "#e0f6ff", "purple": "#a78bfa",
        "socket": "#0f151d", "socket_stroke": "#1c2631", "trace": "#17212c",
        "levels": ["#0f3550", "#1b6391", "#3aa6dc", "#a5e8ff"],
        "badge_fill": "#0f141b", "badge_stroke": "#232c38", "badge_text": "#d5dee8",
        "disc": "#020305",
    },
    "light": {
        "bg0": "#ffffff", "bg1": "#f6f8fa", "card": "#ffffff", "card2": "#f6f8fa",
        "border": "#d0d7de", "grid": "#0f172a", "grid_op": "0.045",
        "text": "#1f2328", "text2": "#3b4550", "muted": "#626c77",
        "ice": "#0284c7", "ice2": "#0369a1", "ice3": "#0b1220", "purple": "#7c3aed",
        "socket": "#f1f4f7", "socket_stroke": "#d8dee4", "trace": "#e3e8ed",
        "levels": ["#bfe6fb", "#7cc8f0", "#2f97d3", "#075985"],
        "badge_fill": "#ffffff", "badge_stroke": "#d0d7de", "badge_text": "#1f2328",
        "disc": "#0b1220",
    },
}

REDUCED = "@media (prefers-reduced-motion: reduce){*{animation:none!important}}"
EASE = "cubic-bezier(.2,.75,.25,1)"


# --------------------------------------------------------------------------- helpers

def x(s) -> str:
    return escape(str(s), quote=True)


_W = {**{c: 0.28 for c in "il.,:;|!'`"}, **{c: 0.36 for c in "fjrt()[]-/"}, **{c: 0.84 for c in "mw"},
      **{c: 0.9 for c in "MW"}, " ": 0.28, "&": 0.7, "+": 0.6, "#": 0.62, "·": 0.3, "≈": 0.6}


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


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def readable(color: str, bg: str, minimum: float = 3.0) -> str:
    """Shift lightness until the brand color is legible on bg."""
    color = "#" + color.lstrip("#")
    if contrast(color, bg) >= minimum:
        return color
    h = color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    step = 0.04 if luminance(bg) < 0.5 else -0.04
    for _ in range(25):
        light = min(1, max(0, light + step))
        r2, g2, b2 = colorsys.hls_to_rgb(hue, light, sat)
        cand = "#%02x%02x%02x" % (round(r2 * 255), round(g2 * 255), round(b2 * 255))
        if contrast(cand, bg) >= minimum:
            return cand
    return cand


def fmt(n: int | float | None) -> str:
    if n is None:
        return "—"
    n = float(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M".replace(".0M", "M")
    if n >= 100_000:
        return f"{n / 1000:.0f}k"
    if n >= 10_000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return f"{int(n):,}"


def svg(w: int, h: int, body: str, css: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-labelledby="t">\n<title id="t">{x(title)}</title>\n'
        f"<style>{css}{REDUCED}</style>\n{body}\n</svg>\n"
    )


def grid_pattern(t: dict, pid: str, size: int = 32) -> str:
    return (
        f'<pattern id="{pid}" width="{size}" height="{size}" patternUnits="userSpaceOnUse">'
        f'<path d="M{size} 0H0V{size}" fill="none" stroke="{t["grid"]}" stroke-opacity="{t["grid_op"]}"/></pattern>'
    )


# --------------------------------------------------------------------------- wordmark

# Geometric glyphs on a 56x72 grid, drawn as strokes with chamfered corners.
GLYPHS = {
    "C": "M52 5H17L5 17V55L17 67H52",
    "U": "M5 0V55L17 67H39L51 55V0",
    "F": "M52 5H17L5 17V72M5 36H40",
    "L": "M5 0V67H52",
}


def wordmark(word: str = "CUFFCL", scale: float = 1.0, advance: int = 74) -> tuple[str, float]:
    parts = []
    for i, ch in enumerate(word):
        parts.append(f'<path transform="translate({i * advance} 0)" d="{GLYPHS[ch]}"/>')
    width = (len(word) - 1) * advance + 56
    return "".join(parts), width * scale


def eclipse(t: dict, cx: float, cy: float, r: float, uid: str, animate: bool = True) -> str:
    rot = (f'<animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" '
           f'to="360 {cx} {cy}" dur="48s" repeatCount="indefinite"/>') if animate else ""
    return f"""
<defs>
  <radialGradient id="{uid}corona" cx="50%" cy="50%" r="50%">
    <stop offset="55%" stop-color="{t['ice']}" stop-opacity="0"/>
    <stop offset="72%" stop-color="{t['ice']}" stop-opacity=".22"/>
    <stop offset="86%" stop-color="{t['purple']}" stop-opacity=".08"/>
    <stop offset="100%" stop-color="{t['purple']}" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="{uid}ring" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="{t['ice3']}"/>
    <stop offset=".45" stop-color="{t['ice']}"/>
    <stop offset="1" stop-color="{t['purple']}" stop-opacity=".55"/>
  </linearGradient>
</defs>
<g class="emblem">
  <circle cx="{cx}" cy="{cy}" r="{r * 1.9:.1f}" fill="url(#{uid}corona)"/>
  <circle cx="{cx}" cy="{cy}" r="{r:.1f}" fill="none" stroke="url(#{uid}ring)" stroke-width="{max(1.5, r * 0.035):.1f}"/>
  <g>{rot}
    <circle cx="{cx}" cy="{cy}" r="{r * 1.16:.1f}" fill="none" stroke="{t['ice']}" stroke-opacity=".35"
      stroke-width="1" stroke-dasharray="{r * 0.9:.0f} {r * 6.4:.0f}" stroke-linecap="round"/>
  </g>
  <circle cx="{cx + r * 0.16:.1f}" cy="{cy - r * 0.1:.1f}" r="{r * 0.97:.1f}" fill="{t['disc']}"/>
</g>"""


# --------------------------------------------------------------------------- header

def header(t: dict, theme: str) -> str:
    W, H = 1200, 340
    glyphs, wm_w = wordmark(scale=1.0)
    s = 1.05
    wm_x, wm_y = 72, 92
    css = f"""
.wm{{fill:none;stroke:url(#wmg);stroke-width:9;stroke-linecap:square;stroke-linejoin:miter}}
.slide{{animation:slide 1.1s {EASE} both}}
.d1{{animation-delay:.18s}}.d2{{animation-delay:.34s}}.d3{{animation-delay:.5s}}
.fade{{animation:fade 1.6s ease-out both .2s}}
.sweep{{animation:sweep 14s ease-in-out infinite alternate}}
.pulse{{animation:pulse 5.5s linear infinite 1.4s}}
.tag{{font:500 30px {SANS};fill:{t['text']};letter-spacing:-.2px}}
.meta{{font:500 13px {MONO};fill:{t['muted']};letter-spacing:2.6px;text-transform:uppercase}}
.label{{font:500 11px {MONO};fill:{t['ice']};letter-spacing:2.4px}}
@keyframes slide{{from{{opacity:0;transform:translateX(-46px)}}}}
@keyframes fade{{from{{opacity:0}}}}
@keyframes sweep{{from{{transform:translateX(-420px)}}to{{transform:translateX(420px)}}}}
@keyframes pulse{{0%{{stroke-dashoffset:700}}55%,100%{{stroke-dashoffset:0}}}}
"""
    body = f"""
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="{t['bg0']}"/><stop offset="1" stop-color="{t['bg1']}"/>
  </linearGradient>
  <linearGradient id="wmg" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{t['ice3']}"/><stop offset=".62" stop-color="{t['ice']}"/>
    <stop offset="1" stop-color="{t['purple']}"/>
  </linearGradient>
  <linearGradient id="band" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{t['ice']}" stop-opacity="0"/>
    <stop offset=".5" stop-color="{t['ice']}" stop-opacity="{'.07' if theme == 'dark' else '.06'}"/>
    <stop offset=".75" stop-color="{t['purple']}" stop-opacity="{'.05' if theme == 'dark' else '.04'}"/>
    <stop offset="1" stop-color="{t['purple']}" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="trace" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{t['ice']}" stop-opacity="0"/><stop offset="1" stop-color="{t['ice']}"/>
  </linearGradient>
  {grid_pattern(t, 'grid', 32)}
  <clipPath id="frame"><rect width="{W}" height="{H}" rx="18"/></clipPath>
</defs>
<g clip-path="url(#frame)">
  <rect width="{W}" height="{H}" fill="url(#bg)"/>
  <rect width="{W}" height="{H}" fill="url(#grid)"/>
  <rect class="sweep" x="200" y="0" width="800" height="{H}" fill="url(#band)"/>
  <g class="fade">{eclipse(t, 965, 170, 84, 'h')}</g>
  <g class="fade" fill="none" stroke="{t['ice']}" stroke-opacity=".28" stroke-width="1.2">
    <path d="M{wm_x + wm_w * s + 24:.0f} 130H820L846 156H866"/>
    <path d="M{wm_x + wm_w * s + 24:.0f} 168H760L784 192H858"/>
    <circle cx="{wm_x + wm_w * s + 24:.0f}" cy="130" r="3" fill="{t['ice']}" fill-opacity=".5"/>
    <circle cx="{wm_x + wm_w * s + 24:.0f}" cy="168" r="3" fill="{t['ice']}" fill-opacity=".5"/>
  </g>
  <path class="pulse" d="M{wm_x + wm_w * s + 24:.0f} 130H820L846 156H866" fill="none" stroke="url(#trace)"
    stroke-width="1.6" stroke-dasharray="70 630" stroke-dashoffset="700" stroke-linecap="round"/>
  <g class="slide"><text class="label" x="{wm_x}" y="66">// {USER} · est. {STATS.get('calendar', {}).get('created_year', '')}</text></g>
  <g class="slide d1" transform="translate({wm_x} {wm_y}) scale({s})"><g class="wm">{glyphs}</g></g>
  <g class="slide d2"><text class="tag" x="{wm_x - 2}" y="230">{x(PROFILE['tagline'])}</text></g>
  <g class="slide d3"><text class="meta" x="{wm_x}" y="272">{x(PROFILE['roles'])}</text></g>
  <rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="17.5" fill="none" stroke="{t['border']}"/>
</g>"""
    return svg(W, H, body, css, f"{USER} — {PROFILE['tagline']}")


# --------------------------------------------------------------------------- stat cards

def card_frame(t: dict, W: int, H: int, title: str, right: str) -> str:
    return f"""
<defs>
  <linearGradient id="cbg" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{t['card2']}"/><stop offset="1" stop-color="{t['card']}"/>
  </linearGradient>
  <linearGradient id="edge" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{t['ice']}" stop-opacity="0"/>
    <stop offset=".5" stop-color="{t['ice']}" stop-opacity=".55"/>
    <stop offset="1" stop-color="{t['purple']}" stop-opacity="0"/>
  </linearGradient>
</defs>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="url(#cbg)" stroke="{t['border']}"/>
<rect x="40" y="0" width="{W - 80}" height="1" fill="url(#edge)"/>
<text class="h" x="24" y="38">{x(title)}</text>
<text class="hr" x="{W - 24}" y="38" text-anchor="end">{x(right)}</text>"""


def card_css(t: dict, direction: str) -> str:
    dx = "-56px" if direction == "left" else "56px"
    delay = "0s" if direction == "left" else ".22s"
    return f"""
.card{{animation:in 1s {EASE} both {delay}}}
.h{{font:600 11px {MONO};fill:{t['ice']};letter-spacing:2.4px}}
.hr{{font:500 11px {MONO};fill:{t['muted']};letter-spacing:.6px}}
.v{{font:600 23px {SANS};fill:{t['text']};letter-spacing:-.3px}}
.k{{font:500 11.5px {SANS};fill:{t['muted']}}}
.u{{font:500 13px {SANS};fill:{t['muted']}}}
.f{{font:500 10px {SANS};fill:{t['muted']}}}
.n{{font:600 12.5px {SANS};fill:{t['text2']}}}
.p{{font:500 12px {MONO};fill:{t['muted']}}}
.rise{{animation:rise .8s {EASE} both}}
.grow{{transform-box:fill-box;transform-origin:left center;animation:grow 1.3s {EASE} both}}
@keyframes in{{from{{opacity:0;transform:translateX({dx})}}}}
@keyframes rise{{from{{opacity:0;transform:translateY(8px)}}}}
@keyframes grow{{from{{transform:scaleX(0)}}}}
"""


def activity_card(t: dict) -> str:
    W, H = 480, 300
    cal = STATS.get("calendar", {})
    tot = STATS.get("totals", {})
    lines = tot.get("lines_changed")
    cells = [
        (fmt(cal.get("lifetime_contributions")), "", "Contributions"),
        (fmt(tot.get("commits")), "", "Commits"),
        (fmt(tot.get("pull_requests")), "", "Pull requests"),
        (fmt(tot.get("repos_contributed")), "", "Repositories"),
        (fmt(tot.get("stars")), "", "Stars earned"),
        (fmt(tot.get("forks")), "", "Forks"),
        (fmt(cal.get("current_streak")), " d", "Current streak"),
        (fmt(cal.get("longest_streak")), " d", "Longest streak"),
        (("≈ " + fmt(lines)) if lines is not None else "—", "", "Lines changed"),
    ]
    out = []
    for i, (value, unit, label) in enumerate(cells):
        col, row = i % 3, i // 3
        cx = 24 + col * 150
        cy = 88 + row * 64
        out.append(
            f'<g class="rise" style="animation-delay:{.35 + i * .06:.2f}s">'
            f'<text class="v" x="{cx}" y="{cy}">{x(value)}<tspan class="u">{x(unit)}</tspan></text>'
            f'<text class="k" x="{cx}" y="{cy + 20}">{x(label)}</text></g>'
        )
        if col < 2:
            out.append(f'<rect x="{cx + 134}" y="{cy - 22}" width="1" height="44" fill="{t["border"]}" opacity=".7"/>')
    since = cal.get("created_year", "")
    note = "Includes private work as totals" if STATS.get("includes_private") else "Public data"
    body = f"""<g class="card">{card_frame(t, W, H, 'DEVELOPMENT ACTIVITY', f'since {since}')}
{''.join(out)}
<rect x="24" y="252" width="{W - 48}" height="1" fill="{t['border']}"/>
<text class="f" x="24" y="276">{x(note)} · ≈ estimated · updated {x(STATS.get('updated', ''))}</text>
</g>"""
    return svg(W, H, body, card_css(t, "left"), f"{USER} development activity")


def language_card(t: dict) -> str:
    W, H = 480, 300
    langs = STATS.get("languages", {})
    total = sum(langs.values()) or 1
    ranked = sorted(langs.items(), key=lambda kv: -kv[1])
    top = [(k, v) for k, v in ranked if v / total >= 0.004][:7]
    other = total - sum(v for _, v in top)
    rows = top + ([("Other", other)] if other > 0 else [])

    def color(name: str) -> str:
        c = LANG_COLORS.get(name, "#8b949e") if name != "Other" else t["muted"]
        return readable(c, t["card"], 1.6)

    bar_x, bar_w, bar_y = 24, W - 48, 60
    seg, acc = [], 0.0
    for name, v in rows:
        w = bar_w * v / total
        seg.append(f'<rect x="{bar_x + acc:.2f}" y="{bar_y}" width="{max(w, 0.8):.2f}" height="10" fill="{color(name)}"/>')
        acc += w
    items = []
    for i, (name, v) in enumerate(rows):
        col, row = i // 4, i % 4
        ix = 24 + col * 222
        iy = 112 + row * 36
        pct = 100 * v / total
        label = f"{pct:.1f}%" if pct >= 0.1 else "<0.1%"
        c = color(name)
        width = max(2.0, 196 * pct / max(100 * rows[0][1] / total, 1))
        items.append(
            f'<g class="rise" style="animation-delay:{.4 + i * .07:.2f}s">'
            f'<circle cx="{ix + 4}" cy="{iy - 4}" r="4" fill="{c}"/>'
            f'<text class="n" x="{ix + 16}" y="{iy}">{x(name)}</text>'
            f'<text class="p" x="{ix + 196}" y="{iy}" text-anchor="end">{label}</text>'
            f'<rect x="{ix}" y="{iy + 9}" width="196" height="3" rx="1.5" fill="{t["border"]}" opacity=".8"/>'
            f'<rect class="grow" style="animation-delay:{.55 + i * .07:.2f}s" x="{ix}" y="{iy + 9}" width="{width:.1f}" height="3" rx="1.5" fill="{c}"/>'
            f"</g>"
        )
    body = f"""<g class="card">{card_frame(t, W, H, 'LANGUAGE DISTRIBUTION', 'by code size')}
<defs><clipPath id="bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="10" rx="5"/></clipPath></defs>
<g clip-path="url(#bar)"><g class="grow" style="animation-delay:.3s">{''.join(seg)}</g></g>
{''.join(items)}
<rect x="24" y="252" width="{W - 48}" height="1" fill="{t['border']}"/>
<text class="f" x="24" y="276">GitHub Linguist bytes across {STATS.get('totals', {}).get('repos_owned', '')} owned repositories · updated {x(STATS.get('updated', ''))}</text>
</g>"""
    return svg(W, H, body, card_css(t, "right"), f"{USER} language distribution")


# --------------------------------------------------------------------------- contribution circuit

def circuit(t: dict) -> str:
    cal = STATS.get("calendar", {})
    weeks = cal.get("weeks", [])[-53:]
    W, H = 1200, 260
    cell, gap = 14, 6
    pitch = cell + gap
    ox = W - 40 - len(weeks) * pitch + gap
    oy = 70
    counts = sorted((c for w in weeks for _, c in w if c > 0))

    def level(c: int) -> int:
        if c <= 0 or not counts:
            return 0
        q = [counts[int(len(counts) * f)] for f in (0.25, 0.5, 0.8)]
        return 1 + sum(c > v for v in q)

    traces, pads, glows, months = [], [], [], []
    for r in range(7):
        y = oy + r * pitch + cell / 2
        traces.append(f'<path d="M{ox - 14} {y}H{ox + len(weeks) * pitch - gap + 14}"/>')
    hot = sorted(((c, wi, di) for wi, w in enumerate(weeks) for di, (_, c) in enumerate(w)), reverse=True)[:18]
    hot_set = {(wi, di) for c, wi, di in hot if c > 0}
    last_month, last_wi = None, -9
    for wi, week in enumerate(weeks):
        x0 = ox + wi * pitch
        if week:
            month = week[0][0][:7]
            if month != last_month and wi - last_wi >= 3 and (wi == 0 or week[0][0][8:10] <= "07"):
                label = dt.date.fromisoformat(week[0][0]).strftime("%b")
                months.append(f'<text class="m" x="{x0}" y="{oy - 14}">{label}</text>')
                last_month, last_wi = month, wi
        if wi % 4 == 2:
            traces.append(f'<path d="M{x0 + cell / 2} {oy - 4}V{oy + 6 * pitch + cell + 4}"/>')
        for _, (date, c) in enumerate(week):
            di = dt.date.fromisoformat(date).isoweekday() % 7
            y0 = oy + di * pitch
            lv = level(c)
            if lv == 0:
                pads.append(f'<rect x="{x0}" y="{y0}" width="{cell}" height="{cell}" rx="3" class="s"/>')
            else:
                pads.append(
                    f'<rect x="{x0}" y="{y0}" width="{cell}" height="{cell}" rx="3" fill="{t["levels"][lv - 1]}">'
                    f"<title>{c} contributions on {date}</title></rect>"
                    f'<rect x="{x0 + 5}" y="{y0 + 5}" width="4" height="4" rx="1" fill="{t["bg0"]}" opacity=".35"/>'
                )
            if (wi, di) in hot_set:
                delay = (wi * 7 + di) % 11 * 0.6
                glows.append(
                    f'<rect class="g" style="animation-delay:{delay:.1f}s" x="{x0 - 3}" y="{y0 - 3}" '
                    f'width="{cell + 6}" height="{cell + 6}" rx="5"/>'
                )
    pulses = []
    for r in range(7):
        y = oy + r * pitch + cell / 2
        dur = 7 + (r * 37 % 6)
        pulses.append(
            f'<path class="e" style="animation-duration:{dur}s;animation-delay:-{r * 1.3:.1f}s" '
            f'd="M{ox - 14} {y}H{ox + len(weeks) * pitch - gap + 14}"/>'
        )
    days_lbl = "".join(
        f'<text class="m" x="{ox - 22}" y="{oy + d * pitch + 11}" text-anchor="end">{n}</text>'
        for d, n in ((1, "Mon"), (3, "Wed"), (5, "Fri"))
    )
    legend_x = W - 40 - 5 * pitch - 34
    legend = (f'<text class="m" x="{legend_x - 8}" y="{H - 22}" text-anchor="end">less</text>'
              + f'<rect x="{legend_x}" y="{H - 33}" width="{cell}" height="{cell}" rx="3" class="s"/>'
              + "".join(f'<rect x="{legend_x + (i + 1) * pitch}" y="{H - 33}" width="{cell}" height="{cell}" rx="3" fill="{c}"/>'
                        for i, c in enumerate(t["levels"]))
              + f'<text class="m" x="{legend_x + 5 * pitch + 2}" y="{H - 22}">more</text>')
    css = f"""
.h{{font:600 11px {MONO};fill:{t['ice']};letter-spacing:2.4px}}
.hr{{font:500 12px {SANS};fill:{t['muted']}}}
.m{{font:500 10.5px {SANS};fill:{t['muted']}}}
.s{{fill:{t['socket']};stroke:{t['socket_stroke']};stroke-width:1}}
.tr path{{fill:none;stroke:{t['trace']};stroke-width:1.4}}
.e{{fill:none;stroke:{t['ice']};stroke-width:1.6;stroke-linecap:round;stroke-dasharray:28 1172;
   stroke-opacity:.55;animation:flow linear infinite}}
.g{{fill:none;stroke:{t['ice']};stroke-width:1.2;opacity:0;animation:glow 6.6s ease-in-out infinite}}
.wake{{animation:wake 1.4s ease-out both .2s}}
@keyframes flow{{from{{stroke-dashoffset:1200}}to{{stroke-dashoffset:0}}}}
@keyframes glow{{0%,100%{{opacity:0}}45%{{opacity:.55}}}}
@keyframes wake{{from{{opacity:0}}}}
"""
    body = f"""
<defs><clipPath id="frame"><rect width="{W}" height="{H}" rx="14"/></clipPath></defs>
<g clip-path="url(#frame)">
<rect width="{W}" height="{H}" fill="{t['card']}"/>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="13.5" fill="none" stroke="{t['border']}"/>
<text class="h" x="40" y="38">CONTRIBUTION CIRCUIT</text>
<text class="hr" x="{W - 40}" y="38" text-anchor="end">{fmt(cal.get('last_year_contributions'))} contributions in the last year · longest streak {cal.get('longest_streak', 0)} days</text>
<g class="wake">
<g class="tr">{''.join(traces)}</g>
<g>{''.join(pulses)}</g>
{''.join(months)}{days_lbl}
<g>{''.join(pads)}</g>
<g>{''.join(glows)}</g>
</g>
{legend}
<text class="m" x="40" y="{H - 22}">Includes private contributions as daily counts · updated {x(STATS.get('updated', ''))}</text>
</g>"""
    return svg(W, H, body, css, f"{USER} contribution history as a circuit board")


# --------------------------------------------------------------------------- badges and labels

MONOGRAMS = {"SQL": "SQL", "PowerShell": ">_", "Paper API": "P", "pgvector": "pg", "Valkey": "V", "Playwright": "PW"}
MONO_COLORS = {"SQL": "#336790", "PowerShell": "#2d7dd2", "Paper API": "#444444", "pgvector": "#336791",
               "Valkey": "#6983ff", "Playwright": "#2ead33"}


def badge(t: dict, label: str, slug: str | None) -> str:
    H = 30
    size = 12.5
    tw = text_width(label, size, bold=True)
    icon_w = 16
    W = round(12 + icon_w + 8 + tw + 13)
    bg = t["badge_fill"]
    if slug and slug in ICONS:
        hexc = ICONS[slug]["hex"]
        r, g, b = (int(hexc[i:i + 2], 16) for i in (0, 2, 4))
        achromatic = max(r, g, b) - min(r, g, b) < 24
        c = t["badge_text"] if achromatic else readable(hexc, bg, 3.0)
        icon = (f'<g transform="translate(12 7) scale({icon_w / 24})"><path fill="{c}" d="{ICONS[slug]["path"]}"/></g>')
    else:
        c = readable(MONO_COLORS.get(label, "#8b98a9"), bg, 3.0)
        mono = MONOGRAMS.get(label, label[:2])
        fs = 7.5 if len(mono) > 2 else 9
        icon = (f'<rect x="12" y="7" width="16" height="16" rx="4" fill="none" stroke="{c}" stroke-width="1.4"/>'
                f'<text x="20" y="18.2" text-anchor="middle" style="font:700 {fs}px {MONO};fill:{c}">{x(mono)}</text>')
    css = f".l{{font:600 {size}px {SANS};fill:{t['badge_text']}}}"
    body = (f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="7.5" fill="{bg}" stroke="{t["badge_stroke"]}"/>'
            f'{icon}<text class="l" x="{12 + icon_w + 8}" y="19.5" textLength="{tw:.1f}" lengthAdjust="spacing">{x(label)}</text>')
    return svg(W, H, body, css, label)


def chip(t: dict, label: str) -> str:
    H, size = 30, 12.5
    tw = text_width(label, size, bold=True)
    W = round(14 + 6 + 10 + tw + 14)
    css = f".l{{font:600 {size}px {SANS};fill:{t['badge_text']}}}"
    body = (f'<defs><linearGradient id="d" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{t["ice"]}"/>'
            f'<stop offset="1" stop-color="{t["purple"]}"/></linearGradient></defs>'
            f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="15" fill="{t["badge_fill"]}" stroke="{t["badge_stroke"]}"/>'
            f'<rect x="14" y="12" width="6" height="6" rx="1.5" fill="url(#d)" transform="rotate(45 17 15)"/>'
            f'<text class="l" x="30" y="19.5" textLength="{tw:.1f}" lengthAdjust="spacing">{x(label)}</text>')
    return svg(W, H, body, css, label)


def section_label(t: dict, index: int, title: str) -> str:
    label = f"{index:02d}  /  {title.upper()}"
    tw = len(label) * (12 * 0.6 + 2.2)
    W, H = round(tw + 120), 28
    css = (f".s{{font:600 12px {MONO};fill:{t['text2']};letter-spacing:2.2px}}"
           f".i{{fill:{t['ice']}}}")
    body = (f'<defs><linearGradient id="ln" x1="0" x2="1"><stop offset="0" stop-color="{t["ice"]}"/>'
            f'<stop offset="1" stop-color="{t["purple"]}" stop-opacity="0"/></linearGradient></defs>'
            f'<rect class="i" x="0" y="11" width="6" height="6" rx="1"/>'
            f'<text class="s" x="18" y="18.5">{x(label)}</text>'
            f'<rect x="{tw + 30:.0f}" y="13.5" width="88" height="1" fill="url(#ln)"/>')
    return svg(W, H, body, css, title)


# --------------------------------------------------------------------------- featured project cards

def wrap(text: str, size: float, width: float, max_lines: int = 3) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if text_width(trial, size) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,") + "…"
    return lines


def project_card(t: dict, repo: dict) -> str:
    W, H = 480, 168
    desc = PROFILE.get("featured_overrides", {}).get(repo["name"]) or repo["description"] or "No description yet."
    lines = wrap(desc, 12.5, W - 48, 4)
    lang = repo.get("language") or ""
    lc = readable(LANG_COLORS.get(lang, "#8b949e"), t["card"], 1.6)
    meta = []
    mx = 24
    if lang:
        meta.append(f'<circle cx="{mx + 4}" cy="{H - 26}" r="4" fill="{lc}"/><text class="m" x="{mx + 14}" y="{H - 22}">{x(lang)}</text>')
        mx += 14 + text_width(lang, 11.5) + 18
    stars = "1 star" if repo["stars"] == 1 else f'{repo["stars"]} stars'
    forks = "1 fork" if repo["forks"] == 1 else f'{repo["forks"]} forks'
    meta.append(f'<text class="m" x="{mx}" y="{H - 22}">{stars} · {forks} · updated {repo["pushed"]}</text>')
    css = f"""
.n{{font:600 16px {SANS};fill:{t['text']}}}
.d{{font:400 12.5px {SANS};fill:{t['text2']}}}
.m{{font:500 11.5px {SANS};fill:{t['muted']}}}
.o{{font:500 11px {MONO};fill:{t['ice']};letter-spacing:1px}}
.c{{animation:in .9s {EASE} both}}
@keyframes in{{from{{opacity:0;transform:translateY(10px)}}}}
"""
    body = f"""<g class="c">
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="{t['card']}" stroke="{t['border']}"/>
<text class="o" x="24" y="32">{x(USER)} /</text>
<text class="n" x="{24 + text_width(USER + ' / ', 11) * 1.18:.0f}" y="33">{x(repo['name'])}</text>
{''.join(f'<text class="d" x="24" y="{60 + i * 18}">{x(line)}</text>' for i, line in enumerate(lines))}
{''.join(meta)}
</g>"""
    return svg(W, H, body, css, repo["name"])


# --------------------------------------------------------------------------- brand

def brand_wordmark(t: dict) -> str:
    glyphs, w = wordmark()
    W, H = int(w + 40), 112
    body = f"""<defs><linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="{t['ice3']}"/>
<stop offset=".62" stop-color="{t['ice']}"/><stop offset="1" stop-color="{t['purple']}"/></linearGradient></defs>
<g transform="translate(20 20)" fill="none" stroke="url(#g)" stroke-width="9" stroke-linecap="square">{glyphs}</g>"""
    return svg(W, H, body, "", f"{USER} wordmark")


def avatar(t: dict, animate: bool = False) -> str:
    W = H = 1024
    dark = THEMES["dark"]
    body = f"""<rect width="{W}" height="{H}" fill="#000"/>
<defs><radialGradient id="v" cx="50%" cy="46%" r="60%"><stop offset="0" stop-color="#0b1824"/>
<stop offset="1" stop-color="#000"/></radialGradient></defs>
<rect width="{W}" height="{H}" fill="url(#v)"/>
{eclipse(dark, 512, 512, 300, 'a', animate)}"""
    return svg(W, H, body, "", f"{USER} avatar")


# --------------------------------------------------------------------------- README

def picture(name: str, alt: str, attrs: str = "", folder: str = "assets/generated") -> str:
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{folder}/{name}-dark.svg">'
            f'<source media="(prefers-color-scheme: light)" srcset="{folder}/{name}-light.svg">'
            f'<img src="{folder}/{name}-dark.svg" alt="{x(alt)}" {attrs}></picture>')


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def readme(featured: list) -> str:
    stack_html = []
    for group in PROFILE["stack"]:
        pics = " ".join(picture(slugify(label), label, 'height="30"', "assets/badges") for label, _ in group["items"])
        stack_html.append(f'<p><sub><b>{x(group["title"].upper())}</b></sub><br>\n{pics}\n</p>')
    focus = " ".join(picture("focus-" + slugify(a), f"{a}: {b}", 'height="30"', "assets/badges")
                     for a, b in PROFILE["focus"])
    proj = []
    for repo in featured:
        proj.append(f'<a href="{x(repo["url"])}">{picture("project-" + slugify(repo["name"]), repo["name"], 'width="410"')}</a>')
    tot = STATS.get("totals", {})
    note = PROFILE.get("private_note", "")
    return f"""<!-- Generated by scripts/render.py from data/*.json. Edit those files, not this one. -->
<div align="center">

{picture('header', USER + ' — ' + PROFILE['tagline'], 'width="100%"')}

</div>

<br>

{picture('label-activity', 'Activity', 'height="28"')}

<p align="center">
{picture('activity', 'Development activity: contributions, commits, pull requests, repositories, stars, forks and streaks', 'width="410"')}
{picture('languages', 'Language distribution by code size', 'width="410"')}
</p>

{picture('circuit', 'Contribution history drawn as a circuit board', 'width="100%"')}

<br>

{picture('label-stack', 'Stack', 'height="28"')}

{chr(10).join(stack_html)}

{picture('label-focus', 'Focus', 'height="28"')}

<p>
{focus}
</p>

{picture('label-work', 'Selected work', 'height="28"')}

<p>
{chr(10).join(proj)}
</p>

<sub>{x(note)}</sub>

<br><br>

<div align="center">

{picture('wordmark', USER, 'height="34"', 'assets/brand')}

<sub>Statistics come from the GitHub API and refresh every six hours. Private work is included only as totals ({fmt(tot.get('repos_owned'))} repositories, no names). ≈ marks an estimate.</sub>

<img src="https://komarev.com/ghpvc/?username={USER}&label=profile%20views&color=0b1220&style=flat" alt="Profile views (page loads, not unique visitors)" height="18">

</div>
"""


# --------------------------------------------------------------------------- output + checks

WRITTEN: dict[Path, str] = {}


def put(path: Path, content: str) -> None:
    WRITTEN[path] = content


def check(path: Path, content: str, guard: list[str]) -> list[str]:
    problems = []
    if path.suffix == ".svg":
        try:
            ET.fromstring(content)
        except ET.ParseError as err:
            problems.append(f"{path.name}: invalid XML ({err})")
        low = content.lower()
        if "<script" in low or "javascript:" in low or re.search(r"\son\w+=", low):
            problems.append(f"{path.name}: script content")
        if re.search(r'(href|src)="(?!#)', content) or "@import" in low or "url(http" in low:
            problems.append(f"{path.name}: external reference")
    if re.search(r"[\w.+-]+@(?!media)[\w-]+\.[a-z]{2,}", content):
        problems.append(f"{path.name}: email-like text")
    low = content.lower()
    for name in guard:
        n = name.strip("-_").lower()
        if len(n) >= 4 and re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", low):
            problems.append(f"{path.name}: private repository name")
    return problems


def main() -> int:
    for theme, t in THEMES.items():
        put(GEN / f"header-{theme}.svg", header(t, theme))
        put(GEN / f"activity-{theme}.svg", activity_card(t))
        put(GEN / f"languages-{theme}.svg", language_card(t))
        put(GEN / f"circuit-{theme}.svg", circuit(t))
        for idx, key, title in ((1, "activity", "Activity"), (2, "stack", "Stack"), (3, "focus", "Focus"), (4, "work", "Selected work")):
            put(GEN / f"label-{key}-{theme}.svg", section_label(t, idx, title))
        for group in PROFILE["stack"]:
            for label, slug in group["items"]:
                put(BADGES / f"{slugify(label)}-{theme}.svg", badge(t, label, slug))
        for label, _ in PROFILE["focus"]:
            put(BADGES / f"focus-{slugify(label)}-{theme}.svg", chip(t, label))
        for repo in STATS.get("featured", []):
            put(GEN / f"project-{slugify(repo['name'])}-{theme}.svg", project_card(t, repo))
        put(BRAND / f"wordmark-{theme}.svg", brand_wordmark(t))
    put(BRAND / "avatar.svg", avatar(THEMES["dark"]))
    put(ROOT / "README.md", readme(STATS.get("featured", [])))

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
