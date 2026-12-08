"""Time script takeaways to the recorded voice and draw classic paper cards in ASS."""

from collections.abc import Sequence
from dataclasses import dataclass

from studio.voice.humanize import split_sentences
from studio.voice.types import Timing


@dataclass(frozen=True)
class Flashcard:
    start: float
    end: float
    text: str
    focus: bool


def valid_cards(value):
    if not isinstance(value, list):
        return []
    cards = {}
    for item in value:
        if not isinstance(item, dict):
            continue
        n, text, mode = item.get("sentence"), item.get("text"), item.get("mode", "alongside")
        if (
            type(n) is not int
            or n < 1
            or not isinstance(text, str)
            or mode not in ("alongside", "focus")
        ):
            continue
        text = " ".join(text.split())
        if text and len(text) <= 48:
            cards.setdefault(n, dict(sentence=n, text=text, mode=mode))
    return list(cards.values())


def plan_cards(scene, timings: Sequence[Timing], index):
    if not timings or scene.get("flashcards") == []:
        return []
    cues = [c for c in valid_cards(scene.get("flashcards")) if c["sentence"] <= len(timings)]
    if not cues:
        # Old scripts already carry display-language titles and labels. A short
        # complete clause also works for authored examples without either.
        text = scene.get("label") or scene.get("title")
        if not text:
            lines = split_sentences(
                scene.get("caption") or scene.get("narration") or timings[0].text
            )
            text = next((line for line in lines if len(line) <= 48), None)
            if text:
                n = lines.index(text) + 1
                if len(lines) != len(timings):
                    return []
        else:
            n = 1
        if not text or len(text) > 48:
            return []
        cues = [dict(sentence=n, text=text, mode="focus" if index % 3 == 2 else "alongside")]
    result = []
    for cue in cues:
        timing = timings[cue["sentence"] - 1]
        span = timing.end - timing.start
        # Let the action establish itself, then leave the frame before the next beat.
        hold = min(3.8, max(1.15, len(cue["text"]) / 13))
        duration = min(span, hold)
        if duration < max(0.8, len(cue["text"]) / 20):
            continue
        start = timing.start + min(0.6, max(0, span - duration) * 0.5)
        result.append(Flashcard(start, start + duration, cue["text"], cue["mode"] == "focus"))
    return result


def card_events(cards, width, height, stamp):
    portrait = height > width
    for card in cards:
        focus = card.focus
        cx = width // 2 if portrait or focus else round(width * 0.81)
        cy = round(height * ((0.38 if focus else 0.755) if portrait else (0.46 if focus else 0.52)))
        w = round(width * ((0.82 if focus else 0.79) if portrait else (0.55 if focus else 0.31)))
        h = round(height * ((0.145 if focus else 0.093) if portrait else (0.27 if focus else 0.17)))
        x, y = cx - w // 2, cy - h // 2
        r = 20
        # Cream stock, rounded corners and a dark offset shadow echo the original boards.
        outline = (
            f"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h - r} "
            f"b {w} {h} {w} {h} {w - r} {h} l {r} {h} b 0 {h} 0 {h} 0 {h - r} "
            f"l 0 {r} b 0 0 0 0 {r} 0"
        )
        prefix = f"Dialogue: 3,{stamp(card.start)},{stamp(card.end)},Card,,0,0,0,,"
        for dx, dy, color in [(4, 7, "1F2935"), (0, 0, "C9E8F6")]:
            yield (
                prefix
                + rf"{{\an7\pos({x + dx},{y + dy})\fad(110,140)\bord0\shad0\1c&H{color}&\p1}}"
                + outline
            )
        words = card.text.replace("\\", " ").replace("{", "(").replace("}", ")").split()
        lines = [" ".join(words)]
        if len(lines[0]) > 23 and len(words) > 1:
            cut = min(
                range(1, len(words)),
                key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))),
            )
            lines = [" ".join(words[:cut]), " ".join(words[cut:])]
        size = min(70 if focus else 50, int((w - 65) / max(1, max(map(len, lines))) * 1.35))
        yield prefix + rf"{{\an5\pos({cx},{cy})\fad(110,140)\fs{size}\q2}}" + r"\N".join(lines)
