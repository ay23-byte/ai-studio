from studio.content.samosa import samosa_pilot
from studio.media.storyboard import valid_board
from studio.pipeline import shorts_storyboard as planner
from studio.voice.types import Timing, VoiceTrack


def test_planner_checks_each_scene_against_measured_sentences(monkeypatch, tmp_path):
    track = VoiceTrack(
        path=tmp_path / "audio.wav",
        duration=4,
        timings=[
            Timing(0, 1, "A coin moves.", "scene0"),
            Timing(1, 2, "It arrives.", "scene0"),
            Timing(2, 4, "A plant grows.", "scene1"),
        ],
    )
    coin = {"id": "payment", "kind": "coin", "slot": 0}
    board = [[coin], [{**coin, "slot": 2}]]
    monkeypatch.setattr(planner.config, "GEMINI_API_KEY", "test")
    monkeypatch.delenv("STUDIO_OFFLINE", raising=False)

    def reply(prompt, **kwargs):
        assert "It arrives." in prompt
        return {"0": board, "1": [[coin, coin]]}

    monkeypatch.setattr(planner, "_ask_json", reply)
    assert planner.plan_boards([{}, {}], track) == {0: board}


def test_authored_example_runs_offline(monkeypatch, tmp_path):
    scene = samosa_pilot("hindi")["scenes"][0]
    track = VoiceTrack(
        path=tmp_path / "audio.wav",
        duration=4,
        timings=[Timing(i, i + 1, "line", "scene0") for i in range(4)],
    )
    monkeypatch.setenv("STUDIO_OFFLINE", "1")
    boards = planner.plan_boards([scene], track)
    assert valid_board(boards[0], 4)
    assert [sum(o["kind"] == "samosa" for o in beat) for beat in boards[0]] == [1, 2, 1, 1]
    assert boards[0][1][1] == boards[0][3][1]
