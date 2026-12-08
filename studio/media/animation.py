"""Select and draw production scenes on the voice track's sentence clock."""

import math
import re
from bisect import bisect_right

from PIL import Image, ImageDraw

from studio.media.frames import encode_frames
from studio.media.tabletop import INSTRUMENTS, desk, place, stage_size

RULES = {
    "threads": r"trust|friendship|भरोसा|दोस्त|रिश्त",
    "book": r"manuscript|book|किताब|पुस्तक|ग्रंथ",
    "map": r"terrain|geography|map of|ज़मीन|नक्श",
    "hourglass": r"deadline|hourglass|time limit|वक़्त|समय सीमा",
    "compass": r"compass|bearing|direction|दिशा",
    "exchange": r"money|price|coin|inflation|stock|market|finance|paise|पैस|दाम|रुप",
    "balance": r"balance|justice|fairness|risk|trade.off|न्याय|जोखिम",
    "growth": r"grow|plant|seed|learn|habit|practice|progress|बढ़|सीख|बीज",
    "connections": r"network|society|team|connect|community|समाज|लोग",
    "choice": r"decision|choice|path|option|question|रास्त|सवाल",
}
ANIMATIONS = (*RULES, "wu_wei_river")


def _select(text, fallback):
    return next(
        (name for name, pattern in RULES.items() if re.search(pattern, text, re.I)), fallback
    )


def scene_plan(scene, timings, start, index, category):
    fallback = ("choice", "connections", "balance")[index % 3]
    context = " ".join(str(scene.get(k) or "") for k in ("title", "caption", "image", "keywords"))
    default = _select(context, _select(category, fallback))
    explicit = scene.get("animation")
    beats = [(max(0, t.start - start), _select(t.text, default)) for t in timings]
    if explicit in ANIMATIONS:
        default = explicit
        beats = [(at, explicit) for at, _ in beats]
    return {"type": "animation", "beats": beats or [(0, default)]}


def _objects(draw, motif, u):
    gold, mint, coral = "#efbc70", "#92d3b8", "#dc795e"

    def oval(x, y, rx, ry, color):
        draw.ellipse((x - rx, y - ry, x + rx, y + ry), fill=color)

    if motif == "exchange":
        count = min(3, int(3 * u))
        for x, n in ((89, 6 - count), (266, 2 + count)):
            for i in range(n):
                oval(x, 238 - i * 10, 37, 11, "#965f44")
                oval(x, 235 - i * 10, 37, 10, gold)
        phase = (3 * u) % 1
        x = 89 + 177 * phase
        y = 159 - 72 * math.sin(math.pi * phase)
        oval(x, y, 14, 14, gold)
        oval(x, y, 7, 7, "#bd895b")
    elif motif == "balance":
        tilt = 28 * math.cos(u * math.pi)
        draw.polygon([(150, 246), (180, 141), (210, 246)], fill="#629389")
        draw.line([(72, 144 + tilt), (288, 144 - tilt)], fill=gold, width=7)
        oval(180, 144, 9, 9, coral)
        for x, y in [(76, 144 + tilt), (284, 144 - tilt)]:
            draw.line([(x - 35, y + 53), (x, y), (x + 35, y + 53)], fill=mint, width=3)
            draw.polygon(
                [(x - 38, y + 53), (x + 38, y + 53), (x + 23, y + 66), (x - 23, y + 66)], fill=gold
            )
    elif motif == "growth":
        draw.polygon([(140, 214), (220, 214), (206, 258), (154, 258)], fill=coral)
        top = 208 - 137 * u
        draw.line([(180, 215), (180, top)], fill=mint, width=5)
        for k in range(5):
            length = 52 * max(0, min(1, (u - k * 0.18) * 5)) * (-1) ** k
            y = 208 - k * 26
            if length:
                draw.polygon(
                    [
                        (180, y),
                        (180 + length * 0.45, y - 19),
                        (180 + length, y - 23),
                        (180 + length * 0.7, y - 5),
                    ],
                    fill=mint,
                )
        oval(180, top, 5, 5, gold)
    else:
        path = [(61, 211), (133, 164), (213, 193), (294, 114)]
        branches = (
            [(path[1], (209, 90))]
            if motif == "choice"
            else [(path[0], (96, 98)), ((96, 98), path[2]), (path[2], (272, 250))]
        )
        for a, b in branches:
            draw.line([a, b], fill="#537d83", width=4)
            oval(*b, 7, 7, coral)
        draw.line(path, fill=mint, width=5)
        for x, y in path:
            oval(x, y, 9, 9, "#589387")
        pos = min(2.99999, u * 3)
        i = int(pos)
        a, b = path[i : i + 2]
        oval(a[0] + (b[0] - a[0]) * (pos - i), a[1] + (b[1] - a[1]) * (pos - i), 12, 12, gold)


def render_animation(path, target, duration, plan):
    if "board" in plan:
        from studio.media.storyboard import render_storyboard

        return render_storyboard(path, target, duration, plan)
    starts, motifs = zip(*plan["beats"])
    if motifs[0] == "wu_wei_river":
        from studio.media.river import render_river

        return render_river(path, duration, starts, target)
    size = stage_size(target)

    def frame(t):
        i = max(0, bisect_right(starts, t) - 1)
        end = starts[i + 1] if i + 1 < len(starts) else duration
        u = max(0, min(1, (t - starts[i]) / max(0.01, end - starts[i])))
        motif = motifs[i]
        if motif in INSTRUMENTS:
            prop = INSTRUMENTS[motif](u)
        else:
            prop = Image.new("RGBA", (360, 360))
            _objects(ImageDraw.Draw(prop), motif, u)
        canvas = desk(size).copy()
        w, h = size
        place(canvas, prop, (w * 0.5, h * (0.39 if h > w else 0.48)), min(w * 1.13, h * 0.91))
        return canvas

    return encode_frames(path, size, target, duration, frame)
