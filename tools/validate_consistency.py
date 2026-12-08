"""Self-check for pipeline/consistency.py (no dependencies, no render).

Run from the repo root:  python tools/validate_consistency.py
Exits non-zero on the first failing case so CI can gate story renders.
"""
import sys
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline import consistency  # noqa: E402

CASES = []


def case(name):
    def wrap(fn):
        CASES.append((name, fn))
        return fn
    return wrap


def scene(**kw):
    base = {
        "setting": "town_street",
        "shot": "medium",
        "camera": "static",
        "speaker": "Ly",
        "other": "",
        "expression": "neutral",
        "pose": "idle",
        "prop": "none",
        "caption": "",
        "narration": "",
        "duration": 4.8,
    }
    base.update(kw)
    return base


@case("prop comes from narration (điện thoại)")
def _prop_from_narration():
    fixed, warns = consistency.fix_scene(
        scene(narration="Tôi nhìn vào điện thoại, tay run run.")
    )
    assert fixed["prop"] == "phone", fixed["prop"]
    assert warns, "expected a warning for the changed prop"


@case("watch is picked over the wall clock when it is worn (đồng hồ đeo tay)")
def _watch_wearable():
    fixed, _ = consistency.fix_scene(
        scene(narration="Tôi xem đồng hồ đeo tay: 3 giờ chiều.")
    )
    assert fixed["prop"] == "watch", fixed["prop"]


@case("wall clock stays a clock (đồng hồ treo tường)")
def _wall_clock():
    fixed, _ = consistency.fix_scene(
        scene(setting="shop", narration="Đồng hồ treo tường kêu tích tắc.")
    )
    assert fixed["prop"] == "clock", fixed["prop"]


@case("pose comes from narration (chạy)")
def _pose_from_narration():
    fixed, warns = consistency.fix_scene(
        scene(narration="Ly chạy ra chợ giữa trưa.")
    )
    assert fixed["pose"] == "run", fixed["pose"]
    assert fixed["setting"] == "town_street", fixed["setting"]
    assert any("pose" in w for w in warns), warns


@case("unknown setting falls back to the town street")
def _setting_fallback():
    fixed, warns = consistency.fix_scene(
        scene(setting="spaceship", narration="Ly đứng trong bếp.")
    )
    assert fixed["setting"] == "kitchen", fixed["setting"]
    assert any("spaceship" in w for w in warns), warns


@case("unknown pose falls back to idle and unknown prop to none")
def _unknown_vocab():
    fixed, warns = consistency.fix_scene(
        scene(pose="dance", prop="lightsaber", narration="Ly chạy ra phố.")
    )
    assert fixed["pose"] == "run", fixed["pose"]
    assert fixed["prop"] == "none", fixed["prop"]
    assert len(warns) >= 2, warns


@case("no-op when narration already matches the scene")
def _noop():
    src = scene(
        setting="kitchen", pose="eat", prop="bowl",
        narration="Tôi ăn cơm trong bếp, không nói gì.",
    )
    fixed, warns = consistency.fix_scene(src)
    assert warns == [], warns
    assert fixed == src, "consistent scene must come back unchanged"
    assert fixed is not src, "fix_scene must return a copy"


@case("input scene is never mutated")
def _immutable():
    src = scene(narration="Tôi cầm tiền.")
    consistency.fix_scene(src)
    assert src["prop"] == "none" and src["pose"] == "idle", src


@case("ambience prop stays quietly, narrative prop warns")
def _unmentioned_prop():
    quiet, quiet_warns = consistency.fix_scene(
        scene(setting="shop", prop="sign", narration="Trời mưa rất to.")
    )
    assert quiet["prop"] == "sign" and quiet_warns == [], quiet_warns
    loud, loud_warns = consistency.fix_scene(
        scene(prop="money", narration="Trời mưa rất to.")
    )
    assert loud["prop"] == "money", loud["prop"]
    assert any("never narrated" in w for w in loud_warns), loud_warns


@case("validate_scene reports without changing anything")
def _validate_only():
    bad = scene(setting="moon", pose="fly", prop="laser", narration="Ly ngồi im.")
    warns = consistency.validate_scene(bad)
    assert len(warns) == 3, warns
    assert bad["setting"] == "moon", "validate_scene must not repair"


@case("bowl from a classifier phrase (cái bát)")
def _bowl():
    fixed, _ = consistency.fix_scene(scene(narration="Ly bưng cái bát canh nóng."))
    assert fixed["prop"] == "bowl", fixed["prop"]


@case("world props: unknown asset dropped, allowed kept")
def _world():
    world = {
        "time_of_day": "sunset",
        "weather": "clear",
        "buildings": [{"x": 0, "z": -8}],
        "props": [
            {"asset": "tree", "x": 1.0, "z": -2.0},
            {"asset": "spaceship", "x": 0.0, "z": -1.0},
            "not-an-object",
        ],
    }
    fixed, warns = consistency.fix_world(world)
    assets = [p["asset"] for p in fixed["props"]]
    assert assets == ["tree"], assets
    assert fixed["time_of_day"] == "sunset", fixed["time_of_day"]
    assert len(warns) == 2, warns


@case("world atmosphere falls back to day/clear")
def _world_atmosphere():
    fixed, warns = consistency.fix_world(
        {"time_of_day": "midnight", "weather": "lava", "props": [], "buildings": []}
    )
    assert fixed["time_of_day"] == "day", fixed["time_of_day"]
    assert fixed["weather"] == "clear", fixed["weather"]
    assert len(warns) == 2, warns


@case("vocabularies stay in sync with the renderers")
def _vocab():
    assert "watch" in consistency.PROPS
    assert "clock" in consistency.PROPS
    assert "sign" in consistency.WORLD_ASSETS
    assert consistency.is_supported_setting("classroom")
    assert not consistency.is_supported_setting("spaceship")


def main() -> int:
    failed = 0
    for name, fn in CASES:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
        else:
            print(f"ok   {name}")
    print(f"\n{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
