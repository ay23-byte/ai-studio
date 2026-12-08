"""Full render test (slow, opt-in with STUDIO_SLOW_TESTS=1).

It exercises the real ffmpeg path end to end with the silent engine, so no
model, network or GPU is required.
"""

from __future__ import annotations

import os

import pytest

from studio.media import ffmpeg
from studio.pipeline import build_shorts
from tests.conftest import requires_ffmpeg

SLOW = pytest.mark.skipif(
    os.getenv("STUDIO_SLOW_TESTS") != "1", reason="set STUDIO_SLOW_TESTS=1 to run"
)

SCRIPT = {
    "title": "Test Short",
    "hook": "Ye test hai",
    "category": "finance",
    "language": "hindi",
    "scenes": [
        {
            "say": "Kya aapne kabhi socha hai ki paise ki value kyun ghat jaati hai?",
            "caption": "Kya aapne kabhi socha hai ki paise ki value kyun ghat jaati hai?",
            "label": "Inflation",
            "image": "test scene",
        },
        {
            "say": "Aaj ek samosa das rupaye ka hai. Kuch saal baad pandrah ka ho sakta hai.",
            "caption": "Aaj ek samosa 10 rupaye ka hai. Kuch saal baad 15 ka ho sakta hai.",
            "label": "Example",
            "image": "test scene two",
        },
    ],
}


@SLOW
@requires_ffmpeg
def test_build_shorts_end_to_end(temp_config, monkeypatch, tmp_path):
    output = build_shorts(SCRIPT, 4242, build_dir=tmp_path / "build",
                          engine="silent", profile="fast")

    assert ",Card,," in (tmp_path / "build" / "subs.ass").read_text()
    assert output.is_file()
    assert output.stat().st_size > 100_000
    assert ffmpeg.duration(output) > 4
    assert (temp_config / "output" / "shorts_4242.jpg").is_file()


@SLOW
@requires_ffmpeg
def test_wu_wei_renders_without_external_media(temp_config, tmp_path, monkeypatch):
    from studio.content.demo_scripts import river_pilot
    from studio.validation import validate_shorts_script

    script = validate_shorts_script(river_pilot("hindi"))
    output = build_shorts(script, 42, build_dir=tmp_path / "river", engine="silent")
    assert ffmpeg.duration(output) > 5
    assert "Socho" in (tmp_path / "river" / "subs.ass").read_text(encoding="utf-8")


@SLOW
@requires_ffmpeg
def test_longform_animates_legacy_sections(temp_config, tmp_path):
    from studio.pipeline.longform import build_longform

    script = {"title": "A choice", "language": "english", "sections": [
        {"title": "Choices", "narration": "We have a choice. We can follow either path."},
        {"title": "Trade-offs", "narration": "Balance those options before deciding."},
    ]}
    build_dir = tmp_path / "wide"
    output = build_longform(script, 43, build_dir=build_dir, engine="silent")
    assert ffmpeg.duration(output) > 2
    assert ",Card,," in (build_dir / "subs.ass").read_text()
    assert ffmpeg.image_size(build_dir / "lseg0.mp4") == (1920, 1080)
    assert (build_dir / "lseg1.mp4").is_file()
