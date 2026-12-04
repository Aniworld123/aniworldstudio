import os
import uuid
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from vn_voice import ProsodyStyle, VOICE_PROFILES, VietVoiceSynthesizer

app = FastAPI(title="VN Regional Voice Studio", version="1.0.0")
OUTPUT_DIR = "generated_audio"
os.makedirs(OUTPUT_DIR, exist_ok=True)


class TTSRequest(BaseModel):
    text: str
    voice_id: str = "bac_nu"
    en_voice_id: str = "en_us_nu"
    style: str = "natural"
    rate_offset: int = 0
    pitch_offset: int = 0


HTML_PAGE = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>VN Regional Voice Studio</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 2rem; }
    .container { max-width: 780px; margin: 0 auto; background: #1e293b; padding: 2rem; border-radius: 16px; box-shadow: 0 10px 30px rgba(0,0,0,0.4); }
    h1 { margin-top: 0; color: #38bdf8; font-size: 1.75rem; }
    p.sub { color: #94a3b8; margin-bottom: 1.5rem; }
    label { display: block; margin-top: 1rem; font-weight: 600; color: #cbd5e1; }
    textarea, select, input[type="range"] { width: 100%; margin-top: 0.4rem; padding: 0.75rem; border-radius: 8px; border: 1px solid #334155; background: #0f172a; color: #f8fafc; font-size: 1rem; box-sizing: border-box; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
    button { margin-top: 1.5rem; width: 100%; padding: 0.9rem; border: none; border-radius: 10px; background: #0284c7; color: white; font-size: 1.05rem; font-weight: 600; cursor: pointer; }
    button:hover { background: #0369a1; }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    audio { width: 100%; margin-top: 1.5rem; }
    .hint { font-size: 0.85rem; color: #94a3b8; margin-top: 0.4rem; }
  </style>
</head>
<body>
  <div class="container">
    <h1>VN Regional Voice Studio</h1>
    <p class="sub">Giọng đọc tiếng Việt tự nhiên theo vùng miền (Bắc - Trung - Nam) &amp; song ngữ Anh - Việt</p>

    <label for="text">Nội dung văn bản</label>
    <textarea id="text" rows="5">Xin chào các bạn! Hôm nay chúng ta sẽ cùng khám phá công nghệ [en]Artificial Intelligence[/en] giúp tạo giọng đọc *vô cùng tự nhiên* và truyền cảm.</textarea>
    <div class="hint">Mẹo: Dùng <code>*từ*</code> hoặc <code>**từ**</code> để nhấn nhá, và <code>[en]...[/en]</code> cho cụm từ tiếng Anh.</div>

    <div class="row">
      <div>
        <label for="voice">Giọng vùng miền (Tiếng Việt)</label>
        <select id="voice">
          <option value="bac_nu">Hoài My (Miền Bắc - Nữ)</option>
          <option value="bac_nam">Nam Minh (Miền Bắc - Nam)</option>
          <option value="trung_nu">Thanh Thảo (Miền Trung - Nữ)</option>
          <option value="trung_nam">Quốc Bảo (Miền Trung - Nam)</option>
          <option value="nam_nu">Ngọc Lan (Miền Nam - Nữ)</option>
          <option value="nam_nam">Minh Tuấn (Miền Nam - Nam)</option>
        </select>
      </div>
      <div>
        <label for="en_voice">Giọng tiếng Anh (Song ngữ)</label>
        <select id="en_voice">
          <option value="en_us_nu">Jenny (English US - Nữ)</option>
          <option value="en_us_nam">Guy (English US - Nam)</option>
        </select>
      </div>
    </div>

    <div class="row">
      <div>
        <label for="style">Phong cách nhấn nhá</label>
        <select id="style">
          <option value="natural">Tự nhiên (Natural)</option>
          <option value="storytelling">Kể chuyện (Storytelling)</option>
          <option value="news">Tin tức (News)</option>
          <option value="cheerful">Vui tươi (Cheerful)</option>
          <option value="calm">Nhẹ nhàng (Calm)</option>
        </select>
      </div>
      <div>
        <label for="rate">Tốc độ đọc: <span id="rateVal">0%</span></label>
        <input type="range" id="rate" min="-30" max="30" value="0" oninput="document.getElementById('rateVal').innerText = this.value + '%'" />
      </div>
    </div>

    <button id="btn" onclick="synthesize()">Tạo giọng đọc</button>
    <audio id="player" controls style="display:none;"></audio>
  </div>

  <script>
    async function synthesize() {
      const btn = document.getElementById('btn');
      const player = document.getElementById('player');
      btn.disabled = true;
      btn.innerText = 'Đang tổng hợp giọng nói...';
      try {
        const res = await fetch('/api/tts', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            text: document.getElementById('text').value,
            voice_id: document.getElementById('voice').value,
            en_voice_id: document.getElementById('en_voice').value,
            style: document.getElementById('style').value,
            rate_offset: parseInt(document.getElementById('rate').value, 10)
          })
        });
        if (!res.ok) throw new Error(await res.text());
        const blob = await res.blob();
        player.src = URL.createObjectURL(blob);
        player.style.display = 'block';
        player.play();
      } catch (e) {
        alert('Lỗi: ' + e.message);
      } finally {
        btn.disabled = false;
        btn.innerText = 'Tạo giọng đọc';
      }
    }
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PAGE


@app.get("/api/voices")
def list_voices():
    return {k: v.__dict__ for k, v in VOICE_PROFILES.items()}


@app.post("/api/tts")
async def create_tts(req: TTSRequest):
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Văn bản không được để trống.")
    try:
        style = ProsodyStyle(req.style)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Phong cách không hợp lệ: {req.style}")

    filename = f"{uuid.uuid4().hex}.mp3"
    out_path = os.path.join(OUTPUT_DIR, filename)
    synth = VietVoiceSynthesizer(
        voice_id=req.voice_id,
        en_voice_id=req.en_voice_id,
        style=style,
    )
    await synth.synthesize_async(
        text=req.text,
        output_path=out_path,
        rate_offset=req.rate_offset,
        pitch_offset=req.pitch_offset,
    )
    return FileResponse(out_path, media_type="audio/mpeg", filename=filename)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
