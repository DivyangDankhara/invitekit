"""Build the ready-made card designs that come with InviteKit.

Each design is drawn here as an SVG picture with no words on it (the card's artwork), printed to
a vector PDF by Chromium, and packed with its text boxes and fonts as a template pack in
``src/invitekit/designs/``. Every word on a card is a text box the person can change in the
editor, so a design works in any language.

    python designs/make_designs.py                 # make the packs
    python designs/make_designs.py --preview DIR   # also pictures of each card with sample guests

Needs InviteKit installed (``pip install -e .``) and Playwright's Chromium
(``python -m playwright install chromium``; or set INVITEKIT_CHROMIUM to a Chrome or Chromium).
The fonts in ``designs/fonts`` are under the SIL Open Font License (see the OFL-*.txt files); the
fixed weights were made from the variable fonts with fontTools.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
FONTS = HERE / "fonts"
OUT = REPO / "src" / "invitekit" / "designs"
W, H = 148.0, 210.0  # A5 portrait, in mm


# ---------------------------------------------------------------------------------------------
# drawing helpers (millimetres, y down)
def f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def pt(x: float, y: float) -> str:
    return f"{f(x)},{f(y)}"


def leaf(bx: float, by: float, tx: float, ty: float, width: float, bulge: float = 0.38) -> str:
    """An almond-shaped leaf or petal from its base (bx, by) to its tip (tx, ty)."""
    dx, dy = tx - bx, ty - by
    length = math.hypot(dx, dy) or 1
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    half = width / 2
    a1 = (bx + ux * length * bulge + px * half * 1.35, by + uy * length * bulge + py * half * 1.35)
    a2 = (tx - ux * length * 0.28 + px * half * 0.55, ty - uy * length * 0.28 + py * half * 0.55)
    b2 = (tx - ux * length * 0.28 - px * half * 0.55, ty - uy * length * 0.28 - py * half * 0.55)
    b1 = (bx + ux * length * bulge - px * half * 1.35, by + uy * length * bulge - py * half * 1.35)
    return (f"M{pt(bx, by)} C{pt(*a1)} {pt(*a2)} {pt(tx, ty)} "
            f"C{pt(*b2)} {pt(*b1)} {pt(bx, by)}Z")


def polar(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    a = math.radians(deg)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def sparkle(x: float, y: float, r: float, thin: float = 0.18) -> str:
    """A four-pointed twinkle."""
    t = r * thin
    return (f"M{pt(x, y - r)} Q{pt(x + t, y - t)} {pt(x + r, y)} Q{pt(x + t, y + t)} {pt(x, y + r)} "
            f"Q{pt(x - t, y + t)} {pt(x - r, y)} Q{pt(x - t, y - t)} {pt(x, y - r)}Z")


def bezier(p0, p1, p2, p3, t):
    u = 1 - t
    return tuple(u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t ** 3 * d for a, b, c, d in zip(p0, p1, p2, p3))


def bezier_tangent(p0, p1, p2, p3, t):
    u = 1 - t
    return tuple(3 * u * u * (b - a) + 6 * u * t * (c - b) + 3 * t * t * (d - c) for a, b, c, d in zip(p0, p1, p2, p3))


def svg_page(body: str, defs: str = "") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{f(W)}mm" height="{f(H)}mm" '
            f'viewBox="0 0 {f(W)} {f(H)}"><defs>{defs}</defs>{body}</svg>')


GOLD_DEFS = """
<linearGradient id="gold" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="148" y2="210">
  <stop offset="0" stop-color="#B88A3B"/><stop offset=".22" stop-color="#F2D98F"/>
  <stop offset=".45" stop-color="#C79E4A"/><stop offset=".7" stop-color="#F5E2A6"/>
  <stop offset="1" stop-color="#A87B33"/>
</linearGradient>"""


# ---------------------------------------------------------------------------------------------
# 1. Wedding, classic: deep red and gold, an arch, rosettes in the corners
def rosette(cx: float, cy: float, r: float, petals: int = 12, start: float = 0, sweep: float = 360,
            fill: str = "url(#gold)", rings: int = 2) -> str:
    out = []
    for ring in range(rings):
        r0 = r * (0.18 + 0.3 * ring)
        r1 = r * (0.62 + 0.38 * ring)
        n = petals if sweep == 360 else petals
        step = sweep / (n if sweep == 360 else max(n - 1, 1))
        off = step / 2 if ring % 2 else 0
        for i in range(n):
            a = start + off + i * step
            if sweep != 360 and not (start - 0.01 <= a <= start + sweep + 0.01):
                continue
            bx, by = polar(cx, cy, r0, a)
            tx, ty = polar(cx, cy, r1, a)
            width = (r1 - r0) * (0.55 if ring == 0 else 0.42)
            style = f'fill="{fill}"' if ring == 0 else f'fill="none" stroke="{fill}" stroke-width="0.28"'
            out.append(f'<path d="{leaf(bx, by, tx, ty, width)}" {style}/>')
    out.append(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(r * 0.13)}" fill="{fill}"/>')
    return "".join(out)


def classic_art() -> str:
    defs = GOLD_DEFS + """
