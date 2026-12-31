**Fixed:**

* ``R1-004`` and ``R1-005`` no longer crash on unquoted (float) ``python_version`` values or ``python: null`` tests, and recognize an upper bound on ``python`` written without a space (e.g. ``python<3.13``). (#2799)
* ``R1-004`` now also checks outputs that inherit ``noarch: python`` from the top-level ``build`` section, and no longer crashes on ``build: null`` in an output. (#2799)
