import os
import shutil
import subprocess
import time
from typing import List


def _run_silent(cmd: list):
    kwargs = {"check": True, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    subprocess.run(cmd, **kwargs)


def get_ffmpeg_exe() -> str:
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return ""


def has_ffmpeg() -> bool:
    return bool(get_ffmpeg_exe())


def cleanup_old_files(directory: str, max_age_seconds: int = 3600) -> int:
    """Remove temporary files older than max_age_seconds."""
    if not os.path.exists(directory):
        return 0
    now = time.time()
    removed = 0
    for fname in os.listdir(directory):
        fpath = os.path.join(directory, fname)
        if os.path.isfile(fpath) and (now - os.path.getmtime(fpath)) > max_age_seconds:
            try:
                os.remove(fpath)
                removed += 1
            except OSError:
                pass
    return removed


def concat_audio_ffmpeg(input_paths: List[str], output_path: str) -> str:
    """Concatenate audio files with FFmpeg; use a byte fallback only when FFmpeg is unavailable."""
    if not input_paths:
        raise ValueError("Danh sách file audio trống.")

    ffmpeg_bin = get_ffmpeg_exe()
    if not ffmpeg_bin:
        combined = bytearray()
        for path in input_paths:
            with open(path, "rb") as source:
                combined.extend(source.read())
        with open(output_path, "wb") as target:
            target.write(combined)
        return output_path

    list_file = output_path + ".txt"
    with open(list_file, "w", encoding="utf-8") as f:
        for path in input_paths:
            abs_path = os.path.abspath(path).replace("'", "'\\''")
            f.write(f"file '{abs_path}'\\n")

    try:
        cmd = [
            ffmpeg_bin, "-y", "-f", "concat", "-safe", "0",
            "-i", list_file, "-c", "copy", output_path,
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        if os.path.exists(list_file):
            os.remove(list_file)
    return output_path


def convert_audio_format(
    input_path: str,
    output_path: str,
    volume_db: float = 0.0,
    fade_in: float = 0.0,
    fade_out: float = 0.0,
) -> str:
    """Export MP3/WAV and optionally adjust volume and fade-in/fade-out."""
    ffmpeg_bin = get_ffmpeg_exe()
    if not ffmpeg_bin:
        raise RuntimeError("Chưa cài đặt ffmpeg. Vui lòng cài ffmpeg để dùng Audio Editor & xuất WAV/Mixing.")

    filters = []
    if volume_db != 0.0:
        filters.append(f"volume={volume_db}dB")
    if fade_in > 0:
        filters.append(f"afade=t=in:st=0:d={fade_in}")
    if fade_out > 0:
        filters.append(f"areverse,afade=t=in:st=0:d={fade_out},areverse")

    cmd = [ffmpeg_bin, "-y", "-i", input_path]
    if filters:
        cmd.extend(["-af", ",".join(filters)])
    cmd.append(output_path)

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_path


def mix_voice_with_bgm(voice_path: str, bgm_path: str, output_path: str, bgm_volume: float = 0.2, ducking: bool = True) -> str:
    """Mix voice and background music with optional sidechain ducking and loudness normalization."""
    ffmpeg_bin = get_ffmpeg_exe()
    if not ffmpeg_bin:
        raise RuntimeError("Chưa cài đặt ffmpeg để trộn âm thanh.")

    if ducking:
        filter_complex = (
            f"[1:a]volume={bgm_volume}[bgm];"
            f"[bgm][0:a]sidechaincompress=threshold=0.02:ratio=4:attack=50:release=300[ducked];"
            f"[0:a][ducked]amix=inputs=2:duration=first:dropout_transition=2,loudnorm[out]"
        )
    else:
        filter_complex = (
            f"[1:a]volume={bgm_volume}[bgm];"
            f"[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2,loudnorm[out]"
        )

    cmd = [
        ffmpeg_bin, "-y",
        "-i", voice_path,
        "-i", bgm_path,
        "-filter_complex", filter_complex,
        "-map", "[out]",
        output_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_path


def sync_audio_to_video(video_path: str, audio_path: str, output_path: str) -> str:
    """Mux audio into video without re-encoding the video stream."""
    ffmpeg_bin = get_ffmpeg_exe()
    if not ffmpeg_bin:
        raise RuntimeError("Chưa cài đặt ffmpeg để đồng bộ Video.")

    cmd = [
        ffmpeg_bin, "-y",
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
