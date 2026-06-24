"""GigaAM ASR wrapper. The model is loaded once and reused for every job.

`transcribe()` handles clips up to 25 s. Longer audio raises ``ValueError`` in
GigaAM and must go through ``transcribe_longform`` (VAD-based segmentation),
which needs the ``longform`` extra (pyannote) and an ``HF_TOKEN`` to fetch the
segmentation model. When longform is unavailable we raise ``AudioTooLongError``
so the caller can tell the user instead of failing silently.
"""

import asyncio


class AudioTooLongError(Exception):
    """Audio exceeds the short-form limit and longform support is disabled."""


class Transcriber:
    def __init__(
        self,
        model_name: str = "ctc",
        device: str = "cuda",
        enable_longform: bool = False,
    ) -> None:
        # Imported lazily so the bot (producer) image doesn't need torch/gigaam.
        import gigaam

        self._model = gigaam.load_model(model_name, device=device)
        self._enable_longform = enable_longform

    def _transcribe_sync(self, wav_path: str) -> str:
        try:
            result = self._model.transcribe(wav_path)
            return str(result).strip()
        except ValueError:
            # GigaAM raises ValueError for clips longer than ~25 seconds.
            if not self._enable_longform:
                raise AudioTooLongError from None
            try:
                result = self._model.transcribe_longform(wav_path)
            except (ImportError, ModuleNotFoundError):
                # longform extra (pyannote) not installed in this image.
                raise AudioTooLongError from None
            return " ".join(seg.text for seg in result.segments).strip()

    async def transcribe(self, wav_path: str) -> str:
        # Inference is blocking/CPU-GPU bound -> run off the event loop.
        return await asyncio.to_thread(self._transcribe_sync, wav_path)
