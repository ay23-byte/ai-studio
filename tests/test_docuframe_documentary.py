import json

import pytest

from tools import docuframe_documentary as pipeline


def test_doctor_requires_optional_local_voice(monkeypatch):
    report = {
        "checks": [
            {
                "name": "local voice (kokoro-onnx)",
                "optional": True,
                "ok": False,
                "detail": "missing",
                "fix": "install voice extra",
            }
        ]
    }
    monkeypatch.setattr(pipeline, "run", lambda *args, **kw: json.dumps(report))
    with pytest.raises(ValueError, match="install voice extra"):
        pipeline.doctor()


def test_duration_limit_precedes_dependencies(tmp_path):
    with pytest.raises(ValueError, match="30 minutes"):
        pipeline.produce(tmp_path / "film", "echo", 31, "hi", tmp_path / "skill", False)


def test_resume_after_interrupted_chunk_render(tmp_path, monkeypatch):
    project = tmp_path / "echo"
    skill = tmp_path / "SKILL.md"
    skill.write_text("test")
    calls = []

    def runner(*args, **kwargs):
        cmd = args[1]
        calls.append(cmd)
        if cmd == "doctor":
            return json.dumps({"checks": [{"name": "local voice (kokoro-onnx)", "ok": True}]})
        if cmd == "new":
            project.mkdir()
            for name in ("film", "script", "facts"):
                (project / f"{name}.json").write_text("{}")
        if cmd == "exec":
            for name in ("film", "script", "facts"):
                (project / f"{name}.json").write_text('{"title":"Echo"}')
        if cmd == "narration":
            audio = project / "audio"
            audio.mkdir()
            (audio / "timing.json").write_text('{"total_duration":30}')
            (audio / "narration.m4a").touch()
        if cmd == "render" and calls.count(cmd) == 1:
            raise RuntimeError("interrupted")
        if cmd == "package":
            out = project / "out"
            yt = out / "youtube"
            yt.mkdir(parents=True)
            for path in (
                yt / "titles.txt",
                yt / "description.txt",
                out / "captions.srt",
                out / "echo_16x9.mp4",
            ):
                path.write_text("fixture")
            (out / "manifest.json").write_text(
                json.dumps({"chapters": [], "duration_s": 30, "outputs": {"out/echo_16x9.mp4": {}}})
            )

    monkeypatch.setattr(pipeline, "run", runner)
    with pytest.raises(RuntimeError, match="interrupted"):
        pipeline.produce(project, "echo", 1, "hi", skill, False)
    receipt = pipeline.produce(project, "echo", 1, "hi", skill, True)
    assert receipt["video"] == str(project / "out/echo_16x9.mp4")
    assert calls.count("new") == calls.count("exec") == calls.count("narration") == 1
    assert calls.count("render") == 2
