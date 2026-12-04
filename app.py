import os
import uuid
from typing import Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from vn_voice import ProsodyStyle, VOICE_PROFILES, VietVoiceSynthesizer
from vn_voice.ai_providers import AIProviderClient
from vn_voice.audio_tools import convert_audio_format, has_ffmpeg, mix_voice_with_bgm, sync_audio_to_video
from vn_voice.dictionary import PronunciationDictionary
from vn_voice.projects import ProjectManager

app = FastAPI(title="VN Regional Voice Studio Pro", version="2.0.0")
OUTPUT_DIR = "generated_audio"
UPLOAD_DIR = "studio_uploads"
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

pron_dict = PronunciationDictionary()
project_mgr = ProjectManager()
ai_client = AIProviderClient()


class TTSRequest(BaseModel):
    text: str
    voice_id: str = "bac_nu"
    en_voice_id: str = "en_us_nu"
    age_group: str = "adult"  # child | teen | adult | middle_aged | elder
    style: str = "natural"
    rate_offset: int = 0
    pitch_offset: int = 0
    volume_db: float = 0.0
    export_format: str = "mp3"  # mp3 | wav


class AIRequest(BaseModel):
    provider: str  # google | claude | gpt | fosta
    api_key: Optional[str] = None
    prompt: str
    mode: str = "script_writer"  # script_writer | voice_director | dialogue


class DictEntry(BaseModel):
    word: str
    pronunciation: str


class ProjectSaveRequest(BaseModel):
    project_id: str
    name: str
    payload: Dict


class DialogueLine(BaseModel):
    speaker_voice: str
    text: str


class DialogueRequest(BaseModel):
    lines: List[DialogueLine]
    en_voice_id: str = "en_us_nu"
    style: str = "natural"


class BatchRequest(BaseModel):
    items: List[str]
    voice_id: str = "bac_nu"
    style: str = "natural"


