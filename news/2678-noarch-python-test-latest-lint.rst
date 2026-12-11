**Changed:**

* ``R1-004`` (``noarch: python`` v1 recipes whose ``python`` tests don't cover both ``python_min`` and a latest Python) is now a lint instead of a hint.
  Where this is unavoidable for some unusual reason, it can be skipped via ``lint_noarch_python_test_latest``; the old ``hint_noarch_python_test_latest`` name still works as well. (#2678 via #2790)

**Fixed:**

* ``R1-004`` no longer crashes on unquoted ``python_version`` values and now also applies to outputs that inherit a top-level ``noarch: python``. (#2790)
* The noarch python test-latest skip names are now accepted in ``conda-forge.yml``. (#2790)
