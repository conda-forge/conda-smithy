**Added:**

* Added a linter hint (``R1-010``) for verifiable PyPI and GitHub release-asset URL sources in v1 (``recipe.yaml``) recipes missing ``source.attestations.publishers`` metadata (or with attestation entries lacking ``publishers``), and a linter error (``R1-011``) for invalid ``source.attestations`` shapes on any URL source (e.g. empty ``attestations`` or ``publishers`` lists) and for missing ``bundle_url`` on URLs or mirrors where automatic bundle discovery is unavailable. Each is skippable independently with ``linter.skip`` using ``MissingSourceAttestations`` or ``InvalidSourceAttestations``, respectively; the hint suggests ``rattler-build generate-recipe pypi --add-attestations`` for PyPI sources.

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
