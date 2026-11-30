#!/usr/bin/env python3
"""Check that colors which carry different meanings stay tell-apart-able for colorblind users.

Run from the repo root:  python tools/check_colorblind.py            (report only, always exits 0)
                         python tools/check_colorblind.py --strict   (exits 1 on any FAIL, for CI)

How it works:
  1. Each color is converted to how it looks with protanopia (no red cones), deuteranopia
     (no green cones) and tritanopia (no blue cones), using the Machado et al. (2009) model
     at full severity (the hardest case).
  2. The distance between the two colors of a pair is measured with CIEDE2000, a formula that
     tracks how different two colors look to people. Around 2 is "barely noticeable" and
     10 or more is "clearly different".
  3. A pair is flagged when it is clearly different for normal vision but gets too close for
     one of the three types: FAIL below FAIL_DELTA_E (nearly the same color), WARN below
     WARN_DELTA_E (hard to tell apart as small text). Pairs that already look alike to everyone
     are not flagged (that is a design choice, not a colorblind problem).

Pairs checked: the main syntax roles, plus the red/green meanings (added/deleted, passed/failed,
error/warning, ANSI red/green). Colors are compared as they appear on the editor background.
"""
import json
import math
import sys
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FAIL_DELTA_E = 5.0     # below this, two colors look almost the same
WARN_DELTA_E = 10.0    # below this, two colors are hard to tell apart as small text
NORMAL_DELTA_E = 12.0  # pairs closer than this to begin with are not a colorblind problem

# Machado et al. (2009), severity 1.0, applied to linear RGB
MATRICES = {
    "protanopia": [[0.152286, 1.052583, -0.204868],
                   [0.114503, 0.786281, 0.099216],
                   [-0.003882, -0.048116, 1.051998]],
    "deuteranopia": [[0.367322, 0.860646, -0.227968],
                     [0.280085, 0.672501, 0.047413],
                     [-0.011820, 0.042940, 0.968881]],
    "tritanopia": [[1.255528, -0.076749, -0.178779],
                   [-0.078411, 0.930809, 0.147602],
                   [0.004733, 0.691367, 0.303900]],
}

# Syntax roles, by the "name" of the rule in the theme's tokenColors. Every pair of these
# should stay distinguishable, because each one means something different in the code.
SYNTAX_ROLES = ["Keywords", "Strings", "Comments", "Functions", "Types & classes",
                "Numbers & constants", "Variables", "Properties", "Operators", "Parameters"]

# Pairs of UI colors that mean opposite things, as (label, key A, key B)
STATUS_PAIRS = [
    ("git added / deleted", "editorGutter.addedBackground", "editorGutter.deletedBackground"),
    ("git added / modified", "editorGutter.addedBackground", "editorGutter.modifiedBackground"),
    ("git modified / deleted", "editorGutter.modifiedBackground", "editorGutter.deletedBackground"),
    ("test passed / failed", "testing.iconPassed", "testing.iconFailed"),
    ("error / warning", "editorError.foreground", "editorWarning.foreground"),
    ("terminal red / green", "terminal.ansiRed", "terminal.ansiGreen"),
    ("terminal bright red / bright green", "terminal.ansiBrightRed", "terminal.ansiBrightGreen"),
]


