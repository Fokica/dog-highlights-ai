import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Dog Highlights AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

DEMO_CAPTIONS = [
    "POV: your dog made a whole movie out of an ordinary day",
    "The zoomies, the drama, the reunion — all in one clip",
    "Why are dogs funniest when nobody is supposed to be watching?",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_json_loads(text: str) -> Any | None:
    try:
        return json.loads(text)
    except Exception:
        pass

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except Exception:
            return None
    return None


def ffprobe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffprobe failed")
    return float(result.stdout.strip())


def detect_scene_timestamps(path: Path, threshold: float = 0.32, max_points: int = 8) -> list[float]:
    cmd = [
        "ffmpeg",
        "-i",
        str(path),
        "-filter:v",
        f"select='gt(scene,{threshold})',showinfo",
        "-an",
        "-f",
        "null",
        "-",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    output = (result.stderr or "") + "\n" + (result.stdout or "")
    times = []
    for match in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", output):
        try:
            times.append(float(match.group(1)))
        except ValueError:
            continue
    deduped: list[float] = []
    for item in times:
        if not deduped or abs(deduped[-1] - item) > 2.5:
            deduped.append(item)
    return deduped[:max_points]


def fallback_timestamps(duration: float, count: int = 4) -> list[float]:
    if duration <= 8:
        return [max(0.0, duration / 2)]
    gap = duration / (count + 1)
    return [round(gap * i, 2) for i in range(1, count + 1)]


def sec_to_hhmmss(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def build_segments(duration: float, timestamps: list[float]) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    labels = [
        "Zoomies / burst of movement",
        "Strong reaction or greeting",
        "Curious camera moment",
        "Playful interaction",
        "Funny pause or stare",
        "High-energy movement",
        "Human interaction peak",
        "Cute idle moment",
    ]
    emotions = ["playful", "excited", "curious", "playful", "curious", "excited", "excited", "calm"]

    if not timestamps:
        timestamps = fallback_timestamps(duration)

    for idx, t in enumerate(timestamps[:8]):
        start = max(0.0, t - 3)
        end = min(duration, t + 4)
        if end - start < 2:
            end = min(duration, start + 3)
        segments.append(
            {
                "start": sec_to_hhmmss(start),
                "end": sec_to_hhmmss(end),
                "start_seconds": round(start, 2),
                "end_seconds": round(end, 2),
                "description": labels[idx % len(labels)],
                "emotion": emotions[idx % len(emotions)],
                "score": round(max(0.45, 0.94 - idx * 0.06), 2),
            }
        )
    return segments


async def call_openai(prompt: str, duration: float, segments: list[dict[str, Any]]) -> dict[str, Any] | None:
    api_key = os.getenv("OPENAI_API_KEY")
    model = os.getenv("OPENAI_MODEL")
    if not api_key or not model:
        return None

    instructions = (
        "You are a dog-video highlight editor. Return only valid JSON with keys: captions (array of 3 strings), "
        "story (string), insights (object with summary, bullets, recommendation). Keep tone natural, native English, "
        "social-media ready, not cringe. Use the segment data to describe the dog's likely behavior without making medical claims."
    )

    input_payload = {
        "duration_seconds": round(duration, 2),
        "user_prompt": prompt,
        "segments": segments,
    }

    body = {
        "model": model,
        "instructions": instructions,
        "input": json.dumps(input_payload, ensure_ascii=False),
        "text": {
            "format": {
                "type": "json_schema",
                "name": "dog_video_analysis",
                "schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "captions": {
                            "type": "array",
                            "items": {"type": "string"},
                            "minItems": 3,
                            "maxItems": 3,
                        },
                        "story": {"type": "string"},
                        "insights": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "summary": {"type": "string"},
                                "bullets": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "minItems": 2,
                                    "maxItems": 4,
                                },
                                "recommendation": {"type": "string"},
                            },
                            "required": ["summary", "bullets", "recommendation"],
                        },
                    },
                    "required": ["captions", "story", "insights"],
                },
            }
        },
    }

    try:
        import urllib.request

        req = urllib.request.Request(
            "https://api.openai.com/v1/responses",
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            data=json.dumps(body).encode("utf-8"),
        )
        with urllib.request.urlopen(req, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None

    text_candidate = payload.get("output_text")
    if not text_candidate:
        try:
            text_candidate = payload["output"][0]["content"][0]["text"]
        except Exception:
            text_candidate = None

    if not isinstance(text_candidate, str):
        return None
    return safe_json_loads(text_candidate)


async def save_to_supabase(record: dict[str, Any]) -> bool:
    supabase_url = os.getenv("SUPABASE_URL")
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_role_key:
        return False

    url = f"{supabase_url.rstrip('/')}/rest/v1/analyses"
    data = json.dumps(record).encode("utf-8")

    try:
        import urllib.request

        req = urllib.request.Request(
            url,
            method="POST",
            headers={
                "apikey": service_role_key,
                "Authorization": f"Bearer {service_role_key}",
                "Content-Type": "application/json",
                "Prefer": "return=minimal",
            },
            data=data,
        )
        with urllib.request.urlopen(req, timeout=20):
            return True
    except Exception:
        return False


@app.get("/", response_class=HTMLResponse)
async def root() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))


