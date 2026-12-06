# MoneyPrint – ReZain YT Autopilot

Faceless space/science YouTube pipeline: plan → research → script → TTS → stock media → ffmpeg → YouTube upload. Runs on GitHub Actions; local machine only runs the dashboard.

## Setup

1. `pip install -r requirements.txt`
2. Copy `.env.example` → `.env`, fill keys.
3. Get YouTube `refresh_token` (one-time local login):

```bash
python scripts/get_refresh_token.py
```

4. Put all `.env` values into GitHub **Settings → Secrets and variables → Actions**:

| Secret | Value |
|---|---|
| `GEMINI_KEY_A` / `GEMINI_KEY_B` | 2 free AI Studio keys (auto-rotate) |
| `GEMINI_MODEL` | `gemini-flash-latest` (auto-tracks newest free Flash) |
| `GEMINI_MODEL_FALLBACK` | `gemini-3.5-flash` (stable GA backup) |
| `GEMINI_MODELS` | optional comma list override; default 9-model chain: flash-latest → 3.5 → 3.5-lite → 3.6 → 3.7 → 3.8 → 3.1-lite → 2.5 → 2.5-lite |
| `YOUTUBE_CLIENT_ID` / `YOUTUBE_CLIENT_SECRET` | OAuth Desktop client |
| `YOUTUBE_REFRESH_TOKEN` | one-time local login output |
| `PEXELS_API_KEY` | free stock API |
| `PIXABAY_API_KEY` | optional |

## Local commands

```bash
python main.py short        # one <60s vertical Short (video clips + burned subs)
python main.py story        # one Vietnamese toon micro-story Short (slot 3)
python main.py long         # one >5min video
python main.py plan         # only generate idea bank
python main.py dashboard    # local log dashboard (port 5050)
python main.py retry VIDEO_ID
python main.py delete YT_VIDEO_ID   # delete a YouTube upload
```

## Story mode (slot 3)

`story` dùng Gemini 4 Hydrogen để viết một tập micro-story tiếng Việt gốc
(series "Ở thị trấn Bún..."), rồi render bằng **`pipeline/toon3d.py`** (3D thật:
Three.js + headless Chromium) và tự fallback về `pipeline/toon.py` (2.5D) nếu
môi trường chưa có Node/Chromium:

- nhân vật 3D đầu to, mắt biểu cảm, tóc/quần áo riêng
- bối cảnh 3D nhiều lớp, đèn + bóng đổ, prop, camera zoom/pan/shake
- text overlay, SFX, caption karaoke
- 8–12 scene, 45–55 giây

Cài renderer 3D:

```bash
npm ci
```

Cấu hình chính:

```env
VISUAL_STYLE=toon3d
STORY_MODE=1
STORY_SERIES=Ở thị trấn Bún...
STORY_TARGET_SEC=50
TOON_3D=1
TOON_FPS=30
TOON_W=1080
TOON_H=1920
GEMINI_MODEL=gemini-4-hydrogen
GEMINI_MODELS=gemini-4-hydrogen,gemini-3.8-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite
GEMINI_RPM=18
```

`GEMINI_RPM=18` giữ dưới giới hạn free tier 20 req/phút; một tập story chỉ
gọi Gemini khoảng 1 lần (viết episode), phần render/TTS không gọi Gemini.

`pipeline/toon3d.py` là renderer 3D thật (Three.js + headless Chromium):
nhân vật, bối cảnh, prop đều là mesh 3D có perspective, đèn và bóng đổ.
`pipeline/toon.py` vẫn giữ làm fallback 2.5D (Pillow + ffmpeg) khi CI/local
chưa cài `npm ci` hoặc không có Chromium. Muốn đúng chất asset Roblox như
Rô Tới Chơi thì bước tiếp theo là thay model primitive bằng GLB/GLTF nhân vật
và set 3D; phần story/schema/camera/timeline đã sẵn để cắm vào.

## Mỗi acc một chủ đề

Không trộn niche giữa các kênh. Mỗi workflow chỉ set `NICHE`, `VOICE`,
`VISUAL_STYLE` cho đúng một acc:

| Acc | Kênh | Chủ đề cố định | Ngôn ngữ | Định dạng |
| --- | --- | --- | --- | --- |
| 1 | ReZain | khoa học & công nghệ đời sống | EN | long-form |
| 2 | seigh | phim tài liệu lịch sử nhân loại | EN | short + long |
| 3 | rescey | truyện ngắn hoạt hình 3D "Ở thị trấn Bún..." | VI | short story |

`config.ACCOUNT_TOPICS` là bản đồ chuẩn; `NICHE`/`NICHE_2`/`NICHE_3` trong
workflow phải khớp bảng này.

## Automation

- `.github/workflows/shorts-acc1.yml` – 3 Shorts/day acc1 (cron 16/19/22 UTC)
- `.github/workflows/shorts-acc2.yml` – 3 Shorts/day acc2 (cron 17:30/20:30/23:30 UTC)
- `.github/workflows/long.yml` – 1 long video every 5 days
- Logs written to `logs` branch as `state.json` (dashboard pulls it).

## Exact-time ping (optional, thay cron GitHub)

GitHub cron co the tre vai phut. Muon kich CHINH XAC tung phut:

1. Cloudflare dashboard → Workers → Create → paste `worker-ping.js`
2. Worker Settings → Variables: `GH_REPO=easportat2025-blip/MoneyPrint`,
   `GH_TOKEN=` (token moi, scope Actions: Read and write)
3. Triggers → Cron Triggers: them 7 cron tren (UTC)
4. Comment out cac dong `schedule:` trong workflows de tranh chay trung
   (worker ping qua `repository_dispatch`, cron GitHub tat)

Khong dung worker thi cron GitHub hien tai van chay (sai so vai phut, Shorts khong anh huong).

## M0 checklist (manual)

- [ ] GCP: enable **YouTube Data API v3**
- [ ] GCP: OAuth Client ID (Desktop) → ID/Secret into secrets
- [ ] OAuth consent **Published** (Testing expires refresh_token in 7 days)
- [ ] Gemini keys ×2 (rotate), Pexels key, optional Pixabay key
