"""Canonical JSON output and deterministic run SHA-256 (PROJECT_BOOK §7.1 / §8.2).

Owner: T008 (requires S0 PASS + T002-T007).

This module defines the *only* serialization rules the analysis
output (``frameshift.analysis/v1``) and the run hash may use:

- integers are JSON numbers (exact counts and frame indices);
- exact times are never JSON numbers: a :class:`fractions.Fraction`
  serializes as the normalized ``"numerator/denominator"`` string
  (integers included, ``"86400/1"``), so no inexact decimal or
  float ever carries a time value;
- floats are rejected outright (:class:`CanonicalError`) — a float
  must never be smuggled into a canonical document, not even as
  a hash input;
- objects are serialized with stable key order (``sort_keys``),
  no whitespace differences (``separators=(",", ":")``) and UTF-8
  (``ensure_ascii=False``), so the same document always produces
  the same bytes;
- hypothesis ids, segment ids and output fields have a fixed
  order: hypothesis ids sort lexicographically, ``results`` is
  keyed by hypothesis id, and every list that has a canonical
  order (valid hypotheses, excluded hypotheses, continuity
  findings, warnings) is built in that order by the caller —
  this module only guarantees the byte-level rules above.

The run hash (``run_hash``) covers exactly three things, and
nothing else:

1. the normalized input — the semantic analysis input
   (schema, scenario id, normalized declarations, the contract
   fields of the segments in input order, the contract fields of
   the continuity assertions in input order), as built by
   :func:`frameshift.analyze.canonical_input`;
2. the algorithm version (:data:`CANONICAL_VERSION`) — any change
   to the canonicalization or hash rules bumps this version, so
   hashes from different rule sets can never be confused;
3. the normalized result — the full analysis dict *without*
   ``run_hash`` itself (a hash cannot cover its own value).

It never covers wall-clock time, a random run id, UI state, or
any input field the analysis does not consume (``source_kind``,
``title``, ``notes`` and the fixtures' ``expected`` block are
metadata, not analysis input, and do not affect the hash).

Recomputation contract: given the input document and the analysis
result (minus ``run_hash``), anyone can recompute the hash with
only the public functions of this module plus
:func:`frameshift.analyze.canonical_input` — rebuild the hash
document ``{"algorithm_version": CANONICAL_VERSION, "input": ...,
"result": ...}``, canonicalize it, and SHA-256 the UTF-8 bytes.
:func:`compute_run_hash` does exactly that; the test suite
recomputes it by hand with ``hashlib`` and compares.

Nothing here reads real video or the network, and the product
makes zero model calls at runtime.
"""

from __future__ import annotations

import hashlib
import json
from fractions import Fraction

__all__ = [
    "CANONICAL_VERSION",
    "ANALYSIS_SCHEMA",
    "EDIT_LIST_SCHEMA",
    "USER_VALUE_STATUS",
    "CanonicalError",
    "fraction_str",
    "canonicalize",
    "canonical_json",
    "canonical_bytes",
    "sha256_hex",
    "compute_run_hash",
]

# Version of the canonicalization + run-hash rules (§7.1). Bump it
# whenever any rule in this module changes; the version is part of
# the hashed document, so old and new hashes stay distinguishable.
CANONICAL_VERSION = "frameshift.canonical/v1"

# Frozen schemas (IMPLEMENTATION_PLAN §7.1).
ANALYSIS_SCHEMA = "frameshift.analysis/v1"
EDIT_LIST_SCHEMA = "frameshift.edit-list/v1"

# Frozen by the spec (PROJECT_BOOK §0.1 / IMPLEMENTATION_PLAN §0.2):
# user value has NOT been measured; keep this value in every output.
USER_VALUE_STATUS = "USER_VALUE_NOT_MEASURED"


class CanonicalError(Exception):
    """A value cannot be represented in canonical JSON (§7.1).

    Raised for floats, non-string dict keys, and any other type
    with no canonical form. Code ``NON_CANONICAL_VALUE``. This is
    deliberately *not* a :class:`frameshift.rates.FrameShiftError`:
    a canonicalization failure is a serialization failure, not an
    analysis-input failure, and must never be caught by the
    analysis layer's ``INVALID_INPUT`` mapping.
    """

    code = "NON_CANONICAL_VALUE"


