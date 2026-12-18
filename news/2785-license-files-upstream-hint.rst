**Added:**

* New hint ``R-054`` when ``license_file`` (top-level or of any output) doesn't list ``LICENSE*``, ``NOTICE*`` or ``COPYING*`` files found on the default branch of the upstream GitHub repository. Only runs when ``GH_TOKEN`` is set; skip it with ``hint_license_files_missing_upstream``. (#2785 via #2791)
