"""Full analysis entry: hypotheses + witness + continuity + canonical output.

Owner: T008 (requires S0 PASS + T002-T007). Used by T009 for the
local API (``POST /api/analyze``).

:func:`analyze` is the single ``frameshift.analysis/v1`` entry
point. It takes one parsed ``frameshift.edit-list/v1`` document
(a plain ``dict``) and returns the complete analysis dict
(PROJECT_BOOK §6.3 shape, plus the Oracle's ``error_code`` /
``segment_count`` fields, the witness ``excluded_hypotheses``
evidence, and the T008 ``run_hash``)::

    {
      "schema": "frameshift.analysis/v1",
      "scenario_id": "FS-025",
      "status": "AMBIGUOUS",
      "user_value_status": "USER_VALUE_NOT_MEASURED",
      "hypothesis_count": 7,
      "valid_hypotheses": [{"id": ..., "rate": ..., "mode": ...,
                            "endpoint": ...}, ...],
      "error_code": None,
      "results": {"<hypothesis_id>": {...}, ...},
      "shortest_witness": {...} | None,
      "continuity_findings": [...],
      "warnings": [...],
      "segment_count": 1,
      "excluded_hypotheses": [{"hypothesis_id": ..., "error_code": ...}],
      "run_hash": "sha256:...",
    }

Pipeline (one call, no I/O, no network, no model calls):

1. schema gate, then the >500 segment bound, then the explicit
   target-timeline-rate gate — in exactly the order the frozen
   TypeScript BigInt Oracle (``web/oracle/timecodeOracle.ts``
   ``analyzeEditList``) checks them;
2. :func:`frameshift.witness.analyze_witness` for enumeration,
   per-hypothesis evaluation, the result-comparison status
   (§7.5) and the shortest witness (§5.6);
3. :func:`frameshift.continuity.classify_assertions` for every
   explicit continuity assertion under every surviving
   hypothesis (assertion-major, hypothesis-id order — the
   Oracle's loop);
4. :func:`frameshift.canonical.compute_run_hash` over the
   normalized input, the algorithm version and the result
   without ``run_hash``.

Malformed input never leaks an exception: the witness layer
raises :class:`InvalidWitnessError` / :class:`InvalidDeclarationError`
for a missing hint / segment field or a missing / unsupported
target, and the continuity layer raises
:class:`InvalidContinuityError` for a malformed assertion object —
:func:`analyze` catches every :class:`FrameShiftError` from those
layers and maps it to status ``INVALID_INPUT`` with the
exception's code (``INVALID_DECLARATION``,
``INVALID_WITNESS_INPUT``, ``TARGET_RATE_REQUIRED``,
``INVALID_CONTINUITY_ASSERTION``). The returned dict still
carries ``user_value_status`` and a recomputable ``run_hash``.

Documented divergences from the Oracle (frozen fixtures never
hit them):

- The Oracle's ``enumerateHypotheses`` treats a *missing* hint
  key as "no candidate matches" and reports
  ``NO_VALID_HYPOTHESIS`` / ``DECLARATION_CONFLICT``. The T008
  task instruction requires missing hint / segment fields to be
  ``INVALID_INPUT`` instead, so Python reports
  ``INVALID_INPUT`` / ``INVALID_DECLARATION`` (or
  ``INVALID_WITNESS_INPUT``) for a missing key. An unknown hint
  *value* still yields ``NO_VALID_HYPOTHESIS`` on both sides.
- The Oracle's schema-mismatch branch reports error code
  ``INVALID_TIMECODE``; this module reproduces that frozen code
  verbatim rather than inventing a new one.
- The target rate must be exactly one of the five canonical rate
  ids (``"24000/1001"`` etc., PROJECT_BOOK §4.1) — the Oracle's
  membership test. A display name such as ``"29.97"`` is *not*
  accepted as a target, even though T006 normalizes display
  names inside rate *hints*.
- The Oracle would throw (not return) on a non-array
  ``segments`` or a malformed assertion object; Python returns
  ``INVALID_INPUT`` instead.
- Hint values are matched strictly, with no case folding: a
  lowercase hint (``"ndf"``, ``"half_open"``, ``"unknown"``) is
  kept verbatim by :func:`hypotheses.Declarations.from_dict` and
  matches no candidate, so both sides report
  ``NO_VALID_HYPOTHESIS`` / ``DECLARATION_CONFLICT`` — the same
  strict equality the Oracle's ``enumerateHypotheses`` applies
  (FIX-T013, R-04). The one case-folding exception that remains
  is the rate-hint display name (``"29.97"`` → ``"30000/1001"``,
  T006), which the Oracle does not accept; it is a separately
  registered divergence and is untouched by the R-04 change.

The run hash covers the *normalized input* built by
:func:`canonical_input` — schema, scenario id, normalized
declarations, the contract fields of the segments (in input
order) and of the continuity assertions (in input order). Input
fields the analysis does not consume (``source_kind``,
``title``, ``notes``, the fixtures' ``expected`` block) do not
affect the hash. Two inputs that normalize to the same semantic
input (e.g. rate hint ``"29.97"`` vs ``"30000/1001"``) hash the
same; any change to a consumed field changes the hash.
"""

