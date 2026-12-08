import pytest

from studio.media import animation
from studio.media.tabletop import INSTRUMENTS, stage_size
from studio.pipeline import shorts_storyboard
from studio.voice.types import Timing, VoiceTrack


@pytest.mark.parametrize("name", sorted(INSTRUMENTS))
def test_action_changes_geometry_at_fixed_camera(name):
    render = INSTRUMENTS[name]
    assert render(0.12).tobytes() != render(0.67).tobytes()


@pytest.mark.parametrize("target", [(1080, 1920), (1920, 1080)])
def test_landscape_and_portrait_follow_sentence_clock(monkeypatch, target):
    def capture(path, size, output, duration, frame):
        assert size == stage_size(output)
        assert frame(1.5).size == size
        assert frame(0.5).tobytes() != frame(1.5).tobytes()

    monkeypatch.setattr(animation, "encode_frames", capture)
    animation.render_animation(None, target, 2, {"beats": [(0, "book"), (1, "map")]})


def test_explicit_instrument_survives_online_planning(monkeypatch, tmp_path):
    monkeypatch.setattr(shorts_storyboard.config, "GEMINI_API_KEY", "test")
    monkeypatch.delenv("STUDIO_OFFLINE", raising=False)
    track = VoiceTrack(tmp_path / "voice.wav", 2, [Timing(0, 2, "Look at the map.", "scene0")])
    assert shorts_storyboard.plan_boards([{"animation": "map"}], track) == {}