<radialGradient id="velvet" cx="74" cy="96" r="150" gradientUnits="userSpaceOnUse">
  <stop offset="0" stop-color="#861B2E"/><stop offset=".55" stop-color="#6A0F21"/><stop offset="1" stop-color="#3F0612"/>
</radialGradient>"""
    b = [f'<rect width="{f(W)}" height="{f(H)}" fill="url(#velvet)"/>']
    # a brocade of tiny four-petal flowers
    dots = []
    for row in range(0, 38):
        for col in range(0, 27):
            x = 3 + col * 5.6 + (2.8 if row % 2 else 0)
            y = 3 + row * 5.6
            dots.append(f'<path d="{sparkle(x, y, 0.75, 0.45)}"/>')
    b.append(f'<g fill="#F2D98F" opacity="0.07">{"".join(dots)}</g>')
    # frame: a strong outer rule and a fine inner one, stopping at a rosette in each corner
    R = 12.5  # the corner rosettes' reach, from the outer corner

    def ruled(inset: float, width: float) -> str:
        reach = math.sqrt(max(R * R - (inset - 6) ** 2, 0)) + 6 + 0.9  # where this rule meets the rosette's arc
        x0, x1, y0, y1 = inset, W - inset, inset, H - inset
        d = (f"M{pt(reach, y0)} L{pt(W - reach, y0)} M{pt(x1, reach)} L{pt(x1, H - reach)} "
             f"M{pt(W - reach, y1)} L{pt(reach, y1)} M{pt(x0, H - reach)} L{pt(x0, reach)}")
        return f'<path d="{d}" fill="none" stroke="url(#gold)" stroke-width="{width}"/>'
    b.append(ruled(6, 0.7))
    b.append(ruled(8.2, 0.25))
    for (cx, cy, start) in [(6, 6, 0), (W - 6, 6, 90), (W - 6, H - 6, 180), (6, H - 6, 270)]:
        b.append(f'<path d="M{pt(*polar(cx, cy, R, start))} A{f(R)} {f(R)} 0 0 1 {pt(*polar(cx, cy, R, start + 90))}" '
                 f'fill="none" stroke="url(#gold)" stroke-width="0.25"/>')
        b.append(f'<path d="M{pt(*polar(cx, cy, R - 1.3, start))} A{f(R - 1.3)} {f(R - 1.3)} 0 0 1 {pt(*polar(cx, cy, R - 1.3, start + 90))}" '
                 f'fill="none" stroke="url(#gold)" stroke-width="0.6" stroke-dasharray="0.01 1.25" stroke-linecap="round"/>')
        b.append(rosette(cx, cy, R - 2.6, petals=9, start=start, sweep=90))
    # beads along the inner rule, between the rosettes
    beads = []
    for i in range(1, 20):
        x = 8.2 + 16 + i * (W - 16.4 - 32) / 20
        beads += [f'<circle cx="{f(x)}" cy="8.2" r="0.42"/>', f'<circle cx="{f(x)}" cy="{f(H - 8.2)}" r="0.42"/>']
    for i in range(1, 30):
        y = 8.2 + 16 + i * (H - 16.4 - 32) / 30
        beads += [f'<circle cx="8.2" cy="{f(y)}" r="0.42"/>', f'<circle cx="{f(W - 8.2)}" cy="{f(y)}" r="0.42"/>']
    b.append(f'<g fill="url(#gold)">{"".join(beads)}</g>')

    # the arch: a pointed (ogee) arch in two lines, standing on a ledge, beads along its inside
    def arch_segments(inset: float):
        l, r_, base, spring, apex = 22 + inset, W - 22 - inset, 181, 74, 33 + inset * 1.15
        cx = W / 2
        left = [((l, spring), (l, spring - 24), (cx - 30 + inset * .6, spring - 30), (cx - 6, apex + 8)),
                ((cx - 6, apex + 8), (cx - 2.6, apex + 4.5), (cx - .9, apex + 2), (cx, apex))]
        right = [tuple((W - x, y) for x, y in reversed(seg)) for seg in reversed(left)]
        return (l, r_, base, spring), left + right

    def arch(inset: float) -> str:
        (l, r_, base, spring), segs = arch_segments(inset)
        d = f"M{pt(l, base)} L{pt(l, spring)} " + " ".join(f"C{pt(*a)} {pt(*b_)} {pt(*c)}" for _, a, b_, c in segs)
        return d + f" L{pt(r_, base)}"
    b.append(f'<path d="{arch(0)}" fill="#5C0A1C" fill-opacity="0.35" stroke="url(#gold)" stroke-width="0.6"/>')
    b.append(f'<path d="{arch(2.2)}" fill="none" stroke="url(#gold)" stroke-width="0.22"/>')
    (l, r_, base, spring), segs = arch_segments(4.1)
    line = [(l, base - 4), (l, spring)]  # the inside of the arch as many short steps, for even beads
    for seg in segs:
        line += [bezier(*seg, k / 60) for k in range(1, 61)]
    line.append((r_, base - 4))
    beads, gap, travelled = [], 2.5, 0.0
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        step = math.hypot(bx - ax, by - ay)
        while travelled + step >= gap:
            t = (gap - travelled) / step
            ax, ay = ax + (bx - ax) * t, ay + (by - ay) * t
            step = math.hypot(bx - ax, by - ay)
            travelled = 0.0
            beads.append(f'<circle cx="{f(ax)}" cy="{f(ay)}" r="0.36"/>')
        travelled += step
    b.append(f'<g fill="url(#gold)" opacity="0.85">{"".join(beads)}</g>')
    # a medallion in the top of the arch
    b.append(f'<circle cx="{f(W / 2)}" cy="53.5" r="8.6" fill="none" stroke="url(#gold)" stroke-width="0.22"/>')
    b.append(rosette(W / 2, 53.5, 7.6, petals=12, rings=2))
    # bells hanging from the arch's shoulders on strings of beads
    for side in (-1, 1):
        x = W / 2 + side * 34
        top = 49.5
        b.append(f'<path d="M{pt(x, top)} L{pt(x, top + 9)}" stroke="url(#gold)" stroke-width="0.18"/>')
        b.append("".join(f'<circle cx="{f(x)}" cy="{f(top + 1.5 + k * 2)}" r="0.42" fill="url(#gold)"/>' for k in range(4)))
        bell = top + 9.5
        b.append(f'<path d="M{pt(x - 2, bell + 3)} C{pt(x - 2, bell + .4)} {pt(x - .9, bell)} {pt(x, bell)} '
                 f'C{pt(x + .9, bell)} {pt(x + 2, bell + .4)} {pt(x + 2, bell + 3)} Z" fill="url(#gold)"/>')
        b.append(f'<path d="M{pt(x - 2.4, bell + 3)} L{pt(x + 2.4, bell + 3)}" stroke="url(#gold)" stroke-width="0.35"/>')
        b.append(f'<circle cx="{f(x)}" cy="{f(bell + 3.9)}" r="0.55" fill="url(#gold)"/>')
    # ledge under the arch
    b.append(f'<path d="M{pt(16, 181)} L{pt(W - 16, 181)}" stroke="url(#gold)" stroke-width="0.6"/>')
    b.append(f'<path d="M{pt(19, 183.2)} L{pt(W - 19, 183.2)}" stroke="url(#gold)" stroke-width="0.22"/>')
    # a lotus finial on the arch's point
    cx, top = W / 2, 33
    b.append(f'<path d="{leaf(cx, top - 1, cx, top - 12, 4.6)}" fill="url(#gold)"/>')
    for side in (-1, 1):
        b.append(f'<path d="{leaf(cx, top - 1, cx + side * 6.5, top - 9, 3.4)}" fill="url(#gold)"/>')
        b.append(f'<path d="{leaf(cx, top - 0.5, cx + side * 9.5, top - 3.5, 2.6)}" fill="none" stroke="url(#gold)" stroke-width="0.25"/>')
    b.append(f'<circle cx="{f(cx)}" cy="{f(top - 14.2)}" r="0.9" fill="url(#gold)"/>')
    # a divider under the names, and the line the guest's name stands on
    b.append(divider_lotus(W / 2, 118.2, 30))
    b.append(f'<path d="M{pt(38, 140.5)} L{pt(W - 38, 140.5)}" stroke="url(#gold)" stroke-width="0.25"/>')
    b.append(f'<path d="{sparkle(W / 2, 140.5, 1.6, 0.3)}" fill="url(#gold)"/>')
    # a small rosette at the foot of the card
    b.append(rosette(W / 2, 194.5, 4.2, petals=10, rings=1))
    return svg_page("".join(b), defs)


def divider_lotus(cx: float, y: float, half: float, fill: str = "url(#gold)") -> str:
    parts = [f'<path d="M{pt(cx - half, y)} L{pt(cx - 4.5, y)} M{pt(cx + 4.5, y)} L{pt(cx + half, y)}" '
             f'stroke="{fill}" stroke-width="0.25"/>']
    parts.append(f'<path d="{leaf(cx, y + 1.2, cx, y - 3.6, 2.4)}" fill="{fill}"/>')
    for side in (-1, 1):
        parts.append(f'<path d="{leaf(cx, y + 1.2, cx + side * 3.6, y - 1.6, 1.7)}" fill="{fill}"/>')
        parts.append(f'<circle cx="{f(cx + side * (half + 1.2))}" cy="{f(y)}" r="0.55" fill="{fill}"/>')
    return "".join(parts)


# ---------------------------------------------------------------------------------------------
# 2. Wedding, modern: warm white, olive branches in fine sage
def branch(p0, p1, p2, p3, leaves: int, length: float, width: float, colours: list[str], rng: random.Random,
           stem: str, angle: float = 38, berries: int = 0) -> str:
    out = []
    out.append(f'<path d="M{pt(*p0)} C{pt(*p1)} {pt(*p2)} {pt(*p3)}" fill="none" stroke="{stem}" '
               f'stroke-width="0.32" stroke-linecap="round"/>')
    for i in range(leaves):
        t = 0.06 + 0.9 * i / max(leaves - 1, 1)
        x, y = bezier(p0, p1, p2, p3, t)
        tx, ty = bezier_tangent(p0, p1, p2, p3, t)
        base = math.degrees(math.atan2(ty, tx))
        side = 1 if i % 2 else -1
        a = base + side * (angle + rng.uniform(-6, 6))
        size = length * (1 - 0.45 * t) * rng.uniform(0.85, 1.1)
        ex, ey = polar(x, y, size, a)
        colour = rng.choice(colours)
        if rng.random() < 0.22:  # some leaves only drawn in outline, like a pen sketch
            out.append(f'<path d="{leaf(x, y, ex, ey, width * (1 - 0.3 * t))}" fill="none" stroke="{colour}" stroke-width="0.25"/>')
        else:
            out.append(f'<path d="{leaf(x, y, ex, ey, width * (1 - 0.3 * t))}" fill="{colour}" fill-opacity="{rng.uniform(0.72, 0.95):.2f}"/>')
            mx, my = polar(x, y, size * 0.82, a)
            out.append(f'<path d="M{pt(x, y)} L{pt(mx, my)}" stroke="#FAF7F2" stroke-opacity="0.55" stroke-width="0.14"/>')
    tip = bezier(p0, p1, p2, p3, 1.0)
    tt = bezier_tangent(p0, p1, p2, p3, 1.0)
    ta = math.degrees(math.atan2(tt[1], tt[0]))
    out.append(f'<path d="{leaf(*tip, *polar(*tip, length * 0.5, ta), width * 0.6)}" fill="{colours[0]}"/>')
    for _ in range(berries):
        t = rng.uniform(0.15, 0.8)
        x, y = bezier(p0, p1, p2, p3, t)
        tx, ty = bezier_tangent(p0, p1, p2, p3, t)
        a = math.degrees(math.atan2(ty, tx)) + rng.choice([-1, 1]) * rng.uniform(55, 80)
        bx, by = polar(x, y, rng.uniform(2.2, 3.6), a)
        out.append(f'<path d="M{pt(x, y)} L{pt(bx, by)}" stroke="{stem}" stroke-width="0.2"/>')
        out.append(f'<circle cx="{f(bx)}" cy="{f(by)}" r="{rng.uniform(0.7, 1.05):.2f}" fill="#B7A48A"/>')
    return "".join(out)


def modern_art() -> str:
    rng = random.Random(7)
    sage = ["#7D8C6E", "#8E9C7F", "#6F7F62", "#A3AF94"]
    stem = "#7A876C"
    b = [f'<rect width="{f(W)}" height="{f(H)}" fill="#FAF7F2"/>']
    # two olive branches from the top left corner, one from the bottom right
    # a hairline frame, open where the branches are
    b.append(f'<path d="M{pt(62, 8)} L{pt(W - 8, 8)} L{pt(W - 8, H - 64)} M{pt(W - 64, H - 8)} L{pt(8, H - 8)} L{pt(8, 62)}" '
             f'fill="none" stroke="#CDBFA9" stroke-width="0.22"/>')
    b.append(branch((-5, 60), (8, 40), (26, 14), (60, -2), 22, 11, 2.9, sage, rng, stem, berries=4))
    b.append(branch((-6, 30), (6, 24), (18, 12), (32, -5), 12, 8.5, 2.4, sage, rng, stem, angle=44, berries=2))
    b.append(branch((6, 50), (14, 46), (20, 44), (34, 40), 6, 6.5, 2.0, sage, rng, stem, angle=46))
    b.append(branch((W + 5, H - 60), (W - 8, H - 40), (W - 26, H - 14), (W - 60, H + 2), 20, 10.5, 2.8, sage, rng, stem, berries=3))
    b.append(branch((W + 6, H - 28), (W - 6, H - 22), (W - 18, H - 12), (W - 30, H + 5), 10, 8, 2.3, sage, rng, stem, angle=44))
    # the date block's rules
    rule = "#CDBFA9"
    b.append(f'<path d="M{pt(30, 146)} L{pt(W - 30, 146)} M{pt(30, 165)} L{pt(W - 30, 165)}" stroke="{rule}" stroke-width="0.25"/>')
    b.append(f'<path d="M{pt(58, 149)} L{pt(58, 162)} M{pt(90, 149)} L{pt(90, 162)}" stroke="{rule}" stroke-width="0.25"/>')
    # a tiny sprig under the names
    b.append(branch((W / 2 - 9, 120), (W / 2 - 4, 118.6), (W / 2 + 4, 118.6), (W / 2 + 9, 120), 6, 3.2, 1.2,
                    sage, random.Random(3), stem, angle=50))
    return svg_page("".join(b))


# ---------------------------------------------------------------------------------------------
# 3. Birthday: cream paper, confetti and balloons
PARTY = ["#EF6F5E", "#F4B740", "#2F9C95", "#6B4E8C", "#F7A8B8", "#7FB7E6"]


def confetti(rng: random.Random, n: int, area: tuple[float, float, float, float], keep_out=None, spread=None) -> str:
    x0, y0, x1, y1 = area
    out = []
    placed = 0
    while placed < n:
        x, y = spread() if spread else (rng.uniform(x0, x1), rng.uniform(y0, y1))
        if keep_out and keep_out(x, y):
            continue
        placed += 1
        c = rng.choice(PARTY)
        kind = rng.random()
        rot = rng.uniform(0, 180)
        if kind < 0.34:
            out.append(f'<circle cx="{f(x)}" cy="{f(y)}" r="{rng.uniform(0.6, 1.5):.2f}" fill="{c}"/>')
        elif kind < 0.64:
            w, h = rng.uniform(0.9, 1.4), rng.uniform(2.2, 3.4)
            out.append(f'<rect x="{f(x - w / 2)}" y="{f(y - h / 2)}" width="{f(w)}" height="{f(h)}" rx="0.25" fill="{c}" '
                       f'transform="rotate({rot:.0f} {f(x)} {f(y)})"/>')
        elif kind < 0.82:
            s = rng.uniform(1.4, 2.2)
            out.append(f'<path d="M{pt(x, y - s)} L{pt(x + s * .9, y + s * .6)} L{pt(x - s * .9, y + s * .6)}Z" fill="{c}" '
                       f'transform="rotate({rot:.0f} {f(x)} {f(y)})"/>')
        else:
            s = rng.uniform(1.1, 1.6)
            out.append(f'<path d="M{pt(x - 2 * s, y)} q{f(s * .5)},{f(-s)} {f(s)},0 t{f(s)},0 t{f(s)},0 t{f(s)},0" fill="none" '
                       f'stroke="{c}" stroke-width="0.55" stroke-linecap="round" transform="rotate({rot:.0f} {f(x)} {f(y)})"/>')
    return "".join(out)


def balloon(x: float, y: float, rx: float, ry: float, colour: str, string_to: tuple[float, float], tilt: float) -> str:
    knot_y = y + ry
    sx, sy = string_to
    return (f'<g transform="rotate({tilt:.1f} {f(x)} {f(knot_y)})">'
            f'<path d="M{pt(x, knot_y + 1.2)} C{pt(x - 2.5, knot_y + 8)} {pt(sx + 3, sy - 12)} {pt(sx, sy)}" fill="none" '
            f'stroke="#B9A99A" stroke-width="0.25"/>'
            f'<ellipse cx="{f(x)}" cy="{f(y)}" rx="{f(rx)}" ry="{f(ry)}" fill="{colour}"/>'
            f'<path d="M{pt(x - 1.1, knot_y + 1.4)} L{pt(x, knot_y - 0.3)} L{pt(x + 1.1, knot_y + 1.4)}Z" fill="{colour}"/>'
            f'<ellipse cx="{f(x - rx * .38)}" cy="{f(y - ry * .42)}" rx="{f(rx * .2)}" ry="{f(ry * .3)}" fill="#FFFFFF" '
            f'fill-opacity="0.38" transform="rotate(-25 {f(x - rx * .38)} {f(y - ry * .42)})"/></g>')


def birthday_art() -> str:
    rng = random.Random(11)
    b = [f'<rect width="{f(W)}" height="{f(H)}" fill="#FFF7EC"/>']
    # a soft disc behind the big number, in a ring of dots
    b.append(f'<circle cx="{f(W / 2)}" cy="88" r="26.5" fill="#F7A8B8" fill-opacity="0.2"/>')
    b.append("".join(f'<circle cx="{f(polar(W / 2, 88, 31, a)[0])}" cy="{f(polar(W / 2, 88, 31, a)[1])}" r="0.6" '
                     f'fill="{PARTY[1]}"/>' for a in range(0, 360, 9)))

    def clear(x, y):  # leave the words and the balloons room
        return (20 < x < W - 20 and 34 < y < 178) or (x > 92 and y < 66)
    falling = random.Random(12)
    b.append(confetti(rng, 70, (4, 3, W - 4, 3), clear, spread=lambda: (falling.uniform(4, W - 4), 3 + 46 * falling.random() ** 1.7)))
    b.append(confetti(rng, 62, (4, 3, W - 4, 3), clear, spread=lambda: (falling.uniform(4, W - 4), H - 3 - 34 * falling.random() ** 1.6)))
    b.append(confetti(rng, 9, (4, 60, 18, 170)))
    b.append(confetti(rng, 9, (W - 18, 70, W - 4, 170)))
    # three balloons at the top right, their strings tied together
    tie = (W - 20, 66)
    b.append(balloon(W - 37, 22, 8.2, 10.2, "#2F9C95", tie, -8))
    b.append(balloon(W - 15, 18, 8.6, 10.8, "#F4B740", tie, 7))
    b.append(balloon(W - 26, 34, 9.2, 11.4, "#EF6F5E", tie, -1))
    b.append(f'<path d="M{pt(tie[0] - 2.2, tie[1] + 0.5)} q1.1,-2.2 2.2,-0.5 q1.1,-1.7 2.2,0.5" fill="none" '
             f'stroke="#6B4E8C" stroke-width="0.4"/>')
    # a hand-drawn squiggle under the guest's name
    b.append(f'<path d="M{pt(W / 2 - 22, 143)} q2.75,-2.2 5.5,0 t5.5,0 t5.5,0 t5.5,0 t5.5,0 t5.5,0 t5.5,0 t5.5,0" '
             f'fill="none" stroke="#2F9C95" stroke-width="0.55" stroke-linecap="round"/>')
    return svg_page("".join(b))


# ---------------------------------------------------------------------------------------------
# 4. Celebration: midnight blue, string lights and gold sparkles
def lights(x0: float, y0: float, x1: float, y1: float, sag: float, bulbs: int, rng: random.Random) -> str:
    cx = (x0 + x1) / 2
    c = (cx, (y0 + y1) / 2 + sag * 2)
    out = [f'<path d="M{pt(x0, y0)} Q{pt(*c)} {pt(x1, y1)}" fill="none" stroke="#C9A24D" stroke-width="0.25" stroke-opacity="0.8"/>']
    for i in range(1, bulbs + 1):
        t = i / (bulbs + 1)
        x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * c[0] + t * t * x1
        y = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * c[1] + t * t * y1
        glow = rng.uniform(3.2, 4.4)
        out.append(f'<circle cx="{f(x)}" cy="{f(y + 2.4)}" r="{f(glow)}" fill="url(#glow)"/>')
        out.append(f'<path d="M{pt(x, y)} L{pt(x, y + 0.9)}" stroke="#C9A24D" stroke-width="0.35"/>')
        out.append(f'<rect x="{f(x - 0.55)}" y="{f(y + 0.7)}" width="1.1" height="0.8" rx="0.2" fill="#C9A24D"/>')
        out.append(f'<ellipse cx="{f(x)}" cy="{f(y + 2.5)}" rx="0.95" ry="1.35" fill="#FFE7A8"/>')
    return "".join(out)


def celebration_art() -> str:
    rng = random.Random(5)
    defs = GOLD_DEFS + """
