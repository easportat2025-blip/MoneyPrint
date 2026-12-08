"""Scene/narration consistency guard for the story renderer.

Gemini writes narration and the visual metadata in one pass, so a scene can end
up saying "tôi cầm điện thoại" while the renderer draws a bowl. This module
repairs that before a render: it maps what the Vietnamese narration actually
mentions onto the prop / pose / setting vocabularies that
`pipeline/toon.py` and `assets/toon3d/app.js` understand.

Pure module on purpose: no config, no network, no Pillow, no state. Vocabularies
below mirror the renderers, so an unknown value fails here instead of turning
into a floating object on screen.
"""
from __future__ import annotations

import copy
import re
import unicodedata

# --- vocabularies (mirror pipeline/toon.py and assets/toon3d/app.js) ---------
SETTINGS = frozenset({
    "town_street", "market", "school", "classroom", "house",
    "kitchen", "bedroom", "shop", "alley", "park", "sky",
})
POSES = frozenset({
    "idle", "point", "run", "hold", "eat", "sleep", "shrug",
    "facepalm", "celebrate",
})
PROPS = frozenset({
    "banh_mi", "phone", "money", "bowl", "bed", "sign", "book",
    "ball", "cake", "coffee", "mirror", "clock", "watch", "none",
})
# `watch` is worn on the speaker's wrist by the 3D renderer; `clock` stays the
# wall/world clock. The 2.5D fallback simply does not draw `watch`.
WORLD_ASSETS = frozenset({
    "tree", "lamp", "bench", "stall", "crate", "barrel", "sign", "fence",
    "flower", "well", "bike", "cart", "boat", "rock", "bush", "umbrella",
    "table", "chair", "flag",
})
TIMES_OF_DAY = frozenset({"day", "sunset", "night", "dawn"})
WEATHERS = frozenset({"clear", "cloudy", "rain", "fog"})
# Props that read as set dressing: they may be in frame without being spoken
# about. Everything else that is shown but never narrated is a floating object.
AMBIENCE_PROPS = frozenset({"none", "sign", "clock", "bed", "bowl", "mirror"})

# --- narration -> vocabulary ------------------------------------------------
# Strong needles score 2, weak (bare, ambiguous) needles score 1. The highest
# total wins, so "đồng hồ treo tường" resolves to `clock` via its strong needle
# while plain "đồng hồ" resolves to `watch`.
_WEAK = frozenset({"dong ho", "banh", "bat", "bong", "sach"})

PROP_KEYWORDS = {
    "watch": ("dong ho deo tay", "dong ho", "deo tay"),
    "clock": ("dong ho treo tuong", "dong ho tren tuong", "dong ho dien"),
    "phone": ("dien thoai", "may dien thoai", "dien thoai di dong"),
    "money": ("tien", "to tien", "tui tien", "vi tien", "tra tien", "tien mat"),
    "book": ("sach", "cuon sach", "quyen sach", "vo sach", "sach vo"),
    "banh_mi": ("banh mi", "o banh mi"),
    "coffee": ("ca phe", "ly ca phe", "coc ca phe"),
    "mirror": ("guong", "cai guong", "soi guong"),
    "ball": ("bong", "trai bong", "qua bong"),
    "cake": ("banh kem", "cai banh", "banh"),
    "bed": ("giuong", "cai giuong", "len giuong"),
    "sign": ("bien hieu", "bang hieu", "bien quang cao"),
    "bowl": ("cai bat", "bat com", "bat bun", "bat pho", "bat nuoc", "luc lac bat"),
}

POSE_KEYWORDS = {
    "run": ("chay", "chay tron", "chay thuc mang", "vut chay", "bo chay"),
    "point": ("chi tay", "chi ve", "chi thang", "chi"),
    "hold": ("cam", "giu", "om"),
    "eat": ("an com", "an sang", "an toi", "an mieng", "an het", "an"),
    "sleep": ("di ngu", "ngu trua", "ngu thieu", "tren giuong ngu", "ngu"),
    "shrug": ("khoanh tay", "khoanh tay truoc nguc", "nhun vai"),
    "facepalm": ("om mat", "lay tay che mat", "vo mat", "dap tay vao mat"),
    "celebrate": ("an mung", "reo len", "nhay len vi vui", "sung suong"),
}

