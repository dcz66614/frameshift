"""Continuity classification: label skip vs actual frame gap (§5.7).

Owner: T005 (requires S0 PASS + T004).

A continuity verdict is made ONLY from an explicit
``continuity_assertion`` that states how many picture frames two
observed timecode labels *should* be apart
(``expected_picture_frame_step``). Nothing in this module infers
continuity from arbitrary segment in/out labels, from a playlist
order, or from any other input: with no assertion there is no
classification at all (``classify_assertions([])`` returns ``[]``),
and a label that cannot even be parsed under the hypothesis yields
``NOT_ASSERTED`` instead of a guess.

Classification rules (PROJECT_BOOK §5.7), evaluated in exactly the
order the independent TypeScript BigInt Oracle evaluates them
(``web/oracle/timecodeOracle.ts`` ``classifyContinuity`` — the
frozen cross-check contract, §8.1):

1. ``RESOLUTION_INSUFFICIENT`` — 59.94 ST 12-1 frame-pair profile
   and the expected step is odd: one pair label covers two picture
   frames, so an odd step cannot be expressed at pair resolution.
   ``missing_picture_frames`` is ``None``. This check comes first,
   so it wins even when the actual step is ``<= 0``.
2. ``DUPLICATE_OR_REVERSED`` — actual picture-frame step ``<= 0``.
   ``missing_picture_frames = actual - expected`` (negative).
3. ``LABEL_SKIP_ONLY`` — actual step equals the expected step and
   at least one DF label was skipped between the two observations
   (the nominal label ordinals jumped further than the label
   indices). A normal DF minute-boundary jump such as
   ``00:00:59;29 -> 00:01:00;02`` is one picture frame, not a lost
   frame. ``missing_picture_frames`` is ``0``.
4. ``CONTIGUOUS`` — actual step equals the expected step and no
   label was skipped. ``missing_picture_frames`` is ``0``.
5. ``ACTUAL_FRAME_GAP`` — every other case with actual step ``> 0``:
   the actual step is positive and differs from the expected step.
   Greater than expected is a real frame loss
   (``missing_picture_frames > 0``); smaller than expected is a
   shortfall (``missing_picture_frames < 0`` — fewer frames elapsed
   than asserted). ``missing_picture_frames = actual - expected``.
   (PROJECT_BOOK §5.7 as revised by ADR-T013-R01; the pre-ADR book
   prose said only "greater than expected".)

Two frozen Oracle behaviours are reproduced deliberately — they are
the cross-language contract, and T012 compares Python against the
Oracle field for field:

- The ``ACTUAL_FRAME_GAP`` fall-through also covers
  ``0 < actual < expected`` (fewer frames elapsed than asserted),
  with a *negative* ``missing_picture_frames``. This is the
  ADR-T013-R01 revision of §5.7 (the pre-ADR wording said "actual
  greater than expected"); the Oracle (and this module) treat any
  non-equal positive step as a gap against the assertion.
  See ``evidence/environment/ADR-T013-R01.md``.
- ``label_skip_labels`` is pure arithmetic,
  ``(to_nominal - from_nominal) - (to_label_index -
  from_label_index)``. For a *reversed* pair straddling a DF
  boundary it can be negative (e.g. ``-2``); that is the Oracle's
  value, not a clamp.

``missing_picture_frames`` is always ``actual - expected`` except
for ``RESOLUTION_INSUFFICIENT`` (``None``) and for unparseable
assertions (``NOT_ASSERTED``, ``None`` — see
:func:`classify_assertions`).

All arithmetic is integer. No float is used as a truth value
anywhere in this module. Label parsing (including DF-skipped-label
rejection and the 59.94 full-frame vendor-profile rejection) stays
in T002 ``timecode.py``; this module only consumes the integer
indices it returns. The 59.94 odd-step rule uses the profile's
``pictures_per_label`` only through the frozen rate id
``"60000/1001"``, exactly as the Oracle does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from .rates import FrameShiftError, RateProfile, get_profile, get_profile_for_mode
from .timecode import ParsedTimecode, parse_timecode

__all__ = [
    "CONTIGUOUS",
    "LABEL_SKIP_ONLY",
    "ACTUAL_FRAME_GAP",
    "DUPLICATE_OR_REVERSED",
    "RESOLUTION_INSUFFICIENT",
    "NOT_ASSERTED",
    "CONTINUITY_STATUSES",
    "InvalidContinuityError",
    "ContinuityAssertion",
    "ContinuityFinding",
    "label_skip_labels",
    "classify_step",
    "classify_continuity",
    "classify_assertion",
    "classify_assertions",
    "not_asserted_finding",
]

CONTIGUOUS = "CONTIGUOUS"
LABEL_SKIP_ONLY = "LABEL_SKIP_ONLY"
ACTUAL_FRAME_GAP = "ACTUAL_FRAME_GAP"
DUPLICATE_OR_REVERSED = "DUPLICATE_OR_REVERSED"
RESOLUTION_INSUFFICIENT = "RESOLUTION_INSUFFICIENT"
NOT_ASSERTED = "NOT_ASSERTED"

CONTINUITY_STATUSES = frozenset(
    {
        CONTIGUOUS,
        LABEL_SKIP_ONLY,
        ACTUAL_FRAME_GAP,
        DUPLICATE_OR_REVERSED,
        RESOLUTION_INSUFFICIENT,
        NOT_ASSERTED,
    }
)

# The only rate whose timecode resolution is coarser than one picture
# frame (PROJECT_BOOK §4.2: ST 12-1 frame-pair, 2 pictures / label).
_PAIR_RATE_ID = "60000/1001"


class InvalidContinuityError(FrameShiftError):
    """A continuity assertion is malformed (not a label-parse failure).

    Code ``INVALID_CONTINUITY_ASSERTION``. A *label* that cannot be
    parsed (skipped DF label, full-frame vendor label, illegal
    rate/mode) raises the T002 / rates error unchanged — it is not
    rewritten into this error — and :func:`classify_assertions`
    turns that case into a ``NOT_ASSERTED`` finding, mirroring the
    Oracle's ``analyzeEditList`` catch branch.
    """

    code = "INVALID_CONTINUITY_ASSERTION"


def _check_step(value: Any, name: str) -> int:
    """Validate one integer picture-frame step.

    Must be a real ``int``: bools and floats are rejected — a float
    step would silently smuggle inexact arithmetic into a verdict
    that must be integer-exact. Any integer (including 0 and
    negatives) is accepted; the classifier, not the validator,
    decides what it means.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidContinuityError(
            f"{name} must be an integer picture-frame step, got {value!r}",
            code="INVALID_CONTINUITY_ASSERTION",
        )
    return value


