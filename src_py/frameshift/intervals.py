"""CLOSED / HALF_OPEN interval endpoint semantics (PROJECT_BOOK §4.5).

Owner: T004 (requires S0 PASS).

An interval is defined by two timecode *address* (label) indices, an
endpoint convention, and the rate profile that maps addresses to
picture frames::

    HALF_OPEN: [in, out)  out is the first address NOT included
               address units = out_index - in_index
               (requires out_index > in_index)
    CLOSED:    [in, out]  out is the last address included
               address units = out_index - in_index + 1
               (requires out_index >= in_index)

    picture frames = address units * pictures_per_label

The 59.94 SMPTE ST 12-1 frame-pair profile has ``pictures_per_label
= 2``, so a CLOSED endpoint adds one whole frame pair — two picture
frames, not one. The same address pair [100, 150) / [100, 150] is
50 / 51 address units, which is 50 / 51 picture frames at 29.97 and
100 / 102 picture frames at 59.94 pair (PROJECT_BOOK §7.4).

All inputs and outputs here are integers or ``fractions.Fraction``.
No float is used as a truth value anywhere in this module. Label
parsing (including DF-skipped-label rejection and the 59.94
full-frame vendor-profile rejection) stays in T002 ``timecode.py``;
this module only consumes the integer indices it returns and never
re-parses a label itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .rates import FrameShiftError, RateProfile, get_profile, get_profile_for_mode
from .timecode import duration_seconds, parse_timecode

__all__ = [
    "CLOSED",
    "HALF_OPEN",
    "ENDPOINTS",
    "InvalidIntervalError",
    "IntervalResult",
    "address_units",
    "picture_frames",
    "interval_from_label_indices",
    "interval_from_labels",
]

CLOSED = "CLOSED"
HALF_OPEN = "HALF_OPEN"
ENDPOINTS = frozenset({CLOSED, HALF_OPEN})


class InvalidIntervalError(FrameShiftError):
    """An interval is empty, reversed, or has an unknown endpoint.

    Code ``INVALID_INTERVAL`` for empty / reversed intervals
    (PROJECT_BOOK §4.5); code ``INVALID_ENDPOINT`` for an unknown
    endpoint name. Illegal intervals are rejected, never silently
    repaired or clamped to zero length.
    """

    code = "INVALID_INTERVAL"


def _normalise_endpoint(endpoint: str) -> str:
    """Return ``"CLOSED"`` or ``"HALF_OPEN"`` for an endpoint name.

    Accepts surrounding whitespace and any letter case, mirroring
    how ``rates`` normalises the timecode mode. Anything else raises
    :class:`InvalidIntervalError` with code ``INVALID_ENDPOINT``.
    """
    if not isinstance(endpoint, str):
        raise InvalidIntervalError(
            f"interval endpoint must be 'CLOSED' or 'HALF_OPEN', "
            f"got {endpoint!r}",
            code="INVALID_ENDPOINT",
        )
    cleaned = endpoint.strip().upper()
    if cleaned not in ENDPOINTS:
        raise InvalidIntervalError(
            f"unknown interval endpoint {endpoint!r}; expected "
            f"'CLOSED' or 'HALF_OPEN'",
            code="INVALID_ENDPOINT",
        )
    return cleaned


def _check_label_index(index, name: str) -> int:
    """Validate one integer address (label) index.

    Must be a real ``int`` (bools and floats are rejected — a float
    index would silently smuggle inexact arithmetic) and ``>= 0``:
    timecode label indices start at 0.
    """
    if isinstance(index, bool) or not isinstance(index, int):
        raise InvalidIntervalError(
            f"{name} must be an integer label index, got {index!r}",
            code="INVALID_INTERVAL",
        )
    if index < 0:
        raise InvalidIntervalError(
            f"{name} must be >= 0, got {index}",
            code="INVALID_INTERVAL",
        )
    return index


def address_units(in_label_index: int, out_label_index: int, endpoint: str) -> int:
    """Address units covered by ``[in, out)`` or ``[in, out]`` (§4.5).

    HALF_OPEN: ``out_index - in_index`` (requires ``out > in``).
    CLOSED: ``out_index - in_index + 1`` (requires ``out >= in``).
    A zero-length HALF_OPEN interval and any reversed interval raise
    :class:`InvalidIntervalError` (``INVALID_INTERVAL``).
    """
    convention = _normalise_endpoint(endpoint)
    in_index = _check_label_index(in_label_index, "in_label_index")
    out_index = _check_label_index(out_label_index, "out_label_index")
    if convention == HALF_OPEN:
        if out_index <= in_index:
            raise InvalidIntervalError(
                f"HALF_OPEN interval requires out_index > in_index, "
                f"got in={in_index} out={out_index}",
                code="INVALID_INTERVAL",
            )
        return out_index - in_index
    if out_index < in_index:
        raise InvalidIntervalError(
            f"CLOSED interval requires out_index >= in_index, "
            f"got in={in_index} out={out_index}",
            code="INVALID_INTERVAL",
        )
    return out_index - in_index + 1


def picture_frames(
    in_label_index: int,
    out_label_index: int,
    rate,
    endpoint: str,
) -> int:
    """Picture frames covered by the interval (§4.5).

    ``address units * pictures_per_label``. ``rate`` is any key
    accepted by :func:`rates.get_profile` (rate id, display name,
    Fraction, or ``(num, den)`` pair). For the 59.94 pair profile
    one address unit is two picture frames, so the CLOSED ``+1``
    adds two picture frames.
    """
    profile = get_profile(rate)
    units = address_units(in_label_index, out_label_index, endpoint)
    return units * profile.pictures_per_label


@dataclass(frozen=True)
class IntervalResult:
    """One evaluated interval: exact integer addresses and duration.

    ``in/out_label_index`` are timecode address indices (§5.2);
    ``in/out_picture_frame_index`` are picture-frame indices
    (``label_index * pictures_per_label``); ``address_units`` and
    ``picture_frames`` follow §4.5; ``duration_seconds`` is the exact
    :class:`fractions.Fraction` duration of ``picture_frames`` frames
    at this profile's picture rate (§5.4).
    """

    rate_id: str
    mode: str
    endpoint: str
    in_label_index: int
    out_label_index: int
    in_picture_frame_index: int
    out_picture_frame_index: int
    address_units: int
    picture_frames: int
    duration_seconds: Fraction


def interval_from_label_indices(
    in_label_index: int,
    out_label_index: int,
    rate,
    mode: str,
    endpoint: str,
) -> IntervalResult:
    """Evaluate an interval from already-parsed integer label indices.

    ``rate``/``mode`` are validated as a legal combination through
    :func:`rates.get_profile_for_mode` (an illegal DF combination is
    rejected, never rewritten to NDF — PROJECT_BOOK §4.3).
    """
    profile: RateProfile = get_profile_for_mode(rate, mode)
    convention = _normalise_endpoint(endpoint)
    units = address_units(in_label_index, out_label_index, convention)
    per_label = profile.pictures_per_label
    frames = units * per_label
    return IntervalResult(
        rate_id=profile.rate_id,
        mode=mode.strip().upper() if isinstance(mode, str) else mode,
        endpoint=convention,
        in_label_index=in_label_index,
        out_label_index=out_label_index,
        in_picture_frame_index=in_label_index * per_label,
        out_picture_frame_index=out_label_index * per_label,
        address_units=units,
        picture_frames=frames,
        duration_seconds=duration_seconds(frames, profile),
    )


def interval_from_labels(
    source_in: str,
    source_out: str,
    rate,
    mode: str,
    endpoint: str,
) -> IntervalResult:
    """Evaluate an interval from two timecode labels.

    Labels are parsed by T002 :func:`timecode.parse_timecode`, so a
    skipped DF label, a 59.94 full-frame vendor label (FF 30..59),
    or an illegal rate/mode combination raises the same error the
    parser raises — this module adds no second parser and no
    reinterpretation. The endpoint rules of §4.5 are then applied to
    the parsed integer label indices.
    """
    profile: RateProfile = get_profile_for_mode(rate, mode)
    parsed_in = parse_timecode(source_in, profile, mode)
    parsed_out = parse_timecode(source_out, profile, mode)
    return interval_from_label_indices(
        parsed_in.label_index,
        parsed_out.label_index,
        profile,
        mode,
        endpoint,
    )