<linearGradient id="night" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#0B1630"/><stop offset=".6" stop-color="#14254A"/><stop offset="1" stop-color="#1D3260"/>
</linearGradient>
<radialGradient id="glow"><stop offset="0" stop-color="#FFD98A" stop-opacity="0.55"/>
  <stop offset=".45" stop-color="#FFD98A" stop-opacity="0.18"/><stop offset="1" stop-color="#FFD98A" stop-opacity="0"/></radialGradient>
<radialGradient id="warm" cx="74" cy="86" r="62" gradientUnits="userSpaceOnUse">
  <stop offset="0" stop-color="#F2D98F" stop-opacity="0.13"/><stop offset="1" stop-color="#F2D98F" stop-opacity="0"/></radialGradient>"""
    b = [f'<rect width="{f(W)}" height="{f(H)}" fill="url(#night)"/>',
         f'<rect width="{f(W)}" height="{f(H)}" fill="url(#warm)"/>']
    # tiny stars all over, brighter twinkles in the sky above and below the words
    stars = []
    for _ in range(140):
        x, y = rng.uniform(2, W - 2), rng.uniform(2, H - 2)
        stars.append(f'<circle cx="{f(x)}" cy="{f(y)}" r="{rng.uniform(0.12, 0.32):.2f}" fill-opacity="{rng.uniform(0.25, 0.8):.2f}"/>')
    b.append(f'<g fill="#F7EBD3">{"".join(stars)}</g>')
    for _ in range(26):
        while True:
            x, y = rng.uniform(10, W - 10), rng.uniform(36, H - 12)
            if not (22 < x < W - 22 and 46 < y < 172):
                break
        b.append(f'<path d="{sparkle(x, y, rng.uniform(0.9, 2.6))}" fill="url(#gold)" fill-opacity="{rng.uniform(0.6, 1):.2f}"/>')
    # a rounded double frame
    b.append(f'<rect x="7" y="7" width="{f(W - 14)}" height="{f(H - 14)}" rx="5" fill="none" stroke="url(#gold)" stroke-width="0.5"/>')
    b.append(f'<rect x="9" y="9" width="{f(W - 18)}" height="{f(H - 18)}" rx="3.6" fill="none" stroke="url(#gold)" stroke-width="0.18"/>')
    # two strings of lights across the top
    b.append(lights(-2, 10, W + 2, 12, 9, 13, rng))
    b.append(lights(-2, 22, W + 2, 18, 6, 11, rng))
    # a gold flourish under the title and one at the foot
    b.append(flourish(W / 2, 101, 26))
    b.append(flourish(W / 2, 184, 18))
    return svg_page("".join(b), defs)


def flourish(cx: float, y: float, half: float) -> str:
    out = []
    for side in (-1, 1):
        x1 = cx + side * half
        out.append(f'<path d="M{pt(cx + side * 3.2, y)} C{pt(cx + side * half * .4, y - 2.6)} {pt(cx + side * half * .7, y + 2.6)} '
                   f'{pt(x1, y)}" fill="none" stroke="url(#gold)" stroke-width="0.3" stroke-linecap="round"/>')
        out.append(f'<circle cx="{f(x1 + side * 1.2)}" cy="{f(y)}" r="0.55" fill="url(#gold)"/>')
    out.append(f'<path d="{sparkle(cx, y, 2.6, 0.22)}" fill="url(#gold)"/>')
    return "".join(out)


# ---------------------------------------------------------------------------------------------
# the designs: artwork, fonts and text boxes
@dataclass
class Design:
    slug: str
    name: str
    description: str
    art: callable
    fonts: dict[str, str]
    styles: dict[str, dict]
    boxes: list[dict]
    defaults: dict = field(default_factory=dict)


def text(id_: str, words: str, box: list[float], style: str, **more) -> dict:
    return {"id": id_, "text": words, "box": box, "style": style, **more}


DESIGNS = [
    Design(
        slug="wedding-classic", name="Wedding · classic",
        description="Deep red and gold, with an arch and rosettes",
        art=classic_art,
        fonts={"script": "GreatVibes-Regular.ttf", "caps": "Marcellus-Regular.ttf", "italic": "CormorantGaramond-Italic.ttf"},
        styles={
            "caps": {"font": "caps", "size": 7, "color": "#E8CC85"},
            "script": {"font": "script", "size": 40, "color": "#FBEFD8"},
            "words": {"font": "italic", "size": 11.5, "color": "#F6E7CC"},
            "guest": {"size": 19, "color": "#F2D98F", "min_size": 10},
            "detail": {"font": "caps", "size": 9, "color": "#E8CC85"},
        },
        boxes=[
            text("blessing", "WITH THE BLESSINGS OF OUR FAMILIES", [28, 65, 92, 6], "caps"),
            text("first_name", "Anaya", [22, 71, 104, 20], "script"),
            text("and", "&", [22, 88, 104, 10], "words", size=22, color="#E8CC85"),
            text("second_name", "Rohan", [22, 95, 104, 20], "script"),
            text("invite", "request the pleasure of your company", [28, 123, 92, 6], "words"),
            text("guest", "{Name}", [28, 129, 92, 11], "guest"),
            text("occasion", "at the celebration of their marriage", [28, 142.5, 92, 6], "words"),
            text("date", "SATURDAY · 12 DECEMBER 2026", [26, 152, 96, 6], "detail"),
            text("time", "at six o'clock in the evening", [28, 158, 92, 6], "words", size=10.5),
            text("venue", "THE ROSE GARDEN PALACE", [26, 166, 96, 6], "detail", size=8),
            text("city", "Jaipur", [28, 172, 92, 6], "words", size=10.5),
            text("after", "Dinner and celebrations to follow", [26, 186, 96, 6], "words", size=9.5, color="#E8CC85"),
        ],
    ),
    Design(
        slug="wedding-modern", name="Wedding · modern",
        description="Warm white with olive branches",
        art=modern_art,
        fonts={"light": "CormorantGaramond-Light.ttf", "italic": "CormorantGaramond-Italic.ttf", "sans": "Jost-Regular.ttf",
               "sans_medium": "Jost-Medium.ttf"},
        styles={
            "small_caps": {"font": "sans", "size": 7, "color": "#8C7B65"},
            "names": {"font": "light", "size": 46, "color": "#2E2B28"},
            "words": {"font": "italic", "size": 12, "color": "#3E3A35"},
            "guest": {"size": 17, "color": "#2E2B28", "min_size": 10},
            "detail": {"font": "sans_medium", "size": 7.5, "color": "#4A443D"},
        },
        boxes=[
            text("together", "TOGETHER WITH THEIR FAMILIES", [24, 50, 100, 5], "small_caps"),
            text("first_name", "Sofia", [14, 57, 120, 20], "names"),
            text("and", "&", [14, 76, 120, 11], "words", size=24, color="#7D8C6E"),
            text("second_name", "Daniel", [14, 86, 120, 20], "names"),
            text("invite", "invite you to celebrate their wedding", [20, 109, 108, 6], "words"),
            text("guest", "{Name}", [20, 125, 108, 11], "guest"),
            text("weekday", "SATURDAY", [30, 152, 28, 6], "detail"),
            text("day", "12", [58, 147.5, 32, 14], "names", size=30),
            text("time", "AT 4 PM", [90, 152, 28, 6], "detail"),
            text("month", "DECEMBER 2026", [30, 167.5, 88, 6], "detail", size=8),
            text("venue", "VILLA ROSA", [24, 177, 100, 5], "detail"),
            text("place", "Lake Como, Italy", [24, 182, 100, 6], "words", size=11),
            text("after", "Reception to follow", [24, 190, 100, 6], "words", size=9.5, color="#6F7F62"),
        ],
    ),
    Design(
        slug="birthday", name="Birthday",
        description="Confetti and balloons on cream paper",
        art=birthday_art,
        fonts={"display": "Fraunces-SoftBlack.ttf", "italic": "Fraunces-Italic.ttf", "sans": "Jost-Medium.ttf",
               "sans_light": "Jost-Regular.ttf"},
        styles={
            "label": {"font": "sans", "size": 8, "color": "#6B4E8C"},
            "words": {"font": "italic", "size": 22, "color": "#6B4E8C"},
            "guest": {"size": 18, "color": "#3D2F52", "min_size": 10},
            "detail": {"font": "sans", "size": 9.5, "color": "#3D2F52"},
        },
        boxes=[
            text("invited", "YOU'RE INVITED TO CELEBRATE", [20, 38, 108, 6], "label"),
            text("who", "Leila is turning", [16, 44, 116, 12], "words"),
            text("age", "30", [16, 64, 116, 48], "words", font="display", size=96, color="#EF6F5E"),
            text("what", "CAKE · MUSIC · DANCING", [20, 121.5, 108, 6], "label", color="#2F9C95", size=8.5),
            text("guest", "{Name}", [20, 129.5, 108, 11], "guest"),
            text("date", "FRIDAY, 18 DECEMBER · 8 PM", [20, 151, 108, 6], "detail"),
            text("place", "The Rooftop, 21 Marine Drive", [20, 158, 108, 8], "words", size=13, color="#3D2F52"),
            text("rsvp", "Please reply to Sam by 10 December", [20, 168, 108, 6], "detail", font="sans_light", size=8.5,
                 color="#7A6A5A"),
        ],
    ),
    Design(
        slug="celebration", name="Celebration",
        description="For a festival, an anniversary or a new home",
        art=celebration_art,
        fonts={"script": "GreatVibes-Regular.ttf", "caps": "Marcellus-Regular.ttf", "italic": "CormorantGaramond-Italic.ttf"},
        styles={
            "caps": {"font": "caps", "size": 7.5, "color": "#E8CC85"},
            "words": {"font": "italic", "size": 12, "color": "#F7EBD3"},
            "guest": {"size": 19, "color": "#F7EBD3", "min_size": 10},
        },
        boxes=[
            text("invited", "YOU ARE INVITED TO", [20, 52, 108, 6], "caps"),
            text("title", "Let's Celebrate", [12, 59, 124, 22], "words", font="script", size=46),
            text("occasion", "our 25th wedding anniversary", [16, 83, 116, 8], "words", size=15, color="#F2D98F"),
            text("guest", "{Name}", [20, 110, 108, 12], "guest"),
            text("invite", "please join us for an evening of dinner and music", [20, 124, 108, 6], "words", size=11.5),
            text("date", "SATURDAY · 26 DECEMBER · 7 PM", [20, 138, 108, 6], "caps", size=8.5),
            text("place", "The Grand Ballroom, Hotel Imperial", [20, 145, 108, 7], "words", size=11.5),
            text("hosts", "WITH LOVE, MEERA & ARJUN", [20, 163, 108, 6], "caps"),
        ],
    ),
]

BOX_DEFAULTS = {"align": "center", "valign": "middle", "if_too_long": "shrink"}


# ---------------------------------------------------------------------------------------------
# building
def chromium():
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    path = os.environ.get("INVITEKIT_CHROMIUM")
    browser = pw.chromium.launch(executable_path=path) if path else pw.chromium.launch()
    return pw, browser


def print_pdf(browser, svg: str, target: Path) -> None:
    page = browser.new_page()
    page.set_content("<!doctype html><html><head><style>@page{size:148mm 210mm;margin:0}"
                     "html,body{margin:0;padding:0}svg{display:block}</style></head><body>" + svg + "</body></html>")
    page.pdf(path=str(target), width="148mm", height="210mm", print_background=True, prefer_css_page_size=True)
    page.close()


def project_data(design: Design) -> dict:
    fields = []
    for box in design.boxes:
        fields.append({**BOX_DEFAULTS, **box})
    return {
        "version": 1, "units": "mm", "template": "card.pdf",
        "fonts": {key: f"fonts/{name}" for key, name in design.fonts.items()},
        "defaults": {"size": 12, "color": "#000000", **design.defaults},
        "styles": design.styles,
        "fields": fields,
        "output": {"folder": "output", "filename": "{Name}.pdf"},
    }


def make_folder(design: Design, browser, folder: Path) -> Path:
    from invitekit.project import project_from_dict, save_project

    folder.mkdir(parents=True, exist_ok=True)
    print_pdf(browser, design.art(), folder / "card.pdf")
    (folder / "fonts").mkdir(exist_ok=True)
    for name in design.fonts.values():
        shutil.copy(FONTS / name, folder / "fonts" / name)
    project = project_from_dict(project_data(design), root=folder)
    return save_project(project, folder / "project.yaml")


SAMPLE_GUESTS = ["Priya Sharma", "ليلى الحسيني", "黄静", "Dr. Alexander Montgomery-Fitzgerald", "अमित गुप्ता"]


def preview(project_file: Path, target: Path, guests: list[str]) -> list[Path]:
    import pymupdf

    from invitekit import Engine, load_project
    from invitekit.data import DataTable, Row

    project = load_project(project_file)
    rows = [Row(number=i + 2, values={"Name": g}) for i, g in enumerate(guests)]
    out = []
    with Engine(project, table=DataTable(columns=["Name"], rows=rows)) as engine:
        report = engine.check()
        for p in report.problems:
            print(f"  {p}")
        for row in rows:
            doc, _ = engine.render(row, row.number, force=True)
            pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(2.2, 2.2))
            path = target / f"{project_file.parent.name}-{row.number - 1}.png"
            pix.save(path)
            out.append(path)
            doc.close()
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--preview", type=Path, help="also write pictures of each card with sample guests here")
    ap.add_argument("--only", help="make only this design (its slug)")
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / "src"))
    from invitekit.templates import save_template
    from invitekit import load_project

    OUT.mkdir(parents=True, exist_ok=True)
    pw, browser = chromium()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for design in DESIGNS:
                if args.only and design.slug != args.only:
                    continue
                folder = Path(tmp) / design.slug
                project_file = make_folder(design, browser, folder)
                pack = save_template(load_project(project_file), OUT / f"{design.slug}.invitekit",
                                     name=design.name, description=design.description, preview_px=640)
                print(f"{pack.relative_to(REPO)}  {pack.stat().st_size // 1024} KB")
                if args.preview:
                    args.preview.mkdir(parents=True, exist_ok=True)
                    preview(project_file, args.preview, SAMPLE_GUESTS)
    finally:
        browser.close()
        pw.stop()
    for licence in FONTS.glob("OFL-*.txt"):
        shutil.copy(licence, OUT / licence.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
