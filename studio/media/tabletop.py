"""A procedural tabletop set with animated instruments, paper and ink."""

import math
import random
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

TAU = math.tau
PAPER = (218, 195, 148)


def smooth(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


@lru_cache(maxsize=12)
def font(size):
    try:
        return ImageFont.truetype("DejaVuSerif.ttf", size)
    except OSError:
        return ImageFont.load_default()


@lru_cache(maxsize=4)
def desk(size):
    w, h = size
    y, x = np.mgrid[:h, :w]
    rng = np.random.default_rng(82)
    grain = x + 0.13 * y + 9 * np.sin(y / 185 + x / 57) + 3 * np.sin(y / 97 + x / 33)
    light = np.exp(-((x / w - 0.31) ** 2 * 2 + (y / h - 0.29) ** 2 * 5))
    wood = 8 * np.sin(grain / 4) + 4 * np.sin(grain * 1.8) + rng.normal(0, 2, size=(h, w))
    rgb = np.stack(
        [
            base + gain * light + wood * factor
            for base, gain, factor in [(22, 81, 0.65), (17, 48, 0.43), (16, 30, 0.31)]
        ],
        axis=-1,
    )
    canvas = Image.fromarray(np.uint8(np.clip(rgb, 0, 255)))
    # Peripheral set dressing leaves an uninterrupted band for spoken captions.
    chart_corner = (
        paper(True)
        .resize((round(w * 0.62), round(w * 0.45)))
        .rotate(16, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(0, 0, 0))
    )
    mask = chart_corner.convert("L").point(lambda n: 255 if n else 0)
    canvas.paste(chart_corner, (-round(w * 0.24), -round(w * 0.27)), mask)
    trim = Image.new("RGBA", (320, 54))
    detail = ImageDraw.Draw(trim)
    detail.rounded_rectangle((0, 0, 319, 48), 4, fill="#9a7948", outline="#c8a367", width=2)
    for tick in range(0, 320, 4):
        detail.line((tick, 2, tick, 15 if tick % 20 == 0 else 8), fill="#56442f", width=1)
    trim = trim.rotate(-29, Image.Resampling.BICUBIC, expand=True)
    canvas.paste(trim, (round(w * 0.82), round(h * 0.08)), trim)
    return canvas


def ring(draw, radius, color, width=1):
    draw.ellipse(
        (240 - radius, 240 - radius, 240 + radius, 240 + radius), outline=color, width=width
    )


def point(angle, radius):
    return (240 + math.sin(angle) * radius, 240 - math.cos(angle) * radius)


@lru_cache(maxsize=1)
def dial():
    im = Image.new("RGBA", (480, 480))
    d = ImageDraw.Draw(im)
    for r in range(191, 0, -1):
        bevel = 0.55 + 0.32 * math.cos((191 - r) * 0.51)
        color = tuple(int(k * bevel) for k in (232, 184, 108)) if r > 169 else (33, 49, 48)
        d.ellipse((240 - r, 240 - r, 240 + r, 240 + r), fill=color)
    for r in (75, 117, 148, 161, 167):
        ring(d, r, "#aa936b")
    for i in range(120):
        a = TAU * i / 120
        d.line([point(a, 163), point(a, 149 if i % 5 == 0 else 157)], fill="#eedbb0", width=2)
    for i in range(8):
        a = i * TAU / 8
        tip = point(a, 110 if i % 2 == 0 else 83)
        for sign, color in [(-1, "#a28658"), (1, "#e4c897")]:
            d.polygon([(240, 240), point(a + sign * 0.57, 28), tip], fill=color)
    for i, name in enumerate("NESW"):
        d.text(point(i * TAU / 4, 134), name, anchor="mm", font=font(22), fill="#e5d9b9")
    return im


def compass(u):
    im = dial().copy()
    d = ImageDraw.Draw(im)
    a = -0.84 + 1.58 * (1 - math.exp(-5 * u) * math.cos(9 * u))
    for tip, colors in [
        (point(a, 132), ("#973e30", "#dc7954")),
        (point(a + math.pi, 112), ("#87887a", "#d7d2b8")),
    ]:
        for side, color in zip((-1, 1), colors):
            d.polygon([(240, 240), point(a + side * math.pi / 2, 12), tip], fill=color)
    for r, c in [(13, "#56452c"), (10, "#be995b"), (5, "#e5c791")]:
        d.ellipse((240 - r, 240 - r, 240 + r, 240 + r), fill=c)
    return im


@lru_cache(maxsize=2)
def paper(map_sheet):
    w, h = (400, 288) if map_sheet else (171, 260)
    rng = np.random.default_rng(91)
    y, x = np.mgrid[:h, :w]
    noise = rng.normal(0, 2.3, (h, w)) + 3 * np.sin(x / 16 + y / 39)
    edge = np.minimum(np.minimum(x, w - 1 - x), np.minimum(y, h - 1 - y))
    age = noise - 20 * np.exp(-edge / 8)
    im = Image.fromarray(np.uint8(np.clip(np.array(PAPER) + age[:, :, None], 0, 255)))
    d = ImageDraw.Draw(im)
    if map_sheet:
        for cx, cy in [(0, 55), (315, 16), (205, 285)]:
            for r in range(9, 158, 7):
                pts = []
                for n in range(121):
                    a = TAU * n / 120
                    k = r * (1 + 0.15 * math.sin(3 * a + 0.8) + 0.085 * math.cos(5 * a + r / 140))
                    pts.append((cx + k * math.cos(a), cy + 0.68 * k * math.sin(a)))
                d.line(pts, fill="#a99a72", width=1)
        d.rectangle((7, 7, w - 8, h - 8), outline="#8c7856")
    else:
        rand = random.Random(17)
        d.rectangle((14, 18, w - 14, h - 18), outline="#af9669")
        for j in range(16):
            xx = 24
            while xx < w - 33:
                length = rand.randint(4, 16)
                yy = 48 + j * 11
                d.line((xx, yy, xx + length, yy), fill="#897452", width=2)
                xx += length + 4
        d.rectangle((24, 28, 56, 34), fill="#9c4836")
    return im


def manuscript(u):
    im = Image.new("RGBA", (480, 480))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((53, 109, 426, 385), radius=8, fill="#493128", outline="#b28854", width=3)
    for j in range(10, 0, -1):
        d.rectangle((64, 106 + j, 414, 365 + j), fill=(171 + j * 3, 146 + j * 3, 110 + j * 3))
    sheet = paper(False)
    im.paste(sheet, (68, 105))
    im.paste(sheet, (240, 105))
    # Project narrow strips around the spine. Their height changes as the leaf lifts.
    theta = math.pi * smooth(u)
    for k in range(0, 170, 3):

        def edge(s):
            a = theta + 0.28 * math.sin(theta) * s / 171
            return (240 + s * math.cos(a), 105 - 0.31 * s * math.sin(a))

        x, y = edge(k)
        x2, _ = edge(k + 3)
        strip = sheet.crop((k, 0, k + 3, 260)).resize((max(1, math.ceil(abs(x2 - x))), 260))
        if theta > math.pi / 2:
            strip = strip.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        im.paste(strip, (round(min(x, x2)), round(y)))
    return im


def chart(u):
    im = Image.new("RGBA", (480, 480))
    im.paste(paper(True), (40, 96))
    d = ImageDraw.Draw(im)
    path = [(83, 307), (142, 278), (188, 289), (220, 242), (282, 229), (316, 184), (383, 165)]
    pos = smooth(u) * (len(path) - 1)
    i = min(len(path) - 2, int(pos))
    a, b = path[i : i + 2]
    tip = tuple(a[k] + (b[k] - a[k]) * (pos - i) for k in range(2))
    d.line([*path[: i + 1], tip], fill="#974332", width=5)
    for x, y in [path[0], tip]:
        d.ellipse((x - 6, y - 6, x + 6, y + 6), fill="#643c30", outline="#ecd5a1", width=2)
    return im


def hourglass(u):
    im = Image.new("RGBA", (480, 480))
    d = ImageDraw.Draw(im)
    for x in (151, 323):
        d.rectangle((x, 95, x + 7, 358), fill="#8e6842")
        d.line((x + 2, 98, x + 2, 355), fill="#dfbb78", width=2)
    for sign in (-1, 1):
        rim = 240 + sign * 119
        sides = [
            (240 + dx, 240 + sign * dy)
            for dx, dy in [
                (-66, 119),
                (-62, 86),
                (-46, 56),
                (-5, 6),
                (5, 6),
                (46, 56),
                (62, 86),
                (66, 119),
            ]
        ]
        d.polygon(sides, fill=(132, 164, 161, 115))
        d.line(sides, fill="#c5c7b4", width=3)
        d.ellipse((139, rim - 11, 341, rim + 11), fill="#745337", outline="#ccab70", width=4)
    remaining = 1 - smooth(u)
    sand = math.sqrt(remaining) * 75
    d.polygon(
        [(240, 233), (240 - sand * 0.72, 233 - sand), (240 + sand * 0.72, 233 - sand)],
        fill="#d5ad6e",
    )
    d.line((240, 242, 240, 347), fill="#e3be83", width=2)
    d.polygon([(177, 350), (240, 344 - 45 * smooth(u)), (303, 350)], fill="#d9b780")
    return im


def threads(u):
    """Wind two contrasting strands together between a pair of brass pins."""
    im = Image.new("RGBA", (480, 480))
    d = ImageDraw.Draw(im)
    for x in (63, 417):
        for radius, color in [(21, "#4d3929"), (18, "#a37e46"), (14, "#d1b47b"), (9, "#816238")]:
            d.ellipse((x - radius, 240 - radius, x + radius, 240 + radius), fill=color)
    for j in range(177):
        segments = []
        for strand in (0, 1):
            pts = []
            for k in (j, j + 1):
                t = k / 177
                a = TAU * t * (1 + 2.2 * smooth(u)) + math.pi * strand
                pts.append((63 + 354 * t, 240 + math.sin(a) * math.sin(math.pi * t) * 48))
            segments.append((math.cos(a), pts, strand))
        for _, pts, strand in sorted(segments):
            d.line(pts, fill=("#694431", "#333e3e")[strand], width=12)
            d.line(pts, fill=("#d19b61", "#83ac9e")[strand], width=7)
            if j % 3:
                d.line([(x, y - 2) for x, y in pts], fill=("#f5cb8d", "#bdd8bf")[strand], width=2)
    return im


INSTRUMENTS = {
    "threads": threads,
    "compass": compass,
    "map": chart,
    "book": manuscript,
    "hourglass": hourglass,
}


def stage_size(target):
    scale = min(1, 960 / max(target))
    return tuple(max(2, round(n * scale / 2) * 2) for n in target)


def place(canvas, sprite, center, width):
    size = max(2, round(width))
    prop = sprite.resize((size, size), Image.Resampling.LANCZOS)
    x, y = round(center[0] - size / 2), round(center[1] - size / 2)
    shadow = prop.getchannel("A").filter(ImageFilter.GaussianBlur(max(1, size / 55)))
    canvas.paste(
        (17, 12, 10),
        (x + size // 50, y + size // 34, x + size // 50 + size, y + size // 34 + size),
        shadow,
    )
    canvas.paste(prop, (x, y), prop)
