"""Summing Demucs stems (ADR-0019), on tensors: no model download."""

import pytest

pytestmark = pytest.mark.ml

torch = pytest.importorskip("torch")
demucs = pytest.importorskip("tabforge_worker.adapters.demucs")


def test_sum_of_stems_is_their_sample_by_sample_sum() -> None:
    stems = {
        name: torch.full((2, 4), float(i))
        for i, name in enumerate(["drums", "guitar", "other", "piano"])
    }
    total = demucs.sum_stems(stems, ("guitar", "other", "piano"))
    assert torch.equal(total, torch.full((2, 4), 1.0 + 2.0 + 3.0))
    assert torch.equal(stems["guitar"], torch.full((2, 4), 1.0))  # the inputs are not changed


def test_one_stem_is_that_stem() -> None:
    stems = {"guitar": torch.ones(2, 3)}
    assert torch.equal(demucs.sum_stems(stems, ("guitar",)), torch.ones(2, 3))


def test_unknown_stems_are_refused() -> None:
    with pytest.raises(ValueError, match="unknown stems"):
        demucs.sum_stems({"guitar": torch.ones(1)}, ("guitar", "keys"))
