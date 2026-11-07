"""Exact frame-rate profiles (PROJECT_BOOK §4.1 / §5.1).

Owner: T002.

Every rate is an exact rational ``picture_rate_num / picture_rate_den``.
No floating-point arithmetic is used anywhere in this module: the
picture rate is exposed as :class:`fractions.Fraction`, and all other
fields are plain integers (or a frozenset of mode names).

Rate identifiers are the canonical ``"num/den"`` strings from
PROJECT_BOOK §6.2::

    "24000/1001"  (display "23.976")
    "24/1"        (display "24")
    "25/1"        (display "25")
    "30000/1001"  (display "29.97")
    "60000/1001"  (display "59.94")

59.94 is the SMPTE ST 12-1 frame-pair profile: one timecode label
covers 2 picture frames and the nominal label rate is 30 pair/s.
It is never 60 labels/s.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

__all__ = [
    "NDF",
    "DF",
    "MODES",
    "FrameShiftError",
    "InvalidRateError",
    "InvalidCombinationError",
    "RateProfile",
    "RATE_PROFILES",
    "LEGAL_COMBINATIONS",
    "get_profile",
    "get_profile_for_mode",
    "is_legal_combination",
    "legal_combinations",
    "all_profiles",
    "rate_id_for_fraction",
]

NDF = "NDF"
DF = "DF"
MODES = frozenset({NDF, DF})


class FrameShiftError(ValueError):
    """Base error for FrameShift core failures.

    Every error carries a machine-readable ``code`` (a PROJECT_BOOK
    status / error token) and a human-readable message that states
    the reason instead of silently rewriting the input.
    """

    code = "FRAMESHIFT_ERROR"

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        self.message = message


class InvalidRateError(FrameShiftError):
    """The requested rate is not one of the five supported profiles."""

    code = "INVALID_RATE"


class InvalidCombinationError(FrameShiftError):
    """A rate/mode combination is not a legal profile.

    Illegal combinations are never silently rewritten to NDF
    (PROJECT_BOOK §4.3).
    """

    code = "INVALID_RATE_MODE_COMBINATION"


@dataclass(frozen=True)
class RateProfile:
    """One exact frame-rate profile (PROJECT_BOOK §5.1).

    ``RateProfile = (picture_rate_num, picture_rate_den,
    nominal_label_rate, pictures_per_label, drop_count, allowed_modes)``
    """

    picture_rate_num: int
    picture_rate_den: int
    nominal_label_rate: int
    pictures_per_label: int
    drop_count: int
    allowed_modes: frozenset

    @property
    def picture_rate(self) -> Fraction:
        """Exact picture rate as a Fraction, e.g. Fraction(24000, 1001)."""
        return Fraction(self.picture_rate_num, self.picture_rate_den)

    @property
    def rate_id(self) -> str:
        """Canonical rate id, e.g. ``"30000/1001"``."""
        return f"{self.picture_rate_num}/{self.picture_rate_den}"

    @property
    def display_name(self) -> str:
        """UI shorthand from PROJECT_BOOK §4.1, e.g. ``"29.97"``."""
        return _DISPLAY_BY_RATE_ID[self.rate_id]

    def allows(self, mode: str) -> bool:
        """Return True iff ``mode`` is legal for this profile."""
        return _normalise_mode(mode) in self.allowed_modes


# The five exact profiles, in PROJECT_BOOK §4.1 order.
_RATE_23976 = RateProfile(24000, 1001, 24, 1, 0, frozenset({NDF}))
_RATE_24 = RateProfile(24, 1, 24, 1, 0, frozenset({NDF}))
_RATE_25 = RateProfile(25, 1, 25, 1, 0, frozenset({NDF}))
_RATE_2997 = RateProfile(30000, 1001, 30, 1, 2, frozenset({NDF, DF}))
_RATE_5994 = RateProfile(60000, 1001, 30, 2, 2, frozenset({NDF, DF}))

RATE_PROFILES: dict[str, RateProfile] = {
    _RATE_23976.rate_id: _RATE_23976,
    _RATE_24.rate_id: _RATE_24,
    _RATE_25.rate_id: _RATE_25,
    _RATE_2997.rate_id: _RATE_2997,
    _RATE_5994.rate_id: _RATE_5994,
}

_DISPLAY_BY_RATE_ID: dict[str, str] = {
    "24000/1001": "23.976",
    "24/1": "24",
    "25/1": "25",
    "30000/1001": "29.97",
    "60000/1001": "59.94",
}

_RATE_ID_BY_DISPLAY: dict[str, str] = {
    display: rate_id for rate_id, display in _DISPLAY_BY_RATE_ID.items()
}

# Why each DF-less rate has no DF mode (PROJECT_BOOK §4.3).
_DF_REJECTION_REASON: dict[str, str] = {
    "24000/1001": (
        "SMPTE ST 12-1 §7.2 defines no drop-frame counting mode for "
        "24 / 24÷1.001 time addresses"
    ),
    "24/1": (
        "SMPTE ST 12-1 §7.2 defines no drop-frame counting mode for "
        "24 / 24÷1.001 time addresses"
    ),
    "25/1": (
        "SMPTE ST 12-1 §6.2 defines no drop-frame mode applicable to "
        "25-frame counting"
    ),
}

# The 7 legal (rate, mode) combinations (PROJECT_BOOK §4.3 / §10):
# 3 NDF-only rates + 29.97 NDF/DF + 59.94 NDF/DF.
LEGAL_COMBINATIONS: frozenset = frozenset(
    (profile.rate_id, mode)
    for profile in RATE_PROFILES.values()
    for mode in sorted(profile.allowed_modes)
)


def _normalise_mode(mode: str) -> str:
    if not isinstance(mode, str):
        raise InvalidCombinationError(
            f"timecode mode must be 'NDF' or 'DF', got {mode!r}",
            code="INVALID_MODE",
        )
    cleaned = mode.strip().upper()
    if cleaned not in MODES:
        raise InvalidCombinationError(
            f"unknown timecode mode {mode!r}; expected 'NDF' or 'DF'",
            code="INVALID_MODE",
        )
    return cleaned


def rate_id_for_fraction(rate: Fraction) -> str:
    """Canonical rate id for an exact Fraction picture rate."""
    if not isinstance(rate, Fraction):
        raise InvalidRateError(
            f"picture rate must be a Fraction, got {rate!r}",
            code="INVALID_RATE",
        )
    candidate = f"{rate.numerator}/{rate.denominator}"
    if candidate not in RATE_PROFILES:
        raise InvalidRateError(
            f"unsupported picture rate {rate} ({candidate}); "
            f"supported rates are: {', '.join(RATE_PROFILES)}",
            code="INVALID_RATE",
        )
    return candidate


def get_profile(rate) -> RateProfile:
    """Return the :class:`RateProfile` for a rate key.

    Accepted keys: canonical rate id (``"30000/1001"``), display name
    (``"29.97"``), an exact :class:`Fraction` picture rate, or a
    ``(numerator, denominator)`` integer pair. Anything else raises
    :class:`InvalidRateError` with the supported list; no rate is ever
    silently approximated to a nearby supported rate.
    """
    if isinstance(rate, RateProfile):
        return rate
    if isinstance(rate, Fraction):
        return RATE_PROFILES[rate_id_for_fraction(rate)]
    if isinstance(rate, tuple) and len(rate) == 2:
        num, den = rate
        if isinstance(num, int) and isinstance(den, int) and not isinstance(num, bool) and not isinstance(den, bool):
            return RATE_PROFILES[rate_id_for_fraction(Fraction(num, den))]
        raise InvalidRateError(
            f"picture rate pair must be two integers, got {rate!r}",
            code="INVALID_RATE",
        )
    if isinstance(rate, str):
        cleaned = rate.strip()
        if cleaned in RATE_PROFILES:
            return RATE_PROFILES[cleaned]
        if cleaned in _RATE_ID_BY_DISPLAY:
            return RATE_PROFILES[_RATE_ID_BY_DISPLAY[cleaned]]
        raise InvalidRateError(
            f"unsupported rate {rate!r}; supported rate ids are "
            f"{', '.join(RATE_PROFILES)} and display names "
            f"{', '.join(_RATE_ID_BY_DISPLAY)}",
            code="INVALID_RATE",
        )
    raise InvalidRateError(
        f"unsupported rate {rate!r}; expected a rate id, display name, "
        f"Fraction, or (numerator, denominator) pair",
        code="INVALID_RATE",
    )


def is_legal_combination(rate, mode: str) -> bool:
    """Return True iff ``(rate, mode)`` is one of the 7 legal combos."""
    try:
        profile = get_profile(rate)
        cleaned_mode = _normalise_mode(mode)
    except FrameShiftError:
        return False
    return (profile.rate_id, cleaned_mode) in LEGAL_COMBINATIONS


def legal_combinations() -> tuple:
    """All 7 legal (rate_id, mode) pairs, sorted by rate id then mode."""
    return tuple(sorted(LEGAL_COMBINATIONS))


def all_profiles() -> tuple:
    """All 5 profiles, in PROJECT_BOOK §4.1 order."""
    return tuple(RATE_PROFILES[rate_id] for rate_id in RATE_PROFILES)


def get_profile_for_mode(rate, mode: str) -> RateProfile:
    """Return the profile for ``rate`` if ``mode`` is legal for it.

    Raises :class:`InvalidCombinationError` — with the standard-based
    reason — for an illegal combination. Never rewrites DF to NDF.
    """
    profile = get_profile(rate)
    cleaned_mode = _normalise_mode(mode)
    if cleaned_mode in profile.allowed_modes:
        return profile
    reason = _DF_REJECTION_REASON.get(
        profile.rate_id,
        f"mode {cleaned_mode} is not defined for rate {profile.rate_id}",
    )
    raise InvalidCombinationError(
        f"illegal combination: rate {profile.display_name} "
        f"({profile.rate_id}) with mode {cleaned_mode}; {reason}; "
        f"allowed modes for this rate are "
        f"{', '.join(sorted(profile.allowed_modes))}",
        code="INVALID_RATE_MODE_COMBINATION",
    )
