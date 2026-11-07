"""Shortest drift witness / earliest diverging boundary (PROJECT_BOOK §5.6).

Owner: T007 (requires S0 PASS + T004 + T005 + T006).

Given the legal hypotheses enumerated by T006
(:func:`hypotheses.enumerate_hypotheses`), this module evaluates
every hypothesis over the same segment list — source picture-frame
indices and picture-frame counts from T004
(:func:`intervals.interval_from_labels`), cumulative target-timeline
frame coordinates from T002
(:func:`timecode.target_frame_coordinate`) — and compares the
results pairwise to find the *shortest* clip prefix at which two
hypotheses first diverge.

Selection order (PROJECT_BOOK §5.6, frozen by the independent
TypeScript BigInt Oracle ``web/oracle/timecodeOracle.ts``
``analyzeEditList`` — this module reproduces its witness loop
exactly):

1. shortest prefix ``k`` first (the outer loop is over ``k``);
2. within one prefix, hypothesis pairs in lexicographic
   ``hypothesis_id`` order (``i < j`` over the id-sorted list);
3. within one pair, the earliest differing boundary — which is the
   segment ``k`` itself, since every earlier segment agreed for
   this pair at this prefix.

A pair diverges at segment ``k`` when, for that segment, either
its source picture frames / source in/out indices differ or its
cumulative target boundary differs from the other hypothesis'.
The witness reports both cumulative boundaries as exact
``fractions.Fraction`` values, their exact difference, and the
first different picture frame:

- both boundaries are integer frames and differ:
  ``first_different_picture_frame = min(floor(a), floor(b))``;
- the boundaries agree but the source frames differ:
  ``first_different_picture_frame = min(in_a, in_b)`` (the
  earliest differing source picture frame);
- the boundaries differ only below one frame (both floors equal,
  boundaries unequal): ``SUBFRAME_BOUNDARY_DIVERGENCE`` — the
  witness reports ``subframe_boundary_divergence=True`` and
  ``first_different_picture_frame=None`` instead of inventing an
  integer frame number (§5.6).

Final §7.5 status (this module, not T006): the enumerated
candidate-count status is NOT the analysis status. Several
candidates can still agree on every frame position and timeline
boundary (for example DF vs NDF labels that never cross a drop
boundary), in which case the status is
``UNAMBIGUOUS_WITHIN_MODEL`` even though more than one candidate
was enumerated. The status is ``AMBIGUOUS`` exactly when the
surviving hypotheses' computed results differ. A hypothesis under
which any segment fails to parse (for example a DF-skipped label
that is legal NDF) is excluded from the comparison — its parse
failure is not a whole-input failure while other hypotheses
remain, mirroring the Oracle. Only when *every* hypothesis fails
is the input ``INVALID_INPUT`` (with the first parse error's
code); when enumeration itself yields no hypothesis the status is
``NO_VALID_HYPOTHESIS`` with ``DECLARATION_CONFLICT``; more than
500 segments is ``BOUNDED_INCOMPLETE`` with
``SEGMENT_LIMIT_EXCEEDED``.

No probability ranking, no "most likely" hypothesis: the witness
pair is chosen only by the §5.6 order above. All arithmetic is
integer / ``fractions.Fraction``; no inexact decimal value is used
as a truth value anywhere in this module. Nothing here reads real
video or the network, and the product makes zero model calls at
runtime. Continuity assertions are classified by T005
(:func:`continuity.classify_assertions`) and are not recomputed
here — the witness compares frame positions and timeline
boundaries only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Iterable

from .hypotheses import (
    DECLARATION_CONFLICT,
    EnumerationResult,
    Hypothesis,
    enumerate_hypotheses,
)
from .intervals import interval_from_labels
from .rates import FrameShiftError, get_profile
from .timecode import target_frame_coordinate

__all__ = [
    "AMBIGUOUS",
    "UNAMBIGUOUS_WITHIN_MODEL",
    "NO_VALID_HYPOTHESIS",
    "INVALID_INPUT",
    "BOUNDED_INCOMPLETE",
    "SUBFRAME_BOUNDARY_DIVERGENCE",
    "SEGMENT_LIMIT_EXCEEDED",
    "TARGET_RATE_REQUIRED",
    "MAX_SEGMENTS",
    "InvalidWitnessError",
    "SegmentTimelineResult",
    "HypothesisTimelineResult",
    "ShortestWitness",
    "WitnessAnalysis",
    "fraction_str",
    "evaluate_hypothesis",
    "evaluate_hypotheses",
    "determine_status",
    "find_shortest_witness",
    "analyze_witness",
]

AMBIGUOUS = "AMBIGUOUS"
UNAMBIGUOUS_WITHIN_MODEL = "UNAMBIGUOUS_WITHIN_MODEL"
NO_VALID_HYPOTHESIS = "NO_VALID_HYPOTHESIS"
INVALID_INPUT = "INVALID_INPUT"
BOUNDED_INCOMPLETE = "BOUNDED_INCOMPLETE"
SUBFRAME_BOUNDARY_DIVERGENCE = "SUBFRAME_BOUNDARY_DIVERGENCE"
SEGMENT_LIMIT_EXCEEDED = "SEGMENT_LIMIT_EXCEEDED"
TARGET_RATE_REQUIRED = "TARGET_RATE_REQUIRED"

# PROJECT_BOOK §3.3 / §10: at most 500 segments per edit list.
MAX_SEGMENTS = 500


class InvalidWitnessError(FrameShiftError):
    """A witness input is malformed (not a hypothesis-level failure).

    Code ``INVALID_WITNESS_INPUT`` for malformed segments /
    declarations, ``TARGET_RATE_REQUIRED`` when the target timeline
    rate is missing or unsupported. A *label* that cannot be parsed
    under one hypothesis is not this error: that hypothesis is
    excluded by :func:`evaluate_hypotheses` instead (Oracle rule).
    """

    code = "INVALID_WITNESS_INPUT"


def fraction_str(value: Fraction) -> str:
    """Canonical exact fraction string ``"numerator/denominator"`` (§7.1).

    Integers are included (``"86400/1"``), never a JSON number and
    never an approximation. ``Fraction`` is already reduced, so the
    form is unique.
    """
    if not isinstance(value, Fraction):
        raise InvalidWitnessError(
            f"fraction value must be a Fraction, got {value!r}",
            code="INVALID_WITNESS_INPUT",
        )
    return f"{value.numerator}/{value.denominator}"


def _check_segment(segment: Any) -> dict:
    """Validate one segment dict (``id`` / ``source_in`` / ``source_out``).

    Returns the segment unchanged. A missing / non-string id or
    label is a caller bug, not a hypothesis-level parse failure.
    """
    if not isinstance(segment, dict):
        raise InvalidWitnessError(
            f"each segment must be a dict, got {segment!r}",
            code="INVALID_WITNESS_INPUT",
        )
    segment_id = segment.get("id")
    if not isinstance(segment_id, str) or not segment_id.strip():
        raise InvalidWitnessError(
            f"each segment must have a non-empty string id, "
            f"got {segment!r}",
            code="INVALID_WITNESS_INPUT",
        )
    for key in ("source_in", "source_out"):
        value = segment.get(key)
        if not isinstance(value, str) or not value.strip():
            raise InvalidWitnessError(
                f"segment {segment_id!r} {key} must be a non-empty "
                f"timecode label string, got {value!r}",
                code="INVALID_WITNESS_INPUT",
            )
    return segment


def _check_segments(segments: Any) -> list:
    """Validate the segment list and return it as a list of dicts."""
    if segments is None:
        raise InvalidWitnessError(
            "segments must be an iterable of dicts, got None",
            code="INVALID_WITNESS_INPUT",
        )
    if isinstance(segments, (str, bytes, dict)):
        raise InvalidWitnessError(
            f"segments must be an iterable of dicts, got {segments!r}",
            code="INVALID_WITNESS_INPUT",
        )
    try:
        segment_list = list(segments)
    except TypeError as exc:
        raise InvalidWitnessError(
            f"segments must be an iterable of dicts, got {segments!r}",
            code="INVALID_WITNESS_INPUT",
        ) from exc
    return [_check_segment(segment) for segment in segment_list]


def _check_target_rate(target_rate: Any) -> str:
    """Return the canonical target timeline rate id, or raise.

    The target rate must be explicit (§3.3); an unknown rate is a
    malformed witness input, reported as ``TARGET_RATE_REQUIRED``
    (the Oracle's ``analyzeEditList`` error code for the same case).
    """
    if target_rate is None:
        raise InvalidWitnessError(
            "target timeline rate is required and must be explicit; "
            "got None",
            code=TARGET_RATE_REQUIRED,
        )
    try:
        return get_profile(target_rate).rate_id
    except FrameShiftError as exc:
        raise InvalidWitnessError(
            f"target timeline rate {target_rate!r} is not one of the "
            f"five supported exact rates",
            code=TARGET_RATE_REQUIRED,
        ) from exc


@dataclass(frozen=True)
class SegmentTimelineResult:
    """One segment evaluated under one hypothesis (Oracle field order).

    ``source_in/out_picture_frame`` are the source picture-frame
    indices (T004); ``picture_frames`` is the segment's frame count;
    ``duration_seconds`` is its exact duration; ``cumulative_target_
    boundary`` is the exact target-timeline frame coordinate after
    this segment (the sum of the per-segment coordinates, §5.4);
    ``off_grid`` is True exactly when that cumulative boundary is
    not an integer target frame.
    """

    id: str
    source_in_picture_frame: int
    source_out_picture_frame: int
    picture_frames: int
    duration_seconds: Fraction
    cumulative_target_boundary: Fraction
    off_grid: bool

    def to_dict(self) -> dict:
        """Oracle-compatible dict (same keys, same order, same values)."""
        return {
            "id": self.id,
            "source_in_picture_frame": self.source_in_picture_frame,
            "source_out_picture_frame": self.source_out_picture_frame,
            "picture_frames": self.picture_frames,
            "duration_seconds": fraction_str(self.duration_seconds),
            "cumulative_target_boundary": fraction_str(
                self.cumulative_target_boundary
            ),
            "off_grid": self.off_grid,
        }


@dataclass(frozen=True)
class HypothesisTimelineResult:
    """One hypothesis evaluated over the whole segment list.

    ``segments`` are in input order; the totals are the exact sums
    over them (``final_target_boundary`` is the last segment's
    cumulative boundary, ``"0/1"`` for an empty segment list).
    """

    hypothesis_id: str
    segments: tuple
    total_picture_frames: int
    total_duration_seconds: Fraction
    final_target_boundary: Fraction

    def to_dict(self) -> dict:
        """Oracle-compatible dict (same keys, same order, same values)."""
        return {
            "segments": [segment.to_dict() for segment in self.segments],
            "total_picture_frames": self.total_picture_frames,
            "total_duration_seconds": fraction_str(self.total_duration_seconds),
            "final_target_boundary": fraction_str(self.final_target_boundary),
        }


@dataclass(frozen=True)
class ShortestWitness:
    """The shortest drift witness (PROJECT_BOOK §5.6 / §6.3).

    ``prefix_segment_count`` is the shortest prefix ``k`` at which
    the two hypotheses first diverge and ``segment_id`` is that
    segment's id. ``timeline_boundary_a/b`` are the two exact
    cumulative target boundaries at that segment;
    ``delta_target_frames`` is their exact absolute difference
    (``"0/1"`` when the boundaries agree and only the source
    frames differ). ``first_different_picture_frame`` is the
    earliest differing picture frame, or ``None`` exactly when
    ``subframe_boundary_divergence`` is True (the boundaries differ
    only below one frame, so no integer frame number exists).
    """

    prefix_segment_count: int
    segment_id: str
    hypothesis_a: str
    hypothesis_b: str
    timeline_boundary_a: Fraction
    timeline_boundary_b: Fraction
    delta_target_frames: Fraction
    first_different_picture_frame: int | None
    subframe_boundary_divergence: bool

    def to_dict(self) -> dict:
        """Oracle-compatible dict (same keys, same order, same values)."""
        return {
            "prefix_segment_count": self.prefix_segment_count,
            "segment_id": self.segment_id,
            "hypothesis_a": self.hypothesis_a,
            "hypothesis_b": self.hypothesis_b,
            "timeline_boundary_a": fraction_str(self.timeline_boundary_a),
            "timeline_boundary_b": fraction_str(self.timeline_boundary_b),
            "delta_target_frames": fraction_str(self.delta_target_frames),
            "first_different_picture_frame": self.first_different_picture_frame,
            "subframe_boundary_divergence": self.subframe_boundary_divergence,
        }


@dataclass(frozen=True)
class WitnessAnalysis:
    """The full result of one witness analysis (§5.6 / §7.5).

    ``status`` is the final analysis status (see the module
    docstring — it is the *result-comparison* status, not the
    T006 candidate-count status). ``error_code`` is
    ``DECLARATION_CONFLICT`` when no hypothesis was enumerated,
    the first parse error's code when every hypothesis failed to
    parse, ``SEGMENT_LIMIT_EXCEEDED`` for >500 segments, and None
    otherwise. ``results`` maps each surviving hypothesis id to
    its timeline result; ``excluded_hypotheses`` lists the
    hypotheses dropped because a segment failed to parse under
    them, with the error code of that failure.
    ``shortest_witness`` is None exactly when the status is not
    ``AMBIGUOUS``.
    """

    status: str
    error_code: str | None
    hypothesis_count: int
    valid_hypothesis_ids: tuple
    excluded_hypotheses: tuple
    results: dict
    shortest_witness: ShortestWitness | None
    warnings: tuple

    def to_dict(self) -> dict:
        """Summary dict for the analysis (§6.3 shape, witness layer)."""
        return {
            "status": self.status,
            "error_code": self.error_code,
            "hypothesis_count": self.hypothesis_count,
            "valid_hypothesis_ids": list(self.valid_hypothesis_ids),
            "excluded_hypotheses": [
                {"hypothesis_id": hyp_id, "error_code": code}
                for hyp_id, code in self.excluded_hypotheses
            ],
            "results": {
                hyp_id: result.to_dict()
                for hyp_id, result in self.results.items()
            },
            "shortest_witness": (
                self.shortest_witness.to_dict()
                if self.shortest_witness is not None
                else None
            ),
            "warnings": list(self.warnings),
        }


def evaluate_hypothesis(
    hypothesis: Hypothesis,
    segments: Iterable[dict],
    target_timeline_rate,
) -> HypothesisTimelineResult:
    """Evaluate one hypothesis over the segment list (strict).

    Source indices and frame counts come from T004
    :func:`intervals.interval_from_labels`; each segment's target
    coordinate comes from T002
    :func:`timecode.target_frame_coordinate` and is accumulated
    exactly. A label that cannot be parsed under this hypothesis
    (skipped DF label, full-frame vendor label, empty / reversed
    interval) raises the underlying T002 / T004 error unchanged —
    use :func:`evaluate_hypotheses` when that failure should
    exclude the hypothesis instead of aborting.
    """
    if not isinstance(hypothesis, Hypothesis):
        raise InvalidWitnessError(
            f"hypothesis must be a Hypothesis, got {hypothesis!r}",
            code="INVALID_WITNESS_INPUT",
        )
    segment_list = _check_segments(segments)
    target_rate_id = _check_target_rate(target_timeline_rate)
    evaluated: list = []
    cumulative = Fraction(0, 1)
    total_frames = 0
    total_duration = Fraction(0, 1)
    for segment in segment_list:
        interval = interval_from_labels(
            segment["source_in"],
            segment["source_out"],
            hypothesis.rate,
            hypothesis.mode,
            hypothesis.endpoint,
        )
        coordinate = target_frame_coordinate(
            interval.picture_frames, hypothesis.rate, target_rate_id
        )
        cumulative += coordinate
        total_frames += interval.picture_frames
        total_duration += interval.duration_seconds
        evaluated.append(
            SegmentTimelineResult(
                id=segment["id"],
                source_in_picture_frame=interval.in_picture_frame_index,
                source_out_picture_frame=interval.out_picture_frame_index,
                picture_frames=interval.picture_frames,
                duration_seconds=interval.duration_seconds,
                cumulative_target_boundary=cumulative,
                off_grid=cumulative.denominator != 1,
            )
        )
    return HypothesisTimelineResult(
        hypothesis_id=hypothesis.id,
        segments=tuple(evaluated),
        total_picture_frames=total_frames,
        total_duration_seconds=total_duration,
        final_target_boundary=cumulative,
    )


def evaluate_hypotheses(
    hypotheses: Iterable[Hypothesis],
    segments: Iterable[dict],
    target_timeline_rate,
) -> tuple:
    """Evaluate every hypothesis, excluding ones that fail to parse.

    Returns ``(results, valid_ids, excluded, first_error_code)``:
    ``results`` maps each surviving hypothesis id to its
    :class:`HypothesisTimelineResult`; ``valid_ids`` are the
    surviving ids in lexicographic order; ``excluded`` is a tuple
    of ``(hypothesis_id, error_code)`` for hypotheses dropped
    because a segment failed to parse under them (in the same
    order); ``first_error_code`` is the first exclusion's error
    code, or None when nothing was excluded. Hypotheses are
    evaluated in the order given (callers pass the T006
    id-sorted order); a parse failure under one hypothesis never
    aborts the others.
    """
    if isinstance(hypotheses, (str, bytes, dict)):
        raise InvalidWitnessError(
            f"hypotheses must be an iterable of Hypothesis, "
            f"got {hypotheses!r}",
            code="INVALID_WITNESS_INPUT",
        )
    try:
        hypothesis_list = list(hypotheses)
    except TypeError as exc:
        raise InvalidWitnessError(
            f"hypotheses must be an iterable of Hypothesis, "
            f"got {hypotheses!r}",
            code="INVALID_WITNESS_INPUT",
        ) from exc
    segment_list = _check_segments(segments)
    target_rate_id = _check_target_rate(target_timeline_rate)
    results: dict = {}
    valid_ids: list = []
    excluded: list = []
    first_error_code: str | None = None
    for hypothesis in hypothesis_list:
        try:
            result = evaluate_hypothesis(
                hypothesis, segment_list, target_rate_id
            )
        except FrameShiftError as exc:
            code = getattr(exc, "code", None) or "INVALID_TIMECODE"
            excluded.append((hypothesis.id, code))
            if first_error_code is None:
                first_error_code = code
            continue
        results[hypothesis.id] = result
        valid_ids.append(hypothesis.id)
    valid_ids.sort()
    results = {hyp_id: results[hyp_id] for hyp_id in valid_ids}
    return results, tuple(valid_ids), tuple(excluded), first_error_code


def determine_status(results: dict) -> str:
    """Final §7.5 status from the surviving hypotheses' results.

    ``UNAMBIGUOUS_WITHIN_MODEL`` when every surviving result is
    identical (same source frames, durations and cumulative
    boundaries for every segment), ``AMBIGUOUS`` otherwise. At
    least one result is required — an empty mapping is a caller
    bug (use :func:`analyze_witness` for the no-hypothesis /
    all-failed cases, which carry their own statuses).
    """
    if not isinstance(results, dict) or not results:
        raise InvalidWitnessError(
            "determine_status requires at least one evaluated "
            f"hypothesis result, got {results!r}",
            code="INVALID_WITNESS_INPUT",
        )
    canonical = [result.to_dict() for result in results.values()]
    return (
        UNAMBIGUOUS_WITHIN_MODEL
        if all(item == canonical[0] for item in canonical)
        else AMBIGUOUS
    )


def find_shortest_witness(
    results: dict,
    hypothesis_ids: Iterable[str] | None = None,
) -> ShortestWitness | None:
    """Find the shortest drift witness among evaluated hypotheses (§5.6).

    ``results`` maps hypothesis id to
    :class:`HypothesisTimelineResult`; ``hypothesis_ids`` fixes the
    comparison order (default: the ids sorted lexicographically).
    The search is shortest-prefix first, then hypothesis-id order,
    then the earliest differing boundary — exactly the Oracle's
    loop. Returns None when fewer than two hypotheses survive, when
    there are no segments, or when every pair agrees on every
    segment. The compared quantities are the per-segment source
    picture frames / source in/out indices and the cumulative
    target boundaries; the delta and the first different picture
    frame follow the §5.6 rules in the module docstring.
    """
    if not isinstance(results, dict):
        raise InvalidWitnessError(
            f"results must be a dict of HypothesisTimelineResult, "
            f"got {results!r}",
            code="INVALID_WITNESS_INPUT",
        )
    if hypothesis_ids is None:
        ordered_ids = sorted(results)
    else:
        ordered_ids = list(hypothesis_ids)
        for hyp_id in ordered_ids:
            if hyp_id not in results:
                raise InvalidWitnessError(
                    f"hypothesis {hyp_id!r} has no evaluated result",
                    code="INVALID_WITNESS_INPUT",
                )
    if len(ordered_ids) < 2:
        return None
    segment_counts = {
        len(results[hyp_id].segments) for hyp_id in ordered_ids
    }
    if len(segment_counts) != 1:
        raise InvalidWitnessError(
            "all compared hypotheses must be evaluated over the same "
            f"segment list, got segment counts {sorted(segment_counts)!r}",
            code="INVALID_WITNESS_INPUT",
        )
    segment_count = segment_counts.pop()
    if segment_count == 0:
        return None
    for prefix in range(1, segment_count + 1):
        for i in range(len(ordered_ids)):
            for j in range(i + 1, len(ordered_ids)):
                id_a = ordered_ids[i]
                id_b = ordered_ids[j]
                seg_a = results[id_a].segments[prefix - 1]
                seg_b = results[id_b].segments[prefix - 1]
                same_frames = (
                    seg_a.picture_frames == seg_b.picture_frames
                    and seg_a.source_in_picture_frame
                    == seg_b.source_in_picture_frame
                    and seg_a.source_out_picture_frame
                    == seg_b.source_out_picture_frame
                )
                boundary_a = seg_a.cumulative_target_boundary
                boundary_b = seg_b.cumulative_target_boundary
                if same_frames and boundary_a == boundary_b:
                    continue
                delta = abs(boundary_a - boundary_b)
                floor_a = math.floor(boundary_a)
                floor_b = math.floor(boundary_b)
                subframe = floor_a == floor_b and boundary_a != boundary_b
                if floor_a != floor_b:
                    first_different = min(floor_a, floor_b)
                elif boundary_a == boundary_b:
                    # Boundaries agree but the source frames differ:
                    # earliest differing source picture frame.
                    first_different = min(
                        seg_a.source_in_picture_frame,
                        seg_b.source_in_picture_frame,
                    )
                else:
                    # Subframe-only divergence: no integer frame exists.
                    first_different = None
                return ShortestWitness(
                    prefix_segment_count=prefix,
                    segment_id=seg_a.id,
                    hypothesis_a=id_a,
                    hypothesis_b=id_b,
                    timeline_boundary_a=boundary_a,
                    timeline_boundary_b=boundary_b,
                    delta_target_frames=delta,
                    first_different_picture_frame=(
                        None if subframe else first_different
                    ),
                    subframe_boundary_divergence=subframe,
                )
    return None


def _resolve_hypotheses(
    declarations: Any,
    segments: list,
) -> tuple:
    """Return ``(hypotheses, warnings)`` for an analyze input.

    ``declarations`` may be a dict / :class:`Declarations` (run
    T006 enumeration over it), an :class:`EnumerationResult` (use
    its hypotheses and warnings), or an iterable of
    :class:`Hypothesis` (use them directly, no warnings).
    """
    if isinstance(declarations, EnumerationResult):
        return declarations.hypotheses, declarations.warnings
    if isinstance(declarations, Hypothesis):
        return (declarations,), ()
    if isinstance(declarations, (list, tuple)):
        items = list(declarations)
        if items and all(isinstance(item, Hypothesis) for item in items):
            return tuple(items), ()
        raise InvalidWitnessError(
            "hypotheses must be Hypothesis objects, "
            f"got {declarations!r}",
            code="INVALID_WITNESS_INPUT",
        )
    enumeration = enumerate_hypotheses(declarations, segments)
    return enumeration.hypotheses, enumeration.warnings


def analyze_witness(
    declarations: Any,
    segments: Iterable[dict],
    target_timeline_rate: Any = None,
) -> WitnessAnalysis:
    """Full §5.6 / §7.5 witness analysis for one edit list.

    ``declarations`` is a declarations dict / :class:`Declarations`,
    an :class:`EnumerationResult`, or an iterable of
    :class:`Hypothesis` (see :func:`_resolve_hypotheses`).
    ``segments`` is the edit list's segment dicts.
    ``target_timeline_rate`` is the explicit target rate; when None
    it is taken from the declarations' ``target_timeline_rate``
    (a dict / :class:`Declarations` / :class:`EnumerationResult`
    carries it), and a missing / unsupported target raises
    :class:`InvalidWitnessError` with code
    ``TARGET_RATE_REQUIRED``. Malformed segments or declarations
    raise :class:`InvalidWitnessError`; a segment list over 500
    returns ``BOUNDED_INCOMPLETE`` instead of computing.
    """
    segment_list = _check_segments(segments)
    if target_timeline_rate is None:
        carried = None
        if isinstance(declarations, EnumerationResult):
            carried = declarations.declarations.target_timeline_rate
        elif hasattr(declarations, "target_timeline_rate"):
            carried = declarations.target_timeline_rate
        elif isinstance(declarations, dict):
            carried = declarations.get("target_timeline_rate")
        target_timeline_rate = carried
    target_rate_id = _check_target_rate(target_timeline_rate)
    if len(segment_list) > MAX_SEGMENTS:
        return WitnessAnalysis(
            status=BOUNDED_INCOMPLETE,
            error_code=SEGMENT_LIMIT_EXCEEDED,
            hypothesis_count=0,
            valid_hypothesis_ids=(),
            excluded_hypotheses=(),
            results={},
            shortest_witness=None,
            warnings=(),
        )
    hypotheses, warnings = _resolve_hypotheses(declarations, segment_list)
    if not hypotheses:
        return WitnessAnalysis(
            status=NO_VALID_HYPOTHESIS,
            error_code=DECLARATION_CONFLICT,
            hypothesis_count=0,
            valid_hypothesis_ids=(),
            excluded_hypotheses=(),
            results={},
            shortest_witness=None,
            warnings=tuple(warnings),
        )
    results, valid_ids, excluded, first_error_code = evaluate_hypotheses(
        hypotheses, segment_list, target_rate_id
    )
    if not valid_ids:
        return WitnessAnalysis(
            status=INVALID_INPUT,
            error_code=first_error_code or "INVALID_TIMECODE",
            hypothesis_count=0,
            valid_hypothesis_ids=(),
            excluded_hypotheses=excluded,
            results={},
            shortest_witness=None,
            warnings=tuple(warnings),
        )
    status = determine_status(results)
    witness = (
        find_shortest_witness(results, valid_ids)
        if status == AMBIGUOUS
        else None
    )
    return WitnessAnalysis(
        status=status,
        error_code=None,
        hypothesis_count=len(valid_ids),
        valid_hypothesis_ids=valid_ids,
        excluded_hypotheses=excluded,
        results=results,
        shortest_witness=witness,
        warnings=tuple(warnings),
    )
