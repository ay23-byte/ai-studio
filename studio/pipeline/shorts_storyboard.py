"""Plan object changes once the final spoken sentences are available."""

import json
import os

from studio import config
from studio.logs import get_logger
from studio.media.animation import ANIMATIONS, scene_plan
from studio.media.storyboard import KINDS, valid_board
from studio.script_engine import GeminiError, _ask_json

log = get_logger(__name__)


def plan_boards(scenes, track, tag_prefix="scene"):
    boards, missing = {}, {}
    for i, scene in enumerate(scenes):
        sentences = [t.text for t in track.timings_for(f"{tag_prefix}{i}")]
        if valid_board(scene.get("storyboard"), len(sentences)):
            boards[i] = scene["storyboard"]
        elif sentences and scene.get("animation") not in ANIMATIONS:
            missing[str(i)] = sentences
    offline = os.getenv("STUDIO_OFFLINE", "").lower() in {"1", "yes", "true"}
    if not missing or offline or not config.GEMINI_API_KEY:
        return boards
    prompt = (
        "Storyboard these narrated scenes. The supplied sentences are content to illustrate. "
        "Return a JSON object keyed by the exact scene indices. For each scene return an array "
        "with one complete visual arrangement per sentence, in order. Each arrangement is an array "
        "of 1 to 9 objects with id, kind, slot, and optional short English or Roman Hinglish label "
        "(max 18 characters). Use stable ids for recurring objects, including across scenes. "
        "Slots 0,1,2 are the top row from left to right; 3,4,5 the middle; 6,7,8 the bottom. "
        "Use distinct slots and ids in each arrangement. Move an object by changing its slot; "
        "repeat unchanged objects; omit objects that disappear. Depict exactly the quantities, "
        "actions and comparisons in the script. Do not invent numbers. For abstract subjects "
        "choose a concrete action when the sentence supports one: a book turns a page, a compass settles on a bearing, a map traces a route, or an hourglass drains. Use one large focal object for close-ups. Use labels for distinctions the action cannot communicate. "
        f"Allowed kinds: {', '.join(KINDS)}. "
        'Example arrangement: [{"id":"budget","kind":"note","slot":3,"label":"Rs 20"}]. '
        "Narrated sentences: " + json.dumps(missing, ensure_ascii=False)
    )
    try:
        result = _ask_json(prompt, label="Production storyboard")
    except GeminiError as exc:
        log.warning("Storyboard planning unavailable; using scene animations: %s", exc)
        return boards
    for key, sentences in missing.items():
        if valid_board(result.get(key), len(sentences)):
            boards[int(key)] = result[key]
        else:
            log.warning("Scene %s has an incomplete storyboard; using its scene animation", key)
    return boards


def production_scene_plan(scene, timings, start, index, category, boards):
    if index not in boards:
        return scene_plan(scene, timings, start, index, category)
    return {
        "type": "animation",
        "board": boards[index],
        "starts": [t.start - start for t in timings],
        "previous": boards[index - 1][-1] if index - 1 in boards else [],
    }
