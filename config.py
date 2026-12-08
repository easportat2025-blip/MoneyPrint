import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent
CACHE_DIR = ROOT / "cache"
OUTPUT_DIR = ROOT / "output"
STATE_FILE = ROOT / "state.json"
KILL_FILE = ROOT / "KILL"
STATE_BRANCH = "logs"

for d in (CACHE_DIR, OUTPUT_DIR):
    d.mkdir(exist_ok=True)


def env(key: str, default: str = "") -> str:
    v = (os.environ.get(key, default) or "").strip()
    return v if v else default


def env_bool(key: str, default: bool = False) -> bool:
    v = env(key, "1" if default else "0").lower()
    return v in {"1", "true", "yes", "on"}


GEMINI_KEYS = [k for k in (env("GEMINI_KEY_A"), env("GEMINI_KEY_B")) if k]
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-4-hydrogen")
GEMINI_MODEL_FALLBACK = env("GEMINI_MODEL_FALLBACK", "gemini-3.5-flash")
GEMINI_RPM = int(env("GEMINI_RPM", "18") or 18)

_DEFAULT_CHAIN = [
    "gemini-4-hydrogen",
    "gemini-flash-latest",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]


def model_chain() -> list:
    raw = env("GEMINI_MODELS", "")
    chain = [m.strip() for m in raw.split(",") if m.strip()]
    if not chain:
        chain = list(_DEFAULT_CHAIN)
    if "gemini-4-hydrogen" not in chain:
        chain.insert(0, "gemini-4-hydrogen")
    for m in (GEMINI_MODEL, GEMINI_MODEL_FALLBACK):
        if m and m not in chain:
            chain.append(m)
    seen = []
    for m in chain:
        if m not in seen:
            seen.append(m)
    return seen

CHANNEL = env("CHANNEL", "1")
CHANNEL_1_NAME = env("CHANNEL_1_NAME", "ReZain")
CHANNEL_2_NAME = env("CHANNEL_2_NAME", "Channel2")
CHANNEL_3_NAME = env("CHANNEL_3_NAME", "Channel3")

CHANNEL_NAMES = {
    "1": CHANNEL_1_NAME,
    "2": CHANNEL_2_NAME,
    "3": CHANNEL_3_NAME,
}

# Handle kiem tra tren YouTube - dung cho watermark trong moi video.
# Sai handle = ro ri cong ty khac len video cua minh (bug da lam watermark @ReZain
# lot sang ca acc 2 va acc 3).
CHANNEL_HANDLES = {
    "1": env("CHANNEL_1_HANDLE", "@rezain-com"),
    "2": env("CHANNEL_2_HANDLE", "@seigh"),
    "3": env("CHANNEL_3_HANDLE", "@rescey-s4y"),
}
WATERMARK = env("WATERMARK", "") or CHANNEL_HANDLES.get(CHANNEL, "")

# Ngan sach mo tao chay qua dong deu de vi giong noi dai khong ai xem het.
# Do duoi day tu 57 video That 2/10:
#   acc2 (seigh)  <30s: 864 views/video | 30-36s: 631 | 36-40s: 403
#                 40-45s: 57 views/video  <- tuyet doi
#   acc3 (rescey) 36-40s la nho, nen giu ngan rong hon.
SHORT_MAX_SEC_BY_SLOT = {
    "1": 40,
    "2": 38,
    "3": 55,
}
SHORT_MAX_SEC = int(env("SHORT_MAX_SEC", "0")) or SHORT_MAX_SEC_BY_SLOT.get(CHANNEL, 42)
# Story mode dài hơn short (2:10-3:00), short giu nguyen ngan sach theo slot.
STORY_MAX_SEC = int(env("STORY_MAX_SEC", "180"))

DEFAULT_NICHE = {
    "1": "explained - how everyday technology and science actually works - sleep, memory, money, internet, phones, human body, physics of daily life, psychology of habits",
    "2": "human history documentaries - ancient empires, famous wars, kings queens and historical figures, mysteries of lost civilizations",
    "3": "doi song tieng Viet giai thich bang hoat hinh - co the, giac ngu, an uong, tien, thoi quen, thoi tiet, meo dung dien thoai va may tinh, nhung dieu binh thuong ngay ma it nguoi biet",
}

DEFAULT_VOICE = {
    "1": "en-US-ChristopherNeural",
    "2": "en-US-GuyNeural",
    "3": "vi-VN-NamMinhNeural",
}

# One account = one topic. Do not mix niches between channels.
ACCOUNT_TOPICS = {
    "1": "science & everyday technology explained (EN)",
    "2": "human history documentaries (EN)",
    "3": "Vietnamese 3D toon micro-stories (VI)",
}

YOUTUBE_CLIENT_ID = env("YOUTUBE_CLIENT_ID")
YOUTUBE_CLIENT_SECRET = env("YOUTUBE_CLIENT_SECRET")


def slot_token(slot: str) -> str:
    mapped = env("YOUTUBE_REFRESH_TOKEN")
    if slot == "1":
        return mapped
    return env(f"YOUTUBE_REFRESH_TOKEN_{slot}") or mapped


