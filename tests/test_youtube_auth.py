"""YouTube OAuth refresh/scope failures are safe and actionable."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials

from studio import config
from studio.publishing.youtube import (
    YouTubeAuthError,
    _creds,
    upload,
    wait_processed,
)


def _set_oauth_config(monkeypatch):
    monkeypatch.setattr(config, "YT_CLIENT_ID", "client-id.apps.googleusercontent.com")
    monkeypatch.setattr(config, "YT_CLIENT_SECRET", "client-secret-value")
    monkeypatch.setattr(config, "YT_REFRESH_TOKEN", "private-refresh-token-value")


def test_invalid_grant_explains_refresh_token_rotation_without_leaking_secrets(monkeypatch):
    _set_oauth_config(monkeypatch)

    def invalid_grant(self, request):
        raise RefreshError("invalid_grant: Bad Request")

    monkeypatch.setattr(Credentials, "refresh", invalid_grant)

    with pytest.raises(YouTubeAuthError) as caught:
        _creds()

    message = str(caught.value)
    assert "invalid, revoked, or expired" in message
    assert "YT_REFRESH_TOKEN" in message
    assert "same OAuth client" in message
    assert "No video was uploaded" in message
    assert "private-refresh-token-value" not in message
    assert "client-secret-value" not in message


def test_other_refresh_errors_are_actionable_but_do_not_mislabel_as_invalid_grant(monkeypatch):
    _set_oauth_config(monkeypatch)

    def unavailable(self, request):
        raise RefreshError("temporarily unavailable")

    monkeypatch.setattr(Credentials, "refresh", unavailable)

    with pytest.raises(YouTubeAuthError) as caught:
        _creds()

    assert "Could not refresh YouTube OAuth credentials" in str(caught.value)
    assert "invalid, revoked, or expired" not in str(caught.value)


def test_missing_oauth_settings_are_reported_before_refresh(monkeypatch):
    monkeypatch.setattr(config, "YT_CLIENT_ID", "")
    monkeypatch.setattr(config, "YT_CLIENT_SECRET", "")
    monkeypatch.setattr(config, "YT_REFRESH_TOKEN", "")

    with pytest.raises(RuntimeError, match="YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN"):
        _creds()


class _InsufficientScope(Exception):
    def __init__(self):
        super().__init__("403 Insufficient Permission")
        self.resp = SimpleNamespace(status=403)
        self.content = b'{"error":{"message":"Insufficient Permission"}}'


def test_upload_does_not_require_read_scope_for_video_insert(tmp_path, monkeypatch):
    import studio.publishing.youtube as publishing

    video_path = tmp_path / "short.mp4"
    video_path.write_bytes(b"test video bytes")
    inserted = []

    class Request:
        def next_chunk(self, **kwargs):
            return None, {"id": "uploaded-video-id"}

    class Videos:
        def insert(self, **kwargs):
            inserted.append(kwargs)
            return Request()

    # There is intentionally no channels() or videos().list() method on this
    # client: youtube.upload permission alone must be sufficient for insert.
    client = SimpleNamespace(videos=lambda: Videos())
    monkeypatch.setattr(publishing, "_youtube", lambda: client)
    monkeypatch.setattr(publishing, "_publish_time", lambda: None)

    assert upload(video_path, "title", "description", []) == "uploaded-video-id"
    assert inserted[0]["body"]["status"]["privacyStatus"] == config.PRIVACY


def test_processing_refresh_error_is_best_effort_after_upload(monkeypatch):
    monkeypatch.setattr(
        "studio.publishing.youtube._youtube",
        lambda: (_ for _ in ()).throw(YouTubeAuthError("refresh failure")),
    )

    assert wait_processed("already-uploaded-id", max_wait=1) == "status_unavailable"


def test_processing_scope_error_is_best_effort_after_upload(monkeypatch):
    class VideoList:
        def execute(self):
            raise _InsufficientScope()

    youtube = SimpleNamespace(videos=lambda: SimpleNamespace(list=lambda **kwargs: VideoList()))
    monkeypatch.setattr("studio.publishing.youtube._youtube", lambda: youtube)

    assert wait_processed("already-uploaded-id", max_wait=1) == "status_unavailable"


@pytest.mark.parametrize("privacy,expected", [("private","visibility_private"),("public","ok")])
def test_public_release_checks_visibility(monkeypatch,privacy,expected):
    result={"items":[{"status":{"uploadStatus":"processed","privacyStatus":privacy}}]}
    videos=SimpleNamespace(list=lambda **kwargs: SimpleNamespace(execute=lambda:result))
    monkeypatch.setattr("studio.publishing.youtube._youtube",lambda:SimpleNamespace(videos=lambda:videos))
    assert wait_processed("id",max_wait=1,require_public=True)==expected


@pytest.mark.parametrize("listed,video,expected", [
    (False, "saved-id", "ok"),
    (True, "saved-id", "visibility_unlisted"),
    (None, "saved-id", "status_unavailable"),
    (False, "other-id", "status_unavailable"),
])
def test_signed_out_watch_state_requires_matching_positive_evidence(monkeypatch, listed, video, expected):
    import json

    from studio.publishing import youtube

    player = {"videoDetails":{"videoId":video,"isPrivate":False},
              "playabilityStatus":{"status":"OK"},
              "microformat":{"playerMicroformatRenderer":{"isUnlisted":listed}}}
    response = SimpleNamespace(text="var ytInitialPlayerResponse = " + json.dumps(player) + ";",
                               raise_for_status=lambda: None)
    monkeypatch.setattr(youtube.requests, "get", lambda *a, **kw: response)
    assert youtube._public_watch_state("saved-id", 5) == expected


def test_upload_only_grant_can_confirm_public_short(monkeypatch):
    from studio.publishing import youtube

    def denied(**kwargs):
        raise _InsufficientScope()

    monkeypatch.setattr(youtube, "_youtube", lambda: SimpleNamespace(videos=lambda: SimpleNamespace(list=denied)))
    monkeypatch.setattr(youtube, "_public_watch_state", lambda vid, timeout: "ok" if vid=="saved-id" else "wrong")
    assert wait_processed("saved-id", max_wait=2, require_public=True) == "ok"
