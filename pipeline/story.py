"""Story mode: anthology tiếng Việt kiểu "ở thị trấn này..." bằng Gemini 4 Hydrogen.

Học nhịp kể của kênh tham khảo: luật kỳ quặc, neo cảm xúc, hệ thống tiếp tay,
twist, kết bằng hình ảnh. Nhân vật/series ở đây là IP gốc, không sao chép.
"""
from __future__ import annotations

import copy
import hashlib
import random
import re
import time
from collections import Counter
from typing import List

from pydantic import BaseModel, Field

import config
import state
from gemini_client import GeminiClient
from pipeline import consistency


class SceneModel(BaseModel):
    setting: str = Field(description="town_street|market|school|classroom|house|kitchen|bedroom|shop|alley|park")
    shot: str = Field(description="wide|medium|close|two_shot|pov")
    camera: str = Field(description="static|zoom_in|zoom_out|pan_left|pan_right|shake")
    speaker: str = Field(description="Tên nhân vật đang nói/chính trong scene")
    other: str = Field(default="", description="Tên nhân vật thứ hai khi shot two_shot, nếu có")
    expression: str = Field(description="neutral|happy|sad|angry|shock|smug|cry|laugh|confused|scared|tired|thinking")
    pose: str = Field(description="idle|point|run|hold|eat|sleep|shrug|facepalm|celebrate")
    action: str = Field(description="Hành động nhìn thấy trên màn hình")
    dialogue: str = Field(description="Lời thoại ngắn, có thể rỗng")
    caption: str = Field(description="Text overlay 2-6 từ")
    sfx: str = Field(description="pop|whoosh|boom|ding|gasp|laugh|none")
    prop: str = Field(description="banh_mi|phone|money|bowl|bed|sign|book|ball|cake|coffee|mirror|clock|watch|none")
    narration: str = Field(description="1-2 câu dẫn chuyện cho voiceover")
    duration: float = Field(description="Thời lượng scene, 4-6 giây")


class WorldBuilding(BaseModel):
    x: float = Field(default=0.0, description="-5..5, lệch trái/phải")
    z: float = Field(default=-8.0, description="-9..-5, càng âm càng xa")
    width: float = Field(default=2.5, description="1.8..4.5")
    height: float = Field(default=5.0, description="3..8")
    depth: float = Field(default=2.0, description="1.5..3")
    color: str = Field(default="#f0b35a", description="Màu tường hex #rrggbb")
    roof: str = Field(default="#7a4b2a", description="Màu mái hex #rrggbb")


class WorldProp(BaseModel):
    asset: str = Field(
        default="tree",
        description="tree|lamp|bench|stall|crate|barrel|sign|fence|flower|well|bike|cart|boat|rock|bush|umbrella|table|chair|flag",
    )
    x: float = Field(default=0.0, description="-3.4..3.4")
    z: float = Field(default=-2.0, description="-7..3")
    scale: float = Field(default=1.0, description="0.6..1.6")
    color: str = Field(default="", description="Màu hex #rrggbb hoặc rỗng")
    rotation: float = Field(default=0.0, description="Xoay quanh trục Y, -180..180 độ")


class WorldModel(BaseModel):
    name: str = Field(default="Thị trấn Bún", description="Tên địa điểm 2-5 từ, tiếng Việt")
    description: str = Field(default="", description="Mô tả ngắn 1 câu")
    sky_color: str = Field(default="#8fd3ff", description="Màu trời hex #rrggbb")
    ground_color: str = Field(default="#7ccf78", description="Màu đất/sân hex #rrggbb")
    time_of_day: str = Field(default="day", description="day|sunset|night|dawn")
    weather: str = Field(default="clear", description="clear|cloudy|rain|fog")
    road: bool = Field(default=True, description="Có đường nhựa chạy ngang không")
    buildings: List[WorldBuilding] = Field(default_factory=list, description="2-5 toà nhà")
    props: List[WorldProp] = Field(default_factory=list, description="6-14 món đồ")
    palette: List[str] = Field(default_factory=list, description="3-5 màu hex chủ đạo")


