**Added:**

* New hint ``R-055`` when ``license_file`` (top-level or of any output) doesn't list ``LICENSE*``, ``NOTICE*`` or ``COPYING*`` files found on the default branch of the upstream GitHub repository. Only runs when ``GH_TOKEN`` is set; skip it by adding ``LicenseFileMissingUpstream`` to ``linter.skip``. (#2785 via #2791)
