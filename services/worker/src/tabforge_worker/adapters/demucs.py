"""Guitar source separation with Demucs `htdemucs_6s` (ADR-0002)."""

from collections.abc import Mapping
from pathlib import Path

import torch
from demucs.api import Separator as DemucsApiSeparator
from demucs.audio import save_audio

GUITAR_STEM = "guitar"


class DemucsGuitarSeparator:
    """`Separator` returning the `guitar` stem of a 6-source Demucs model as WAV.

    Weights are fetched by Demucs on first use (HuggingFace hub, then
    dl.fbaipublicfiles.com) unless `repo` points at a local model folder.
    """

    def __init__(
        self,
        model: str = "htdemucs_6s",
        device: str | None = None,
        repo: Path | None = None,
        shifts: int = 1,
    ) -> None:
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._separator = DemucsApiSeparator(
            model=model, repo=repo, device=self.device, shifts=shifts, progress=False
        )
        sources = list(self._separator.model.sources)
        if GUITAR_STEM not in sources:
            raise ValueError(f"model {model!r} has no {GUITAR_STEM!r} source: {sources}")

    def isolate_guitar(
        self, audio: Path, workdir: Path, stems: tuple[str, ...] = (GUITAR_STEM,)
    ) -> Path:
        """The sum of `stems` (ADR-0019: "guitar", or "guitar" + "other" + "piano")."""
        _, separated = self._separator.separate_audio_file(audio)
        out = workdir / f"{audio.stem}_{'+'.join(stems)}.wav"
        save_audio(sum_stems(separated, stems).cpu(), out, samplerate=self._separator.samplerate)
        return out


def sum_stems(separated: Mapping[str, torch.Tensor], stems: tuple[str, ...]) -> torch.Tensor:
    """Demucs stems add up to the mix, so a sum of some is a valid partial mix."""
    missing = [s for s in stems if s not in separated]
    if not stems or missing:
        raise ValueError(f"unknown stems {missing or stems}; the model has {list(separated)}")
    total = separated[stems[0]].clone()
    for name in stems[1:]:
        total += separated[name]
    return total