class EpisodeModel(BaseModel):
    title: str = Field(description="Tiêu đề 3-5 từ, danh từ cụ thể, gây tò mò")
    hook: str = Field(description="Câu mở đầu 0-2 giây: luật + cái giá")
    rule: str = Field(description="Luật kỳ quặc của thị trấn trong tập này")
    cost: str = Field(description="Cái giá cụ thể khi vi phạm luật")
    loophole: str = Field(description="Kẽ hở hoặc cách luật bị lách")
    protagonist: str = Field(description="Tên, tuổi, khuyết điểm và điều đang muốn")
    characters: List[str] = Field(description="2-4 nhân vật mới, gồm protagonist")
    relationship: str = Field(description="Quan hệ cảm xúc trung tâm của tập")
    institution: str = Field(description="Tổ chức/người vận hành luật")
    emotional_target: str = Field(description="Người mà câu chuyện muốn bảo vệ")
    twist_type: str = Field(description="hidden_sacrifice|identity|system|protection|loop|memory|rescue|transfer")
    logline: str = Field(description="Tóm tắt 1 câu")
    scenes: List[SceneModel] = Field(description="28-40 scene")
    twist: str = Field(description="Cú twist hoặc bài học chốt")
    ending_line: str = Field(description="Câu kết hình ảnh/cảm xúc, có thể là twist hoặc bài học ngắn")
    moral: str = Field(default="", description="Ghi chú nội bộ, không đưa vào lời kể")
    thumbnail_text: str = Field(description="Text thumbnail 3-5 từ")
    description: str = Field(description="Mô tả YouTube 2-3 câu + hashtag")
    tags: List[str] = Field(description="5-10 tag")
    voiceover: str = Field(description="Toàn bộ lời dẫn liền mạch, tiếng Việt")
    question: str = Field(description="Câu hỏi ghim comment")


SERIES_BIBLE = """SERIES GỐC: "Ở thị trấn Bún..." (anthology)
- Mỗi tập là một câu chuyện độc lập, dàn nhân vật MỚI. Không dùng lại Mít/Tí/Hùng/Bà Tư.
- Thị trấn Bún chỉ là bối cảnh chung, không phải một nhóm nhân vật cố định.
- Nhân vật chính: người thường 10-70 tuổi, có khuyết điểm, bí mật và một điều đang muốn.
- Mỗi tập có 1-2 người thân/bạn/hàng xóm và 1 tổ chức hoặc người vận hành luật.
- Giọng kể ngôi thứ nhất, câu ngắn, chi tiết cụ thể, hài nhẹ nhưng có cảm xúc thật.
- Học nhịp của kênh tham khảo: luật lạ -> neo cảm xúc -> hệ thống tiếp tay -> thử phá luật -> twist.
- TUYỆT ĐỐI KHÔNG dùng tên Rô, "Rô Tới Chơi", nhân vật hay cốt truyện của họ.
"""


WORLD_ASSETS = consistency.WORLD_ASSETS

ASSET_CATALOG = ", ".join(sorted(WORLD_ASSETS))

WORLD_PROMPT = """{bible}

TẬP MỚI: {title}
LUẬT: {rule}
TÓM TẮT: {logline}
CÁC BỐI CẢNH: {settings}

Bạn là art director của series hoạt hình 3D. Hãy thiết kế MỘT thế giới 3D riêng
cho tập này, dựng hoàn toàn từ các asset có sẵn dưới đây.

ASSET_CATALOG: {assets}

Quy tắc:
- Chỉ dùng asset trong ASSET_CATALOG. Không bịa vật thể mới.
- 2-5 toà nhà ở phía xa (x -5..5, z -9..-5), 6-14 prop rải hai bên.
- Prop trong khoảng x -3.4..3.4, z -7..3 để camera dọc còn thấy.
- Giữ vùng trung tâm x -1.5..1.5, z -1.5..1.5 trống cho nhân vật đứng.
- Màu hex #rrggbb, hài hoà, đúng không khí câu chuyện.
- time_of_day: day|sunset|night|dawn; weather: clear|cloudy|rain|fog.
- Tên địa điểm ngắn, tiếng Việt, không dùng tên kênh tham khảo.
- Trả JSON đúng schema. Không thêm chữ ngoài JSON.
"""