@app.get("/", response_class=HTMLResponse)
def index():
    html_path = os.path.join("static", "index.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return f.read()


@app.get("/api/system")
def system_info():
    return {"ffmpeg": has_ffmpeg(), "voices_count": len(VOICE_PROFILES)}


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

    processed_text = pron_dict.apply(req.text)
    raw_mp3 = os.path.join(OUTPUT_DIR, f"{uuid.uuid4().hex}.mp3")

    synth = VietVoiceSynthesizer(
        voice_id=req.voice_id,
        en_voice_id=req.en_voice_id,
        style=style,
    )
    await synth.synthesize_async(
        text=processed_text,
        output_path=raw_mp3,
        rate_offset=req.rate_offset,
        pitch_offset=req.pitch_offset,
        age_group=req.age_group,
    )

    final_path = raw_mp3
    if req.export_format == "wav" or req.volume_db != 0.0:
        ext = "wav" if req.export_format == "wav" else "mp3"
        final_path = os.path.join(OUTPUT_DIR, f"{uuid.uuid4().hex}.{ext}")
        convert_audio_format(raw_mp3, final_path, volume_db=req.volume_db)

    media_type = "audio/wav" if req.export_format == "wav" else "audio/mpeg"
    return FileResponse(final_path, media_type=media_type, filename=f"voice_output.{req.export_format}")


@app.post("/api/ai/generate")
async def ai_generate(req: AIRequest):
    system_prompts = {
        "script_writer": "Bạn là biên kịch chuyên nghiệp. Hãy viết kịch bản lời bình tự nhiên, có nhịp điệu và đánh dấu *từ nhấn* hợp lý.",
        "voice_director": "Bạn là AI Voice Director. Hãy phân tích văn bản và đề xuất giọng vùng miền (Bắc/Trung/Nam), tốc độ, cao độ và cách nhấn nhá chi tiết.",
        "dialogue": "Bạn là đạo diễn hội thoại. Hãy viết đoạn hội thoại 2-3 nhân vật tự nhiên, sinh động bằng tiếng Việt hoặc song ngữ Anh-Việt.",
    }
    sys_prompt = system_prompts.get(req.mode, system_prompts["script_writer"])
    try:
        result = await ai_client.generate(
            provider=req.provider,
            prompt=req.prompt,
            system_prompt=sys_prompt,
            api_key=req.api_key,
        )
        return {"result": result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/dictionary")
def get_dictionary():
    return pron_dict.entries


@app.post("/api/dictionary")
def add_dictionary(entry: DictEntry):
    pron_dict.add_or_update(entry.word, entry.pronunciation)
    return pron_dict.entries


@app.delete("/api/dictionary/{word}")
def delete_dictionary(word: str):
    pron_dict.delete(word)
    return pron_dict.entries


@app.get("/api/projects")
def list_projects():
    return project_mgr.list_projects()


@app.post("/api/projects")
def save_project(req: ProjectSaveRequest):
    return project_mgr.save_version(req.project_id, req.name, req.payload)


@app.post("/api/dialogue")
async def create_dialogue(req: DialogueRequest):
    if not req.lines:
        raise HTTPException(status_code=400, detail="Danh sách thoại trống.")
    combined = bytearray()
    for line in req.lines:
        tmp_path = os.path.join(OUTPUT_DIR, f"{uuid.uuid4().hex}.mp3")
        synth = VietVoiceSynthesizer(
            voice_id=line.speaker_voice,
            en_voice_id=req.en_voice_id,
            style=ProsodyStyle(req.style),
        )
        await synth.synthesize_async(pron_dict.apply(line.text), tmp_path)
        with open(tmp_path, "rb") as f:
            combined.extend(f.read())

    out_path = os.path.join(OUTPUT_DIR, f"dialogue_{uuid.uuid4().hex}.mp3")
    with open(out_path, "wb") as f:
        f.write(combined)
    return FileResponse(out_path, media_type="audio/mpeg", filename="dialogue.mp3")


@app.post("/api/batch")
async def batch_generate(req: BatchRequest):
    outputs = []
    synth = VietVoiceSynthesizer(voice_id=req.voice_id, style=ProsodyStyle(req.style))
    for idx, text in enumerate(req.items):
        if not text.strip():
            continue
        fname = f"batch_{idx+1}_{uuid.uuid4().hex[:6]}.mp3"
        out_path = os.path.join(OUTPUT_DIR, fname)
        await synth.synthesize_async(pron_dict.apply(text), out_path)
        outputs.append({"index": idx + 1, "file": fname})
    return {"count": len(outputs), "files": outputs}


@app.post("/api/audio/edit")
async def audio_edit(
    audio_file: UploadFile = File(...),
    volume_db: float = Form(0.0),
    fade_in: float = Form(0.0),
    fade_out: float = Form(0.0),
    export_format: str = Form("mp3"),
):
    in_path = os.path.join(UPLOAD_DIR, f"edit_{uuid.uuid4().hex}_{audio_file.filename}")
    ext = "wav" if export_format == "wav" else "mp3"
    out_path = os.path.join(OUTPUT_DIR, f"edited_{uuid.uuid4().hex}.{ext}")
    with open(in_path, "wb") as f:
        f.write(await audio_file.read())
    convert_audio_format(in_path, out_path, volume_db=volume_db, fade_in=fade_in, fade_out=fade_out)
    media_type = "audio/wav" if ext == "wav" else "audio/mpeg"
    return FileResponse(out_path, media_type=media_type, filename=f"edited_audio.{ext}")


@app.post("/api/voice-clone")
async def upload_voice_clone(
    name: str = Form(...),
    sample_file: UploadFile = File(...),
):
    clone_dir = os.path.join("studio_data", "voice_clones")
    os.makedirs(clone_dir, exist_ok=True)
    save_path = os.path.join(clone_dir, f"{name}_{sample_file.filename}")
    with open(save_path, "wb") as f:
        f.write(await sample_file.read())
    return {"status": "saved", "name": name, "file": save_path}


@app.get("/api/voice-clone")
def list_voice_clones():
    clone_dir = os.path.join("studio_data", "voice_clones")
    if not os.path.exists(clone_dir):
        return []
    return sorted(os.listdir(clone_dir))


@app.post("/api/audio/mix")
async def audio_mix(
    voice_file: UploadFile = File(...),
    bgm_file: UploadFile = File(...),
    bgm_volume: float = Form(0.2),
):
    v_path = os.path.join(UPLOAD_DIR, f"v_{uuid.uuid4().hex}_{voice_file.filename}")
    b_path = os.path.join(UPLOAD_DIR, f"b_{uuid.uuid4().hex}_{bgm_file.filename}")
    out_path = os.path.join(OUTPUT_DIR, f"mixed_{uuid.uuid4().hex}.mp3")
    with open(v_path, "wb") as f:
        f.write(await voice_file.read())
    with open(b_path, "wb") as f:
        f.write(await bgm_file.read())
    mix_voice_with_bgm(v_path, b_path, out_path, bgm_volume=bgm_volume)
    return FileResponse(out_path, media_type="audio/mpeg", filename="mixed_output.mp3")


@app.post("/api/video/sync")
async def video_sync(
    video_file: UploadFile = File(...),
    audio_file: UploadFile = File(...),
):
    vid_path = os.path.join(UPLOAD_DIR, f"vid_{uuid.uuid4().hex}_{video_file.filename}")
    aud_path = os.path.join(UPLOAD_DIR, f"aud_{uuid.uuid4().hex}_{audio_file.filename}")
    out_path = os.path.join(OUTPUT_DIR, f"synced_{uuid.uuid4().hex}.mp4")
    with open(vid_path, "wb") as f:
        f.write(await video_file.read())
    with open(aud_path, "wb") as f:
        f.write(await audio_file.read())
    sync_audio_to_video(vid_path, aud_path, out_path)
    return FileResponse(out_path, media_type="video/mp4", filename="synced_video.mp4")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
