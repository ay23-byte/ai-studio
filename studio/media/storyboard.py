"""Draw a sequence of object arrangements against measured narration timings."""

import math
from bisect import bisect_right
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from studio.media.frames import encode_frames
from studio.media.tabletop import INSTRUMENTS, desk, place, smooth, stage_size

KINDS = (
    "person",
    "coin",
    "note",
    "samosa",
    "tag",
    "book",
    "card",
    "plant",
    "stone",
    "map",
    "hourglass",
    "compass",
    "threads",
)


def valid_board(board, count):
    if not isinstance(board, list) or not board or len(board) != count:
        return False
    for beat in board:
        if not isinstance(beat, list) or not 1 <= len(beat) <= 9:
            return False
        ids, slots = set(), set()
        for obj in beat:
            if not isinstance(obj, dict):
                return False
            key, slot = obj.get("id"), obj.get("slot")
            label = obj.get("label", "")
            if (
                not isinstance(key, str)
                or not 1 <= len(key) <= 32
                or key in ids
                or obj.get("kind") not in KINDS
                or type(slot) is not int
                or not 0 <= slot < 9
                or slot in slots
                or not isinstance(label, str)
                or len(label) > 18
            ):
                return False
            ids.add(key)
            slots.add(slot)
    return True


@lru_cache(maxsize=32)
def _font(size):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _prop(d, obj, x, y):
    kind = obj["kind"]
    ink, gold, red, mint = "#233f41", "#f4b24f", "#cf6042", "#7cc1a3"
    if kind == "samosa":
        d.polygon(
            [
                (x - 38, y + 16),
                (x - 25, y - 9),
                (x - 4, y - 38),
                (x + 5, y - 36),
                (x + 36, y + 14),
                (x + 25, y + 21),
                (x - 28, y + 23),
            ],
            fill="#ecaa4d",
            outline=ink,
            width=3,
        )
        d.line([(x - 22, y + 11), (x - 2, y - 19), (x + 25, y + 12)], fill="#be723e", width=3)
        for dx, dy in [(-12, 6), (2, -9), (9, 7), (16, 11)]:
            d.ellipse((x + dx, y + dy, x + dx + 3, y + dy + 2), fill="#8c5b39")
    elif kind == "note":
        d.rounded_rectangle((x - 49, y - 20, x + 49, y + 20), 6, fill=mint, outline=ink, width=3)
        d.rectangle((x - 41, y - 13, x + 41, y + 13), outline="#468a78", width=2)
    elif kind == "tag":
        d.polygon(
            [(x - 49, y), (x - 34, y - 19), (x + 48, y - 19), (x + 48, y + 19), (x - 34, y + 19)],
            fill="#ffdda0",
            outline=ink,
            width=2,
        )
        d.ellipse((x - 37, y - 3, x - 32, y + 2), fill=ink)
    elif kind == "coin":
        d.ellipse((x - 24, y - 24, x + 24, y + 24), fill=gold, outline="#ae773e", width=4)
    elif kind == "person":
        d.rounded_rectangle((x - 23, y - 3, x + 23, y + 22), 10, fill=red)
        d.ellipse((x - 13, y - 30, x + 13, y - 4), fill="#cf956b", outline=ink, width=2)
    elif kind == "book":
        d.polygon(
            [
                (x - 38, y - 18),
                (x - 6, y - 15),
                (x, y - 9),
                (x + 7, y - 16),
                (x + 38, y - 19),
                (x + 38, y + 15),
                (x + 6, y + 20),
                (x, y + 24),
                (x - 8, y + 18),
                (x - 38, y + 15),
            ],
            fill="#efd89d",
            outline=ink,
        )
        d.line((x, y - 8, x, y + 20), fill=ink, width=2)
    elif kind == "plant":
        d.line((x, y + 17, x, y - 26), fill=ink, width=4)
        d.ellipse((x - 26, y - 16, x, y - 3), fill=mint)
        d.ellipse((x, y - 30, x + 26, y - 14), fill="#69a485")
        d.polygon([(x - 20, y + 6), (x + 20, y + 6), (x + 13, y + 27), (x - 13, y + 27)], fill=red)
    elif kind == "stone":
        d.polygon(
            [
                (x - 32, y + 12),
                (x - 22, y - 14),
                (x + 6, y - 23),
                (x + 32, y - 4),
                (x + 24, y + 15),
            ],
            fill="#849a8c",
            outline=ink,
        )
    else:
        d.rounded_rectangle(
            (x - 60, y - 20, x + 60, y + 20), 9, fill="#d4e6d4", outline=ink, width=2
        )
    label = obj.get("label", "")
    if label:
        inside = kind in ("tag", "note", "card", "coin")
        size = 19
        limit = {"tag": 70, "note": 80, "card": 110, "coin": 37}.get(kind, 135)
        while size > 9 and _font(size).getlength(label) > limit:
            size -= 1
        d.text(
            (x + (5 if kind == "tag" else 0), y if inside else y + 36),
            label,
            font=_font(size),
            anchor="mm",
            fill=ink,
        )