SETTING_KEYWORDS = {
    "bedroom": ("phong ngu", "trong phong ngu", "giuong ngu"),
    "kitchen": ("trong bep", "cai bep", "bep nha", "bep"),
    "classroom": ("lop hoc", "trong lop", "cai lop"),
    "school": ("truong hoc", "cong truong", "san truong", "truong lang"),
    "market": ("di cho", "ra cho", "trong cho", "phien cho", "cai cho"),
    "shop": ("cua hang", "tap hoa", "tiem", "cai tiem"),
    "alley": ("trong hem", "con hem", "ngo hem", "hem"),
    "park": ("cong vien", "trong cong vien"),
    "town_street": ("ngoai duong", "duong pho", "tren pho", "pho chinh"),
    "house": ("trong nha", "can nha", "ve nha", "o nha"),
}

_SETTING_WEAK = frozenset({"pho", "duong", "cho", "hem", "phong", "truong", "bep", "nha", "lop"})
_POSE_WEAK = frozenset({"chay", "an", "ngu", "cam", "giu", "om", "chi"})

_SETTING_FALLBACK = "town_street"
_POSE_FALLBACK = "idle"
_PROP_FALLBACK = "none"


def _fold(text) -> str:
    """Lowercase and strip Vietnamese diacritics so 'chợ' matches 'cho'."""
    raw = str(text or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", raw)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _hits(folded: str, needles) -> list:
    """Needles that appear as whole words in `folded`."""
    found = []
    for needle in needles:
        pattern = r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])"
        if re.search(pattern, folded):
            found.append(needle)
    return found


def _best(folded: str, keywords: dict, weak: frozenset, fallback: str | None = None):
    """Pick the keyword target with the strongest evidence, or fallback/None."""
    best_key = fallback
    best_score = 0
    best_len = 0
    for key, needles in keywords.items():
        found = _hits(folded, needles)
        if not found:
            continue
        score = sum(1 if n in weak else 2 for n in found)
        longest = max(len(n) for n in found)
        if score > best_score or (score == best_score and longest > best_len):
            best_key, best_score, best_len = key, score, longest
    return best_key


def prop_from_narration(narration) -> str | None:
    return _best(_fold(narration), PROP_KEYWORDS, _WEAK)


def pose_from_narration(narration) -> str | None:
    return _best(_fold(narration), POSE_KEYWORDS, _POSE_WEAK)


def setting_from_narration(narration) -> str | None:
    return _best(_fold(narration), SETTING_KEYWORDS, _SETTING_WEAK)


def mentioned_props(narration) -> set:
    folded = _fold(narration)
    return {
        key for key, needles in PROP_KEYWORDS.items() if _hits(folded, needles)
    }


def is_supported_setting(setting) -> bool:
    return str(setting or "").strip().lower() in SETTINGS


# Place nouns that pin a scene to one backdrop even when they are a single bare
# word. Used before rewriting a setting so the picture never contradicts the
# voice-over.
_PLACE_WORDS = frozenset({
    "pho", "duong", "cho", "hem", "bep", "lop", "truong", "phong",
    "cua hang", "tiem", "cong vien", "thi tran",
})


def mentions_setting(narration) -> bool:
    """True when the narration names a place, so a rewrite would contradict it."""
    folded = _fold(narration)
    needles = tuple(_PLACE_WORDS) + tuple(
        needle for group in SETTING_KEYWORDS.values() for needle in group
    )
    return bool(_hits(folded, needles))


# --- scene repair -----------------------------------------------------------
def validate_scene(scene: dict) -> list:
    """Warnings only; never mutates and never repairs."""
    warnings = []
    scene = scene if isinstance(scene, dict) else {}
    narration = scene.get("narration") or scene.get("dialogue") or ""

    setting = str(scene.get("setting") or "").strip().lower()
    if setting not in SETTINGS:
        warnings.append(f"setting '{setting or 'empty'}' is not renderable")

    pose = str(scene.get("pose") or "").strip().lower()
    if pose not in POSES:
        warnings.append(f"pose '{pose or 'empty'}' is not renderable")

    prop = str(scene.get("prop") or "").strip().lower()
    if prop not in PROPS:
        warnings.append(f"prop '{prop or 'empty'}' is not renderable")
    elif prop != "none" and prop not in AMBIENCE_PROPS:
        if prop not in mentioned_props(narration):
            warnings.append(f"prop '{prop}' is on screen but never narrated")

    wanted = prop_from_narration(narration)
    if wanted and wanted != prop:
        warnings.append(f"narration asks for prop '{wanted}', scene has '{prop}'")
    return warnings


