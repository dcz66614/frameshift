"""Integer timecode-label <-> picture-frame conversion (§5.2 / §5.3).

Owner: T002.

Forward conversion (PROJECT_BOOK §5.2), all intermediate values
integers::

    nominal_label_ordinal = ((HH * 3600 + MM * 60 + SS)
                             * nominal_label_rate) + FF
    total_minutes         = HH * 60 + MM
    DF:  skipped_labels   = drop_count * (total_minutes
                                          - total_minutes // 10)
         label_index      = nominal_label_ordinal - skipped_labels
    NDF: label_index      = nominal_label_ordinal
    picture_frame_index   = label_index * pictures_per_label

DF label validity (§5.3): in DF mode, when MM is not a multiple of
10 and SS == 00, the first ``drop_count`` labels (FF 00, 01 for
29.97 / 59.94 pair) are skipped and therefore invalid.

59.94 (§4.2): SMPTE ST 12-1 frame-pair addressing only. One label
covers 2 picture frames at a nominal label rate of 30 pair/s.
A label with FF in 30..59 is a 59.94 full-frame vendor profile and
is rejected with ``UNSUPPORTED_59_94_FULL_FRAME_PROFILE`` — never
silently reinterpreted. A picture-frame index that cannot be
expressed by a frame-pair address (odd index) is rejected on the
reverse conversion with ``PAIR_RESOLUTION_LIMIT``.

Separators: both ``:`` and ``;`` are accepted as the frame-field
separator on input (§5.5: the separator is a syntax hint, not an
absolute truth value). Reverse conversion emits ``;`` for DF and
``:`` for NDF, the conventional spelling.

All arithmetic here is integer / Fraction. This module contains no
floating-point conversion of any value that affects a result.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from .rates import (
    DF,
    NDF,
    FrameShiftError,
    RateProfile,
    get_profile,
    get_profile_for_mode,
)

__all__ = [
    "InvalidTimecodeError",
    "Unsupported59_94FullFrameProfileError",
    "PairResolutionLimitError",
    "OffGridError",
    "ParsedTimecode",
    "parse_timecode",
    "label_to_picture_frame_index",
    "timecode_to_picture_frame_index",
    "picture_frame_index_to_timecode",
    "picture_frame_index_to_label",
    "frame_to_label",
    "duration_seconds",
    "target_frame_coordinate",
    "is_skipped_df_label",
]

_LABEL_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})([:;])(\d{2})")


class InvalidTimecodeError(FrameShiftError):
    """A timecode label is malformed, out of range, or a skipped DF label."""

    code = "INVALID_TIMECODE"


class Unsupported59_94FullFrameProfileError(FrameShiftError):
    """Input uses 00-59 per-picture-frame labels for 59.94 (§4.2)."""

    code = "UNSUPPORTED_59_94_FULL_FRAME_PROFILE"


class PairResolutionLimitError(FrameShiftError):
    """A picture-frame position cannot be expressed by a pair address."""

    code = "PAIR_RESOLUTION_LIMIT"


class OffGridError(FrameShiftError):
    """A coordinate does not fall on an integer frame grid (§5.4)."""

    code = "OFF_GRID"


@dataclass(frozen=True)
class ParsedTimecode:
    """A parsed timecode label and its exact integer addresses."""

    hours: int
    minutes: int
    seconds: int
    frames: int
    separator: str
    rate_id: str
    mode: str
    nominal_label_ordinal: int
    label_index: int
    picture_frame_index: int

    def format(self) -> str:
        """Canonical label text, e.g. ``"00:01:00;02"``."""
        return (
            f"{self.hours:02d}:{self.minutes:02d}:{self.seconds:02d}"
            f"{self.separator}{self.frames:02d}"
        )

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.format()


def is_skipped_df_label(minutes: int, seconds: int, frames: int, drop_count: int) -> bool:
    """True iff (§5.3) this label is skipped in DF mode.

    Skipped exactly when the minute is not a multiple of 10, the
    seconds field is 00, and the frame field is one of the first
    ``drop_count`` labels.
    """
    return minutes % 10 != 0 and seconds == 0 and frames < drop_count


def _df_skipped_labels(total_minutes: int, drop_count: int) -> int:
    return drop_count * (total_minutes - total_minutes // 10)


def _decode_nominal(nominal: int, profile: RateProfile) -> tuple:
    """Split a nominal label ordinal into (HH, MM, SS, FF), integers only."""
    rate = profile.nominal_label_rate
    ff = nominal % rate
    total_seconds = nominal // rate
    ss = total_seconds % 60
    total_minutes = total_seconds // 60
    mm = total_minutes % 60
    hh = total_minutes // 60
    return hh, mm, ss, ff


def parse_timecode(text, rate, mode: str) -> ParsedTimecode:
    """Parse ``HH:MM:SS:FF`` / ``HH:MM:SS;FF`` to exact frame addresses.

    ``rate`` is any key accepted by :func:`rates.get_profile`
    (rate id, display name, Fraction, or (num, den) pair); ``mode``
    is ``"NDF"`` or ``"DF"``. An illegal rate/mode combination
    raises :class:`rates.InvalidCombinationError` and is never
    rewritten to NDF.

    Raises :class:`InvalidTimecodeError` for a malformed label, an
    out-of-range field, or a skipped DF label, and
    :class:`Unsupported59_94FullFrameProfileError` when a 59.94
    label uses FF 30..59 (the full-frame vendor profile).
    """
    profile = get_profile_for_mode(rate, mode)
    mode = mode.strip().upper() if isinstance(mode, str) else mode
    if not isinstance(text, str):
        raise InvalidTimecodeError(
            f"timecode label must be a string, got {text!r}",
            code="INVALID_TIMECODE",
        )
    match = _LABEL_RE.fullmatch(text.strip())
    if match is None:
        raise InvalidTimecodeError(
            f"malformed timecode label {text!r}; expected HH:MM:SS:FF "
            f"or HH:MM:SS;FF with two digits per field",
            code="INVALID_TIMECODE",
        )
    hh, mm, ss, sep, ff = (
        int(match.group(1)),
        int(match.group(2)),
        int(match.group(3)),
        match.group(4),
        int(match.group(5)),
    )
    if mm > 59 or ss > 59:
        raise InvalidTimecodeError(
            f"timecode label {text!r} has out-of-range minutes/seconds "
            f"(MM={mm:02d}, SS={ss:02d}); both must be 00-59",
            code="INVALID_TIMECODE",
        )
    # 59.94 full-frame vendor profile (§4.2): FF 30..59 under the
    # pair profile is not a pair label at all. Detect it before the
    # generic FF-range check so the caller gets the specific code.
    if profile.rate_id == "60000/1001" and 30 <= ff <= 59:
        raise Unsupported59_94FullFrameProfileError(
            f"timecode label {text!r} uses FF={ff:02d} (00-59) for 59.94, "
            f"which is the unsupported full-frame vendor profile; "
            f"FrameShift supports only the SMPTE ST 12-1 frame-pair "
            f"profile (FF 00-29, one label = 2 picture frames)",
            code="UNSUPPORTED_59_94_FULL_FRAME_PROFILE",
        )
    if ff >= profile.nominal_label_rate:
        raise InvalidTimecodeError(
            f"timecode label {text!r} has FF={ff:02d} out of range for "
            f"rate {profile.display_name} (nominal label rate "
            f"{profile.nominal_label_rate}, FF must be "
            f"00-{profile.nominal_label_rate - 1:02d})",
            code="INVALID_TIMECODE",
        )
    if mode == DF and is_skipped_df_label(mm, ss, ff, profile.drop_count):
        raise InvalidTimecodeError(
            f"timecode label {text!r} is a skipped drop-frame label: "
            f"in DF mode, minute {mm:02d} is not a multiple of 10 and "
            f"SS=00, so the first {profile.drop_count} labels "
            f"(FF 00-{profile.drop_count - 1:02d}) do not exist",
            code="INVALID_TIMECODE",
        )
    nominal = ((hh * 3600 + mm * 60 + ss) * profile.nominal_label_rate) + ff
    total_minutes = hh * 60 + mm
    if mode == DF:
        label_index = nominal - _df_skipped_labels(total_minutes, profile.drop_count)
    else:
        label_index = nominal
    picture_frame_index = label_index * profile.pictures_per_label
    return ParsedTimecode(
        hours=hh,
        minutes=mm,
        seconds=ss,
        frames=ff,
        separator=sep,
        rate_id=profile.rate_id,
        mode=mode,
        nominal_label_ordinal=nominal,
        label_index=label_index,
        picture_frame_index=picture_frame_index,
    )


def label_to_picture_frame_index(text, rate, mode: str) -> int:
    """Parse a timecode label and return its picture-frame index."""
    return parse_timecode(text, rate, mode).picture_frame_index


# Alias kept for callers that prefer the §5.2 wording.
timecode_to_picture_frame_index = label_to_picture_frame_index


def _invert_df_label_index(label_index: int, profile: RateProfile) -> int:
    """Invert the DF label-index formula to a nominal ordinal.

    Integer-only fixed-point iteration: start from ``nominal =
    label_index`` and repeatedly add the skipped-label count implied
    by the current nominal. The skipped count is monotone
    non-decreasing in nominal and bounded, so the iteration reaches
    the unique fixed point in a few steps; the caller round-trip
    checks the result.
    """
    nominal = label_index
    for _ in range(16):
        total_minutes = (nominal // profile.nominal_label_rate) // 60
        candidate = label_index + _df_skipped_labels(
            total_minutes, profile.drop_count
        )
        if candidate == nominal:
            return nominal
        nominal = candidate
    raise InvalidTimecodeError(
        f"could not invert DF label index {label_index} for rate "
        f"{profile.rate_id}",
        code="INVALID_TIMECODE",
    )


def picture_frame_index_to_timecode(index, rate, mode: str) -> ParsedTimecode:
    """Reverse conversion: picture-frame index -> timecode label.

    Integer arithmetic only. For the 59.94 pair profile an odd
    picture-frame index cannot be expressed by a pair address and
    raises :class:`PairResolutionLimitError`
    (``PAIR_RESOLUTION_LIMIT``). The returned label uses ``;`` for
    DF and ``:`` for NDF.
    """
    profile = get_profile_for_mode(rate, mode)
    mode = mode.strip().upper() if isinstance(mode, str) else mode
    if isinstance(index, bool) or not isinstance(index, int):
        raise InvalidTimecodeError(
            f"picture frame index must be an integer, got {index!r}",
            code="INVALID_TIMECODE",
        )
    if index < 0:
        raise InvalidTimecodeError(
            f"picture frame index must be >= 0, got {index}",
            code="INVALID_TIMECODE",
        )
    if index % profile.pictures_per_label != 0:
        raise PairResolutionLimitError(
            f"picture frame index {index} cannot be expressed by a "
            f"{profile.display_name} frame-pair timecode address: one "
            f"label covers {profile.pictures_per_label} picture frames, "
            f"so only multiples of {profile.pictures_per_label} are "
            f"reachable (PAIR_RESOLUTION_LIMIT / OFF_GRID)",
            code="PAIR_RESOLUTION_LIMIT",
        )
    label_index = index // profile.pictures_per_label
    if mode == DF:
        nominal = _invert_df_label_index(label_index, profile)
    else:
        nominal = label_index
    hh, mm, ss, ff = _decode_nominal(nominal, profile)
    if hh > 99:
        raise InvalidTimecodeError(
            f"picture frame index {index} decodes to HH={hh}, beyond "
            f"the two-digit hour field of a timecode label",
            code="INVALID_TIMECODE",
        )
    if mode == DF and is_skipped_df_label(mm, ss, ff, profile.drop_count):
        # Unreachable if the inversion is correct; guard anyway.
        raise InvalidTimecodeError(
            f"decoded DF label {hh:02d}:{mm:02d}:{ss:02d};{ff:02d} is a "
            f"skipped drop-frame label",
            code="INVALID_TIMECODE",
        )
    # Round-trip check: the decoded label must map back exactly.
    separator = ";" if mode == DF else ":"
    parsed = parse_timecode(
        f"{hh:02d}:{mm:02d}:{ss:02d}{separator}{ff:02d}",
        profile,
        mode,
    )
    if parsed.picture_frame_index != index:
        raise InvalidTimecodeError(
            f"reverse conversion round-trip failed for picture frame "
            f"index {index}: decoded to {parsed.format()} "
            f"(index {parsed.picture_frame_index})",
            code="INVALID_TIMECODE",
        )
    return parsed


def picture_frame_index_to_label(index, rate, mode: str) -> str:
    """Reverse conversion returning the canonical label string."""
    return picture_frame_index_to_timecode(index, rate, mode).format()


# Alias kept for callers that prefer the shorter name.
frame_to_label = picture_frame_index_to_label


def duration_seconds(picture_frames: int, rate) -> Fraction:
    """Exact duration in seconds for ``picture_frames`` frames (§5.4).

    ``duration_seconds = P * den / num`` as a Fraction.
    """
    profile = get_profile(rate)
    if isinstance(picture_frames, bool) or not isinstance(picture_frames, int):
        raise InvalidTimecodeError(
            f"picture frame count must be an integer, got {picture_frames!r}",
            code="INVALID_TIMECODE",
        )
    if picture_frames < 0:
        raise InvalidTimecodeError(
            f"picture frame count must be >= 0, got {picture_frames}",
            code="INVALID_TIMECODE",
        )
    return Fraction(
        picture_frames * profile.picture_rate_den, profile.picture_rate_num
    )


def target_frame_coordinate(picture_frames: int, source_rate, target_rate) -> Fraction:
    """Exact target-timeline frame coordinate (§5.4).

    ``target = duration_seconds * target_num / target_den`` as a
    Fraction. A non-integer result is returned exactly — never
    rounded; callers that need an integer grid check
    ``coordinate.denominator == 1`` and otherwise report OFF_GRID.
    """
    source = get_profile(source_rate)
    target = get_profile(target_rate)
    seconds = duration_seconds(picture_frames, source)
    return seconds * Fraction(target.picture_rate_num, target.picture_rate_den)