from __future__ import annotations

from .canonical import (
    ANALYSIS_SCHEMA,
    EDIT_LIST_SCHEMA,
    USER_VALUE_STATUS,
    compute_run_hash,
)
from .continuity import (
    ContinuityAssertion,
    InvalidContinuityError,
    classify_assertions,
)
from .hypotheses import Declarations
from .rates import FrameShiftError
from .witness import (
    AMBIGUOUS,
    BOUNDED_INCOMPLETE,
    INVALID_INPUT,
    MAX_SEGMENTS,
    SEGMENT_LIMIT_EXCEEDED,
    TARGET_RATE_REQUIRED,
    UNAMBIGUOUS_WITHIN_MODEL,
    analyze_witness,
)

__all__ = [
    "analyze",
    "canonical_input",
]

# The five exact picture rates (PROJECT_BOOK §4.1). The target
# timeline rate must be one of these canonical ids — the Oracle's
# membership test, not a display-name lookup.
_CANONICAL_RATE_IDS = frozenset(
    {"24000/1001", "24/1", "25/1", "30000/1001", "60000/1001"}
)

# Statuses for which the witness layer already produced the final
# answer (no continuity classification, no witness).
_TERMINAL_WITNESS_STATUSES = frozenset(
    {
        "NO_VALID_HYPOTHESIS",
        INVALID_INPUT,
        BOUNDED_INCOMPLETE,
    }
)


def _scenario_id(doc) -> str:
    """Scenario id, or ``""`` when the input carries none (Oracle rule)."""
    if isinstance(doc, dict) and isinstance(doc.get("id"), str):
        return doc["id"]
    return ""


def _segment_count(doc) -> int:
    """Segment count, or 0 when the input carries no segment list."""
    if isinstance(doc, dict) and isinstance(doc.get("segments"), list):
        return len(doc["segments"])
    return 0


def _sanitize_key(key):
    """A dict key with no canonical form, as a deterministic string."""
    if isinstance(key, str):
        return key
    return f"<{type(key).__name__}:{key!r}>"


def _sanitize(value):
    """Best-effort deterministic form of a value with no canonical form.

    Only used for the hash input of an already-rejected document:
    ``None`` / ``bool`` / ``int`` / ``str`` pass through, lists and
    dicts recurse, and anything else (notably ``float``) becomes a
    tagged ``"<type:repr>"`` string. The result is always
    canonicalizable, and the same rejected input always sanitizes
    to the same value — so even an ``INVALID_INPUT`` result has a
    stable, recomputable ``run_hash``. No sanitized value ever
    enters the analysis itself.
    """
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return f"<float:{value!r}>"
    if isinstance(value, (list, tuple)):
        return [_sanitize(item) for item in value]
    if isinstance(value, dict):
        return {_sanitize_key(key): _sanitize(item) for key, item in value.items()}
    return f"<{type(value).__name__}:{value!r}>"


