# Squat Check
Side-view squat video -> pose tracking -> rep detection -> assessment against `skill/rules.yaml` (derived from the reference chapter; pages cited as reference pages 1-35).

## Run (Python 3.10-3.11)
    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    # optional, for AI-written summary: set ANTHROPIC_API_KEY (and optionally CLAUDE_MODEL)
    uvicorn app:app --port 8000
Open http://localhost:8000

## Env vars
ANTHROPIC_API_KEY (optional), CLAUDE_MODEL (optional, default claude-sonnet-4-6)

## Real vs mocked
Real: upload, MediaPipe pose tracking, rep/bottom detection, measurements, rule assessment, synchronized canvas overlay.
Estimated: BAR POSITION/PATH is inferred from the shoulder landmark (no bar detector). Knee joint is a proxy for patella top.
Not mocked: nothing. Manual: none. Untested at hand-off: author must verify on real videos.

## Change a rule
Edit `skill/rules.yaml` (tolerances, text, page cites) and upload again; no restart needed.
