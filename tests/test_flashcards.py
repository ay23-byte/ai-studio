from studio.pipeline.flashcards import plan_cards
from studio.voice.types import Timing


def test_card_uses_its_sentence_and_leaves_room_for_action():
    timings = [Timing(1, 4, "One.", "sec1"), Timing(4.5, 10, "Two.", "sec1")]
    cue = {"sentence": 2, "text": "A change of course", "mode": "focus"}
    cards = plan_cards({"flashcards": [cue, cue]}, timings, 0)
    assert len(cards) == 1 and cards[0].focus
    assert 4.5 < cards[0].start < cards[0].end < 10
    assert plan_cards({"flashcards": [], "label": "unused"}, timings, 0) == []


def test_legacy_and_malformed_scripts_keep_working():
    timings = [Timing(8, 11, "A full sentence.", "scene1")]
    scene = {"label": "Waqt", "flashcards": [None, {"sentence": 10, "text": "wrong beat"}]}
    assert plan_cards(scene, timings, 2)[0].text == "Waqt"
    assert not plan_cards(scene, [Timing(8, 8.2, "Short.", "scene1")], 2)
