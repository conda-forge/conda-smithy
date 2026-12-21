**Changed:**

* ``R1-004`` (``noarch: python`` v1 recipes whose ``python`` tests don't cover both ``python_min`` and a latest Python) is now a lint instead of a hint.
  Where this is unavoidable for some unusual reason, it can be skipped by adding ``NoarchPythonTestLatest`` to ``linter.skip``. (#2678 via #2790)
