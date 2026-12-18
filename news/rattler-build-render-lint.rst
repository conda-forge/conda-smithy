**Added:**

* v1 recipes (``recipe.yaml``) are now additionally validated by rendering
  them with ``rattler-build build --render-only``. This catches a field
  that ``rattler-build`` does not recognize (e.g. ``run_constraint`` instead
  of ``run_constraints``) that none of conda-smithy's own checks inspect.
  The check is skipped (with a hint) if ``rattler-build`` is not installed,
  and can be disabled via ``conda-forge.yml``'s
  ``linter: skip: [lint_rattler_build_render]``. (#2445)

**Changed:**

* <news item>

**Deprecated:**

* <news item>

**Removed:**

* <news item>

**Fixed:**

* <news item>

**Security:**

* <news item>
