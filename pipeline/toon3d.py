"""True 3D toon renderer for story mode (Three.js + headless Chromium).

The 2.5D renderer in pipeline/toon.py is the fallback. This module builds a
scene job, renders it with a small Three.js app in headless Chromium, and pipes
frames straight into ffmpeg. It needs Node.js plus the packages in package.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path

import config

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "assets" / "toon3d"
NODE_SCRIPT = ROOT / "tools" / "render_toon3d.mjs"


def _hex(color) -> str:
    r, g, b = (int(v) for v in color[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def _norm_name(name: str) -> str:
    s = unicodedata.normalize("NFD", str(name or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


def _key_for(name: str) -> str:
    from pipeline import toon

    n = _norm_name(name)
    if n in toon.ALIASES:
        return toon.ALIASES[n]
    return "auto_" + hashlib.md5(n.encode("utf-8")).hexdigest()[:8]


AUTO_SKINS = ["#ffd5aa", "#f2c18d", "#d99a68", "#c47b52", "#ffe0bd", "#b97850"]
AUTO_HAIRS = ["#3b2a22", "#6b3e2e", "#1f1a17", "#a24e2a", "#d9b06c", "#4b4b4b"]
AUTO_SHIRTS = ["#ff6b6b", "#4ab8ff", "#ffb52d", "#72d572", "#b06bd6", "#ff8fb1", "#4fd1c5"]
AUTO_PANTS = ["#324a72", "#3a3f4a", "#5a3a5f", "#6b4b32", "#2f5d50", "#414141"]
AUTO_STYLES = ["short", "bowl", "spiky", "bun", "long"]
AUTO_ACCESSORIES = ["none", "none", "glasses", "chain"]


def _cast(extra_names=None) -> dict:
    from pipeline import toon

    cast = {
        key: {
            "name": item["name"],
            "skin": _hex(item["skin"]),
            "hair": _hex(item["hair"]),
            "shirt": _hex(item["shirt"]),
            "pants": _hex(item["pants"]),
            "shoe": _hex(item["shoe"]),
            "style": item.get("style", "short"),
            "accessory": item.get("accessory", "none"),
        }
        for key, item in toon.CAST.items()
    }
    for name in extra_names or []:
        key = _key_for(name)
        if key in cast:
            continue
        seed = int(hashlib.md5(_norm_name(name).encode("utf-8")).hexdigest()[:8], 16)
        cast[key] = {
            "name": str(name),
            "skin": AUTO_SKINS[seed % len(AUTO_SKINS)],
            "hair": AUTO_HAIRS[(seed // 7) % len(AUTO_HAIRS)],
            "shirt": AUTO_SHIRTS[(seed // 13) % len(AUTO_SHIRTS)],
            "pants": AUTO_PANTS[(seed // 17) % len(AUTO_PANTS)],
            "shoe": "#302c2a",
            "style": AUTO_STYLES[(seed // 19) % len(AUTO_STYLES)],
            "accessory": AUTO_ACCESSORIES[(seed // 23) % len(AUTO_ACCESSORIES)],
        }
    return cast


def _scene(scene: dict, name_map: dict | None = None) -> dict:
    from pipeline import toon

    setting = str(scene.get("setting") or "town_street")
    speaker = str(scene.get("speaker") or "Mít")
    other = str(scene.get("other") or "")
    if name_map:
        speaker = name_map.get(speaker, speaker)
        other = name_map.get(other, other) if other else ""
    return {
        "setting": setting,
        "label": toon.SETTING_LABELS.get(setting, "THỊ TRẤN BÚN"),
        "shot": str(scene.get("shot") or "medium"),
        "camera": str(scene.get("camera") or "static"),
        "speaker": speaker,
        "other": other,
        "expression": str(scene.get("expression") or "neutral"),
        "pose": str(scene.get("pose") or "idle"),
        "prop": str(scene.get("prop") or "none"),
        "sfx": str(scene.get("sfx") or "none"),
        "dialogue": str(scene.get("dialogue") or ""),
        "narration": str(scene.get("narration") or ""),
        "duration": float(scene.get("duration") or 4.0),
    }


def _world(world) -> dict:
    if not isinstance(world, dict):
        return {"enabled": False}
    try:
        from pipeline import story

        data = story._normalize_world(world)
    except Exception:
        return {"enabled": False}
    data["enabled"] = True
    return data


def _chromium() -> str:
    candidates = [
        os.environ.get("CHROMIUM_PATH", ""),
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
        shutil.which("google-chrome") or "",
        "/usr/bin/chromium",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    raise RuntimeError("chromium not found (set CHROMIUM_PATH)")


def available() -> bool:
    if not (
        shutil.which("node")
        and shutil.which("ffmpeg")
        and (ROOT / "node_modules" / "three" / "build" / "three.module.js").exists()
        and (ROOT / "node_modules" / "puppeteer-core").exists()
        and NODE_SCRIPT.exists()
        and (APP_DIR / "index.html").exists()
        and (APP_DIR / "app.js").exists()
    ):
        return False
    try:
        _chromium()
    except RuntimeError:
        return False
    return True


def render(
    scenes: list,
    out: Path,
    total_sec: float,
    w: int = 1080,
    h: int = 1920,
    fps: int = 30,
    watermark: str = "",
    title: str = "",
    hook: str = "",
    draw_captions: bool = True,
    draw_hook: bool = True,
    world: dict | None = None,
) -> Path:
    if not available():
        raise RuntimeError("toon3d dependencies unavailable")

    from pipeline import toon

    weights = toon._scene_duration_weights(scenes)
    scale = total_sec / max(sum(weights), 0.001)
    durations = [max(1.2, weight * scale) for weight in weights]
    total = sum(durations)

    names = []
    for scene in scenes:
        for field in ("speaker", "other"):
            name = str(scene.get(field) or "").strip()
            if name and name not in names:
                names.append(name)
    name_map = {name: _key_for(name) for name in names}

    job = {
        "width": int(w),
        "height": int(h),
        "fps": int(fps),
        "totalSec": round(total, 3),
        "durations": [round(d, 3) for d in durations],
        "scenes": [_scene(scene, name_map) for scene in scenes],
        "cast": _cast(names),
        "world": _world(world),
        "overlay": {
            "watermark": watermark,
            "title": title,
            "hook": hook,
            "drawCaptions": bool(draw_captions),
            "drawHook": bool(draw_hook),
        },
    }

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    job_path = out.parent / f".toon3d_job_{os.getpid()}.json"
    job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    try:
        cmd = [
            shutil.which("node") or "node",
            str(NODE_SCRIPT),
            str(job_path),
            str(out),
            str(w),
            str(h),
            str(fps),
        ]
        env = os.environ.copy()
        env["CHROMIUM_PATH"] = _chromium()
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=1800,
        )
        if proc.returncode != 0 or not out.exists() or out.stat().st_size < 2000:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            tail = " | ".join(detail[-4:])[:600]
            raise RuntimeError(f"toon3d render failed: {tail}")
        return out
    finally:
        job_path.unlink(missing_ok=True)
