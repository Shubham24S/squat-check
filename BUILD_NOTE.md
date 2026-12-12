# Squat Check: Build Note

## What it is
A local web app. The user uploads a side-view barbell squat video and gets an overlay synced to the video (tracked landmarks, estimated bar path, rep bottoms) and per-rep findings assessed against rules derived from the supplied reference chapter.

## Architecture
- **Backend:** FastAPI (`app.py`). Upload, background processing thread, status polling, result JSON.
- **Pose tracking:** MediaPipe Pose (CPU, model_complexity=1). The more visible body side (left/right) is chosen automatically. Landmarks used: ear, shoulder, hip, knee, ankle, heel, toe.
- **Rep detection:** smoothed hip height (Savitzky-Golay), peaks via `scipy.signal.find_peaks` with a prominence relative to torso length. Each peak is a rep bottom.
- **Skill:** `skill/rules.yaml`. Each rule has an id, source reference pages (reference pages 1-35 = combined PDF pages 4-38), the standard as stated in the document, a tolerance with its source (`document` or `app_assumption`), and feedback text. Seven criteria are listed as not assessable from a side view, with the reason. The file is re-read on every upload, so a rule change applies without restarting the app.
- **Assessment:** pure code that applies the skill to measurements at each rep bottom (depth, back angle, bar over mid-foot, bar path, knee vs toe). Results are `meets standard`, `does not meet standard` or `cannot assess`. Low-confidence landmarks at the bottom give `cannot assess` with a reason.
- **AI agent:** an optional Claude call (env var `ANTHROPIC_API_KEY`, model via `CLAUDE_MODEL`) writes the overall summary using only the skill and the findings. Without a key, a templated summary is used.
- **Frontend:** a single HTML page with a canvas overlay synced to the original video (no re-rendered video). Solid dots are measured landmarks, hollow/grey are low confidence, and the orange diamond and trail are the estimated bar. Tapping a finding seeks the video to its frame.

## Real vs estimated vs not done
- **Real:** upload with progress, processing status, errors, pose tracking, rep detection, measurements, rule assessment, synchronized overlay.
- **Estimated:** bar position and path come from the shoulder landmark. There is no barbell detector. The knee joint stands in for the top of the patella.
- **Mocked or manual:** nothing.

## Assumptions (tolerances the document does not give)
The document states "about 45 degrees" for the back angle and "just a little in front of the toes" for the knees, and gives no numeric ranges for depth margin, bar position or bar path. Those bands are in `rules.yaml` marked `app_assumption`, and the UI labels every verdict that depends on them. They are not presented as document requirements.

## Models, tools, cost
- MediaPipe Pose, OpenCV, SciPy, FastAPI; Claude (optional, summary only).
- **Build cost:** no paid services or API spend for the app.
- **Per-video cost:** no compute cost (runs locally); under about $0.01 if the optional Claude summary is enabled.
- **Hosting:** not deployed. It runs locally because CPU-heavy pose processing was not practical to host within the time box. Setup is in `README.md`.

## Time spent
About 2.5 hours, against the 4-6 hour time box.

## Trade-offs
- Browser-side overlay instead of a rendered video: faster and cheaper, with exact sync to the source video.
- Shoulder proxy for the bar instead of a trained barbell detector: fits the time box, but bar-related verdicts are lower-confidence and labelled so.
- Rules in YAML with deterministic code for measurements: the document, not the model, drives each verdict, and the model only writes the summary.

## Verified on the common sample (`sample.mp4`)
- 2 reps detected, bottoms at 2.03 s (frame 61) and 5.93 s (frame 178).
- Overlay renders and follows the lifter; screenshots are in `evidence/`.
- Every finding carries its rule, source pages, timestamp/frame, measurement, explanation and uncertainty.
- Result summary: 3 meets standard, 7 does not meet standard (2 reps x 5 rules).

## Known limitations (unresolved)
- **Verdicts near a band edge are unstable.** Back angle was 59 deg (meets) on rep 1 and 60 deg (does not meet) on rep 2 against an assumed 45 +/- 15 deg band. Depth was only 0.03 and 0.04 torso-lengths above the knee joint, which is within the proxy's error. These should be read as borderline, not conclusive. A "too close to call" band was designed but not implemented.
- **Foot-length ratios depend on a true side view.** If the lifter is not in profile, the foot looks short and the bar-path and knee-over-toe ratios (e.g. 0.56 and 1.36 foot-lengths for bar path) inflate. These two verdicts should be treated with caution on this sample.
- Single person, fixed camera, one set per video, 90 s and 100 MB limits.
- The spine curve is not visible, so the back angle uses a straight shoulder-to-hip line.
- Hip drive, knee tracking, stance, eye gaze, bar-on-back position, grip and rack handling cannot be assessed from a side view and are listed as not assessable rather than guessed.
- Not tested on a large set of videos.

## How I used AI
- **Delegated:** extracting the reference chapter into `rules.yaml` with page citations, writing the backend and frontend, and drafting this note.
- **Inspected:** I ran the app, checked that the overlay and findings render, read the output values, and questioned the results that looked wrong (see limitations).
- **Mistake caught and fixed:** the generated `requirements.txt` pinned `mediapipe==0.10.14`, which had no installable build for my Python version and stopped the install. I moved to 0.10.21, which still has the pose API the code uses, and the app then ran.
- **Second issue caught:** back-angle verdicts flipped between 59 and 60 degrees, so I recorded it as a known limitation rather than present it as precise.

## Evidence
- Common sample: screenshots in `evidence/`.
- Difficult or unsuitable recording: screenshots and description in `evidence/` (see `evidence/README.md`).
