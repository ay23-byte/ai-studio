"""Draw a sequence of object arrangements against measured narration timings."""

import math
from bisect import bisect_right
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from studio.media.frames import encode_frames

KINDS = ("person", "coin", "note", "samosa", "tag", "book", "card", "plant", "stone")
SLOTS = [(x, y) for y in (124, 222, 323) for x in (87, 240, 393)]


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


def render_storyboard(path, target, duration, plan):
    board, starts = plan["board"], plan["starts"]
    w, h = 480, 854
    backdrop = Image.new("RGB", (w, h), "#244e50")
    bg = ImageDraw.Draw(backdrop)
    bg.rounded_rectangle((13, 68, 467, 397), radius=22, fill="#f6e8c9")
    bg.rectangle((16, 364, 464, 378), fill="#d49d69")
    bg.rectangle((16, 378, 464, 385), fill="#ad7650")

    def frame(t):
        i = max(0, bisect_right(starts, t) - 1)
        previous = {obj["id"]: obj for obj in (board[i - 1] if i else plan.get("previous", []))}
        end = starts[i + 1] if i + 1 < len(starts) else duration
        u = min(1, max(0, (t - starts[i]) / max(0.01, min(0.85, (end - starts[i]) * 0.65))))
        u = u * u * (3 - 2 * u)
        image = backdrop.copy()
        draw = ImageDraw.Draw(image)
        for obj in board[i]:
            x, y = SLOTS[obj["slot"]]
            prior = previous.get(obj["id"])
            px, py = SLOTS[prior["slot"]] if prior else (x, y + 16)
            lift = 12 * math.sin(math.pi * u) if px != x else 0
            _prop(draw, obj, px + (x - px) * u, py + (y - py) * u - lift)
        return image

    return encode_frames(path, (w, h), target, duration, frame)