EPISODE_PROMPT = """{bible}

Hãy viết MỘT Shorts mới (dài 2:10-3:00, khoảng {target} giây) cho series trên.

Yêu cầu bắt buộc:
- Tiếng Việt tự nhiên, ngôi thứ nhất, câu ngắn, dễ nghe.
- 28-40 scene, mỗi scene 4-6 giây; voiceover khoảng {target} giây.
- Voiceover khoảng 1.900-2.600 ký tự (~450-620 từ), đọc tự nhiên 2:10-3:00.
- Câu đầu tiên của voiceover PHẢI bắt đầu đúng bằng "Ở thị trấn này", rồi mới
  nêu luật kỳ quặc + cái giá; không chào hỏi, không giải thích dài.
- 0-3 giây: hook "Ở thị trấn này..." + luật + cái giá.
- 3-20 giây: neo cảm xúc — nhân vật chính, quan hệ, thứ họ sắp mất.
- 20-70 giây: thị trấn coi luật là bình thường; một tổ chức/người kiếm lời từ luật.
- 70-120 giây: nhân vật thử phá luật hoặc dùng kẽ hở; cái giá lộ dần.
- 120-155 giây: twist đổi nghĩa toàn bộ luật.
- 155-{target} giây: kết bằng twist HOẶC một hình ảnh/câu nói cảm xúc.
- TUYỆT ĐỐI KHÔNG kết bằng "bài học là...", "hãy...", hay câu giảng đạo.
- Không dùng lại dàn nhân vật Mít/Tí/Hùng/Bà Tư. Tạo 2-4 nhân vật mới.
- Phải có 1 vật thể/chi tiết cụ thể làm linh hồn câu chuyện.
- Phải có ít nhất một con số, ngày tháng, giá tiền hoặc thời hạn cụ thể.
- Ưu tiên twist thuộc một trong các loại:
  hidden_sacrifice, identity, system, protection, loop, memory, rescue, transfer.
- Tiêu đề 3-5 từ, là danh từ/cụm danh từ cụ thể, đọc tự nhiên như tên truyện ngắn;
  KHÔNG ghép từ rời, KHÔNG bắt đầu bằng "Luật", KHÔNG dùng "POV", KHÔNG dùng câu hỏi.
- Hình ảnh 3D toon: mỗi scene chọn setting/shot/camera/prop/expression/pose
  trong đúng danh sách; thêm "other" nếu two_shot.
- Bắt buộc dùng ÍT NHẤT 4 bối cảnh khác nhau trong cả tập (ví dụ:
  town_street, shop, house, alley, market, kitchen, park, school, classroom,
  bedroom). Không quá 3 scene liên tiếp cùng một bối cảnh; phải có ít nhất
  một ngoại cảnh và một nội cảnh.
- Không bạo lực máu me, không tục tĩu, không chính trị, an toàn 13+.
- Tránh trùng ý tưởng với các tập gần đây:
{recent}
- Không dùng lại tiêu đề: {used}
- Hướng ý tưởng cho tập này (chỉ là gợi ý, đừng bám máy móc): {theme}
- Có thể phi lý nhưng phải có logic cảm xúc; ưu tiên chi tiết đời thường.

Trả JSON đúng schema. Không thêm chữ ngoài JSON.
"""


THEME_FAMILIES = [
    "một thứ trên cơ thể bị đem ra đổi",
    "tên hoặc ký ức bị mua bán",
    "thời gian bị đánh cắp",
    "một vật thể tưởng vô hại",
    "một tổ chức biến luật thành dịch vụ",
    "người thân che giấu cái giá",
    "đứa trẻ phát hiện sự thật của người lớn",
    "cả thị trấn cùng tiếp tay",
    "một nghề mới sinh ra từ luật",
    "giá trị bị đảo ngược",
    "một lời hứa bị hiểu sai",
    "thứ bị cấm lại là thứ duy nhất cứu người",
    "người hùng hoá ra là người gây ra luật",
    "một món quà có điều kiện",
    "nơi chốn biết nhiều hơn con người",
    "một đêm thay đổi tất cả",
    "người chết vẫn còn một việc chưa xong",
    "sự thật bị giấu trong một vật nhỏ",
    "một cuộc thi có luật kỳ quặc",
    "người yếu thế dùng luật để phản kháng",
]