def fix_scene(scene: dict) -> tuple:
    """Return a corrected copy of `scene` plus the warnings that explain it."""
    out = copy.deepcopy(scene) if isinstance(scene, dict) else {}
    warnings = []
    narration = out.get("narration") or out.get("dialogue") or ""
    folded = _fold(narration)

    # setting: only overwritten when the current value cannot be rendered.
    setting = str(out.get("setting") or "").strip().lower()
    if setting not in SETTINGS:
        derived = _best(folded, SETTING_KEYWORDS, _SETTING_WEAK) or _SETTING_FALLBACK
        warnings.append(f"setting '{setting or 'empty'}' -> '{derived}'")
        out["setting"] = derived
    else:
        out["setting"] = setting
        derived = _best(folded, SETTING_KEYWORDS, _SETTING_WEAK)
        if derived and derived != setting:
            warnings.append(f"setting '{setting}' while narration says '{derived}'")

    # pose: narration wins, because the voice-over is what the viewer hears.
    pose = str(out.get("pose") or "").strip().lower()
    if pose not in POSES:
        warnings.append(f"pose '{pose or 'empty'}' -> '{_POSE_FALLBACK}'")
        pose = _POSE_FALLBACK
    wanted_pose = _best(folded, POSE_KEYWORDS, _POSE_WEAK)
    if wanted_pose and wanted_pose != pose:
        warnings.append(f"pose '{pose}' -> '{wanted_pose}' (narration)")
        pose = wanted_pose
    out["pose"] = pose

    # prop: narration names the object, so the renderer must draw that object.
    prop = str(out.get("prop") or "").strip().lower()
    if prop not in PROPS:
        warnings.append(f"prop '{prop or 'empty'}' -> '{_PROP_FALLBACK}'")
        prop = _PROP_FALLBACK
    wanted_prop = _best(folded, PROP_KEYWORDS, _WEAK)
    if wanted_prop and wanted_prop != prop:
        warnings.append(f"prop '{prop}' -> '{wanted_prop}' (narration)")
        prop = wanted_prop
    elif prop not in AMBIENCE_PROPS and prop not in mentioned_props(narration):
        warnings.append(f"prop '{prop}' kept but never narrated")
    out["prop"] = prop
    return out, warnings


# --- open world -------------------------------------------------------------
def validate_world(world: dict) -> list:
    warnings = []
    world = world if isinstance(world, dict) else {}
    for item in world.get("props") or []:
        asset = str((item or {}).get("asset") or "").strip().lower() if isinstance(item, dict) else ""
        if asset not in WORLD_ASSETS:
            warnings.append(f"world prop '{asset or 'empty'}' has no renderer asset")
    if world.get("buildings") and not isinstance(world.get("buildings"), list):
        warnings.append("world buildings is not a list")
    return warnings


def fix_world(world: dict) -> tuple:
    """Drop world props the renderer cannot build; restore default atmosphere."""
    if not isinstance(world, dict):
        return {"enabled": False}, ["world is not an object -> disabled"]
    out = copy.deepcopy(world)
    warnings = []

    props = []
    for item in out.get("props") or []:
        if not isinstance(item, dict):
            warnings.append("world prop is not an object -> dropped")
            continue
        asset = str(item.get("asset") or "").strip().lower()
        if asset not in WORLD_ASSETS:
            warnings.append(f"world prop '{asset or 'empty'}' -> dropped")
            continue
        item["asset"] = asset
        props.append(item)
    out["props"] = props

    buildings = []
    for item in out.get("buildings") or []:
        if isinstance(item, dict):
            buildings.append(item)
        else:
            warnings.append("world building is not an object -> dropped")
    out["buildings"] = buildings

    tod = str(out.get("time_of_day") or "").strip().lower()
    if tod not in TIMES_OF_DAY:
        warnings.append(f"time_of_day '{tod or 'empty'}' -> 'day'")
        out["time_of_day"] = "day"
    else:
        out["time_of_day"] = tod

    weather = str(out.get("weather") or "").strip().lower()
    if weather not in WEATHERS:
        warnings.append(f"weather '{weather or 'empty'}' -> 'clear'")
        out["weather"] = "clear"
    else:
        out["weather"] = weather
    return out, warnings
