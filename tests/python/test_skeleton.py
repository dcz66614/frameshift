"""T001 skeleton tests.

Convention (frozen by T001): the Python core lives in ``src_py/frameshift``
(a ``src`` layout, see ``pyproject.toml``), so test modules insert that
directory at the front of ``sys.path`` before importing ``frameshift``.
Run from the project root; on this Linux VM the interpreter is ``python3``
(there is no bare ``python`` command — see
``evidence/environment/environment.md`` and ``ADR-T001.md``):

    python3 -m unittest discover -s tests/python -v

T002+ test modules must follow the same ``sys.path`` convention.
"""

import os
import sys
import unittest

# Make the src-layout package importable without an install step.
sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..", "src_py")
)

import frameshift  # noqa: E402


class TestSkeleton(unittest.TestCase):
    def test_package_imports(self):
        self.assertEqual(frameshift.PROJECT_ID, "P017")
        self.assertEqual(frameshift.SPEC_VERSION, "1.0.0")

    def test_version_is_t001_skeleton(self):
        self.assertTrue(frameshift.__version__.startswith("0.1.0-t001"))

    def test_user_value_status_frozen(self):
        # PROJECT_BOOK §0.1 / IMPLEMENTATION_PLAN §0.2: user value has
        # NOT been measured; this string must survive in every output.
        self.assertEqual(
            frameshift.USER_VALUE_STATUS, "USER_VALUE_NOT_MEASURED"
        )


if __name__ == "__main__":
    unittest.main()
