"""Story mode: micro-story tiếng Việt kiểu "ở thị trấn này..." bằng Gemini 4 Hydrogen.

Kênh tham khảo (Rô Tới Chơi) chỉ dùng để học nhịp kể: luật kỳ quặc, nhân vật
có nhược điểm, twist, bài học. Nhân vật/series ở đây là IP gốc, không sao chép.
"""
from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field

import config
import state
from gemini_client import GeminiClient


class SceneModel(BaseModel):
    setting: str = Field(description="town_street|market|school|classroom|house|kitchen|bedroom|shop|alley|park")
    shot: str = Field(description="wide|medium|close|two_shot|pov")
    camera: str = Field(description="static|zoom_in|zoom_out|pan_left|pan_right|shake")
    speaker: str = Field(description="Tên nhân vật đang nói/chính trong scene")
    expression: str = Field(description="neutral|happy|sad|angry|shock|smug|cry|laugh|confused|scared|tired|thinking")
    pose: str = Field(description="idle|point|run|hold|eat|sleep|shrug|facepalm|celebrate")
    action: str = Field(description="Hành động nhìn thấy trên màn hình")
    dialogue: str = Field(description="Lời thoại ngắn, có thể rỗng")
    caption: str = Field(description="Text overlay 2-6 từ")
    sfx: str = Field(description="pop|whoosh|boom|ding|gasp|laugh|none")
    prop: str = Field(description="banh_mi|phone|money|bowl|bed|sign|book|ball|cake|coffee|mirror|clock|none")
    narration: str = Field(description="1-2 câu dẫn chuyện cho voiceover")
    duration: float = Field(description="Thời lượng scene, 3-6 giây")


class EpisodeModel(BaseModel):
    title: str = Field(description="Tiêu đề 3-7 từ, gây tò mò")
    hook: str = Field(description="Câu mở đầu 0-1 giây")
    rule: str = Field(description="Luật kỳ quặc của thị trấn trong tập này")
    logline: str = Field(description="Tóm tắt 1 câu")
    characters: List[str] = Field(description="Các nhân vật xuất hiện")
    scenes: List[SceneModel] = Field(description="8-12 scene")
    twist: str = Field(description="Cú twist")
    moral: str = Field(description="Bài học 1 câu, không giảng đạo")
    thumbnail_text: str = Field(description="Text thumbnail 3-5 từ")
    description: str = Field(description="Mô tả YouTube 2-3 câu + hashtag")
    tags: List[str] = Field(description="5-10 tag")
    voiceover: str = Field(description="Toàn bộ lời dẫn liền mạch, tiếng Việt")
    question: str = Field(description="Câu hỏi ghim comment")


SERIES_BIBLE = """SERIES GỐC: "Ở thị trấn Bún..."
- Nhân vật chính: Mít, 12 tuổi, nhỏ con, nói hơi ngọng, tốt bụng nhưng hay bị hiểu lầm.
- Bạn thân: Tí, nhanh nhảu, hay mách lẻo nhưng thương Mít.
- Người bắt nạt: Hùng, to con, thích khoe mẽ, không ác đến mức phản diện.
- Người lớn: Bà Tư, bán tạp hoá, nói câu nào cũng có ẩn ý; Cô giáo Hạnh, công bằng.
- Thế giới: thị trấn Bún, mỗi tập có một luật kỳ quặc được mọi người coi là bình thường.
- Giọng kể: ngôi thứ nhất của Mít, hài nhẹ, châm biếm nhẹ, không độc ác.
- Bài học: về nói thật, tự tin, tiền, tình bạn, gia đình, thói quen, điện thoại.
- TUYỆT ĐỐI KHÔNG dùng tên Rô, series "Ở thị trấn này...", hay cốt truyện
  của kênh Rô Tới Chơi. Chỉ học nhịp: luật lạ -> bất lợi -> thử sai -> twist -> bài học.
"""


EPISODE_PROMPT = """{bible}

Hãy viết MỘT tập Shorts mới cho series trên.

Yêu cầu:
- Tiếng Việt tự nhiên, xưng "tôi" (Mít kể), câu ngắn, dễ nghe.
- Độ dài voiceover 45-55 giây khi đọc (khoảng 650-800 ký tự).
- 8-12 scene, mỗi scene 3-6 giây.
- Mở đầu bằng hook 0-1 giây, không chào hỏi.
- Luật kỳ quặc phải được giới thiệu bằng một ví dụ cụ thể trong 3-5 giây.
- Mít gặp bất lợi vì luật, thử cách sai, rồi twist bằng chính nhược điểm.
- Kết bằng 1 câu bài học ngắn, không giảng đạo; câu cuối có thể loop lại hook.
- Hình ảnh phải dựng được bằng hoạt hình 2.5D đơn giản (nhân vật đầu to,
  bối cảnh vector): nhân vật, bối cảnh, prop, biểu cảm, camera. Mỗi scene chọn
  setting/shot/camera/prop/expression/pose trong đúng danh sách.
- Không bạo lực máu me, không tục tĩu, không chính trị, an toàn 13+.
- Không dùng lại các tiêu đề đã có: {used}
- Chủ đề gợi ý cho tập này: {theme}
- Tạo bất ngờ, có thể hơi phi lý nhưng phải có logic cảm xúc.

Trả JSON đúng schema. Không thêm chữ ngoài JSON.
"""