def _legacy_prop(kind, u):
    prop = Image.new("RGBA", (144, 144))
    d = ImageDraw.Draw(prop)
    _prop(d, {"kind": kind}, 72, 72)
    if kind == "coin":
        for r in (16, 19):
            d.ellipse((72 - r, 72 - r, 72 + r, 72 + r), outline="#b38045", width=1)
        for i in range(24):
            angle = i * math.tau / 24
            d.line(
                [(72 + r * math.cos(angle), 72 + r * math.sin(angle)) for r in (20, 22)],
                fill="#ffe1a1",
            )
        # Foreshorten the face while the coin rolls onto the table.
        width = max(10, round(144 * abs(math.cos(math.pi * (1 - smooth(u))))))
        face = prop.resize((width, 144), Image.Resampling.LANCZOS)
        prop = Image.new("RGBA", (144, 144))
        prop.paste(face, ((144 - width) // 2, 0))
    elif kind == "samosa":
        for strand in range(2):
            phase = (u * 1.5 + strand * 0.5) % 1
            pts = [
                (61 + strand * 16 + 3 * math.sin(phase * 5 + n / 4), 41 - phase * 11 - n)
                for n in range(14)
            ]
            d.line(pts, fill=(255, 234, 202, round(90 * math.sin(math.pi * phase))), width=2)
    elif kind in {"plant", "tag", "note", "card", "person"}:
        angle = 9 * math.exp(-5 * u) * math.cos(8 * u)
        prop = prop.rotate(angle, Image.Resampling.BICUBIC, center=(72, 92))
    return prop


def render_storyboard(path, target, duration, plan):
    board, starts = plan["board"], plan["starts"]
    w, h = stage_size(target)

    def layout(beat, obj):
        row, col = divmod(obj["slot"], 3)
        if len(beat) == 1:
            return w * 0.5, h * (0.38 if h > w else 0.46), min(w * 1.08, h * 0.85)
        # Preserve the planner's relative rows and columns while filling the focal area.
        rows = [item["slot"] // 3 for item in beat]
        columns = [item["slot"] % 3 for item in beat]
        span = max(columns) - min(columns)
        size = min(w * (0.94 if not span else 0.8 / span), h * 0.65 / (max(rows) - min(rows) + 1))
        x = w * (0.5 + (col - (max(columns) + min(columns)) / 2) * (0.59 / max(1, span)))
        y = h * (0.38 if h > w else 0.46) + (row - (max(rows) + min(rows)) / 2) * size * 0.84
        return x, y, size

    def frame(t):
        i = max(0, bisect_right(starts, t) - 1)
        beat = board[i]
        prior = board[i - 1] if i else plan.get("previous", [])
        previous = {obj["id"]: obj for obj in prior}
        end = starts[i + 1] if i + 1 < len(starts) else duration
        u = max(0, min(1, (t - starts[i]) / max(0.01, end - starts[i])))
        transition = smooth((t - starts[i]) / min(0.7, max(0.01, (end - starts[i]) * 0.4)))
        image = desk((w, h)).copy()
        for obj in beat:
            x, y, size = layout(beat, obj)
            if obj["id"] in previous and transition < 1:
                px, py, ps = layout(prior, previous[obj["id"]])
                x, y, size = (a + (b - a) * transition for a, b in [(px, x), (py, y), (ps, size)])
            kind = obj["kind"]
            if kind in INSTRUMENTS:
                prop = INSTRUMENTS[kind](u)
            else:
                prop = _legacy_prop(kind, u)
            place(image, prop, (x, y), size)
            if label := obj.get("label"):
                fs = max(12, min(25, round(size * 0.14)))
                while fs > 9 and _font(fs).getlength(label) > min(w * 0.92, size):
                    fs -= 1
                ImageDraw.Draw(image).text(
                    (x, y + size * 0.35),
                    label,
                    font=_font(fs),
                    anchor="mt",
                    fill="#fff1d0",
                    stroke_width=2,
                    stroke_fill="#312620",
                )
        return image

    return encode_frames(path, (w, h), target, duration, frame)
