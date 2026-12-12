# Squat Check

Upload a side-view barbell squat video and get an annotated overlay plus per-rep feedback assessed against rules derived from the supplied reference chapter (cited as reference pages 1-35).

**Pipeline:** upload -> MediaPipe pose tracking -> rep and bottom detection -> assessment against `skill/rules.yaml` -> synchronized overlay and findings.

## Run locally (tested on Python 3.11, Windows)

```
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --port 8000
```

Open http://localhost:8000, choose a video, and click Analyse.

Limits: MP4/MOV/WEBM, up to 90 s and 100 MB. Film from the side, whole body in frame, camera fixed at hip height, good light, barbell visible. Several reps per video are supported.

Hosting: not deployed. Pose processing is CPU-heavy and was not practical to host within the time box.

## Environment variables (all optional)
- `ANTHROPIC_API_KEY`: enables an AI-written summary. Without it, a templated summary is shown.
- `CLAUDE_MODEL`: model for the summary (default `claude-sonnet-4-6`).

No secret values are stored in this repo.

## How the assessment works
- `skill/rules.yaml` is the document-derived skill. Each rule has a standard, source reference pages, a tolerance, and feedback text. Tolerances are marked `document` or `app_assumption`, and the UI labels results that depend on an assumption.
- Assessed from a side view: depth, back angle at the bottom, bar over mid-foot, vertical bar path, knee position relative to toes.
- Listed as not assessable from a side view (knee tracking, stance, eye gaze, bar-on-back position, grip, rack handling, hip drive), with the reason for each.
- Each result is `meets standard`, `does not meet standard` or `cannot assess`, with rep, timestamp/frame, measurement, explanation and uncertainty.

## Real vs estimated
- **Real:** upload, progress and errors, pose tracking, rep detection, measurements, rule assessment,