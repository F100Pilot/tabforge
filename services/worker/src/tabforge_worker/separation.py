"""Which Demucs stems a band recording is transcribed from (ADR-0019)."""

DEFAULT_SEPARATION = "guitar"
SEPARATIONS: dict[str, tuple[str, ...]] = {
    "guitar": ("guitar",),
    # Demucs often puts guitars in "other" or "piano" (M3-notes); keyboards may come along.
    "guitar_other_piano": ("guitar", "other", "piano"),
}


def stems_for(separation: str | None) -> tuple[str, ...]:
    """The stems to sum; an unknown or missing value is the default."""
    return SEPARATIONS.get(separation or DEFAULT_SEPARATION, SEPARATIONS[DEFAULT_SEPARATION])
