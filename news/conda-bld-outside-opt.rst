**Added:**

* <news item>

**Changed:**

* Mount the feedstock at ``/conda-bld/feedstock_root`` in Linux Docker builds and build in
  ``/Library/conda-bld`` on macOS CI, instead of under ``/opt/conda-bld``. CMake's
  ``GNUInstallDirs`` maps the ``etc``, ``var`` and ``var/run`` dirs of any prefix under
  ``/opt`` to ``/etc/opt/<prefix>``, ``/var/opt/<prefix>`` and ``/var/run/opt/<prefix>``,
  so packages installed or compiled in paths outside their prefix. (#2822)

**Deprecated:**

* <news item>

**Removed:**

* <news item>

**Fixed:**

* <news item>

**Security:**

* <news item>
