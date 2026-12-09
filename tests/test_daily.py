"""Scheduled runner guards: QA gate before upload, freshness watchdog."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from studio import config, daily, db, qa
from studio.db import init_db, save_video, update_video


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Temp DB + output dir, and no Telegram traffic."""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "db" / "studio.sqlite")
    monkeypatch.setattr(db, "_SCHEMA_READY", False)
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(daily, "send", lambda *a, **k: None)
    (tmp_path / "db").mkdir(parents=True, exist_ok=True)
    init_db()


def _built_video(tmp_path: Path, title: str = "Test video") -> tuple[int, Path]:
    path = tmp_path / "out" / "video.mp4"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * 64)
    job = save_video(title, "shorts", "hindi", "finance", {"title": title})
    update_video(job, video_path=str(path), status="built")
    return job, path


def _set_created_at(job: int, hours_ago: int) -> None:
    with sqlite3.connect(config.DB_PATH) as conn:
        conn.execute(
            "UPDATE videos SET created_at = datetime('now', ?) WHERE id = ?",
            (f"-{hours_ago} hours", job),
        )


# --------------------------------------------------------------------------- #
# QA gate
# --------------------------------------------------------------------------- #
def test_upload_blocked_when_qa_fails(tmp_path, monkeypatch):
    job, _ = _built_video(tmp_path)
    report = qa.QAReport(
        path=tmp_path / "out" / "video.mp4",
        checks=[qa.Check("audio level", False, "silent: -91.0 dBFS")],
    )
    monkeypatch.setattr(qa, "inspect_video", lambda *a, **k: report)

    assert daily.upload_latest() is False
    from studio.db import get_video

    assert "FAIL" in (get_video(job)["notes"] or "")


def test_upload_blocked_skips_google_import(tmp_path, monkeypatch):
    """The gate runs before any YouTube client is constructed."""
    _built_video(tmp_path)
    report = qa.QAReport(path=tmp_path / "x.mp4", checks=[qa.Check("duration", False, "0s")])
    monkeypatch.setattr(qa, "inspect_video", lambda *a, **k: report)
    import studio.publishing as publishing

    def explode(*args, **kwargs):
        raise AssertionError("upload must not be reached")

    monkeypatch.setattr(publishing, "upload", explode)
    assert daily.upload_latest() is False


def test_invalid_youtube_oauth_fails_cleanly_without_marking_video_uploaded(
    tmp_path, monkeypatch
):
    import studio.publishing as publishing
    from studio.db import get_video
    from studio.publishing import YouTubeAuthError

    job, video = _built_video(tmp_path)
    monkeypatch.setattr(
        qa,
        "inspect_video",
        lambda *a, **k: qa.QAReport(
            path=video,
            checks=[qa.Check("audio/video", True, "ok")],
            duration=12.0,
            mean_volume_db=-18.0,
        ),
    )
    monkeypatch.setattr(
        publishing,
        "upload",
        lambda *a, **k: (_ for _ in ()).throw(
            YouTubeAuthError("replace YT_REFRESH_TOKEN; no video was uploaded")
        ),
    )
    notifications = []
    monkeypatch.setattr(daily, "send", lambda message: notifications.append(message))

    assert daily.upload_latest() is False
    assert get_video(job)["youtube_id"] is None
    assert any("replace YT_REFRESH_TOKEN" in message for message in notifications)


def test_post_upload_scope_error_is_success_and_never_retries_upload(tmp_path, monkeypatch):
    import studio.publishing as publishing
    from studio.db import get_video

    job, video = _built_video(tmp_path)
    monkeypatch.setattr(
        qa,
        "inspect_video",
        lambda *a, **k: qa.QAReport(
            path=video,
            checks=[qa.Check("audio/video", True, "ok")],
            duration=12.0,
            mean_volume_db=-18.0,
        ),
    )
    uploads = []

    def fake_upload(*args, **kwargs):
        uploads.append(True)
        return "already-uploaded-id"

    monkeypatch.setattr(publishing, "upload", fake_upload)
    monkeypatch.setattr(publishing, "wait_processed", lambda video_id: "status_unavailable")
    monkeypatch.setattr(
        publishing,
        "add_to_playlist",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("skip optional playlist call")),
    )
    monkeypatch.setattr(
        publishing,
        "post_comment",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("skip optional comment call")),
    )
    notifications = []
    monkeypatch.setattr(daily, "send", lambda *a, **k: notifications.append(a[0]))

    assert daily.upload_latest() is True
    saved = get_video(job)
    assert saved["youtube_id"] == "already-uploaded-id"
    assert saved["status"] == "uploaded"
    assert any("processing status: status_unavailable" in message for message in notifications)
    assert daily.upload_latest() is False
    assert len(uploads) == 1