def _fallback_world(seed_text: str = "") -> dict:
    world = {
        "name": "Thị trấn Bún",
        "description": "Thị trấn nhỏ với chợ, trường học và những luật kỳ quặc.",
        "sky_color": "#8fd3ff",
        "ground_color": "#7ccf78",
        "time_of_day": "day",
        "weather": "clear",
        "road": True,
        "buildings": [
            {"x": -5.4, "z": -8.2, "width": 3.0, "height": 5.6, "depth": 2.2, "color": "#f0b35a", "roof": "#7a4b2a"},
            {"x": -1.7, "z": -8.8, "width": 2.5, "height": 7.0, "depth": 2.0, "color": "#8ec9e8", "roof": "#3d6d8c"},
            {"x": 2.1, "z": -8.4, "width": 2.7, "height": 5.1, "depth": 2.1, "color": "#e38f93", "roof": "#7a3d43"},
            {"x": 5.7, "z": -8.0, "width": 2.6, "height": 4.2, "depth": 2.0, "color": "#9bd39c", "roof": "#3f7042"},
        ],
        "props": [
            {"asset": "tree", "x": -7.6, "z": -2.2, "scale": 1.0},
            {"asset": "tree", "x": 7.6, "z": -2.2, "scale": 1.1},
            {"asset": "lamp", "x": -3.9, "z": 1.2, "scale": 1.0},
            {"asset": "lamp", "x": 3.9, "z": 1.2, "scale": 1.0},
            {"asset": "stall", "x": -3.2, "z": -2.4, "scale": 1.0},
            {"asset": "stall", "x": 3.2, "z": -2.4, "scale": 1.0},
            {"asset": "bench", "x": -4.8, "z": 0.8, "scale": 1.0},
            {"asset": "flower", "x": 5.0, "z": 0.6, "scale": 1.0},
            {"asset": "sign", "x": 1.2, "z": -2.8, "scale": 1.0},
            {"asset": "bush", "x": -6.0, "z": 1.4, "scale": 1.0},
        ],
        "palette": ["#8fd3ff", "#7ccf78", "#f0b35a", "#e38f93", "#7a4b2a"],
    }
    if seed_text:
        # Even without Gemini the stage still belongs to this episode: the time
        # of day and the weather come from the story idea, not a constant.
        seed = int(hashlib.md5(str(seed_text).encode("utf-8")).hexdigest()[:8], 16)
        world["time_of_day"] = ("day", "sunset", "dawn", "day", "night")[seed % 5]
        world["weather"] = ("clear", "clear", "cloudy", "clear", "fog")[(seed // 5) % 5]
        if world["time_of_day"] == "night":
            world["sky_color"] = "#243a63"
            world["palette"][0] = "#243a63"
        elif world["time_of_day"] == "sunset":
            world["sky_color"] = "#f5a06a"
            world["palette"][0] = "#f5a06a"
        elif world["time_of_day"] == "dawn":
            world["sky_color"] = "#d9e6f5"
            world["palette"][0] = "#d9e6f5"
    return world


def _fallback_episode() -> dict:
    """Episode mẫu 75 giây để test renderer khi không có GEMINI key."""

    def scene(setting, shot, speaker, other, expression, pose, prop, caption, narration, duration=5.2):
        return {
            "setting": setting, "shot": shot, "camera": "static",
            "speaker": speaker, "other": other, "expression": expression, "pose": pose,
            "action": narration, "dialogue": "", "caption": caption,
            "sfx": "none", "prop": prop, "narration": narration, "duration": duration,
        }

    scenes = [
        scene("town_street", "wide", "Ly", "Bà Bảy", "neutral", "idle", "clock",
              "ĐỒNG HỒ TÊN", "Ở thị trấn Bún, mỗi người có một chiếc đồng hồ đếm số lần được gọi tên. Kim về 0 thì họ quên mất mình là ai."),
        scene("house", "close", "Ly", "", "scared", "hold", "clock",
              "BA NGÀY", "Đồng hồ của bà Bảy chỉ còn đúng ba ngày. Bà vẫn cười, bảo bà già rồi, quên cũng được."),
        scene("shop", "medium", "Ông Chín", "Ly", "smug", "point", "money",
              "TIỆM THỜI GIAN", "Ông Chín mở tiệm cầm đồ thời gian. Ai muốn thêm một năm, chỉ cần bán một ký ức."),
        scene("shop", "close", "Ly", "", "thinking", "hold", "money",
              "BÁN KÝ ỨC", "Tôi đem ký ức đầu tiên ra đổi: ngày bà dạy tôi đi xe đạp. Ông Chín trả tôi một tháng."),
        scene("school", "two_shot", "Na", "Ly", "happy", "point", "none",
              "GỌI TÊN", "Na bảo muốn giữ tên thì phải có người gọi mỗi ngày. Tôi nhờ Na gọi tên bà Bảy thật to."),
        scene("town_street", "medium", "Ly", "Na", "neutral", "run", "sign",
              "MỖI NGƯỜI MỘT TÊN", "Cả thị trấn gọi tên nhau như gọi đò."),
        scene("house", "close", "Bà Bảy", "Ly", "confused", "idle", "clock",
              "BÀ QUÊN", "Sáng hôm sau, bà hỏi tôi là ai. Đồng hồ của bà vẫn chạy, nhưng kim tên đã quay ngược."),
        scene("shop", "close", "Ly", "", "cry", "hold", "money",
              "MẤT TUỔI THƠ", "Tôi bán tiếp ký ức thứ hai, rồi thứ ba. Tôi quên Na, quên cả bánh bà làm."),
        scene("town_street", "wide", "Bà Bảy", "Ly", "tired", "run", "clock",
              "BÀ VẪN NHỚ", "Bà chạy ra giữa phố, gọi đúng tên tôi dù đồng hồ đã về 0."),
        scene("house", "close", "Bà Bảy", "Ly", "sad", "hold", "clock",
              "BÀ CẦN CON", "Tôi định bán nốt ký ức cuối cùng. Bà giữ tay tôi lại: Bà không cần thêm thời gian, bà cần con gọi bà."),
        scene("town_street", "close", "Ly", "", "cry", "idle", "none",
              "BÀ BẢY", "Tôi gọi: Bà Bảy ơi. Chiếc đồng hồ trên tay bà kêu một tiếng, rồi kim dừng hẳn."),
        scene("house", "two_shot", "Ly", "Bà Bảy", "happy", "hold", "clock",
              "KIM DỪNG", "Bà vẫn quên ngày tháng, quên tên mình. Nhưng mỗi sáng, bà vẫn mở cửa khi nghe tôi gọi."),
        scene("town_street", "wide", "Ly", "Bà Bảy", "happy", "idle", "none",
              "TÊN CỦA BÀ", "Ông Chín dẹp tiệm. Cả thị trấn tập gọi tên nhau. Còn tôi, tôi gọi bà mỗi ngày."),
        scene("house", "close", "Ly", "", "happy", "idle", "clock",
              "BÀ VẪN ĐỢI", "Bà bảo bà giỏi nhớ tên con hơn nhớ tuổi mình. Tôi tin bà."),
    ]
    return {
        "title": "Chiếc Đồng Hồ Của Bà",
        "hook": "Ở thị trấn này, ai bị quên tên quá lâu sẽ quên luôn mình là ai.",
        "rule": "Mỗi người có một chiếc đồng hồ đếm số lần được gọi tên; kim về 0 thì họ quên mất bản thân.",
        "cost": "Bán một ký ức để mua thêm thời gian.",
        "loophole": "Một người có thể giữ tên người khác bằng cách gọi tên họ mỗi ngày.",
        "protagonist": "Ly, 12 tuổi, hay quên, sống với bà Bảy.",
        "characters": ["Ly", "Bà Bảy", "Ông Chín", "Na"],
        "relationship": "bà cháu",
        "institution": "tiệm cầm đồ thời gian của ông Chín",
        "emotional_target": "Bà Bảy",
        "twist_type": "hidden_sacrifice",
        "logline": "Ly bán ký ức để mua thời gian cho bà, rồi phát hiện bà chỉ cần được gọi tên.",
        "scenes": scenes,
        "twist": "Bà Bảy đã quên mình từ lâu, nhưng vẫn nhớ tên Ly vì Ly gọi bà mỗi ngày.",
        "ending_line": "Bà bảo bà giỏi nhớ tên con hơn nhớ tuổi mình.",
        "moral": "",
        "thumbnail_text": "ĐỒNG HỒ CỦA BÀ",
        "description": "Ở thị trấn Bún, mỗi người có một chiếc đồng hồ đếm số lần được gọi tên. Ly bán ký ức để mua thời gian cho bà. #shorts #hoathinh #truyenhinh #vietnam",
        "tags": ["hoathinh", "truyenhinh", "vietnam", "shorts", "giadinh", "bi"],
        "voiceover": " ".join(s["narration"] for s in scenes),
        "question": "Nếu quên tên một người, bạn có còn nhớ họ là ai?",
        "world": _fallback_world(),
    }


_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _hex_or(value, fallback: str) -> str:
    s = str(value or "").strip()
    return s.lower() if _HEX_RE.match(s) else fallback


def _clamp(value, lo: float, hi: float, fallback: float) -> float:
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return fallback


def _normalize_world(raw) -> dict:
    """Clamp Gemini's world spec to the asset catalog and safe stage bounds."""
    if isinstance(raw, BaseModel):
        raw = raw.model_dump()
    base = _fallback_world()
    if not isinstance(raw, dict):
        return base

    out = copy.deepcopy(base)
    out["name"] = " ".join(str(raw.get("name") or base["name"]).split())[:40] or base["name"]
    out["description"] = " ".join(str(raw.get("description") or "").split())[:180]
    out["sky_color"] = _hex_or(raw.get("sky_color"), base["sky_color"])
    out["ground_color"] = _hex_or(raw.get("ground_color"), base["ground_color"])
    tod = str(raw.get("time_of_day") or "day").strip().lower()
    out["time_of_day"] = tod if tod in {"day", "sunset", "night", "dawn"} else "day"
    weather = str(raw.get("weather") or "clear").strip().lower()
    out["weather"] = weather if weather in {"clear", "cloudy", "rain", "fog"} else "clear"
    road = raw.get("road", True)
    out["road"] = road.lower() in {"1", "true", "yes"} if isinstance(road, str) else bool(road)

    buildings = []
    for b in (raw.get("buildings") or [])[:5]:
        if isinstance(b, BaseModel):
            b = b.model_dump()
        if not isinstance(b, dict):
            continue
        buildings.append({
            "x": _clamp(b.get("x"), -5.5, 5.5, 0.0),
            "z": _clamp(b.get("z"), -9.0, -5.0, -8.0),
            "width": _clamp(b.get("width"), 1.8, 4.5, 2.5),
            "height": _clamp(b.get("height"), 3.0, 8.0, 5.0),
            "depth": _clamp(b.get("depth"), 1.5, 3.0, 2.0),
            "color": _hex_or(b.get("color"), "#f0b35a"),
            "roof": _hex_or(b.get("roof"), "#7a4b2a"),
        })
    if len(buildings) < 2:
        buildings.extend(copy.deepcopy(base["buildings"][: 2 - len(buildings)]))
    out["buildings"] = buildings[:5]

    props = []
    for p in (raw.get("props") or [])[:16]:
        if isinstance(p, BaseModel):
            p = p.model_dump()
        if not isinstance(p, dict):
            continue
        asset = str(p.get("asset") or "").strip().lower()
        if asset not in WORLD_ASSETS:
            continue
        x = _clamp(p.get("x"), -3.4, 3.4, 0.0)
        z = _clamp(p.get("z"), -7.0, 3.0, -2.0)
        if abs(x) < 1.5 and -1.5 < z < 1.5:
            continue
        props.append({
            "asset": asset,
            "x": round(x, 2),
            "z": round(z, 2),
            "scale": round(_clamp(p.get("scale"), 0.6, 1.6, 1.0), 2),
            "color": _hex_or(p.get("color"), ""),
            "rotation": round(_clamp(p.get("rotation"), -180.0, 180.0, 0.0), 1),
        })
    if len(props) < 6:
        for extra in base["props"]:
            if len(props) >= 6:
                break
            if all(extra["asset"] != p["asset"] or abs(extra["x"] - p["x"]) > 0.5 for p in props):
                props.append(copy.deepcopy(extra))
    out["props"] = props[:14]

    palette = []
    for color in (raw.get("palette") or [])[:5]:
        c = _hex_or(color, "")
        if c and c not in palette:
            palette.append(c)
    out["palette"] = palette if len(palette) >= 3 else base["palette"]
    return out


def _generate_world(episode: dict) -> dict:
    scenes = episode.get("scenes") or []
    settings = ", ".join(sorted({str(s.get("setting") or "town_street") for s in scenes})) or "town_street"
    prompt = WORLD_PROMPT.format(
        bible=SERIES_BIBLE,
        title=episode.get("title") or "Tập mới",
        rule=episode.get("rule") or "",
        logline=episode.get("logline") or "",
        settings=settings,
        assets=ASSET_CATALOG,
    )
    started = time.time()
    try:
        client = GeminiClient(max_retries=1)
        client.models = [config.GEMINI_MODEL]
        world = client.generate_structured(
            prompt,
            WorldModel,
            thinking_level="low",
            max_output_tokens=2048,
            http_timeout_ms=180000,
        )
        data = world.model_dump() if hasattr(world, "model_dump") else dict(world)
        data = _normalize_world(data)
        print(
            f"[world] Gemini built: {data['name']} "
            f"({len(data['buildings'])} buildings, {len(data['props'])} props) "
            f"in {time.time() - started:.1f}s",
            flush=True,
        )
        return data
    except Exception as e:
        print(f"[world] Gemini unavailable, using fallback world: {e}", flush=True)
        return _normalize_world(_fallback_world(str(episode.get("title") or "")))


# Backdrops the renderer can build. An episode should visit several of these
# instead of parking the camera in one repeated stage.
SETTING_ROTATION = (
    "town_street", "house", "shop", "market", "school",
    "alley", "kitchen", "park", "classroom", "bedroom",
)


def _vary_settings(scenes: list, title: str = "") -> list:
    """Spread one episode over several backdrops (deterministic, seed = title).

    Only scenes whose narration does not name a place are reassigned, and a
    setting is never reused back-to-back, so the voice-over stays true while the
    map keeps moving with the story.
    """
    if len(scenes) < 4:
        return scenes
    counts = Counter(str(s.get("setting") or "town_street") for s in scenes)
    cap = max(2, len(scenes) // 4)
    if len(counts) >= 3 and max(counts.values()) <= cap:
        return scenes
    seed = int(hashlib.md5(str(title).encode("utf-8")).hexdigest()[:8], 16) if title else 0
    shift = seed % len(SETTING_ROTATION)
    order = list(SETTING_ROTATION[shift:]) + list(SETTING_ROTATION[:shift])
    used = set(counts)
    for index, scene in enumerate(scenes):
        if consistency.mentions_setting(scene.get("narration") or ""):
            continue
        if str(scene.get("prop") or "") == "bed":
            continue  # a bed only belongs in a room; do not move the scene
        setting = str(scene.get("setting") or "town_street")
        neighbour = str(scenes[index - 1].get("setting") or "") if index else ""
        if counts[setting] <= cap and setting != neighbour:
            continue
        for candidate in order:
            if candidate == setting or candidate == neighbour:
                continue
            # Prefer a backdrop the episode has not used yet.
            if counts[candidate] >= cap or (candidate in used and len(used) < 3):
                continue
            counts[setting] -= 1
            counts[candidate] += 1
            used.add(candidate)
            scene["setting"] = candidate
            break
    return scenes


SETTING_POOL = [
    "town_street", "shop", "house", "alley", "market",
    "kitchen", "park", "school", "classroom", "bedroom",
]


def _diversify_settings(scenes: list[dict]) -> None:
    counts = {}
    for scene in scenes:
        key = str(scene.get("setting") or "town_street")
        counts[key] = counts.get(key, 0) + 1
    if len(counts) >= 3 and max(counts.values()) <= max(4, len(scenes) // 3):
        return
    dominant = max(counts, key=counts.get)
    plan = [
        "town_street", dominant, "alley", "house", "market", dominant,
        "house", "alley", "town_street", dominant, "market", "house",
        "alley", "town_street", "house",
    ]
    for index, scene in enumerate(scenes):
        # A bed only belongs in a room, and a scene whose narration names a
        # place must keep that place - same rules as _vary_settings.
        if index == 0 or str(scene.get("prop") or "") == "bed":
            continue
        if consistency.mentions_setting(scene.get("narration") or ""):
            continue
        scene["setting"] = plan[index % len(plan)]


def _normalize(data: dict) -> dict:
    scenes = [s for s in (data.get("scenes") or []) if isinstance(s, dict)]
    if len(scenes) < 8:
        return _fallback_episode()
    scenes = scenes[:40]
    for s in scenes:
        s["narration"] = (s.get("narration") or s.get("dialogue") or s.get("caption") or "").strip()
        s["caption"] = " ".join(str(s.get("caption") or "").split())[:60]
        s["setting"] = str(s.get("setting") or "town_street").strip().lower()
        s["shot"] = str(s.get("shot") or "medium").strip().lower()
        s["camera"] = str(s.get("camera") or "static").strip().lower()
        s["speaker"] = str(s.get("speaker") or "").strip()
        s["other"] = str(s.get("other") or "").strip()
        s["expression"] = str(s.get("expression") or "neutral").strip().lower()
        s["pose"] = str(s.get("pose") or "idle").strip().lower()
        s["sfx"] = str(s.get("sfx") or "none").strip().lower()
        s["prop"] = str(s.get("prop") or "none").strip().lower()
        try:
            s["duration"] = max(4.0, min(float(s.get("duration") or 4.8), 6.0))
        except (TypeError, ValueError):
            s["duration"] = 4.8
    data["scenes"] = scenes
    # Two variety passes came out of the merge. Ours moves only scenes whose
    # narration does not name a place; upstream's blunt plan is the last resort
    # when an episode still sits in one or two backdrops.
    scenes = _vary_settings(scenes, str(data.get("title") or ""))
    if len({str(s.get("setting") or "") for s in scenes}) < 3:
        _diversify_settings(scenes)
    warnings = []
    fixed = []
    for index, scene in enumerate(scenes, start=1):
        scene, scene_warnings = consistency.fix_scene(scene)
        warnings.extend(f"scene {index}: {w}" for w in scene_warnings)
        fixed.append(scene)
    scenes = fixed
    data["scenes"] = scenes
    data["consistency_warnings"] = warnings
    if warnings:
        print(f"[story] consistency: {len(warnings)} warning(s)", flush=True)

    if not (data.get("voiceover") or "").strip():
        data["voiceover"] = " ".join(s["narration"] for s in scenes)

    characters = [str(c).strip() for c in (data.get("characters") or []) if str(c).strip()]
    if not characters:
        characters = list(dict.fromkeys(
            s["speaker"] for s in scenes if s.get("speaker")
        ))
    data["characters"] = characters or ["Nhân vật chính"]

    data["protagonist"] = str(data.get("protagonist") or data["characters"][0]).strip()
    data["relationship"] = str(data.get("relationship") or "gia đình").strip()
    data["institution"] = str(data.get("institution") or "một tổ chức trong thị trấn").strip()
    data["emotional_target"] = str(data.get("emotional_target") or data["relationship"]).strip()
    data["cost"] = str(data.get("cost") or "mất một thứ không thể lấy lại").strip()
    data["loophole"] = str(data.get("loophole") or "một kẽ hở tưởng vô hại").strip()
    data["twist_type"] = str(data.get("twist_type") or "hidden_sacrifice").strip().lower()
    data["ending_line"] = str(data.get("ending_line") or "").strip()
    data["moral"] = str(data.get("moral") or "").strip()
    if data["ending_line"] and data["ending_line"] not in data["voiceover"]:
        data["voiceover"] = (data["voiceover"].rstrip() + " " + data["ending_line"]).strip()

    data["title"] = " ".join(str(data.get("title") or "Tập mới").split())[:70]
    data["thumbnail_text"] = " ".join(str(data.get("thumbnail_text") or data["title"]).split())[:40]
    data["description"] = str(data.get("description") or data.get("logline") or "").strip()
    tags = [str(t).strip().lstrip("#") for t in (data.get("tags") or []) if str(t).strip()]
    for t in ("shorts", "hoathinh", "truyenhinh", "vietnam"):
        if t not in tags:
            tags.append(t)
    data["tags"] = tags[:12]
    data["question"] = str(
        data.get("question")
        or "Nếu bạn ở trong hoàn cảnh này, bạn sẽ chọn gì?"
    ).strip()
    data["kind"] = "story"
    data["series"] = config.STORY_SERIES
    data["beats"] = [s["caption"] for s in scenes if s["caption"]]
    data["world"] = _normalize_world(data.get("world"))
    world, world_warnings = consistency.fix_world(data["world"])
    data["world"] = world
    data.setdefault("consistency_warnings", []).extend(world_warnings)
    return data


def _recent_story_ideas(limit: int = 8) -> str:
    lines = []
    for rec in state.load():
        if rec.get("kind") != "story":
            continue
        idea = rec.get("idea") or {}
        title = str(idea.get("title") or rec.get("title") or "").strip()
        if not title:
            continue
        rule = str(idea.get("rule") or "").strip()
        twist = str(idea.get("twist") or "").strip()
        line = f"- {title}"
        if rule:
            line += f" | luật: {rule[:100]}"
        if twist:
            line += f" | twist: {twist[:80]}"
        lines.append(line)
        if len(lines) >= limit:
            break
    return "\n".join(lines) or "- chưa có tập story nào"


def _pick_theme() -> str:
    recent = _recent_story_ideas(10).lower()
    fresh = [t for t in THEME_FAMILIES if t.lower() not in recent]
    return random.choice(fresh or THEME_FAMILIES)


def next_episode() -> dict:
    used = ", ".join(sorted(state.used_titles())) or "chưa có"
    recent = _recent_story_ideas(8)
    theme = _pick_theme()
    prompt = EPISODE_PROMPT.format(
        bible=SERIES_BIBLE,
        used=used,
        theme=theme,
        recent=recent,
        target=max(60, int(config.STORY_MAX_SEC)),
    )
    try:
        client = GeminiClient()
        ep = client.generate_structured(
            prompt, EpisodeModel, thinking_level="high", max_output_tokens=12000
        )
        data = ep.model_dump() if hasattr(ep, "model_dump") else dict(ep)
        data = _normalize(data)
        print(f"[story] Gemini built: {data['title']}", flush=True)
    except Exception as e:
        print(f"[story] Gemini unavailable, using fallback episode: {e}", flush=True)
        data = _normalize(_fallback_episode())
    data["world"] = _generate_world(data)
    world, world_warnings = consistency.fix_world(data["world"])
    data["world"] = world
    data.setdefault("consistency_warnings", []).extend(world_warnings)
    return data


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