def _string_or_sanitize(value):
    """A string value, or ``None``, or its sanitized form."""
    if isinstance(value, str) or value is None:
        return value
    return _sanitize(value)


def _canonical_declarations(raw):
    """Normalized declarations dict (T006 rules) or the raw value.

    A well-formed declarations dict is normalized with
    :meth:`Declarations.from_dict` — display-name rate hints become
    canonical rate ids, mode / endpoint hints are upper-cased —
    so semantically identical declarations hash identically. A
    malformed value (not a dict, missing hint key, non-string hint)
    falls back to its sanitized raw form; the analysis itself still
    rejects it, but the hash input stays deterministic.
    """
    if not isinstance(raw, dict):
        return _sanitize(raw)
    try:
        return Declarations.from_dict(raw).to_dict()
    except FrameShiftError:
        return _sanitize(raw)


def _canonical_segments(raw):
    """Segments reduced to their contract fields, in input order.

    Each well-formed segment contributes only ``id`` /
    ``source_in`` / ``source_out`` — the fields the analysis
    consumes. A malformed segment contributes its sanitized raw
    form instead, so the hash input stays deterministic for
    rejected inputs. ``None`` means "no segments" and becomes
    ``[]``; a non-list value sanitizes as-is.
    """
    if raw is None:
        return []
    if not isinstance(raw, list):
        return _sanitize(raw)
    canonical = []
    for item in raw:
        if (
            isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and isinstance(item.get("source_in"), str)
            and isinstance(item.get("source_out"), str)
        ):
            canonical.append(
                {
                    "id": item["id"],
                    "source_in": item["source_in"],
                    "source_out": item["source_out"],
                }
            )
        else:
            canonical.append(_sanitize(item))
    return canonical


def _canonical_assertions(raw):
    """Continuity assertions reduced to contract fields, in order.

    Same rules as :func:`_canonical_segments`: the four contract
    fields (``id`` / ``from_timecode`` / ``to_timecode`` /
    ``expected_picture_frame_step`` as a real ``int``) when
    well-formed, the sanitized raw form otherwise. ``None`` means
    "no assertions" and becomes ``[]``.
    """
    if raw is None:
        return []
    if not isinstance(raw, list):
        return _sanitize(raw)
    canonical = []
    for item in raw:
        step = item.get("expected_picture_frame_step") if isinstance(item, dict) else None
        if (
            isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and isinstance(item.get("from_timecode"), str)
            and isinstance(item.get("to_timecode"), str)
            and isinstance(step, int)
            and not isinstance(step, bool)
        ):
            canonical.append(
                {
                    "id": item["id"],
                    "from_timecode": item["from_timecode"],
                    "to_timecode": item["to_timecode"],
                    "expected_picture_frame_step": step,
                }
            )
        else:
            canonical.append(_sanitize(item))
    return canonical


def canonical_input(doc) -> dict:
    """Normalized analysis input for the run hash (§7.1).

    The semantic input the analysis consumes — schema, scenario
    id, normalized declarations, segments and continuity
    assertions — in a fixed shape, independent of dict insertion
    order and of unconsumed metadata fields. Given this dict and
    the analysis result (minus ``run_hash``), the hash is
    recomputable with :func:`frameshift.canonical.compute_run_hash`
    alone (see :func:`analyze`).
    """
    if not isinstance(doc, dict):
        return {
            "schema": None,
            "scenario_id": None,
            "declarations": None,
            "segments": [],
            "continuity_assertions": [],
        }
    return {
        "schema": _string_or_sanitize(doc.get("schema")),
        "scenario_id": _string_or_sanitize(doc.get("id")),
        "declarations": _canonical_declarations(doc.get("declarations")),
        "segments": _canonical_segments(doc.get("segments")),
        "continuity_assertions": _canonical_assertions(
            doc.get("continuity_assertions")
        ),
    }


