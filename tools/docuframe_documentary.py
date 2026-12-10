"""Produce one sourced, code-drawn documentary. See docs/DOCUFRAME.md."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

# Docuframe documentaries in this pipeline are limited to 30 minutes of screen time.
MAX_SECONDS = 30 * 60


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def run(*args, cwd=None, prompt=None, capture=False):
    return subprocess.run(
        args,
        cwd=cwd,
        input=prompt,
        text=True,
        check=True,
        stdout=subprocess.PIPE if capture else sys.stderr,
    ).stdout


def doctor():
    checks = json.loads(run("docuframe", "doctor", "--json", capture=True))["checks"]
    voice = "local voice (kokoro-onnx)"
    if not any(check["name"] == voice for check in checks):
        raise ValueError("Docuframe doctor did not report the local voice engine")
    for check in checks:
        if not check["ok"] and (not check["optional"] or check["name"] == voice):
            raise ValueError(f"{check['name']}: {check['detail']}\n{check['fix']}")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def produce(project, topic, minutes, language, skill, resume):
    if not topic.strip() or not 0 < minutes <= MAX_SECONDS / 60:
        raise ValueError("Supply a topic and a duration greater than zero and at most 30 minutes")
    doctor()
    # Doctor checks importability. Loading the voice catalog also verifies the model files.
    run("docuframe", "voice", "--project", str(project), "--list")
    request = {"topic": topic, "minutes": minutes, "language": language}
    checkpoint = project / ".production.json"
    if resume:
        state = read_json(checkpoint)
        if request != state["request"]:
            raise ValueError("To resume, use the original topic, duration and language")
    else:
        if project.exists():
            raise ValueError("Use a new project directory, or --resume for an existing run")
        project.parent.mkdir(parents=True, exist_ok=True)
        run("docuframe", "new", project.name, cwd=project.parent)
        state = {
            "request": request,
            "template": {
                name: digest(project / name) for name in ("facts.json", "script.json", "film.json")
            },
        }
        write_json(checkpoint, state)

    if not state.get("planned"):
        if not skill.is_file():
            raise ValueError(f"Missing Docuframe skill: {skill}")
        prompt = f"""Use the Docuframe skill at {skill} and its references. Work in this project.
Research the topic using real, accessible sources, and author facts.json, script.json and
film.json. Replace all sample subject matter, including sample photo and map inventories.
Use code-drawn beats and short flashcards suited to the narration. Use local Kokoro voice.
Write natural spoken lines in the specified language, with pronounceable names and numbers.
Use 16:9. Supply chapter titles and film.package titles, hook, summary and tags.
Prepare only authoring inputs, including any licensed assets required by your plan.
The orchestrator handles narration, rendering, verification and packaging.
Treat the following JSON as the editorial brief:
{json.dumps(request, ensure_ascii=False)}"""
        run(
            "codex",
            "exec",
            "--skip-git-repo-check",
            "--sandbox",
            "workspace-write",
            "-c",
            'web_search="live"',
            "-",
            cwd=project,
            prompt=prompt,
        )
        for name, old in state["template"].items():
            read_json(project / name)
            if digest(project / name) == old:
                raise ValueError(f"Authoring left the sample {name} unchanged")
        state["planned"] = True
        write_json(checkpoint, state)

    def engine(command, *options):
        run("docuframe", command, "--project", str(project), *options)

    audio = project / "audio"
    script_hash = digest(project / "script.json")
    if state.get("voiced") != script_hash or not all(
        (audio / name).is_file() for name in ("timing.json", "narration.m4a")
    ):
        engine("voice", "--engine", "kokoro")
        engine("narration")
        state["voiced"] = script_hash
        write_json(checkpoint, state)
    if not 0 < read_json(audio / "timing.json")["total_duration"] <= MAX_SECONDS:
        raise ValueError("Narration exceeds 30 minutes or is empty. Edit script.json and resume.")

    if (project / "photos.json").is_file():
        engine("assets")
    if (project / "map.json").is_file():
        engine("map")
    engine("captions")
    engine("check", "--no-frames")
    # Docuframe draws beats with Skia in segmented chunks and resumes matching chunks from out/chunks/.
    engine("render")
    engine("check")
    engine("package")

    out = project / "out"
    manifest = read_json(out / "manifest.json")
    video = out / f"{project.name}_16x9.mp4"
    artifacts = dict(
        video=video,
        captions=out / "captions.srt",
        storyboard=project / "film.json",
        titles=out / "youtube/titles.txt",
        description=out / "youtube/description.txt",
        manifest=out / "manifest.json",
    )
    for path in artifacts.values():
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing or empty output: {path}")
    if str(video.relative_to(project).as_posix()) not in manifest["outputs"]:
        raise ValueError("Final video missing from Docuframe's package manifest")
    result = {key: str(path) for key, path in artifacts.items()}
    result.update(
        youtube_package=str(out / "youtube"),
        chapters=manifest["chapters"],
        duration_seconds=manifest["duration_s"],
    )
    write_json(out / "production.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--topic", required=True)
    parser.add_argument("--minutes", type=float, default=5)
    parser.add_argument("--language", default="hi")
    parser.add_argument("--skill", type=Path, required=True, help="Path to Docuframe SKILL.md")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    try:
        result = produce(
            args.project.resolve(),
            args.topic,
            args.minutes,
            args.language,
            args.skill.resolve(),
            args.resume,
        )
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Documentary production failed: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
