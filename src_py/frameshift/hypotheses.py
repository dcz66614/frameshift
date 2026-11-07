"""Legal hypothesis enumeration and ambiguity analysis (PROJECT_BOOK §5.5).

Owner: T006 (requires S0 PASS + T004 + T005).

An AI-generated edit list may leave the source rate, the timecode
mode (DF / NDF) and the interval endpoint convention (CLOSED /
HALF_OPEN) undeclared. This module enumerates every *legal*
``(rate, mode, endpoint)`` combination those declarations admit —
never a "most likely" one:

- ``source_rate_hint`` is one of the five exact rates or ``UNKNOWN``
  (``UNKNOWN`` admits all five);
- ``timecode_mode_hint`` is ``DF``, ``NDF`` or ``UNKNOWN`` (``UNKNOWN``
  admits both modes);
- ``interval_convention_hint`` is ``CLOSED``, ``HALF_OPEN`` or
  ``UNKNOWN`` (``UNKNOWN`` admits both endpoints).

Legality is decided by the frozen T002 contract
(:func:`rates.legal_combinations` / :func:`rates.get_profile_for_mode`,
PROJECT_BOOK §4.3 / §5.5): the 7 legal rate/mode pairs times 2
endpoints give at most **14** hypotheses. Illegal combinations are
excluded with the standard-based reason (e.g. SMPTE ST 12-1 §7.2
defines no drop-frame mode for 24 / 24÷1.001), never silently
rewritten to NDF. A fully explicit but illegal declaration yields
zero hypotheses, status ``NO_VALID_HYPOTHESIS`` and error code
``DECLARATION_CONFLICT``.

Every candidate carries its exact :class:`rates.RateProfile`, its
mode and endpoint, a legality reason, and a separator-hint flag.
The separator ``;`` / ``:`` is only a syntax hint (§5.5), never
absolute truth: ``;`` is the drop-frame mark, so a ``;`` label under
an explicit ``NDF`` declaration produces the
``SEPARATOR_STYLE_MISMATCH`` warning (the declaration always wins —
mirroring the frozen Oracle's ``analyzeEditList``); ``:`` is neutral
and never warns; under an ``UNKNOWN`` mode hint no top-level warning
is raised, but each NDF candidate whose labels use ``;`` is still
flagged individually.

Status semantics: :attr:`EnumerationResult.status` is the
*candidate-count* status — 0 candidates is ``NO_VALID_HYPOTHESIS``,
1 candidate is ``UNAMBIGUOUS_WITHIN_MODEL``, 2 or more candidates
is ``AMBIGUOUS``. The final §7.5 analysis status additionally
requires comparing the candidates' computed results: several
candidates can still agree on every frame position and timeline
boundary (e.g. DF vs NDF labels that never cross a drop boundary),
in which case the analysis status is ``UNAMBIGUOUS_WITHIN_MODEL``
even though more than one candidate was enumerated. That comparison
belongs to T007 (witness) / the analyze layer, not to this module.

No probability ranking, no LLM, no default "most likely" choice:
a :class:`Hypothesis` has no score, rank or probability field, and
the enumeration order is the fixed lexicographic order of the
hypothesis ids (the same order the Oracle uses). All arithmetic is
integer; no floating-point value is used as a truth value anywhere
in this module. Nothing here reads real video or the network.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

from .intervals import CLOSED, ENDPOINTS, HALF_OPEN
from .rates import (
    DF,
    NDF,
    FrameShiftError,
    InvalidCombinationError,
    RateProfile,
    get_profile,
    get_profile_for_mode,
    is_legal_combination,
)

__all__ = [
    "AMBIGUOUS",
    "UNAMBIGUOUS_WITHIN_MODEL",
    "NO_VALID_HYPOTHESIS",
    "SEPARATOR_STYLE_MISMATCH",
    "DECLARATION_CONFLICT",
    "UNKNOWN",
    "MAX_HYPOTHESES",
    "InvalidDeclarationError",
    "Declarations",
    "Hypothesis",
    "ExcludedCombination",
    "EnumerationResult",
    "hypothesis_id",
    "separator_hint",
    "legality_reason",
    "candidate_status",
    "enumerate_hypotheses",
]

AMBIGUOUS = "AMBIGUOUS"
UNAMBIGUOUS_WITHIN_MODEL = "UNAMBIGUOUS_WITHIN_MODEL"
NO_VALID_HYPOTHESIS = "NO_VALID_HYPOTHESIS"
SEPARATOR_STYLE_MISMATCH = "SEPARATOR_STYLE_MISMATCH"
DECLARATION_CONFLICT = "DECLARATION_CONFLICT"
UNKNOWN = "UNKNOWN"

# PROJECT_BOOK §3.3 / §4: 7 legal (rate, mode) pairs x 2 endpoints.
MAX_HYPOTHESES = 14

# Why each legal (rate, mode) combination is legal (PROJECT_BOOK §4.3).
_LEGALITY_REASONS: dict[tuple[str, str], str] = {
    ("24000/1001", NDF): (
        "23.976 supports NDF; SMPTE ST 12-1 §7.2 defines no "
        "drop-frame counting mode for 24 / 24÷1.001 time addresses, "
        "so NDF is the only legal mode"
    ),
    ("24/1", NDF): (
        "24 supports NDF; SMPTE ST 12-1 §7.2 defines no "
        "drop-frame counting mode for 24 / 24÷1.001 time addresses, "
        "so NDF is the only legal mode"
    ),
    ("25/1", NDF): (
        "25 supports NDF; SMPTE ST 12-1 §6.2 defines no "
        "drop-frame mode applicable to 25-frame counting, so NDF "
        "is the only legal mode"
    ),
    ("30000/1001", NDF): (
        "29.97 supports NDF (30/1.001 system; no labels are skipped)"
    ),
    ("30000/1001", DF): (
        "29.97 supports DF (30/1.001 system; DF skips labels 00 "
        "and 01 at each non-ten-minute boundary)"
    ),
    ("60000/1001", NDF): (
        "59.94 supports NDF under the SMPTE ST 12-1 §12 "
        "frame-pair profile (one label = 2 picture frames)"
    ),
    ("60000/1001", DF): (
        "59.94 supports DF under the SMPTE ST 12-1 §12 "
        "frame-pair profile (one label = 2 picture frames; DF "
        "skips two pair labels at each non-ten-minute boundary)"
    ),
}

# The Oracle's separator-hint rule, in regex form: the last field's
# separator (``;`` = drop-frame mark, ``:`` = neutral).
_SEPARATOR_RE = re.compile(r"([:;])\d{2}$")


class InvalidDeclarationError(FrameShiftError):
    """A declarations document is malformed (not a hint conflict).

    Code ``INVALID_DECLARATION``. This is a caller bug — a missing
    hint key, a non-dict document, or a non-string hint value — not
    a *value* conflict. An unknown hint *value* (e.g. rate
    ``"30/1"``, mode ``"XX"``) is not this error: it yields zero
    hypotheses with status ``NO_VALID_HYPOTHESIS`` and error code
    ``DECLARATION_CONFLICT``, exactly as the Oracle's
    ``enumerateHypotheses`` does for a value it does not recognise.
    """

    code = "INVALID_DECLARATION"


def _normalise_hint(value: Any, name: str) -> str:
    """Return a hint value stripped of surrounding whitespace.

    Must be a non-empty string; anything else is a malformed
    declaration, not a conflict.
    """
    if not isinstance(value, str) or not value.strip():
        raise InvalidDeclarationError(
            f"declaration {name} must be a non-empty string, "
            f"got {value!r}",
            code="INVALID_DECLARATION",
        )
    return value.strip()


@dataclass(frozen=True)
class Declarations:
    """The three time-semantics hints of an edit list (§5.5).

    ``source_rate_hint`` is a canonical rate id (``"30000/1001"``),
    ``timecode_mode_hint`` is ``"DF"`` / ``"NDF"``, and
    ``interval_convention_hint`` is ``"CLOSED"`` / ``"HALF_OPEN"`` —
    or ``"UNKNOWN"`` for any of them. ``target_timeline_rate`` is
    carried for completeness (the target rate must be explicit in a
    full analysis, §3.3) but plays no part in enumeration; it may be
    ``None`` when only enumeration is being performed.

    Unknown hint *values* are kept verbatim (not normalised away):
    enumeration then finds no matching rate / mode / endpoint and
    reports ``DECLARATION_CONFLICT`` instead of raising.
    """

    source_rate_hint: str
    timecode_mode_hint: str
    interval_convention_hint: str
    target_timeline_rate: str | None = None

    @classmethod
    def from_dict(cls, doc: Any) -> "Declarations":
        """Build declarations from a fixture / input dict.

        The three hint keys are required. Hint values are matched
        strictly: they must be the exact canonical literals
        (``"UNKNOWN"``, ``"DF"`` / ``"NDF"``, ``"CLOSED"`` /
        ``"HALF_OPEN"``, a canonical rate id) — no case folding is
        applied, mirroring the Oracle's ``enumerateHypotheses``
        strict equality (FIX-T013, R-04). A lowercase hint such as
        ``"ndf"`` or ``"half_open"`` is kept verbatim, so
        enumeration finds no matching mode / endpoint and reports
        ``DECLARATION_CONFLICT`` (``NO_VALID_HYPOTHESIS``), exactly
        as the Oracle does. Only surrounding whitespace is stripped.
        A rate hint is normalised through
        :func:`rates.get_profile`, so a display name such as
        ``"29.97"`` becomes the canonical ``"30000/1001"`` (T006;
        that display-name acceptance is unchanged and is a
        separately registered divergence from the Oracle). A rate
        hint that matches no supported profile is kept verbatim so
        enumeration can report the conflict.
        """
        if not isinstance(doc, dict):
            raise InvalidDeclarationError(
                f"declarations must be a dict, got {doc!r}",
                code="INVALID_DECLARATION",
            )
        for key in (
            "source_rate_hint",
            "timecode_mode_hint",
            "interval_convention_hint",
        ):
            if key not in doc:
                raise InvalidDeclarationError(
                    f"declarations are missing required key {key!r}: {doc!r}",
                    code="INVALID_DECLARATION",
                )
        rate_hint = _normalise_hint(doc["source_rate_hint"], "source_rate_hint")
        if rate_hint == UNKNOWN:
            rate_hint = UNKNOWN
        else:
            try:
                rate_hint = get_profile(rate_hint).rate_id
            except FrameShiftError:
                # Unknown rate value: keep verbatim for the
                # DECLARATION_CONFLICT path in enumerate_hypotheses.
                pass
        # FIX-T013 (R-04): no case folding on mode / endpoint hints.
        # Lowercase values are kept verbatim and match no candidate,
        # exactly as the Oracle's strict-equality enumerateHypotheses
        # rejects them (NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT).
        mode_hint = _normalise_hint(
            doc["timecode_mode_hint"], "timecode_mode_hint"
        )
        endpoint_hint = _normalise_hint(
            doc["interval_convention_hint"], "interval_convention_hint"
        )
        target = doc.get("target_timeline_rate")
        if target is not None:
            target = _normalise_hint(target, "target_timeline_rate")
            try:
                target = get_profile(target).rate_id
            except FrameShiftError:
                pass
        return cls(
            source_rate_hint=rate_hint,
            timecode_mode_hint=mode_hint,
            interval_convention_hint=endpoint_hint,
            target_timeline_rate=target,
        )

    def to_dict(self) -> dict:
        """Declarations dict (same keys, same order as the input)."""
        doc = {
            "source_rate_hint": self.source_rate_hint,
            "timecode_mode_hint": self.timecode_mode_hint,
            "interval_convention_hint": self.interval_convention_hint,
        }
        if self.target_timeline_rate is not None:
            doc["target_timeline_rate"] = self.target_timeline_rate
        return doc


def hypothesis_id(rate, mode: str, endpoint: str) -> str:
    """Canonical hypothesis id ``"<rate>|<mode>|<endpoint>"`` (§6.3).

    ``rate`` is any key accepted by :func:`rates.get_profile`, so a
    display name normalises to the canonical rate id.
    """
    profile = get_profile(rate)
    cleaned_mode = mode.strip().upper() if isinstance(mode, str) else mode
    cleaned_endpoint = (
        endpoint.strip().upper() if isinstance(endpoint, str) else endpoint
    )
    if cleaned_mode not in (NDF, DF):
        raise InvalidDeclarationError(
            f"hypothesis mode must be 'NDF' or 'DF', got {mode!r}",
            code="INVALID_DECLARATION",
        )
    if cleaned_endpoint not in ENDPOINTS:
        raise InvalidDeclarationError(
            f"hypothesis endpoint must be 'CLOSED' or 'HALF_OPEN', "
            f"got {endpoint!r}",
            code="INVALID_DECLARATION",
        )
    return f"{profile.rate_id}|{cleaned_mode}|{cleaned_endpoint}"


def separator_hint(label: Any) -> str | None:
    """Separator hint of one timecode label (§5.5).

    ``";"`` suggests DF, ``":"`` is neutral (used for both DF and
    NDF labels) and is reported as ``"NDF"`` only in the sense that
    it is *not* the drop-frame mark. Returns ``None`` when the label
    has no recognisable ``HH:MM:SS:FF`` / ``HH:MM:SS;FF`` tail —
    an unparseable label is a parse problem for T002, not a hint.
    """
    if not isinstance(label, str):
        return None
    match = _SEPARATOR_RE.search(label.strip())
    if match is None:
        return None
    return "DF" if match.group(1) == ";" else "NDF"


def legality_reason(rate_id: str, mode: str) -> str:
    """Why the (rate, mode) combination is legal (§4.3).

    Raises :class:`rates.InvalidCombinationError` for an illegal
    combination — callers that need the *exclusion* reason should
    catch that error (see :func:`enumerate_hypotheses`, which uses
    the frozen error message verbatim).
    """
    profile = get_profile_for_mode(rate_id, mode)
    cleaned_mode = mode.strip().upper() if isinstance(mode, str) else mode
    return _LEGALITY_REASONS[(profile.rate_id, cleaned_mode)]


def _illegal_reason(rate_id: str, mode: str) -> str:
    """The frozen T002 reason an (rate, mode) combination is illegal."""
    try:
        get_profile_for_mode(rate_id, mode)
    except InvalidCombinationError as exc:
        return exc.message
    return f"combination {rate_id} with mode {mode} is legal"


@dataclass(frozen=True)
class Hypothesis:
    """One legal (rate, mode, endpoint) interpretation (§5.5).

    ``profile`` is the exact T002 :class:`rates.RateProfile`
    (Fraction picture rate, pictures per label, drop count);
    ``legality_reason`` states why the rate/mode combination is
    legal; ``separator_mismatch`` is True when this candidate's
    mode is NDF but some supplied segment label uses the ``;``
    drop-frame mark (the separator is a hint, so this flags the
    candidate — it never removes it). There is deliberately no
    score, rank or probability: candidates are not ordered by
    likelihood, only by hypothesis id.
    """

    id: str
    rate: str
    mode: str
    endpoint: str
    profile: RateProfile
    legality_reason: str
    separator_mismatch: bool

    def to_dict(self) -> dict:
        """Oracle-compatible dict (same keys, same order, same values)."""
        return {
            "id": self.id,
            "rate": self.rate,
            "mode": self.mode,
            "endpoint": self.endpoint,
        }

    def to_detail_dict(self) -> dict:
        """Full candidate detail for the hypothesis matrix (§8.1).

        Extends :meth:`to_dict` with the exact profile, the
        legality reason and the separator-hint flag.
        """
        return {
            "id": self.id,
            "rate": self.rate,
            "mode": self.mode,
            "endpoint": self.endpoint,
            "display_name": self.profile.display_name,
            "picture_rate": (
                f"{self.profile.picture_rate_num}"
                f"/{self.profile.picture_rate_den}"
            ),
            "nominal_label_rate": self.profile.nominal_label_rate,
            "pictures_per_label": self.profile.pictures_per_label,
            "drop_count": self.profile.drop_count,
            "legality_reason": self.legality_reason,
            "separator_mismatch": self.separator_mismatch,
        }


@dataclass(frozen=True)
class ExcludedCombination:
    """One rate/mode combination considered and excluded (§4.3).

    The combination is illegal under the frozen T002 contract and
    is never silently rewritten (e.g. DF is never rewritten to
    NDF); ``reason`` is the standard-based T002 message.
    """

    rate: str
    mode: str
    reason: str

    def to_dict(self) -> dict:
        """Excluded-combination dict (same keys, same order)."""
        return {
            "rate": self.rate,
            "mode": self.mode,
            "reason": self.reason,
        }


def candidate_status(count: int) -> str:
    """Candidate-count status for ``count`` enumerated hypotheses.

    0 -> ``NO_VALID_HYPOTHESIS``; 1 -> ``UNAMBIGUOUS_WITHIN_MODEL``;
    2 or more -> ``AMBIGUOUS`` (candidate level — see the module
    docstring: the final §7.5 status also needs the T007 result
    comparison).
    """
    if isinstance(count, bool) or not isinstance(count, int):
        raise InvalidDeclarationError(
            f"hypothesis count must be an integer, got {count!r}",
            code="INVALID_DECLARATION",
        )
    if count < 0:
        raise InvalidDeclarationError(
            f"hypothesis count must be >= 0, got {count}",
            code="INVALID_DECLARATION",
        )
    if count == 0:
        return NO_VALID_HYPOTHESIS
    if count == 1:
        return UNAMBIGUOUS_WITHIN_MODEL
    return AMBIGUOUS


@dataclass(frozen=True)
class EnumerationResult:
    """The full result of one hypothesis enumeration (§5.5).

    ``hypotheses`` are sorted by hypothesis id (lexicographic, the
    Oracle's order). ``excluded_combinations`` lists every illegal
    rate/mode pair that was considered and dropped, with its
    reason. ``warnings`` carries ``SEPARATOR_STYLE_MISMATCH`` exactly
    when the declaration explicitly says NDF and a segment label
    uses ``;`` (Oracle rule). ``narrowing_notes`` states explicitly
    how each hint narrowed the candidate set, so a caller can show
    the user what the declarations did and did not pin down.
    ``status`` is the candidate-count status and ``error_code`` is
    ``DECLARATION_CONFLICT`` exactly when there are no hypotheses.
    """

    declarations: Declarations
    hypotheses: tuple
    excluded_combinations: tuple
    warnings: tuple
    narrowing_notes: tuple
    status: str
    error_code: str | None

    @property
    def hypothesis_ids(self) -> tuple:
        """Hypothesis ids, in enumeration order."""
        return tuple(h.id for h in self.hypotheses)

    @property
    def count(self) -> int:
        """Number of enumerated hypotheses (at most 14)."""
        return len(self.hypotheses)

    def to_dict(self) -> dict:
        """Summary dict for the hypothesis matrix (§8.1)."""
        return {
            "status": self.status,
            "error_code": self.error_code,
            "hypothesis_count": self.count,
            "hypothesis_ids": list(self.hypothesis_ids),
            "valid_hypotheses": [h.to_dict() for h in self.hypotheses],
            "excluded_combinations": [
                item.to_dict() for item in self.excluded_combinations
            ],
            "warnings": list(self.warnings),
            "narrowing_notes": list(self.narrowing_notes),
        }


def _candidate_rates(rate_hint: str) -> list:
    """Rates admitted by a rate hint (UNKNOWN admits all five)."""
    if rate_hint == UNKNOWN:
        return ["24000/1001", "24/1", "25/1", "30000/1001", "60000/1001"]
    if rate_hint in ("24000/1001", "24/1", "25/1", "30000/1001", "60000/1001"):
        return [rate_hint]
    return []


def _candidate_modes(mode_hint: str) -> list:
    """Modes admitted by a mode hint (UNKNOWN admits both)."""
    if mode_hint == UNKNOWN:
        return [NDF, DF]
    if mode_hint in (NDF, DF):
        return [mode_hint]
    return []


def _candidate_endpoints(endpoint_hint: str) -> list:
    """Endpoints admitted by an endpoint hint (UNKNOWN admits both)."""
    if endpoint_hint == UNKNOWN:
        return [CLOSED, HALF_OPEN]
    if endpoint_hint in (CLOSED, HALF_OPEN):
        return [endpoint_hint]
    return []


def _segment_labels(segments: Any) -> list:
    """All source_in / source_out label strings of the segments.

    ``segments`` is an iterable of dicts (the fixture / input shape)
    or ``None``. A segment that is not a dict, or a label that is
    present but not a string, is a malformed declaration. Missing
    labels simply contribute no separator hint.
    """
    labels: list = []
    if segments is None:
        return labels
    if isinstance(segments, (str, bytes, dict)):
        raise InvalidDeclarationError(
            f"segments must be an iterable of dicts, got {segments!r}",
            code="INVALID_DECLARATION",
        )
    try:
        segment_list = list(segments)
    except TypeError as exc:
        raise InvalidDeclarationError(
            f"segments must be an iterable of dicts, got {segments!r}",
            code="INVALID_DECLARATION",
        ) from exc
    for segment in segment_list:
        if not isinstance(segment, dict):
            raise InvalidDeclarationError(
                f"each segment must be a dict, got {segment!r}",
                code="INVALID_DECLARATION",
            )
        for key in ("source_in", "source_out"):
            value = segment.get(key)
            if value is None:
                continue
            if not isinstance(value, str):
                raise InvalidDeclarationError(
                    f"segment {key} must be a string, got {value!r}",
                    code="INVALID_DECLARATION",
                )
            labels.append(value)
    return labels


def enumerate_hypotheses(
    declarations: Declarations | dict,
    segments: Iterable[dict] | None = None,
) -> EnumerationResult:
    """Enumerate the legal hypotheses admitted by ``declarations``.

    ``declarations`` is a :class:`Declarations` or a fixture / input
    dict (converted with :meth:`Declarations.from_dict`);
    ``segments`` is the edit list's segment dicts (only their
    ``source_in`` / ``source_out`` labels are read, for the
    separator hint — no frame is computed here).

    The result is bounded (at most 14 hypotheses), sorted by
    hypothesis id, and carries the exclusion reasons, the separator
    warning, and explicit narrowing notes. It never guesses, ranks
    or drops a legal candidate.
    """
    if isinstance(declarations, dict):
        decl = Declarations.from_dict(declarations)
    elif isinstance(declarations, Declarations):
        decl = declarations
    else:
        raise InvalidDeclarationError(
            f"declarations must be a Declarations or dict, "
            f"got {declarations!r}",
            code="INVALID_DECLARATION",
        )
    labels = _segment_labels(segments)

    rates = _candidate_rates(decl.source_rate_hint)
    modes = _candidate_modes(decl.timecode_mode_hint)
    endpoints = _candidate_endpoints(decl.interval_convention_hint)

    # Explicit narrowing notes: what each hint did to the candidate set.
    if decl.source_rate_hint == UNKNOWN:
        rate_note = "source_rate_hint UNKNOWN: all 5 rates considered"
    elif rates:
        rate_note = (
            f"source_rate_hint {decl.source_rate_hint}: rates narrowed "
            f"to 1 of 5"
        )
    else:
        rate_note = (
            f"source_rate_hint {decl.source_rate_hint!r}: no supported "
            f"rate matches"
        )
    if decl.timecode_mode_hint == UNKNOWN:
        mode_note = "timecode_mode_hint UNKNOWN: both modes (NDF, DF) considered"
    elif modes:
        mode_note = (
            f"timecode_mode_hint {decl.timecode_mode_hint}: modes "
            f"narrowed to 1 of 2"
        )
    else:
        mode_note = (
            f"timecode_mode_hint {decl.timecode_mode_hint!r}: no "
            f"supported mode matches"
        )
    if decl.interval_convention_hint == UNKNOWN:
        endpoint_note = (
            "interval_convention_hint UNKNOWN: both endpoints "
            "(CLOSED, HALF_OPEN) considered"
        )
    elif endpoints:
        endpoint_note = (
            f"interval_convention_hint {decl.interval_convention_hint}: "
            f"endpoints narrowed to 1 of 2"
        )
    else:
        endpoint_note = (
            f"interval_convention_hint {decl.interval_convention_hint!r}: "
            f"no supported endpoint matches"
        )

    hypotheses: list = []
    excluded: list = []
    for rate_id in rates:
        for mode in modes:
            if not is_legal_combination(rate_id, mode):
                excluded.append(
                    ExcludedCombination(
                        rate=rate_id,
                        mode=mode,
                        reason=_illegal_reason(rate_id, mode),
                    )
                )
                continue
            for endpoint in endpoints:
                hypotheses.append((rate_id, mode, endpoint))
    excluded.sort(key=lambda item: (item.rate, item.mode))
    hypotheses.sort(key=lambda item: hypothesis_id(*item))

    # Separator hint (§5.5, Oracle rule): ';' is the drop-frame mark.
    # The top-level warning fires only under an explicit NDF
    # declaration; ':' is neutral and never warns. Each NDF
    # candidate is still flagged individually when any label uses
    # ';', even under an UNKNOWN mode hint.
    any_df_separator = any(separator_hint(label) == "DF" for label in labels)
    warnings: list = []
    if decl.timecode_mode_hint == NDF and any_df_separator:
        warnings.append(SEPARATOR_STYLE_MISMATCH)

    built: list = []
    for rate_id, mode, endpoint in hypotheses:
        profile = get_profile(rate_id)
        built.append(
            Hypothesis(
                id=hypothesis_id(rate_id, mode, endpoint),
                rate=rate_id,
                mode=mode,
                endpoint=endpoint,
                profile=profile,
                legality_reason=legality_reason(rate_id, mode),
                separator_mismatch=(mode == NDF and any_df_separator),
            )
        )

    legal_pairs = sum(
        1
        for rate_id in rates
        for mode in modes
        if is_legal_combination(rate_id, mode)
    )
    if excluded:
        excluded_note = (
            f"excluded {len(excluded)} illegal rate/mode combination(s): "
            + ", ".join(f"{item.rate}|{item.mode}" for item in excluded)
        )
    else:
        excluded_note = "excluded 0 illegal rate/mode combinations"
    narrowing_notes = (
        rate_note,
        mode_note,
        endpoint_note,
        f"legal rate/mode combinations: {legal_pairs} of 7",
        excluded_note,
    )

    status = candidate_status(len(built))
    error_code = DECLARATION_CONFLICT if not built else None
    if len(built) > MAX_HYPOTHESES:  # pragma: no cover - unreachable by construction
        raise FrameShiftError(
            f"enumeration produced {len(built)} hypotheses, above the "
            f"bound of {MAX_HYPOTHESES}",
            code="HYPOTHESIS_LIMIT_EXCEEDED",
        )
    if not built:
        narrowing_notes = narrowing_notes + (
            "no valid hypothesis: DECLARATION_CONFLICT — the explicit "
            "declarations admit no legal rate/mode/endpoint combination; "
            "no declaration was silently corrected",
        )
    else:
        narrowing_notes = narrowing_notes + (
            f"enumerated {len(built)} hypothesis/hypotheses "
            f"(max {MAX_HYPOTHESES})",
        )
    return EnumerationResult(
        declarations=decl,
        hypotheses=tuple(built),
        excluded_combinations=tuple(excluded),
        warnings=tuple(warnings),
        narrowing_notes=narrowing_notes,
        status=status,
        error_code=error_code,
    )
