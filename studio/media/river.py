"""A fixed-camera, overhead river illustration animated on the narration clock."""

import math
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from studio.media.ffmpeg import require_ffmpeg

W, H = 540, 960
FPS = 30


def _channel(y):
    return 263 + 55 * math.sin(y / 144) + 28 * math.sin(y / 289)


def _landscape():
    rng = random.Random(19)
    image = Image.new("RGB", (W, H), "#17666d")
    draw = ImageDraw.Draw(image)
    for side in (-1, 1):
        edge = [
            (int(_channel(y) + side * (165 + 23 * math.sin(y / 84))), y)
            for y in range(-8, H + 9, 4)
        ]
        outside = 0 if side < 0 else W
        for inset, color in [
            (0, "#40938a"),
            (10, "#80b5a1"),
            (17, "#efda9e"),
            (28, "#c8b978"),
            (43, "#74916a"),
            (65, "#406958"),
        ]:
            curve = [(x + inset * side, y) for x, y in edge]
            draw.polygon([(outside, -8), *curve, (outside, H + 8)], fill=color)
        for _ in range(420):
            x, y = rng.choice(edge)
            x += side * rng.randint(22, 138)
            size = rng.randint(2, 10)
            draw.line(
                (x, y, x + side * size, y - size),
                fill=rng.choice(["#8fa37d", "#697c55", "#e3cc89"]),
                width=2,
            )
    for _ in range(700):
        y = rng.randrange(H)
        x = _channel(y) + rng.uniform(-140, 140)
        draw.line((x, y, x + 1, y + rng.randint(1, 7)), fill="#237078")
    for x, y, r in [
        (182, 411, 33),
        (157, 386, 13),
        (333, 681, 32),
        (365, 696, 14),
        (350, 701, 8),
        (373, 142, 21),
        (143, 840, 17),
    ]:
        draw.ellipse((x - r - 6, y - r / 2, x + r + 6, y + r), outline="#73afa1", width=2)
        pts = [
            (x - r, y),
            (x - r * 0.65, y - r * 0.66),
            (x + r * 0.32, y - r * 0.79),
            (x + r, y - r * 0.13),
            (x + r * 0.55, y + r * 0.49),
            (x - r * 0.6, y + r * 0.48),
        ]
        draw.polygon(pts, fill="#405350")
        draw.polygon([pts[0], pts[1], pts[2], (x + 2, y + 2)], fill="#a2a88c")
        draw.polygon([pts[2], pts[3], (x + 2, y + 2)], fill="#727e6c")
    return image


def _ease(value):
    u = max(0, min(1, value))
    return u * u * (3 - 2 * u)


def _frame(background, t, cues):
    fight, turn, steer, end = cues
    arrival = _ease(t / fight)
    pivot = _ease((t - turn) / (steer - turn))
    glide = _ease((t - steer) / (end - steer))
    x = 278 + 19 * arrival + 27 * pivot - 107 * glide
    y = 100 + 272 * arrival + 70 * pivot + 374 * glide
    struggle = fight <= t < turn
    if struggle:
        y += 4 * math.sin((t - fight) * 7)
    angle = math.pi * pivot + 0.28 * math.sin(glide * math.tau)
    image = background.copy()
    d = ImageDraw.Draw(image)
    for i in range(62):
        yy = (i * 89 + t * (42 + i % 24)) % (H + 50) - 25
        xx = _channel(yy) + ((i * 73) % 267 - 133)
        d.line([(xx, yy), (xx - 2, yy + 7), (xx - 1, yy + 16 + i % 13)], fill="#48908e", width=2)
        if i % 7 == 0:
            d.polygon(
                [(xx, yy), (xx + 7, yy + 4), (xx + 5, yy + 12), (xx - 2, yy + 7)], fill="#dfae58"
            )

    def point(a, b):
        return (
            x + a * math.cos(angle) - b * math.sin(angle),
            y + a * math.sin(angle) + b * math.cos(angle),
        )

    def shape(points, color):
        d.polygon([point(a, b) for a, b in points], fill=color)

    for side in (-1, 1):
        d.line(
            [point(side * u, v) for u, v in [(11, -53), (25, -24), (31, 19), (39, 51)]],
            fill="#85bdb1",
            width=2,
        )
    hull = [
        (0, -64),
        (13, -43),
        (21, -12),
        (19, 26),
        (10, 49),
        (0, 59),
        (-10, 49),
        (-19, 26),
        (-21, -12),
        (-13, -43),
    ]
    shape(hull, "#473d37")
    shape([(a * 0.86, b * 0.94) for a, b in hull], "#daa35d")
    shape([(a * 0.67, b * 0.83) for a, b in hull], "#934e37")
    for b in (-26, -14, 18, 30):
        d.line([point(-12, b), point(12, b)], fill="#edc07c", width=3)
    stroke = math.sin(7 * (t - fight)) if struggle else 0.42 * math.sin(2 * t)
    blade_y = 6 + stroke * 26
    if struggle:
        for i in range(5):
            phase = ((t - fight) * 1.12 + i * 0.2) % 1
            sx, sy = point(44 + phase * 17, blade_y + phase * 13)
            r = 1 + (1 - phase) * 2
            d.ellipse((sx - r, sy - r, sx + r, sy + r), fill="#d6e9cb")
    d.line([point(-5, -3), point(46, blade_y)], fill="#eed2a3", width=4)
    shape([(34, blade_y - 3), (49, blade_y - 2), (53, blade_y + 4), (39, blade_y + 4)], "#edb36b")
    shape(
        [
            (-10, -11),
            (5, -14),
            (13, -6),
            (18, -4 + stroke * 4),
            (15, 2 + stroke * 4),
            (7, 0),
            (9, 13),
            (-9, 15),
            (-14, 4),
        ],
        "#cf5738",
    )
    hat_x, hat_y = point(-1, -6)
    d.ellipse(
        (hat_x - 11, hat_y - 10, hat_x + 11, hat_y + 10), fill="#f5ce85", outline="#714c34", width=2
    )
    d.line((hat_x - 7, hat_y + 4, hat_x, hat_y - 5, hat_x + 7, hat_y + 4), fill="#c79555")
    return image


def render_river(path: Path, duration: float, starts: list[float]) -> Path:
    """Use four sentence starts for arrival, struggle, pivot and steering."""
    if len(starts) == 4 and 0 < starts[1] < starts[2] < starts[3] < duration:
        cues = (*starts[1:], duration)
    else:
        cues = (0.22 * duration, 0.50 * duration, 0.72 * duration, duration)
    background = _landscape()
    command = [
        require_ffmpeg(),
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        f"{W}x{H}",
        "-framerate",
        str(FPS),
        "-i",
        "-",
        "-vf",
        "scale=1080:1920:flags=bicubic,setsar=1",
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-video_track_timescale",
        "15360",
        str(path),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        assert encoder.stdin is not None
        with encoder.stdin as frames:
            for i in range(math.ceil(duration * FPS)):
                frames.write(_frame(background, i / FPS, cues).tobytes())
        if encoder.wait():
            raise subprocess.CalledProcessError(encoder.returncode, command)
    return path