def _fail(status, error_code, scenario_id, segment_count, warnings=()):
    """An analysis result with no hypotheses and no findings.

    The Oracle's ``fail`` branch shape, plus the witness
    ``excluded_hypotheses`` evidence (filled in by the caller
    when the witness produced any). Used for every terminal /
    rejected outcome: ``INVALID_INPUT``, ``NO_VALID_HYPOTHESIS``
    and ``BOUNDED_INCOMPLETE``.
    """
    return {
        "schema": ANALYSIS_SCHEMA,
        "scenario_id": scenario_id,
        "status": status,
        "user_value_status": USER_VALUE_STATUS,
        "hypothesis_count": 0,
        "valid_hypotheses": [],
        "error_code": error_code,
        "results": {},
        "shortest_witness": None,
        "continuity_findings": [],
        "warnings": list(warnings),
        "segment_count": segment_count,
        "excluded_hypotheses": [],
    }


def _finish(result, doc) -> dict:
    """Attach the recomputable ``run_hash`` to a finished result.

    ``result`` must not contain ``run_hash`` yet; the hash covers
    the normalized input, the algorithm version and this result.
    """
    finished = dict(result)
    finished["run_hash"] = compute_run_hash(canonical_input(doc), result)
    return finished


def _classify_all(assertions, valid_hypothesis_ids):
    """Classify every assertion under every surviving hypothesis.

    The Oracle's continuity loop: assertions outer, hypotheses
    (id-sorted) inner; one finding per (assertion, hypothesis). A
    label that cannot be parsed under a hypothesis becomes a
    ``NOT_ASSERTED`` finding (handled inside
    :func:`classify_assertions`). A malformed assertion *object*
    (missing key, non-integer step) raises
    :class:`InvalidContinuityError` — the caller's whole input is
    malformed, not just unparseable under one hypothesis.
    """
    if assertions is None:
        assertions = []
    if isinstance(assertions, (str, bytes, dict)):
        raise InvalidContinuityError(
            f"continuity_assertions must be a list of dicts, "
            f"got {assertions!r}",
            code="INVALID_CONTINUITY_ASSERTION",
        )
    try:
        assertion_list = list(assertions)
    except TypeError as exc:
        raise InvalidContinuityError(
            f"continuity_assertions must be a list of dicts, "
            f"got {assertions!r}",
            code="INVALID_CONTINUITY_ASSERTION",
        ) from exc
    findings = []
    for item in assertion_list:
        assertion = ContinuityAssertion.from_dict(item)
        for hyp_id in valid_hypothesis_ids:
            rate, mode, _endpoint = hyp_id.split("|")
            findings.extend(
                classify_assertions([assertion], hyp_id, rate, mode)
            )
    return findings


