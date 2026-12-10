# Generate a documentary from one topic

Use this optional Python entry point on a runner with FFmpeg, ffprobe, Python 3.10+ and an authenticated Codex CLI with live web search. Keep the project directory on persistent storage so retries can reuse audio and completed render chunks. Run one producer per project directory at a time.

Install the tested upstream revision into a dedicated virtual environment. Editable installation keeps the upstream skill, references, templates and styles accessible.

```bash
git clone https://github.com/moiensaboohi/docuframe.git ../docuframe
git -C ../docuframe checkout b984cd46c5d2c8f5e72e4395c2e106ddcab65952
python -m venv .venv-docuframe
source .venv-docuframe/bin/activate
python -m pip install -e '../docuframe[voice]'
```

From the AI Studio repository root:

```bash
python tools/docuframe_documentary.py ../films/mountain-echo \
  --topic 'Why does a hiker hear an echo from a cliff?' \
  --minutes 5 --language hi \
  --skill ../docuframe/skills/docuframe/SKILL.md
```

Codex researches and writes the project files. Docuframe voices, times, draws with Skia, renders and packages the film. The doctor checks the runtime and the Kokoro package. The preflight loads the local voice catalog before project creation and may download model files on first use. The requested length is a target. The orchestrator enforces the 30-minute ceiling against the narration before rendering.

To continue an interrupted production, repeat the same command with `--resume`. To shorten an already authored film, edit the script and corresponding storyboard beats before resuming. Put a different topic in its own directory.

The command prints a JSON receipt to stdout and saves it to `out/production.json`. Progress goes to stderr. The receipt includes the MP4, SRT, storyboard, package directory, title options, description, chapter timestamps and upstream manifest. The upstream packager includes a chapter block in the description when enough suitably spaced chapters exist. Publication is a separate action.

## Photographs

Code-drawn beats carry the story on their own; add photographs when the film should show real subjects. Drop the images into `assets/photos/` and list them in `photos.json`:

```json
{"grade": "auto", "photos": [
  {"id": "P01", "file": "P01.jpg", "kind": "photo", "what": "Taj Mahal, Agra",
   "license": "CC-BY-4.0", "credit": "Wikimedia Commons"}
]}
```

Reference them from `film.json` beats. Every used photo needs `license` and `credit` — `docuframe check` fails the run otherwise (both land in the YouTube description's image credits); set `"placeholder": true` for throwaway test images. `docuframe archive` can fetch `commons` entries and record their licences where the network allows it.

```json
{"line": 8, "scene": "photo", "photo": "P01", "label": "ताजमहल, आगरा",
 "at": "शाहजहाँ", "source": "Wikimedia Commons"}
```

`at` anchors the photo to a word in that line's narration; leave it off to show the photo at the line start. When two beats share one line, give each a distinct `at` (or line) — identical anchors leave a beat with zero screen time and the post-render check fails it as a blank frame. The orchestrator runs `docuframe assets` whenever `photos.json` exists, which grades every photo into the style's look and generates the board textures.