@app.get("/app", response_class=HTMLResponse)
async def app_page() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "app.html").read_text(encoding="utf-8"))


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "timestamp": now_iso(),
        "openai_configured": bool(os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_MODEL")),
        "supabase_configured": bool(os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY")),
    }


@app.post("/api/analyze")
async def analyze_video(
    video: UploadFile = File(...),
    prompt: str = Form("Find the funniest, cutest, and most energetic dog moments."),
) -> JSONResponse:
    if not video.filename:
        raise HTTPException(status_code=400, detail="Missing file name")

    ext = Path(video.filename).suffix.lower() or ".mp4"
    temp_name = f"{uuid.uuid4().hex}{ext}"
    temp_path = UPLOAD_DIR / temp_name

    with temp_path.open("wb") as buffer:
        shutil.copyfileobj(video.file, buffer)

    try:
        duration = ffprobe_duration(temp_path)
        scenes = detect_scene_timestamps(temp_path)
        segments = build_segments(duration, scenes)

        ai_output = await call_openai(prompt, duration, segments)
        if ai_output is None:
            ai_output = {
                "captions": DEMO_CAPTIONS,
                "story": "A playful sequence of movement, attention-seeking moments, and a few camera-aware reactions turns the clip into an easy short-form highlight.",
                "insights": {
                    "summary": "Moderate-to-high activity with repeated curiosity peaks.",
                    "bullets": [
                        "The most engaging moments cluster around faster movement and sudden reactions.",
                        "Curious pauses and camera-facing moments are strong candidates for social clips.",
                        "Short, high-energy segments are more compelling than the longer quiet stretches.",
                    ],
                    "recommendation": "Export the top two segments as separate vertical shorts and test a funny caption versus a cute caption.",
                },
            }
            mode = "mock_llm"
        else:
            mode = "openai_live"

        record = {
            "created_at": now_iso(),
            "filename": video.filename,
            "prompt": prompt,
            "duration_seconds": round(duration, 2),
            "segments": segments,
            "captions": ai_output.get("captions", []),
            "story": ai_output.get("story", ""),
            "insights": ai_output.get("insights", {}),
            "mode": mode,
        }
        saved = await save_to_supabase(record)

        payload = {
            "ok": True,
            "mode": mode,
            "saved_to_supabase": saved,
            "analysis": {
                "file_name": video.filename,
                "duration_seconds": round(duration, 2),
                "duration_label": sec_to_hhmmss(duration),
                "segments": segments,
                "captions": ai_output.get("captions", []),
                "story": ai_output.get("story", ""),
                "insights": ai_output.get("insights", {}),
            },
        }
        return JSONResponse(payload)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except Exception:
            pass


@app.get("/docs/setup.sql")
async def setup_sql() -> FileResponse:
    return FileResponse(str(BASE_DIR / "docs" / "setup.sql"), filename="setup.sql")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