THEMES = [
    "nói dối và cái mũi dài",
    "luật ai khen nhiều được quà",
    "luật ai đến muộn phải hát",
    "luật ai dùng điện thoại nhiều bị mất tiếng",
    "luật ai ăn nhanh nhất được về sớm",
    "luật ai khóc to nhất được thương",
    "luật ai mặc đẹp nhất không được vào chợ",
    "luật ai nói tiếng Anh giỏi được miễn bài",
    "luật ai ngủ muộn bị đổi giờ",
    "luật ai cho tiền người khác sẽ giàu hơn",
    "luật ai giúp người lạ bị phạt",
    "luật ai cười nhiều bị coi là khóc",
    "luật ai thông minh phải giả ngu",
    "luật ai thấp nhất được ngồi bàn đầu",
    "luật ai nói thật bị mất quà",
    "luật ai xin lỗi trước là người thắng",
]


def _fallback_episode() -> dict:
    """Episode mẫu để test renderer khi không có GEMINI key."""
    scenes = [
        {
            "setting": "town_street", "shot": "wide", "camera": "zoom_in",
            "speaker": "Mít", "expression": "neutral", "pose": "idle",
            "action": "Mít đi học ngang biển thị trấn Bún.",
            "dialogue": "", "caption": "THỊ TRẤN BÚN",
            "sfx": "whoosh", "prop": "sign",
            "narration": "Ở thị trấn Bún, nói dối là mũi dài ra.",
            "duration": 4.5,
        },
        {
            "setting": "school", "shot": "two_shot", "camera": "pan_right",
            "speaker": "Hùng", "expression": "smug", "pose": "point",
            "action": "Hùng khoe mũi thẳng với cả lớp.",
            "dialogue": "Mũi tôi thẳng nhất trường!",
            "caption": "MŨI THẲNG NHẤT",
            "sfx": "laugh", "prop": "mirror",
            "narration": "Hùng khoe mũi thẳng nhất trường, còn tôi thì mũi tẹt từ bé.",
            "duration": 5.0,
        },
        {
            "setting": "classroom", "shot": "close", "camera": "static",
            "speaker": "Mít", "expression": "confused", "pose": "shrug",
            "action": "Mít nhìn gương, chạm vào mũi.",
            "dialogue": "", "caption": "MŨI TẸT",
            "sfx": "pop", "prop": "mirror",
            "narration": "Tôi ghét cái mũi tẹt của mình, nên quyết định nói dối một lần.",
            "duration": 4.0,
        },
        {
            "setting": "market", "shot": "medium", "camera": "zoom_in",
            "speaker": "Mít", "expression": "smug", "pose": "hold",
            "action": "Mít khoe với Tí là mình biết bay.",
            "dialogue": "Tớ biết bay thật mà!",
            "caption": "TỚ BIẾT BAY",
            "sfx": "ding", "prop": "none",
            "narration": "Tôi bảo với Tí rằng tôi biết bay. Mũi tôi dài ra một đốt ngay lập tức.",
            "duration": 4.5,
        },
        {
            "setting": "market", "shot": "close", "camera": "shake",
            "speaker": "Tí", "expression": "shock", "pose": "point",
            "action": "Tí chỉ vào mũi Mít đang dài ra.",
            "dialogue": "Mũi cậu dài kìa!",
            "caption": "MŨI DÀI RA",
            "sfx": "gasp", "prop": "none",
            "narration": "Tí hét lên. Mũi tôi dài ra, vướng vào cái biển tạp hoá.",
            "duration": 4.5,
        },
        {
            "setting": "shop", "shot": "wide", "camera": "pan_left",
            "speaker": "Bà Tư", "expression": "smug", "pose": "point",
            "action": "Bà Tư nhìn Mít bị mũi mắc vào cửa.",
            "dialogue": "Nói thật đi cháu.",
            "caption": "NÓI THẬT ĐI",
            "sfx": "boom", "prop": "sign",
            "narration": "Bà Tư bảo: nói thật đi. Tôi đành thú nhận mình chẳng biết bay.",
            "duration": 5.0,
        },
        {
            "setting": "shop", "shot": "close", "camera": "zoom_out",
            "speaker": "Mít", "expression": "cry", "pose": "facepalm",
            "action": "Mũi Mít co lại, nước mắt chảy.",
            "dialogue": "Tớ xin lỗi...",
            "caption": "MŨI CO LẠI",
            "sfx": "pop", "prop": "none",
            "narration": "Mũi tôi co lại. Tí cười, nhưng lần này tôi thấy nhẹ cả người.",
            "duration": 4.5,
        },
        {
            "setting": "town_street", "shot": "medium", "camera": "static",
            "speaker": "Mít", "expression": "happy", "pose": "idle",
            "action": "Mít và Tí đi bộ về nhà, hoàng hôn.",
            "dialogue": "Mũi tẹt cũng được, miễn là thật.",
            "caption": "MIỄN LÀ THẬT",
            "sfx": "ding", "prop": "none",
            "narration": "Hóa ra mũi tẹt cũng được, miễn là mình không phải nói dối.",
            "duration": 5.0,
        },
    ]
    return {
        "title": "Luật Nói Dối Ở Thị Trấn Bún",
        "hook": "Ở thị trấn này, nói dối là mũi dài ra.",
        "rule": "Ai nói dối thì mũi dài thêm một đốt.",
        "logline": "Mít nói dối để khoe mình biết bay và bị mũi dài mắc vào cửa hàng.",
        "characters": ["Mít", "Tí", "Hùng", "Bà Tư"],
        "scenes": scenes,
        "twist": "Mít thắng nhờ thú nhận sự thật, không phải nhờ mũi đẹp.",
        "moral": "Mũi tẹt cũng được, miễn là thật.",
        "thumbnail_text": "NÓI DỐI MŨI DÀI",
        "description": "Ở thị trấn Bún, ai nói dối thì mũi dài thêm một đốt. Mít thử nói dối một lần và học được bài học nhớ đời. #shorts #hoathinh #truyenhinh #vietnam",
        "tags": ["hoathinh", "truyenhinh", "vietnam", "shorts", "baihoc", "treem"],
        "voiceover": " ".join(s["narration"] for s in scenes),
        "question": "Nếu nói dối mà mũi dài ra, bạn có dám nói thật không?",
    }


