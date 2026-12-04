import os
import shutil
import subprocess
from typing import Optional


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def convert_audio_format(input_path: str, output_path: str, volume_db: float = 0.0, fade_in: float = 0.0, fade_out: float = 0.0) -> str:
    """
    Audio Editor cơ bản: Xuất MP3/WAV, điều chỉnh âm lượng (dB), fade-in / fade-out.
    Yêu cầu ffmpeg trên Windows/macOS.
    """
    if not has_ffmpeg():
        raise RuntimeError("Chưa cài đặt ffmpeg. Vui lòng cài ffmpeg để dùng Audio Editor & xuất WAV/Mixing.")

    filters = []
    if volume_db != 0.0:
        filters.append(f"volume={volume_db}dB")
    if fade_in > 0:
        filters.append(f"afade=t=in:st=0:d={fade_in}")
    if fade_out > 0:
        filters.append(f"areverse,afade=t=in:st=0:d={fade_out},areverse")

    cmd = ["ffmpeg", "-y", "-i", input_path]
    if filters:
        cmd.extend(["-af", ",".join(filters)])
    cmd.append(output_path)

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_path


def mix_voice_with_bgm(voice_path: str, bgm_path: str, output_path: str, bgm_volume: float = 0.2) -> str:
    """Audio Mixing: Trộn giọng đọc với nhạc nền (BGM)."""
    if not has_ffmpeg():
        raise RuntimeError("Chưa cài đặt ffmpeg để trộn âm thanh.")

    cmd = [
        "ffmpeg", "-y",
        "-i", voice_path,
        "-i", bgm_path,
        "-filter_complex",
        f"[1:a]volume={bgm_volume}[bgm];[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[out]",
        "-map", "[out]",
        output_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_path


def sync_audio_to_video(video_path: str, audio_path: str, output_path: str) -> str:
    """Video Sync: Ghép giọng đọc vào video MP4."""
    if not has_ffmpeg():
        raise RuntimeError("Chưa cài đặt ffmpeg để đồng bộ Video.")

    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-i", audio_path,
        "-c:v", "copy",
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-shortest",
        output_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_path
