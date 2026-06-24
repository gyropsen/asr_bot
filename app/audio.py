"""Audio decoding via ffmpeg: OGG/Opus (.oga) -> WAV 16 kHz mono PCM."""

import asyncio


class FfmpegError(RuntimeError):
    pass


async def decode_to_wav(src_path: str, dst_path: str) -> str:
    """Decode an arbitrary audio file into 16 kHz mono PCM WAV (GigaAM input)."""
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        src_path,
        "-ar",
        "16000",
        "-ac",
        "1",
        "-f",
        "wav",
        dst_path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise FfmpegError(stderr.decode(errors="ignore").strip())
    return dst_path