YOUTUBE_REFRESH_TOKEN = slot_token(CHANNEL)
CHANNEL_NAME = CHANNEL_NAMES.get(CHANNEL, CHANNEL_1_NAME)
NICHE_ACTIVE = (
    env("NICHE") if CHANNEL == "1" else env(f"NICHE_{CHANNEL}", "")
) or DEFAULT_NICHE.get(CHANNEL, DEFAULT_NICHE["1"])
VOICE_ACTIVE = (
    (env("VOICE") if CHANNEL == "1" else env(f"VOICE_{CHANNEL}", ""))
    or DEFAULT_VOICE.get(CHANNEL, DEFAULT_VOICE["1"])
)

LANG = "vi" if "viet" in NICHE_ACTIVE.lower() else "en"
LANG_NAME = {"vi": "Vietnamese", "en": "English"}[LANG]

PEXELS_API_KEY = env("PEXELS_API_KEY")
PIXABAY_API_KEY = env("PIXABAY_API_KEY")

SCHEDULE = env("SCHEDULE", "short")
NICHE = NICHE_ACTIVE
VOICE = VOICE_ACTIVE
SHORTS_PER_DAY = int(env("SHORTS_PER_DAY", "3"))
LONG_EVERY_DAYS = int(env("LONG_EVERY_DAYS", "5"))
MAX_DAILY_UPLOADS = int(env("MAX_DAILY_UPLOADS", "30"))
MEDIA_MODE = env("MEDIA_MODE", "mixed")
RETRY_MAX = int(env("RETRY_MAX", "2"))
RETRY_BASE_SEC = int(env("RETRY_BASE_SEC", "30"))
ENABLE_CAPTIONS = env("ENABLE_CAPTIONS", "1") == "1"
ENABLE_COMMENT = env("ENABLE_COMMENT", "1") == "1"
ENABLE_PLAYLIST = env("ENABLE_PLAYLIST", "1") == "1"
ENABLE_THUMB = env("ENABLE_THUMB", "1") == "1"

# Per-slot visual identity. Explicit env override still wins, but if a
# workflow forgets VISUAL_STYLE we still render the right look for the channel.
VISUAL_STYLE_BY_SLOT = {
    "1": "stickman",
    "2": "stock",
    "3": "toon3d",
}
VISUAL_STYLE = env("VISUAL_STYLE", "")
if CHANNEL in VISUAL_STYLE_BY_SLOT and not VISUAL_STYLE:
    VISUAL_STYLE = VISUAL_STYLE_BY_SLOT[CHANNEL]
VISUAL_STYLE = VISUAL_STYLE or "stock"
STICKMAN_FPS = int(env("STICKMAN_FPS", "30"))
STICKMAN_SCENE_SEC = float(env("STICKMAN_SCENE_SEC", "3.0"))
LONG_TARGET_SEC = int(env("LONG_TARGET_SEC", "420"))

# Story mode: micro-story tiếng Việt kiểu "ở thị trấn này..." với nhân vật gốc.
# Không dùng tên/cốt truyện của kênh tham khảo; chỉ học nhịp kể + twist.
STORY_MODE = env("STORY_MODE", "0") == "1"
STORY_SERIES = env("STORY_SERIES", "Ở thị trấn Bún...")
STORY_TARGET_SEC = int(env("STORY_TARGET_SEC", "75"))
SKIP_UPLOAD = env_bool("SKIP_UPLOAD", False)
TOON_FPS = int(env("TOON_FPS", "24"))
TOON_W = int(env("TOON_W", "900"))
TOON_H = int(env("TOON_H", "1920"))
TOON_SCENE_SEC = float(env("TOON_SCENE_SEC", "4.0"))
TOON_3D = env("TOON_3D", "1") == "1"

FONTS_DIR = ROOT / "assets" / "fonts"
FONT_ANTON = FONTS_DIR / "Anton-Regular.ttf"
FONT_POPPINS = FONTS_DIR / "Poppins-Bold.ttf"
FONT_POPPINS_MED = FONTS_DIR / "Poppins-SemiBold.ttf"
SUB_FONT_ASS = env("SUB_FONT_ASS", "DejaVu Sans" if LANG == "vi" else "Poppins")
ACCENT = env("ACCENT_COLOR", "")
if not ACCENT:
    ACCENT_BY_SLOT = {"1": "0xFFC857", "2": "0xFFD700", "3": "0x00E5FF"}
    ACCENT = ACCENT_BY_SLOT.get(CHANNEL, "0xFFD700")
_TRANSITIONS_DEFAULT = "fade,smoothleft,circleopen,slideleft,distance,fadeblack,smoothright"
TRANSITIONS = [
    t.strip() for t in env("TRANSITIONS", _TRANSITIONS_DEFAULT).split(",") if t.strip()
]
FF_CRF = env("FF_CRF", "20")
MEDIA_POLISH = env("MEDIA_POLISH", "1") == "1"
ENABLE_ENDCARD = env("ENABLE_ENDCARD", "1") == "1"

SHORT_FPS = 30
SHORT_W, SHORT_H = 1080, 1920
SHORT_SCENE_SEC = 3

LONG_FPS = 24
LONG_W, LONG_H = 1920, 1080
LONG_MIN_SEC = 300
LONG_SCENE_SEC = 6


def kill_requested() -> bool:
    return KILL_FILE.exists()
