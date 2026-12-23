import subprocess

import pytest

from vn_voice import audio_tools


def test_convert_audio_format_uses_resolved_ffmpeg_and_builds_filters(monkeypatch):
    calls = []
    monkeypatch.setattr(audio_tools, "get_ffmpeg_exe", lambda: "/opt/ffmpeg")
    monkeypatch.setattr(audio_tools.subprocess, "run", lambda cmd, **kwargs: calls.append((cmd, kwargs)))

    result = audio_tools.convert_audio_format(
        "input.wav", "output.mp3", volume_db=-3.0, fade_in=0.5, fade_out=1.25
    )

    assert result == "output.mp3"
    cmd = calls[0][0]
    assert cmd[0] == "/opt/ffmpeg"
    assert cmd[cmd.index("-af") + 1] == (
        "volume=-3.0dB,afade=t=in:st=0:d=0.5,"
        "areverse,afade=t=in:st=0:d=1.25,areverse"
    )
    assert cmd[-1] == "output.mp3"


def test_convert_audio_format_fails_when_ffmpeg_is_missing(monkeypatch):
    monkeypatch.setattr(audio_tools, "get_ffmpeg_exe", lambda: "")

    with pytest.raises(RuntimeError, match="ffmpeg"):
        audio_tools.convert_audio_format("input.wav", "output.mp3")


def test_concat_audio_uses_imageio_or_system_resolved_binary(monkeypatch, tmp_path):
    source = tmp_path / "source.mp3"
    source.write_bytes(b"audio")
    output = tmp_path / "joined.mp3"
    calls = []

    monkeypatch.setattr(audio_tools, "get_ffmpeg_exe", lambda: "/bundled/ffmpeg")
    monkeypatch.setattr(audio_tools.subprocess, "run", lambda cmd, **kwargs: calls.append(cmd))

    assert audio_tools.concat_audio_ffmpeg([str(source)], str(output)) == str(output)
    assert calls[0][0] == "/bundled/ffmpeg"
    assert not (tmp_path / "joined.mp3.txt").exists()


def test_concat_audio_rejects_empty_input():
    with pytest.raises(ValueError, match="trống"):
        audio_tools.concat_audio_ffmpeg([], "output.mp3")