def to_rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def from_linear(c):
    c = min(1.0, max(0.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def simulate(h, kind):
    """The hex color as someone with the given color vision type sees it."""
    lin = [to_linear(c) for c in to_rgb(h)]
    m = MATRICES[kind]
    out = [sum(m[i][j] * lin[j] for j in range(3)) for i in range(3)]
    return "#%02x%02x%02x" % tuple(round(from_linear(c) * 255) for c in out)


def to_lab(h):
    """sRGB hex to CIE L*a*b* (D65 white point)."""
    r, g, b = (to_linear(c) for c in to_rgb(h))
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(h1, h2):
    """CIEDE2000 color difference between two hex colors."""
    L1, a1, b1 = to_lab(h1)
    L2, a2, b2 = to_lab(h2)
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    cbar7 = ((c1 + c2) / 2) ** 7
    g = 0.5 * (1 - math.sqrt(cbar7 / (cbar7 + 25 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360
    h2p = math.degrees(math.atan2(b2, a2p)) % 360
    dL, dC = L2 - L1, c2p - c1p
    if c1p * c2p == 0:
        dh = 0.0
    else:
        dh = h2p - h1p
        dh = dh - 360 if dh > 180 else dh + 360 if dh < -180 else dh
    dH = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh) / 2)
    Lbar, Cbar = (L1 + L2) / 2, (c1p + c2p) / 2
    if c1p * c2p == 0:
        hbar = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbar = (h1p + h2p) / 2
    else:
        hbar = (h1p + h2p + 360) / 2 if h1p + h2p < 360 else (h1p + h2p - 360) / 2
    t = (1 - 0.17 * math.cos(math.radians(hbar - 30)) + 0.24 * math.cos(math.radians(2 * hbar))
         + 0.32 * math.cos(math.radians(3 * hbar + 6)) - 0.20 * math.cos(math.radians(4 * hbar - 63)))
    sl = 1 + 0.015 * (Lbar - 50) ** 2 / math.sqrt(20 + (Lbar - 50) ** 2)
    sc = 1 + 0.045 * Cbar
    sh = 1 + 0.015 * Cbar * t
    rt = (-2 * math.sqrt(Cbar ** 7 / (Cbar ** 7 + 25 ** 7))
          * math.sin(math.radians(60 * math.exp(-(((hbar - 275) / 25) ** 2)))))
    return math.sqrt((dL / sl) ** 2 + (dC / sc) ** 2 + (dH / sh) ** 2 + rt * (dC / sc) * (dH / sh))


def syntax_colors(theme):
    """Map each role name to its foreground color."""
    roles = {}
    for tok in theme["tokenColors"]:
        name, fg = tok.get("name"), tok["settings"].get("foreground")
        if name in SYNTAX_ROLES and fg:
            roles.setdefault(name, fg[:7])
    return roles


def pairs_for(theme):
    """Yield (label, color A, color B) for every pair worth checking in this theme."""
    roles = syntax_colors(theme)
    for name in SYNTAX_ROLES:
        if name not in roles:
            yield f"MISSING syntax role {name!r}", None, None
    for a, b in combinations([r for r in SYNTAX_ROLES if r in roles], 2):
        yield f"{a} / {b}", roles[a], roles[b]
    colors = theme["colors"]
    for label, ka, kb in STATUS_PAIRS:
        yield label, colors[ka][:7], colors[kb][:7]


def main():
    strict = "--strict" in sys.argv[1:]
    fails = warns = 0
    for path in sorted((ROOT / "themes").glob("*.json")):
        theme = json.loads(path.read_text(encoding="utf-8"))
        lines = []
        for label, a, b in pairs_for(theme):
            if a is None:
                lines.append((0.0, "FAIL", label))
                continue
            normal = delta_e(a, b)
            # the worst of the three types decides, so each pair gets one line
            seen, kind = min((delta_e(simulate(a, k), simulate(b, k)), k) for k in MATRICES)
            if normal < NORMAL_DELTA_E or seen >= WARN_DELTA_E:
                continue
            level = "FAIL" if seen < FAIL_DELTA_E else "WARN"
            lines.append((seen, level, f"{label} ({a} / {b}): {normal:.0f} normally, "
                                       f"{seen:.1f} with {kind}"))
        lines.sort()
        n_fail = sum(1 for _, level, _ in lines if level == "FAIL")
        print(f"{'FAIL' if n_fail else 'warn' if lines else 'ok':4} {theme['name']}"
              f"  ({n_fail} fail, {len(lines) - n_fail} warn)")
        for _, level, text in lines:
            print(f"       - {level} {text}")
        fails += n_fail
        warns += len(lines) - n_fail

    print(f"\n{fails} fail, {warns} warn.")
    sys.exit(1 if strict and fails else 0)


if __name__ == "__main__":
    main()