def analyze(doc) -> dict:
    """Full ``frameshift.analysis/v1`` analysis of one edit list.

    ``doc`` is a parsed ``frameshift.edit-list/v1`` document (a
    plain ``dict``). Returns the complete analysis dict — never
    raises for malformed input (see the module docstring for the
    status / error-code mapping). The result is JSON-ready: exact
    times are already normalized ``"numerator/denominator"``
    strings, counts and frame indices are JSON numbers, and
    ``run_hash`` is recomputable from ``doc`` and the result
    minus ``run_hash`` via :func:`canonical_input` and
    :func:`frameshift.canonical.compute_run_hash`.
    """
    scenario_id = _scenario_id(doc)
    segment_count = _segment_count(doc)

    # 1. Schema gate (Oracle fail branch; its frozen error code).
    if not isinstance(doc, dict) or doc.get("schema") != EDIT_LIST_SCHEMA:
        return _finish(
            _fail(INVALID_INPUT, "INVALID_TIMECODE", scenario_id, segment_count),
            doc,
        )

    # 2. Segment bound (Oracle order: before declarations / target).
    if segment_count > MAX_SEGMENTS:
        return _finish(
            _fail(
                BOUNDED_INCOMPLETE,
                SEGMENT_LIMIT_EXCEEDED,
                scenario_id,
                segment_count,
            ),
            doc,
        )

    # 3. Explicit target gate (Oracle order: before enumeration).
    #    The target must be exactly one of the five canonical rate
    #    ids; a missing / unsupported / display-name target is
    #    INVALID_INPUT, never a guess.
    declarations = doc.get("declarations")
    target = (
        declarations.get("target_timeline_rate")
        if isinstance(declarations, dict)
        else None
    )
    if not isinstance(target, str) or target not in _CANONICAL_RATE_IDS:
        return _finish(
            _fail(INVALID_INPUT, TARGET_RATE_REQUIRED, scenario_id, segment_count),
            doc,
        )

    # 4. Witness layer: enumeration + evaluation + §7.5 status +
    #    shortest witness. Malformed declarations / segments raise
    #    here (InvalidDeclarationError / InvalidWitnessError) and
    #    are mapped to INVALID_INPUT — never leaked.
    try:
        witness = analyze_witness(declarations, doc.get("segments"), target)
    except FrameShiftError as exc:
        code = getattr(exc, "code", None) or INVALID_INPUT
        return _finish(
            _fail(INVALID_INPUT, code, scenario_id, segment_count),
            doc,
        )

    # 5. Terminal witness statuses carry no results / witness /
    #    continuity findings; keep the witness error code,
    #    warnings and exclusion evidence.
    if witness.status in _TERMINAL_WITNESS_STATUSES:
        result = _fail(
            witness.status,
            witness.error_code,
            scenario_id,
            segment_count,
            witness.warnings,
        )
        result["excluded_hypotheses"] = [
            {"hypothesis_id": hyp_id, "error_code": code}
            for hyp_id, code in witness.excluded_hypotheses
        ]
        return _finish(result, doc)

    # 6. Continuity: only from explicit assertions, under every
    #    surviving hypothesis. A malformed assertion object is a
    #    malformed input (INVALID_INPUT), not a NOT_ASSERTED
    #    finding.
    try:
        findings = _classify_all(
            doc.get("continuity_assertions"), witness.valid_hypothesis_ids
        )
    except FrameShiftError as exc:
        code = getattr(exc, "code", None) or INVALID_INPUT
        return _finish(
            _fail(INVALID_INPUT, code, scenario_id, segment_count),
            doc,
        )

    # 7. Assemble the full result (Oracle field order) and hash it.
    valid_hypotheses = []
    for hyp_id in witness.valid_hypothesis_ids:
        rate, mode, endpoint = hyp_id.split("|")
        valid_hypotheses.append(
            {
                "id": hyp_id,
                "rate": rate,
                "mode": mode,
                "endpoint": endpoint,
            }
        )
    result = {
        "schema": ANALYSIS_SCHEMA,
        "scenario_id": scenario_id,
        "status": witness.status,
        "user_value_status": USER_VALUE_STATUS,
        "hypothesis_count": witness.hypothesis_count,
        "valid_hypotheses": valid_hypotheses,
        "error_code": None,
        "results": {
            hyp_id: hyp_result.to_dict()
            for hyp_id, hyp_result in witness.results.items()
        },
        "shortest_witness": (
            witness.shortest_witness.to_dict()
            if witness.shortest_witness is not None
            else None
        ),
        "continuity_findings": [finding.to_dict() for finding in findings],
        "warnings": list(witness.warnings),
        "segment_count": segment_count,
        "excluded_hypotheses": [
            {"hypothesis_id": hyp_id, "error_code": code}
            for hyp_id, code in witness.excluded_hypotheses
        ],
    }
    return _finish(result, doc)