def _normalize(data: dict) -> dict:
    scenes = [s for s in (data.get("scenes") or []) if isinstance(s, dict)]
    if len(scenes) < 6:
        return _fallback_episode()
    scenes = scenes[:12]
    for s in scenes:
        s["narration"] = (s.get("narration") or s.get("dialogue") or s.get("caption") or "").strip()
        s["caption"] = " ".join(str(s.get("caption") or "").split())[:60]
        s["setting"] = str(s.get("setting") or "town_street").strip().lower()
        s["shot"] = str(s.get("shot") or "medium").strip().lower()
        s["camera"] = str(s.get("camera") or "static").strip().lower()
        s["expression"] = str(s.get("expression") or "neutral").strip().lower()
        s["pose"] = str(s.get("pose") or "idle").strip().lower()
        s["sfx"] = str(s.get("sfx") or "none").strip().lower()
        s["prop"] = str(s.get("prop") or "none").strip().lower()
        try:
            s["duration"] = max(2.5, min(float(s.get("duration") or 4.0), 7.0))
        except (TypeError, ValueError):
            s["duration"] = 4.0
    data["scenes"] = scenes
    if not (data.get("voiceover") or "").strip():
        data["voiceover"] = " ".join(s["narration"] for s in scenes)
    data["title"] = " ".join(str(data.get("title") or "Tập mới").split())[:70]
    data["thumbnail_text"] = " ".join(str(data.get("thumbnail_text") or data["title"]).split())[:40]
    data["description"] = str(data.get("description") or data.get("logline") or "").strip()
    tags = [str(t).strip().lstrip("#") for t in (data.get("tags") or []) if str(t).strip()]
    for t in ("shorts", "hoathinh", "truyenhinh", "vietnam"):
        if t not in tags:
            tags.append(t)
    data["tags"] = tags[:12]
    data["characters"] = data.get("characters") or ["Mít", "Tí", "Hùng", "Bà Tư"]
    data["question"] = str(data.get("question") or data.get("moral") or "").strip()
    data["kind"] = "story"
    data["series"] = config.STORY_SERIES
    data["beats"] = [s["caption"] for s in scenes if s["caption"]]
    return data


def next_episode() -> dict:
    used = ", ".join(sorted(state.used_titles())) or "chưa có"
    theme = THEMES[len(state.load()) % len(THEMES)]
    prompt = EPISODE_PROMPT.format(
        bible=SERIES_BIBLE,
        used=used,
        theme=theme,
    )
    try:
        client = GeminiClient()
        ep = client.generate_structured(
            prompt, EpisodeModel, thinking_level="high", max_output_tokens=8192
        )
        data = ep.model_dump() if hasattr(ep, "model_dump") else dict(ep)
        return _normalize(data)
    except Exception as e:
        print(f"[story] Gemini unavailable, using fallback episode: {e}", flush=True)
        return _normalize(_fallback_episode())


def to_scenes(episode: dict) -> list:
    """Chuyển episode thành list scene tương thích assemble/tts cũ."""
    out = []
    for s in episode.get("scenes", []):
        item = dict(s)
        item["narration"] = s.get("narration") or s.get("dialogue") or s.get("caption", "")
        item["caption"] = s.get("caption") or ""
        item["search"] = ""  # story mode không dùng stock search
        out.append(item)
    return out


def voiceover(episode: dict) -> str:
    text = (episode.get("voiceover") or "").strip()
    if text:
        return text
    return " ".join(s.get("narration", "") for s in episode.get("scenes", [])).strip()


def description(episode: dict) -> str:
    base = (episode.get("description") or "").strip()
    series = config.STORY_SERIES
    if series and series not in base:
        base = f"{series} {base}".strip()
    return base
