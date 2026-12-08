"""Stream Python-drawn frames to the production video encoder."""

import math
import subprocess

from studio.media.ffmpeg import require_ffmpeg

FPS = 30


def encode_frames(path, size, target, duration, frame):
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
        f"{size[0]}x{size[1]}",
        "-framerate",
        str(FPS),
        "-i",
        "-",
        "-vf",
        f"scale={target[0]}:{target[1]}:flags=bicubic,setsar=1",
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
                frames.write(frame(i / FPS).tobytes())
        if encoder.wait():
            raise subprocess.CalledProcessError(encoder.returncode, command)
    return path