def fraction_str(value: Fraction) -> str:
    """Canonical exact fraction string ``"numerator/denominator"`` (§7.1).

    The same rule as :func:`frameshift.witness.fraction_str`:
    integers are included (``"86400/1"``), never a JSON number and
    never an approximation. ``Fraction`` is already reduced, so the
    form is unique. The canonical layer treats the ``"n/d"``
    strings produced by the T002-T007 ``to_dict()`` methods as
    opaque strings — it never parses them back into fractions.
    """
    if not isinstance(value, Fraction):
        raise CanonicalError(
            f"fraction value must be a Fraction, got {value!r}"
        )
    return f"{value.numerator}/{value.denominator}"


def canonicalize(value):
    """Normalize one Python value to canonical JSON-safe form (§7.1).

    - ``None`` / ``bool`` / ``str`` pass through unchanged;
    - ``int`` passes through as a JSON number (exact counts and
      frame indices only — exact *times* must already be
      ``Fraction`` strings by the time they reach this function);
    - :class:`fractions.Fraction` becomes the normalized
      ``"numerator/denominator"`` string (denominator 1 included);
    - ``list`` / ``tuple`` become a list, in order (order is
      semantic for segments, assertions and per-hypothesis segment
      lists; hypothesis ids and dict keys are sorted elsewhere);
    - ``dict`` keeps its values canonicalized; keys must be
      strings (any other key type is rejected — JSON object keys
      are strings and silent coercion would hide a caller bug);
    - ``float`` is rejected: no inexact decimal may enter a
      canonical document, even as a hash input;
    - anything else (``set``, ``object``, ``Decimal``, ...) is
      rejected.

    The result contains only ``None`` / ``bool`` / ``int`` /
    ``str`` / ``list`` / ``dict``, so ``json.dumps`` on it is
    total. Canonicalization is idempotent: canonicalizing an
    already-canonical value returns an equal value.
    """
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, Fraction):
        return fraction_str(value)
    if isinstance(value, (list, tuple)):
        return [canonicalize(item) for item in value]
    if isinstance(value, dict):
        canonical = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalError(
                    f"canonical JSON object keys must be strings, "
                    f"got {key!r}"
                )
            canonical[key] = canonicalize(item)
        return canonical
    if isinstance(value, float):
        raise CanonicalError(
            f"float {value!r} has no canonical form: exact times "
            f"must be Fraction, counts must be int"
        )
    raise CanonicalError(
        f"value of type {type(value).__name__} has no canonical "
        f"form: {value!r}"
    )


def canonical_json(value) -> str:
    """Canonical JSON text: sorted keys, no whitespace, UTF-8 text.

    ``sort_keys=True`` fixes the key order, ``separators=(",", ":")``
    removes every whitespace difference, and
    ``ensure_ascii=False`` keeps non-ASCII text (e.g. Chinese
    segment labels) as literal UTF-8 instead of ``\\uXXXX``
    escapes. Two equal documents always produce the same string,
    regardless of dict insertion order.
    """
    return json.dumps(
        canonicalize(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def canonical_bytes(value) -> bytes:
    """Canonical JSON as UTF-8 bytes (the exact bytes that are hashed)."""
    return canonical_json(value).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    """Lowercase hex SHA-256 of ``data`` (64 hex characters)."""
    if not isinstance(data, (bytes, bytearray)):
        raise CanonicalError(
            f"sha256_hex requires bytes, got {type(data).__name__}"
        )
    return hashlib.sha256(bytes(data)).hexdigest()


def compute_run_hash(canonical_input, canonical_result) -> str:
    """Run hash ``"sha256:<hex>"`` for one analysis (§7.1).

    The hashed document is exactly::

        {
          "algorithm_version": CANONICAL_VERSION,
          "input": <canonical_input>,
          "result": <canonical_result>,
        }

    ``canonical_input`` is the normalized analysis input (see
    :func:`frameshift.analyze.canonical_input`);
    ``canonical_result`` is the full analysis dict *without*
    ``run_hash``. Both are canonicalized here, so callers may pass
    ``Fraction`` values and ordinary dicts. The hash covers no
    wall-clock time, no random id and no UI state — the same input
    under the same rules always yields the same hash, and any
    change to the normalized input, the algorithm version, or the
    normalized result changes it.
    """
    document = {
        "algorithm_version": CANONICAL_VERSION,
        "input": canonical_input,
        "result": canonical_result,
    }
    return f"sha256:{sha256_hex(canonical_bytes(document))}"