def _check_id(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidContinuityError(
            f"{name} must be a non-empty string, got {value!r}",
            code="INVALID_CONTINUITY_ASSERTION",
        )
    return value


@dataclass(frozen=True)
class ContinuityAssertion:
    """One explicit continuity assertion (§6.1).

    ``from_timecode`` / ``to_timecode`` are the two observed labels;
    ``expected_picture_frame_step`` is how many picture frames they
    *should* be apart. The assertion says nothing about any other
    pair of labels.
    """

    id: str
    from_timecode: str
    to_timecode: str
    expected_picture_frame_step: int

    @classmethod
    def from_dict(cls, doc: Any) -> "ContinuityAssertion":
        """Build an assertion from a fixture / input dict.

        Raises :class:`InvalidContinuityError` for a missing key, a
        non-string label, or a non-integer expected step.
        """
        if not isinstance(doc, dict):
            raise InvalidContinuityError(
                f"continuity assertion must be a dict, got {doc!r}",
                code="INVALID_CONTINUITY_ASSERTION",
            )
        for key in ("id", "from_timecode", "to_timecode", "expected_picture_frame_step"):
            if key not in doc:
                raise InvalidContinuityError(
                    f"continuity assertion is missing required key {key!r}: {doc!r}",
                    code="INVALID_CONTINUITY_ASSERTION",
                )
        assertion_id = _check_id(doc["id"], "assertion id")
        for key in ("from_timecode", "to_timecode"):
            if not isinstance(doc[key], str) or not doc[key].strip():
                raise InvalidContinuityError(
                    f"continuity assertion {key} must be a non-empty "
                    f"timecode label string, got {doc[key]!r}",
                    code="INVALID_CONTINUITY_ASSERTION",
                )
        step = _check_step(doc["expected_picture_frame_step"], "expected_picture_frame_step")
        return cls(
            id=assertion_id,
            from_timecode=doc["from_timecode"],
            to_timecode=doc["to_timecode"],
            expected_picture_frame_step=step,
        )


@dataclass(frozen=True)
class ContinuityFinding:
    """One classified assertion, in Oracle field order (§6.3).

    ``missing_picture_frames`` is ``actual - expected`` for every
    classification except ``RESOLUTION_INSUFFICIENT`` and
    ``NOT_ASSERTED``, where it is ``None``. ``label_skip_labels``
    counts DF labels skipped between the two observations (0 under
    NDF, 2 for a normal 29.97 / 59.94 pair DF minute-boundary jump).
    """

    id: str
    hypothesis_id: str
    classification: str
    actual_picture_frame_step: int
    expected_picture_frame_step: int
    missing_picture_frames: int | None
    label_skip_labels: int

    def to_dict(self) -> dict:
        """Oracle-compatible dict (same keys, same order, same values)."""
        return {
            "id": self.id,
            "hypothesis_id": self.hypothesis_id,
            "classification": self.classification,
            "actual_picture_frame_step": self.actual_picture_frame_step,
            "expected_picture_frame_step": self.expected_picture_frame_step,
            "missing_picture_frames": self.missing_picture_frames,
            "label_skip_labels": self.label_skip_labels,
        }


def label_skip_labels(from_parsed: ParsedTimecode, to_parsed: ParsedTimecode) -> int:
    """DF labels skipped between two parsed observations.

    ``(to_nominal - from_nominal) - (to_label_index -
    from_label_index)`` — the Oracle's formula. Under NDF the two
    differences are equal, so the result is 0. Under DF the nominal
    ordinals still count the skipped labels while the label indices
    do not, so a normal minute-boundary jump yields 2. For a
    reversed pair straddling a DF boundary the result is negative;
    that arithmetic is preserved, not clamped.
    """
    return (to_parsed.nominal_label_ordinal - from_parsed.nominal_label_ordinal) - (
        to_parsed.label_index - from_parsed.label_index
    )


def classify_step(
    actual_picture_frame_step: int,
    expected_picture_frame_step: int,
    skipped_labels: int,
    rate,
) -> tuple[str, int | None]:
    """Pure integer decision tree (§5.7, Oracle order).

    Returns ``(classification, missing_picture_frames)``. ``rate``
    is any key accepted by :func:`rates.get_profile`; only whether
    it is the 59.94 pair profile matters here. Raises
    :class:`InvalidContinuityError` for non-integer steps.
    """
    actual = _check_step(actual_picture_frame_step, "actual_picture_frame_step")
    expected = _check_step(expected_picture_frame_step, "expected_picture_frame_step")
    skip = _check_step(skipped_labels, "label_skip_labels")
    profile: RateProfile = get_profile(rate)
    # 1. Pair resolution first (Oracle order): an odd expected step
    #    cannot be expressed by a frame-pair address at all.
    if profile.rate_id == _PAIR_RATE_ID and expected % 2 != 0:
        return RESOLUTION_INSUFFICIENT, None
    # 2. Duplicate / reversed.
    if actual <= 0:
        return DUPLICATE_OR_REVERSED, actual - expected
    # 3./4. Step matches the assertion: label skip or contiguous.
    if actual == expected:
        return (LABEL_SKIP_ONLY if skip > 0 else CONTIGUOUS), 0
    # 5. Oracle fall-through: any other positive step is a gap
    #    against the assertion (including 0 < actual < expected,
    #    where missing is negative — see module docstring).
    return ACTUAL_FRAME_GAP, actual - expected


def classify_continuity(
    assertion_id: str,
    hypothesis_id: str,
    from_timecode: str,
    to_timecode: str,
    expected_picture_frame_step: int,
    rate,
    mode: str,
) -> ContinuityFinding:
    """Classify one explicit assertion under one rate/mode hypothesis.

    Labels are parsed by T002 :func:`timecode.parse_timecode`, so a
    skipped DF label, a 59.94 full-frame vendor label, or an illegal
    rate/mode combination raises the same error the parser raises —
    this function adds no second parser and no reinterpretation.
    ``hypothesis_id`` is carried verbatim into the finding (the
    usual form is ``"<rate>|<mode>|<endpoint>"``); the endpoint
    plays no part in continuity. Use :func:`classify_assertions`
    when an unparseable assertion must become ``NOT_ASSERTED``
    instead of raising.
    """
    assertion_id = _check_id(assertion_id, "assertion id")
    hypothesis_id = _check_id(hypothesis_id, "hypothesis id")
    expected = _check_step(expected_picture_frame_step, "expected_picture_frame_step")
    profile: RateProfile = get_profile_for_mode(rate, mode)
    mode = mode.strip().upper() if isinstance(mode, str) else mode
    from_parsed = parse_timecode(from_timecode, profile, mode)
    to_parsed = parse_timecode(to_timecode, profile, mode)
    actual = to_parsed.picture_frame_index - from_parsed.picture_frame_index
    skip = label_skip_labels(from_parsed, to_parsed)
    classification, missing = classify_step(actual, expected, skip, profile)
    return ContinuityFinding(
        id=assertion_id,
        hypothesis_id=hypothesis_id,
        classification=classification,
        actual_picture_frame_step=actual,
        expected_picture_frame_step=expected,
        missing_picture_frames=missing,
        label_skip_labels=skip,
    )


def classify_assertion(
    assertion: ContinuityAssertion | dict,
    hypothesis_id: str,
    rate,
    mode: str,
) -> ContinuityFinding:
    """Classify one assertion object / dict (strict: parse errors raise)."""
    if isinstance(assertion, dict):
        assertion = ContinuityAssertion.from_dict(assertion)
    if not isinstance(assertion, ContinuityAssertion):
        raise InvalidContinuityError(
            f"continuity assertion must be a ContinuityAssertion or dict, "
            f"got {assertion!r}",
            code="INVALID_CONTINUITY_ASSERTION",
        )
    return classify_continuity(
        assertion.id,
        hypothesis_id,
        assertion.from_timecode,
        assertion.to_timecode,
        assertion.expected_picture_frame_step,
        rate,
        mode,
    )


def not_asserted_finding(
    assertion_id: str,
    hypothesis_id: str,
    expected_picture_frame_step: int,
) -> ContinuityFinding:
    """The Oracle's catch-branch finding for an unparseable assertion.

    ``NOT_ASSERTED`` with actual step 0, ``missing_picture_frames``
    ``None`` and 0 skipped labels — exactly the shape
    ``analyzeEditList`` emits when ``classifyContinuity`` throws
    under a hypothesis (e.g. a DF-skipped label is legal NDF but
    not DF). It does NOT mean "no assertion was supplied": with no
    assertions at all, :func:`classify_assertions` returns ``[]``
    and emits nothing.
    """
    return ContinuityFinding(
        id=_check_id(assertion_id, "assertion id"),
        hypothesis_id=_check_id(hypothesis_id, "hypothesis id"),
        classification=NOT_ASSERTED,
        actual_picture_frame_step=0,
        expected_picture_frame_step=_check_step(
            expected_picture_frame_step, "expected_picture_frame_step"
        ),
        missing_picture_frames=None,
        label_skip_labels=0,
    )


def classify_assertions(
    assertions: Iterable[ContinuityAssertion | dict],
    hypothesis_id: str,
    rate,
    mode: str,
) -> list[ContinuityFinding]:
    """Classify every explicit assertion under one hypothesis.

    Mirrors the Oracle's ``analyzeEditList`` continuity loop: one
    finding per assertion, in input order; an assertion whose labels
    cannot be parsed under this hypothesis becomes a
    ``NOT_ASSERTED`` finding instead of aborting the list. An empty
    input yields ``[]`` — no assertion, no verdict, no inference.
    A malformed assertion *object* (missing key, non-integer step)
    still raises :class:`InvalidContinuityError`: that is a caller
    bug, not an unparseable label.
    """
    hypothesis_id = _check_id(hypothesis_id, "hypothesis id")
    findings: list[ContinuityFinding] = []
    for item in assertions:
        assertion = (
            ContinuityAssertion.from_dict(item) if isinstance(item, dict) else item
        )
        if not isinstance(assertion, ContinuityAssertion):
            raise InvalidContinuityError(
                f"continuity assertion must be a ContinuityAssertion or dict, "
                f"got {item!r}",
                code="INVALID_CONTINUITY_ASSERTION",
            )
        try:
            findings.append(
                classify_assertion(assertion, hypothesis_id, rate, mode)
            )
        except FrameShiftError:
            findings.append(
                not_asserted_finding(
                    assertion.id, hypothesis_id, assertion.expected_picture_frame_step
                )
            )
    return findings
