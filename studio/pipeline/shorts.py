"""Build a vertical 9:16 YouTube Short from a scene-based script."""

from __future__ import annotations

import json
import os
import random
from pathlib import Path

from studio import config, qa
from studio.artifacts import atomic_path, output_path
from studio.db import update_video
from studio.logs import get_logger
from studio.media import thumbnails
from studio.media.animation import scene_plan
from studio.media.editor_shorts import render as render_shorts
from studio.pipeline.captions import align_caption, make_ass_shorts
from studio.pipeline.shorts_storyboard import plan_boards
from studio.voice import SpeechChunk, synthesize

log = get_logger(__name__)

TAIL = 0.6
DISCLAIMER_CATEGORIES = {"finance", "markets", "money"}
CTA = "Roz ek naya video  •  Follow karo"


def pick_music() -> Path | None:
    files = list(config.MUSIC_DIR.glob("*.mp3")) + list(config.MUSIC_DIR.glob("*.wav"))
    return random.choice(files) if files else None


def local_clips() -> list[Path]:
    if not config.CLIPS_DIR.exists():
        return []
    files = [p for p in config.CLIPS_DIR.iterdir()
             if p.suffix.lower() in (".mp4", ".mov", ".webm")]
    random.shuffle(files)
    return files


def resolve_profile(explicit: str | None) -> str:
    """Shorts default to the `fast` profile unless VOICE_PROFILE is set."""
    return explicit or (config.VOICE_PROFILE if os.getenv("VOICE_PROFILE") else "fast")


def build_shorts(
    script: dict,
    job_id: int,
    build_dir: Path | None = None,
    *,
    engine: str | None = None,
    profile: str | None = None,
    voice_reference: str | Path | None = None,
    device: str | None = None,
) -> Path:
    """Render a Short and return the output path."""
    config.ensure_directories()
    build_dir = Path(build_dir or (config.BUILD_DIR / f"job_{job_id}"))
    build_dir.mkdir(parents=True, exist_ok=True)

    scenes = [s for s in script.get("scenes", []) if s.get("spoken_text") or s.get("say") or s.get("caption")]
    if not scenes:
        raise ValueError("Script has no scenes with text")
    category = script.get("category", "")
    language = script.get("language") or "hindi"

    # 1. Voice — one chunk per scene, so span timings map exactly to visuals.
    chunks = [
        SpeechChunk(scene.get("spoken_text") or scene.get("say") or scene.get("caption", ""), f"scene{i}")
        for i, scene in enumerate(scenes)
    ]
    track = synthesize(
        chunks,
        build_dir=build_dir,
        language=language,
        engine=engine,
        profile=resolve_profile(profile),
        reference=voice_reference,
        device=device,
    )
    log.info("shorts job #%s: %.1fs of narration", job_id, track.duration)

    # 2. Visuals
    media = []
    boards = plan_boards(scenes, track)

    # 3. Captions and labels from the real sentence timings
    captions: list[tuple[float, float, str]] = []
    labels: list[tuple[float, float, str]] = []
    for index, scene in enumerate(scenes):
        tag = f"scene{index}"
        scene_timings = track.timings_for(tag)
        start, _ = track.span(tag) or (0.0, track.duration)
        if index in boards:
            previous = boards[index-1][-1] if index-1 in boards else []
            media.append({"type": "animation", "board": boards[index], "previous": previous,
                          "starts": [t.start-start for t in scene_timings]})
        else:
            media.append(scene_plan(scene, scene_timings, start, index, category))
        captions.extend(
            align_caption(scene.get("caption") or scene.get("say") or scene["spoken_text"], scene_timings)
        )
        label = scene.get("label", "")
        if label and scene_timings:
            start, end = scene_timings[0].start, scene_timings[-1].end
            labels.append((start, min(start + 2.4, end), label))

    ass_path = make_ass_shorts(
        captions,
        path=build_dir / "subs.ass",
        total=track.duration,
        hook=script.get("hook", ""),
        cta=CTA,
        labels=labels,
        disclaimer=category in DISCLAIMER_CATEGORIES,
        channel=config.CHANNEL_NAME,
        tail=TAIL,
    )

    # 4. Render
    spans = [track.span(f"scene{i}") or (0.0, track.duration) for i in range(len(scenes))]
    lens = [max(end - start, 0.8) for start, end in spans]
    cuts = [end for _, end in spans[:-1]]
    out = output_path("shorts", job_id)
    with atomic_path(out) as temp_out:
        render_shorts(media, lens, cuts, track.path, ass_path, track.duration,
                      temp_out, pick_music(), work_dir=build_dir)

    # 5. Thumbnail (best effort)
    thumb = None
    try:
        first = build_dir / "seg0.mp4"
        thumb = thumbnails.make_thumbnail(
            first,
            script.get("title", "Power Codex"),
            config.OUTPUT_DIR / f"shorts_{job_id}.jpg",
            channel=config.CHANNEL_NAME,
        )
    except Exception as exc:  # noqa: BLE001 - thumbnails are optional
        log.warning("thumbnail skipped: %s", exc)

    report = qa.inspect_video(out, expected_seconds=track.duration, kind="shorts")
    voice_level = qa.mean_volume_db(track.path)
    audible = track.engine != "silent" and voice_level is not None and voice_level > qa.MIN_MEAN_VOLUME_DB
    report.checks.append(qa.Check("isolated narration", audible, f"{track.engine}, {voice_level} dBFS"))
    review = {"job_id": job_id, "engine": track.engine, "profile": track.profile,
              "narration_dbfs": voice_level, "audible_narration": audible,
              "storyboard_scenes": len(boards), "total_scenes": len(scenes),
              "sentence_timings": [{"start": t.start, "end": t.end, "text": t.text} for t in track.timings],
              "qa": report.to_dict()}
    with atomic_path(out.with_suffix(".review.json")) as temp:
        temp.write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
    for check in report.checks:
        if not check.ok:
            log.warning("QA %s: %s (%s)", check.name, check.detail, "failed")
    if not report.ok:
        log.warning("QA gate found %d issue(s); upload will be blocked\n%s",
                    len(report.failures), report.summary())

    update_video(
        job_id,
        script_json=json.dumps({**script, "_render": {"audible_narration": audible}}, ensure_ascii=False),
        video_path=str(out),
        thumb_path=str(thumb) if thumb else None,
        notes=None if report.ok else report.summary(),
        status="done",
    )
    log.info("shorts job #%s done → %s", job_id, out)
    return out


__all__ = ["build_shorts", "pick_music", "local_clips"]
