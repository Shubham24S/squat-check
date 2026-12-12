import os, json, uuid, threading, math
from pathlib import Path
import cv2, numpy as np, yaml
import mediapipe as mp
from scipy.signal import find_peaks, savgol_filter
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BASE = Path(__file__).parent
DATA = BASE / "data"; DATA.mkdir(exist_ok=True)
MAX_SEC, MAX_MB, EXTS = 90, 100, {".mp4", ".mov", ".webm", ".m4v"}
JOBS = {}
app = FastAPI()
# joints: ear, shoulder, hip, knee, ankle, heel, toe -> MediaPipe indices per side
IDX = {"L": [7, 11, 23, 25, 27, 29, 31], "R": [8, 12, 24, 26, 28, 30, 32]}
EAR, SH, HIP, KNEE, ANK, HEEL, TOE = range(7)


def rules():  # re-read every job so skill edits apply without restart
    return yaml.safe_load((BASE / "skill" / "rules.yaml").read_text())


def process(jid, path):
    job = JOBS[jid]
    try:
        cap = cv2.VideoCapture(str(path))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); W = cap.get(3); H = cap.get(4)
        if n / fps > MAX_SEC: raise ValueError(f"Video is longer than {MAX_SEC}s.")
        pose = mp.solutions.pose.Pose(model_complexity=1, min_detection_confidence=.5, min_tracking_confidence=.5)
        raw = []
        job["stage"] = "Tracking body landmarks"
        while True:
            ok, f = cap.read()
            if not ok: break
            r = pose.process(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
            raw.append(None if not r.pose_landmarks else [(l.x, l.y, l.visibility) for l in r.pose_landmarks.landmark])
            job["progress"] = round(len(raw) / max(n, 1) * 0.9, 3)
        if sum(x is not None for x in raw) < 0.5 * len(raw): raise ValueError("Person not detected in most frames. Use a full-body side view.")
        job["stage"] = "Detecting reps and assessing"
        vis = {s: np.mean([np.mean([f[i][2] for i in IDX[s][2:5]]) for f in raw if f]) for s in IDX}
        side = max(vis, key=vis.get)
        P = np.full((len(raw), 7, 3), np.nan)
        for t, f in enumerate(raw):
            if f:
                for j, i in enumerate(IDX[side]): P[t, j] = [f[i][0] * W, f[i][1] * H, f[i][2]]
        xy = P[:, :, :2].copy()
        for j in range(7):
            for c in range(2):
                v = xy[:, j, c]; m = ~np.isnan(v)
                xy[:, j, c] = np.interp(np.arange(len(v)), np.where(m)[0], v[m])
        torso = float(np.median(np.hypot(*(xy[:, SH] - xy[:, HIP]).T)))
        hy = savgol_filter(xy[:, HIP, 1], max(5, int(fps / 3) | 1), 2)
        bottoms, _ = find_peaks(hy, prominence=0.25 * torso, distance=int(fps * 0.8))
        facing = 1 if np.nanmean(xy[:, TOE, 0] - xy[:, HEEL, 0]) >= 0 else -1
        R = rules(); F = []
        for k, b in enumerate(bottoms, 1):
            lo = int(bottoms[k - 2]) if k > 1 else 0; hi = int(bottoms[k]) if k < len(bottoms) else len(hy) - 1
            s0 = lo + int(np.argmin(hy[lo:b + 1])); s1 = b + int(np.argmin(hy[b:hi + 1]))
            w = slice(max(b - 2, 0), b + 3); vmin = np.nanmin(P[w, 1:6, 2]) if not np.all(np.isnan(P[w, 1:6, 2])) else 0
            m = np.mean(xy[w], axis=0); t = round(b / fps, 2)
            flen = max(abs(m[TOE, 0] - m[HEEL, 0]), 1e-6)
            for r in R["rules"]:
                tol = r["tolerance"]["value"]; val = None; res = "cannot assess"; why = ""; unc = []
                if vmin < 0.5:
                    why = "Key landmarks were low-confidence or hidden at the bottom."
                elif r["id"] == "depth":
                    val = (m[HIP, 1] - m[KNEE, 1]) / torso
                    res = "meets standard" if val > tol else "does not meet standard" if val < -tol else "cannot assess"
                    why = f"Hip is {abs(val):.2f} torso-lengths {'below' if val > 0 else 'above'} the knee joint (proxy for patella top)."
                    if res == "cannot assess": why += " Too close to the line to call."
                elif r["id"] == "back_angle":
                    d = m[SH] - m[HIP]; val = math.degrees(math.atan2(abs(d[1]), abs(d[0])))
                    tg = r["tolerance"]["target"]; res = "meets standard" if abs(val - tg) <= tol else "does not meet standard"
                    why = f"Torso is {val:.0f} deg from horizontal; document says about {tg}."
                elif r["id"] == "bar_midfoot":
                    val = facing * (m[SH, 0] - (m[HEEL, 0] + m[TOE, 0]) / 2) / flen
                    res = "meets standard" if abs(val) <= tol else "does not meet standard"
                    why = f"Estimated bar is {val:+.2f} foot-lengths from mid-foot (+ = toward toes)."; unc.append("Bar position estimated from shoulder landmark.")
                elif r["id"] == "bar_path":
                    val = float(np.ptp(xy[s0:s1 + 1, SH, 0])) / flen
                    res = "meets standard" if val <= tol else "does not meet standard"
                    why = f"Estimated bar moved {val:.2f} foot-lengths sideways over the rep."; unc.append("Bar path estimated from shoulder landmark.")
                elif r["id"] == "knee_toe":
                    val = facing * (m[KNEE, 0] - m[TOE, 0]) / flen
                    res = "meets standard" if val <= tol else "does not meet standard"
                    why = f"Knee is {val:+.2f} foot-lengths relative to the toe (+ = in front)."
                if r["tolerance"]["source"] == "app_assumption" and res != "cannot assess": unc.append("Pass/fail band is an app assumption, not a number in the document.")
                F.append(dict(rep=k, rule=r["id"], title=r["title"], page=r["page"], standard=r["standard"], result=res,
                              time=t, frame=int(b), value=None if val is None else round(float(val), 2), why=why,
                              uncertainty=unc, tip=r["tip_fail"] if res == "does not meet standard" else ""))
        lm = [None if f is None else [[round(f[i][0], 4), round(f[i][1], 4), round(f[i][2], 2)] for i in IDX[side]] for f in raw]
        job["result"] = dict(fps=fps, side=side, bottoms=[int(b) for b in bottoms], landmarks=lm, findings=F,
                             not_assessable=R["not_assessable_from_side_view"], summary=summarize(F, R))
        job.update(status="done", progress=1.0, stage="Done")
    except Exception as e:
        job.update(status="error", error=str(e))


def summarize(F, R):
    c = {}
    for f in F: c[f["result"]] = c.get(f["result"], 0) + 1
    base = f"{len({f['rep'] for f in F})} rep(s) found. " + ", ".join(f"{v} {k}" for k, v in c.items()) + "."
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key or not F: return base
    try:
        import anthropic
        msg = anthropic.Anthropic(api_key=key).messages.create(
            model=os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6"), max_tokens=500,
            system="You write a short, friendly summary of squat findings. Use ONLY the supplied rules and findings. Never add thresholds or advice not in them. Mention 'cannot assess' items honestly.",
            messages=[{"role": "user", "content": json.dumps({"rules": R, "findings": F})}])
        return msg.content[0].text
    except Exception:
        return base


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    ext = Path(file.filename).suffix.lower()
    if ext not in EXTS: raise HTTPException(400, f"Unsupported format {ext}. Use MP4, MOV, WEBM.")
    jid = uuid.uuid4().hex[:10]; p = DATA / f"{jid}{ext}"; size = 0
    with open(p, "wb") as o:
        while c := await file.read(1 << 20):
            size += len(c)
            if size > MAX_MB << 20: o.close(); p.unlink(); raise HTTPException(400, f"File larger than {MAX_MB} MB.")
            o.write(c)
    JOBS[jid] = dict(status="processing", progress=0, stage="Queued", path=str(p))
    threading.Thread(target=process, args=(jid, p), daemon=True).start()
    return {"id": jid}


@app.get("/api/status/{jid}")
def status(jid: str):
    j = JOBS.get(jid) or HTTPException(404, "Unknown job")
    if isinstance(j, HTTPException): raise j
    return {k: j.get(k) for k in ("status", "progress", "stage", "error")}


@app.get("/api/result/{jid}")
def result(jid: str):
    j = JOBS.get(jid)
    if not j or j["status"] != "done": raise HTTPException(404, "Not ready")
    return j["result"]


@app.get("/api/video/{jid}")
def video(jid: str):
    return FileResponse(JOBS[jid]["path"])


app.mount("/", StaticFiles(directory=BASE / "static", html=True))
