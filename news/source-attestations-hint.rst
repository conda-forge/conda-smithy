**Added:**

* Added a linter hint (``lint_source_attestations``) for verifiable PyPI and GitHub release-asset URL sources in v1 (``recipe.yaml``) recipes missing ``source.attestations.publishers`` metadata, and a linter error for invalid ``source.attestations`` shapes (e.g. empty ``attestations`` or ``publishers`` lists). Both are skippable with ``linter.skip`` under ``lint_source_attestations``; the hint suggests ``rattler-build generate-recipe pypi --add-attestations`` for PyPI sources.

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
