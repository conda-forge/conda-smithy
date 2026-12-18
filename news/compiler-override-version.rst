**Added:**

* New lint ``RC-004``: a recipe variants file overrides ``c_compiler``, ``cxx_compiler`` or ``fortran_compiler`` without the matching ``*_compiler_version``, so it would get the version of the global default compiler (e.g. ``clang-cl`` with MSVC's ``2022``). (#2778)
* New hint ``RC-005``: a compiler override is the same as conda-forge's global pinning and can be removed. (#2778)
* New lint ``RC-006``: a Visual Studio compiler with the year in its name (e.g. ``vs2019``), which should be ``vs`` with the year as ``*_compiler_version``. (#2778)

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
