**Added:**

* <news item>

**Changed:**

* Mount the feedstock at ``/opt/conda-bld/feedstock_root`` instead of
  ``/home/conda/feedstock_root`` (and the recipe at ``/opt/conda-bld/recipe_root``) in
  Linux Docker builds, and build in
  ``/opt/conda-bld`` instead of ``~/miniforge3/conda-bld`` on macOS CI by default.
  The build prefixes embedded in packages then live under a root-owned directory,
  so an unprivileged user (e.g. one named ``conda`` or ``runner``) can't create
  them on the machines the packages are installed on. (#XXXX)

**Deprecated:**

* <news item>

**Removed:**

* <news item>

**Fixed:**

* <news item>

**Security:**

* <news item>