def test_missing_file_is_recorded(tmp_path):
    job = save_video("gone", "shorts", "hindi", "finance", {})
    update_video(job, video_path=str(tmp_path / "missing.mp4"))
    assert daily.upload_latest() is False
    from studio.db import get_video

    assert "missing" in (get_video(job)["notes"] or "")


# --------------------------------------------------------------------------- #
# freshness watchdog
# --------------------------------------------------------------------------- #
def test_freshness_fails_without_uploads():
    assert daily.check_freshness(26) is False


def test_freshness_passes_for_recent_upload(tmp_path):
    job, _ = _built_video(tmp_path)
    update_video(job, youtube_id="abc123")
    assert daily.check_freshness(26) is True


def test_freshness_fails_for_stale_upload(tmp_path):
    job, _ = _built_video(tmp_path)
    update_video(job, youtube_id="abc123")
    _set_created_at(job, 40)
    assert daily.check_freshness(26) is False


def test_freshness_tolerates_rows_without_ids(tmp_path):
    _built_video(tmp_path)
    assert daily.check_freshness(26) is False


def test_explicit_upload_rejects_music_only_short(tmp_path, monkeypatch):
    from argparse import Namespace

    from studio.cli import cmd_upload
    job, video = _built_video(tmp_path)
    update_video(job, script_json='{"_render":{"audible_narration":false}}')
    def mixed_track(path, *, kind):
        assert kind == "shorts"
        return qa.QAReport(path=video, checks=[qa.Check("audio level", True, "music")])
    monkeypatch.setattr(qa, "inspect_video", mixed_track)
    assert cmd_upload(Namespace(id=job)) == 1
    assert "isolated narration" in db.get_video(job)["notes"]


def test_explicit_upload_of_completed_job_does_not_consume_queue(tmp_path, monkeypatch):
    from argparse import Namespace

    from studio.cli import cmd_upload
    job, _ = _built_video(tmp_path)
    update_video(job, youtube_id="existing-id")
    _built_video(tmp_path, title="A different video")
    monkeypatch.setattr(qa, "inspect_video", lambda *a, **k: pytest.fail("wrong job"))
    assert cmd_upload(Namespace(id=job)) == 0


def test_public_release_retry_checks_same_id_and_queue_receipt(tmp_path, monkeypatch):
    import json

    import studio.publishing as publishing

    job, _ = _built_video(tmp_path)
    monkeypatch.setattr(config, "TOPICS_PATH", tmp_path / "queue.json")
    monkeypatch.setattr(config, "PRIVACY", "public")
    monkeypatch.setattr(config, "PUBLISH_AT_IST", "")
    monkeypatch.setenv("SKIP_QA", "1")
    daily.save_topics([{"topic": "book"}, {"topic": "map"}])
    update_video(job, script_json=json.dumps({"_queue_topic": "book"}))
    uploads = []
    monkeypatch.setattr(publishing, "upload", lambda *a, **k: uploads.append(job) or "video-id")
    states = iter(["visibility_private", "ok"])
    monkeypatch.setattr(publishing, "wait_processed", lambda vid, **kwargs: next(states))
    assert not daily.upload_latest(job)
    assert daily.load_topics() == [{"topic":"book","done":True,"youtube_id":"video-id"},{"topic":"map"}]
    assert db.get_video(job)["status"] == "release_unconfirmed"
    assert daily.check_freshness(public_shorts=True)
    assert db.get_video(job)["status"] == "published"
    assert uploads == [job]


def test_queue_preview_does_not_consume_topic(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TOPICS_PATH", tmp_path / "queue.json")
    daily.save_topics([{"title":"Waiting"}])
    monkeypatch.setenv("QUEUE_RELEASE","true")
    monkeypatch.setattr(daily, "build_topic", lambda *a, **k: tmp_path / "preview.mp4")
    assert daily.main(["--format","shorts"]) == 0
    assert not daily.load_topics()[0].get("done")


def test_watchdog_excludes_private_uploads(tmp_path):
    job, _ = _built_video(tmp_path)
    update_video(job, youtube_id="private", status="uploaded")
    assert not daily.check_freshness(public_shorts=True)
