=======================
conda-smithy Change Log
=======================

.. current developments

2026.12.19
====================

**Added:**

* Suggest ``${{ python_check_max }}.*`` as an alternative to ``*`` for v1 ``python_version`` tests (#2807)
* New lint ``RC-004``: a recipe variants file overrides ``c_compiler``, ``cxx_compiler`` or ``fortran_compiler`` without the matching ``*_compiler_version``, so it would get the version of the global default compiler (e.g. ``clang-cl`` with MSVC's ``2022``). (#2778)
* New hint ``RC-005``: a compiler override is the same as conda-forge's global pinning and can be removed. (#2778)
* New lint ``RC-006``: a Visual Studio compiler with the year in its name (e.g. ``vs2019``), which should be ``vs`` with the year as ``*_compiler_version``. (#2778)
* ``linter.skip`` in feedstock configuration now accepts ``LinterMessage`` class names to provide a more fine-grained control over skipped lints. An additional subset of lints can now be skipped. (#2793)

**Changed:**

* Widen `py-rattler` constraint to allow v0.30. (#2805)
* ``osx-arm64`` CI jobs will now use Github Actions runners by default. (#2808)
* All hosted GitHub Actions now use drive ``D:`` for builds. (#2787)
* On macOS and Windows, the ``micromamba`` and ``pixi`` bootstrap binaries are now downloaded from the conda-forge mirror at https://github.com/conda-forge/micromamba-pixi-releases. ``pixi`` is pinned to a fixed version and its checksum is verified, instead of running the upstream install script. (#2783)
* Set EOL format across script & YAMLs (#2236)

**Deprecated:**

* The legacy ``linter.skip`` values are now deprecated in favor of ``LinterMessage`` class names, and trigger a hint. (#2793)

**Fixed:**

* Allow the Windows Python launcher to run ``py build-locally.py`` in rerendered feedstocks. (#2323)
* Prefer the conda-forge main channel in generated README instructions when a feedstock also targets other channels or labels. (#2670 via #2774)
* Use the platform variables from conda-forge-ci-setup to decide whether to run tests in Windows builds. (#2679 via #2789)
* Pass ``channel_priority`` from ``conda-forge.yml`` to ``rattler-build`` for v1 recipe builds. rattler-build uses its own resolver and does not read conda's condarc, so the setting was previously silently ignored on v1 recipes. The value is forwarded verbatim (only for rattler-build; conda-build already reads it from conda-forge.yml).
* All previously supported legacy ``linter.skip`` values are now permitted in the schema. (#2793)
* macOS bootstrap downloads for micromamba, pixi, and Miniforge now use ``curl --retry-all-errors``, so transient receive and connection errors such as curl exit code 56 are retried.
* Fixed version migrations dropping a value from a recipe's variant list when every value of the migration is already present in it, e.g. ``[8.311, 8.312, 8.318]`` with a migration to ``8.318`` no longer loses ``8.311``.
* Apply ``channel_priority`` to ``rattler-build`` on Linux, macOS and Windows.
  Since ``rattler-build`` does not support ``flexible``, that setting disables
  channel priority for the entire solve.
* Preserve the newline before the build setup message in generated Windows build scripts.

**Authors:**

* Isuru Fernando
* Jaime Rodríguez-Guerra
* Michał Górny
* H. Vetinari
* John Kirkham
* Chris Burr
* Nicholas Bollweg
* Dan Yeaw
* velonica0
* ssyunuss
* Salim B
* David L. Qiu
* Boulea7



v2026.12.19
====================

**Added:**

* Suggest ``${{ python_check_max }}.*`` as an alternative to ``*`` for v1 ``python_version`` tests (#2807)
* New lint ``RC-004``: a recipe variants file overrides ``c_compiler``, ``cxx_compiler`` or ``fortran_compiler`` without the matching ``*_compiler_version``, so it would get the version of the global default compiler (e.g. ``clang-cl`` with MSVC's ``2022``). (#2778)
* New hint ``RC-005``: a compiler override is the same as conda-forge's global pinning and can be removed. (#2778)
* New lint ``RC-006``: a Visual Studio compiler with the year in its name (e.g. ``vs2019``), which should be ``vs`` with the year as ``*_compiler_version``. (#2778)
* ``linter.skip`` in feedstock configuration now accepts ``LinterMessage`` class names to provide a more fine-grained control over skipped lints. An additional subset of lints can now be skipped. (#2793)

**Changed:**

* Widen `py-rattler` constraint to allow v0.30. (#2805)
* ``osx-arm64`` CI jobs will now use Github Actions runners by default. (#2808)
* All hosted GitHub Actions now use drive ``D:`` for builds. (#2787)
* On macOS and Windows, the ``micromamba`` and ``pixi`` bootstrap binaries are now downloaded from the conda-forge mirror at https://github.com/conda-forge/micromamba-pixi-releases. ``pixi`` is pinned to a fixed version and its checksum is verified, instead of running the upstream install script. (#2783)
* Set EOL format across script & YAMLs (#2236)

**Deprecated:**

* The legacy ``linter.skip`` values are now deprecated in favor of ``LinterMessage`` class names, and trigger a hint. (#2793)

**Fixed:**

* Allow the Windows Python launcher to run ``py build-locally.py`` in rerendered feedstocks. (#2323)
* Prefer the conda-forge main channel in generated README instructions when a feedstock also targets other channels or labels. (#2670 via #2774)
* Use the platform variables from conda-forge-ci-setup to decide whether to run tests in Windows builds. (#2679 via #2789)
* Pass ``channel_priority`` from ``conda-forge.yml`` to ``rattler-build`` for v1 recipe builds. rattler-build uses its own resolver and does not read conda's condarc, so the setting was previously silently ignored on v1 recipes. The value is forwarded verbatim (only for rattler-build; conda-build already reads it from conda-forge.yml).
* All previously supported legacy ``linter.skip`` values are now permitted in the schema. (#2793)
* macOS bootstrap downloads for micromamba, pixi, and Miniforge now use ``curl --retry-all-errors``, so transient receive and connection errors such as curl exit code 56 are retried.
* Fixed version migrations dropping a value from a recipe's variant list when every value of the migration is already present in it, e.g. ``[8.311, 8.312, 8.318]`` with a migration to ``8.318`` no longer loses ``8.311``.
* Apply ``channel_priority`` to ``rattler-build`` on Linux, macOS and Windows.
  Since ``rattler-build`` does not support ``flexible``, that setting disables
  channel priority for the entire solve.
* Preserve the newline before the build setup message in generated Windows build scripts.

**Authors:**

* Isuru Fernando
* Jaime Rodríguez-Guerra
* Michał Górny
* H. Vetinari
* John Kirkham
* Chris Burr
* Nicholas Bollweg
* Dan Yeaw
* velonica0
* ssyunuss
* Salim B
* David L. Qiu
* Boulea7



v2026.12.2
====================

**Added:**

* A new ``lint_recipe()`` interface that yields ``LintMessage`` instances with complete structured data rather than stringified messages. (#2747)
* ``linter.skip`` now accepts ``lint_check_usage_of_whls`` to skip this check. (#2748)
* A lint for a malformed v1 section. ``tests`` written as a mapping or holding a
  bare string, a mapping in ``requirements`` that is not an ``if``/``then``
  conditional, and an ``if`` with no ``then`` are now reported instead of being
  read past silently. (#2708)

**Changed:**

* Import the GitHub, Cirun and linter modules only in the commands that use them, so ``conda smithy rerender`` starts faster. (#2751)
* Build script no longer uses ``shyaml`` to get the Docker image, always using the shell tool path instead. (#2746)
* Reuse the cached GitHub user ID instead of making a redundant API call. (#2741)

**Deprecated:**

* The ``--without-travis``, ``--without-circle``, ``--without-appveyor``,
  ``--without-drone``, ``--without-cirrus-runners`` and ``--drone-endpoints`` flags of
  ``register-ci``, ``register-feedstock-token`` and ``update-anaconda-token`` (where
  present) have no effect since the removal of these CI providers, and now emit a
  deprecation warning. They will be removed in 2027.2. (#2764)
* The ``travis``, ``circle``, ``appveyor``, ``drone``, ``woodpecker`` and
  ``idle_timeout_minutes`` settings in ``conda-forge.yml`` are now deprecated,
  as they have no effect since the removal of these CI providers. The linter
  will emit a hint for these if found. (#2765)
* Calling individual linting and hinting functions directly. (#2590)
* The ``lintify_meta_yaml()`` interface to linter. (#2747)

**Removed:**

* Removed the unused fast-finish code that fetched ``ff_ci_pr_build.py`` from
  ``conda-forge-ci-setup-feedstock``. It was only used by the removed CI providers. (#2763)
* Removed unnecessary ``shippable.yml`` from ``.gitattributes``. (#2762)

**Fixed:**

* Fixed Azure CI variable group handling so that it is specified by name in the YAML pipeline
  definition instead of by ID in the Azure API. (#2761)
* Compare the Miniforge download in ``run_win_build.bat`` against ``MINIFORGE_SHA256`` instead of the installer file name, which made the hash check always fail. (#2768)
* Retry the pixi installer download in ``run_osx_build.sh`` and ``run_win_build.bat``, and the micromamba and Miniforge downloads in ``run_win_build.bat``, so a transient network error (e.g. a DNS failure for ``pixi.sh``) no longer fails the build. (#2767)
* When rerendering from a linked git worktree, default ``github.repo_name`` to the
  main repository's directory name instead of the worktree's. (#1240)
* The linter no longer raises on those sections. It used to lose every other lint
  for the recipe, so the author saw only that the linting service had failed. (#2708)
* The v1 noarch selector lint no longer fires on a conditional whose selectors
  all come from ``conda_build_config.yaml``. Those keys are variants rather than
  platform selectors, and the v0 path has allowed them since #1843. (#2706)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* Michał Górny
* H. Vetinari
* Mark Harfouche
* Chris Burr
* Pavel Zwerschke
* Filippo Luca Ferretti
* pb01ka
* Atishay Jain
* alokshresthadev



v2026.11.6
====================

**Added:**

* ``workflow_settings.vm_image`` option to set the VM image used by Azure and GitHub Actions runners. (#2739)

**Changed:**

* Widen `py-rattler` constraint to allow v0.28. (#2738)
* The micromamba version used for osx & win builds has been updated to 2.10.0 (#2740).
* The miniforge version is now pinned, starting with 26.9.4-2 (#2705).
* The sha256 hash of micromamba & miniforge downloads is now getting validated (#2705).
* Builds with `provider: {win_arm64: default}` now use native miniforge (#2705).

**Deprecated:**

* ``azure.settings_*.pool`` options, in favor of ``workflow_settings.vm_image``. (#2739)

**Fixed:**

* Fix wrong platform name in pixi.toml (#2737).
* Fail the micromamba and Miniforge downloads in ``run_osx_build.sh`` on HTTP errors and retry transient ones, instead of saving the error page as the installer.
* Pin Python in the build environment of feedstocks using rattler-build, as for the other build tools. Without it, pixi could pick Python 3.10 and with it an old conda-forge-ci-setup, as the newest has no 3.10 build.

**Authors:**

* Jaime Rodríguez-Guerra
* H. Vetinari
* Michał Górny
* pre-commit-ci[bot]
* Mark Harfouche
* Pavel Zwerschke
* dependabot[bot]
* Dan Yeaw



v2026.10.24
====================

**Fixed:**

* Non-unique naming of stored artifacts on Windows. (#2734)
* Removing stale files from the removed CI providers. (#2735)
* Fixed docker images not being found by adding `--platform` argument to `docker pull`. (#2730 via #2732)

**Authors:**

* H. Vetinari
* Michał Górny



v2026.10.21
====================

**Changed:**

* The value of `MACOSX_DEPLOYMENT_TARGET` will be ignored, and isn't being populated anymore in variant configs. (#2721)
* Lints involving the deployment target have been renamed, e.g. `MacOSDeploymentTargetBelowStdlib` is now called `MacosSdkBelowStdlib`. This lint now also applies to `variant.yaml` recipe configuration. (#2728)
* Homogenized capitalization of names of lint classes. (#2728)

**Fixed:**

* Change owner to allow local rootless build with podman. (#2714)

**Authors:**

* H. Vetinari
* Lionel GUEZ



v2026.10.20
====================

**Fixed:**

* Fixed regression in respecting ``NO_TEST`` in osx builds. (#2725)
* Fixed conda-forge/admin-requests#2422 Bare-token Github URL failed to clone

**Authors:**

* Michał Górny
* Jirawat Iamsamang



v2026.10.19
====================

**Removed:**

* Removed deprecated functions `get_common_scripts`, `load_linter_toml_metadata_internal` and the misspelled `load_linter_toml_metdata`, as well as `hint_sources_should_not_mention_pypi_io_but_pypi_org` and the linter class `UsePyPIOrg`. (#2723)

**Authors:**

* H. Vetinari



v2026.10.18
====================

**Added:**

* Document all CEP-44 ``extras`` in a rendered v1 feedstock's ``README.md``. (#2687)
* ``migrator_ts`` in migration files may now be an ISO 8601 date and time with an explicit UTC offset (e.g. ``2026-10-02T03:40:20Z``), in addition to seconds since the Unix epoch.
  Do not rewrite the ``migrator_ts`` of an existing migration, even into the other format, unless the migration is meant to restart: ISO 8601 timestamps are limited to microseconds, so the value may not survive the conversion, and a changed ``migrator_ts`` is a different migration.

**Changed:**

* When ``workflow_settings.store_build_artifacts`` is used, the uploaded artifact names are their respective filenames. (#2720)
* The micromamba version used for osx & win builds has been updated to 2.9.0 (#2701).
* Builds with `provider: {win_arm64: default}` now use a fully native build setup (#2701).
* Widen `py-rattler` constraint to allow v0.27. (#2713)
* Reduced the divergence between Linux and macOS build scripts. (#2695)

**Removed:**

* Support for deprecated Appveyor, CircleCI, Cirrus Runners, Drone, Travis and Woodpecker CI services. (#2719)

**Fixed:**

* Avoid including ``channel_sources`` in ``.ci_support`` filenames for v1 recipes (#2681).
* Register QEMU binfmt handlers on linux-aarch64 GitHub Actions runners, using the emulators from the build image.

**Authors:**

* Michał Górny
* H. Vetinari
* Mark Harfouche
* Nicholas Bollweg
* Daniel Ching
* Memento "RC" Mori
* Benjamin Bertrand



v2026.9.23
====================

**Fixed:**

* ``workflow_settings.pagefile_size`` no longer fails the job on runners whose
  filesystem cannot hold a swap file, such as the containerized (overlayfs)
  RISE ``ubuntu-24.04-riscv`` runners: the step is skipped with a warning
  instead (#2698).

**Authors:**

* Matthew R. Becker
* Michał Górny
* velonica0



v2026.9.22
====================

**Changed:**

* Bump python version of root environment containing build tools (#2697).

**Authors:**

* H. Vetinari



v2026.9.21
====================

**Added:**

* Native ``linux_riscv64`` builds can now be rendered on GitHub Actions using
  the usual interface (``provider: {linux_riscv64: X}`` where ``X`` is
  ``github_actions``, ``default`` or ``native``) in ``conda-forge.yml``. Jobs run
  on RISC-V hardware (``ubuntu-24.04-riscv``) provided by the RISE RISC-V
  runners GitHub App. (#2686)

**Changed:**

* Requesting ``provider: {<platform>: native}`` for a platform without a native
  CI provider now raises an error instead of being silently ignored. (#2686)
* Builds of `win-arm64` will now use native toolchains. (#2680)

**Authors:**

* H. Vetinari
* pre-commit-ci[bot]
* dependabot[bot]
* velonica0



v2026.9.19
====================

**Added:**

* Added a ``trusted_publishers`` key to ``conda-forge.yml``, listing the CI jobs
  allowed to ask conda-forge to update a feedstock's version. A job presents the
  identity token its provider issued it rather than holding a secret. GitHub
  Actions and GitLab CI/CD are supported, including self-managed GitLab.

**Changed:**

* Lint for missing ``stdlib("c")`` when ``compiler("ocaml")`` is used (#2690)
* The SPDX license and exception identifiers used to validate the ``about/license``
  field are now read from the ``spdx-license-list-data`` conda package instead of
  a vendored, manually-synced copy, so the list stays current automatically.

**Removed:**

* Removed the vendored ``licenses.txt``/``license_exceptions.txt`` files and the
  ``conda_smithy.linter.update_licenses_list`` sync script.

**Fixed:**

* Synced the SPDX license list, which had picked up ``BSD-Source-alt-GPL``
  upstream and was failing ``test_license_files_up_to_date``.

**Authors:**

* Isuru Fernando
* Chris Burr
* Memento "RC" Mori



v2026.9.10
====================

**Fixed:**

* Fixed issue where testing recipe parsing w/ the bot infrastructure no longer worked. (#2676)

**Authors:**

* Matthew R. Becker
* H. Vetinari



v2026.9.1
====================

**Added:**

* Add `UnsupportedSchemaVersion`, `InvalidLicenseFamily`, `SectionHasInvalidType` as `LinterMessage`, which were previously strings. (#2651)

**Changed:**

* ``R1-004`` and ``R1-005`` accept more values for a "latest" ``python_version``. (#2645)
* Artifacts on GitHub Actions are no longer packed into a second zip archive. (#2365)
* Build and environment artifacts are now uploaded in ``.tar.zst`` format. (#2365)
* The naming for artifacts from successful and failed builds is more consistent. (#2365)
* Build artifacts and the work directory are now archived separately when ``store_build_artifacts`` is enabled. (#2365)
* Partially created build artifacts are uploaded, with an explicit ``-broken`` suffix, for example when some files can't be read. (#2365)
* The linter now distinguishes between single-output and multi-output v1 recipes when reporting unknown keys. (#2650)
* Synced the bundled SPDX license list with upstream, adding
  ``BSD-Source-Code-no-disclaimer`` and ``FDK-MPEG-H``.

**Fixed:**

* Linter rule R-052, ``RedundantPythonMin``, will not choke on Jinja redefinitions. (#2662)
* Pass ``--target-platform`` to ``rattler-build`` in ``Pixi.toml`` tasks. (#2663)
* Fix building locally on Windows fails to activate the base environment. (#2668 via #2667)
* The ``hint_abi3_missing_abi3audit`` hint no longer fires when the
  ``abi3audit`` test is nested inside an ``if``/``then`` block, such as a test
  guarded by ``if: is_abi3``. The hint is also skipped for ``noarch: generic``
  outputs, which ship no extension module for ``abi3audit`` to check.
* The exclude patterns for artifact uploads no longer accidentally exclude files from work trees. (#2365)
* Build artifacts and environments are now correctly split when using rattler-build. (#2365)
* Build artifact creation no longer fails if one of the archives would end up empty, for example when the workflow failed on artifact validation. (#2365)
* The ``pin_subpackage``/``pin_compatible`` lint now recovers the pinned package
  name correctly when that name is built from a variant variable. Such names
  cannot be resolved at lint time, and truncating the resulting template at its
  first space made valid v1 recipes lint, and reported other pins under a
  truncated name.
* The linter no longer crashes on unexpected sections. (#2650)
* The top-level ``tests`` keys are permitted in multi-output v1 recipes. (#2650)
* Fix the default ``build_workspace_dir`` and ``tools_install_dir`` values for cross Unix-Windows builds, by basing them on the build platform rather than the target platform. (#2658)

**Authors:**

* Jaime Rodríguez-Guerra
* Michał Górny
* H. Vetinari
* Nicholas Bollweg
* Peter Williams
* killua156
* Bas Zalmstra
* Dan Yeaw
* Sophia Castellarin



v2026.8.9
====================

**Fixed:**

* Fixed v1 recipe linting for conditional ``build.noarch`` values such as ``${{ "python" if use_noarch }}``. (#2425)
* Restore missing executable bit on some artifact creation scripts (#2647)

**Authors:**

* H. Vetinari
* Benjamin Bertrand



v2026.8.5
====================

**Added:**

* New hint: abi3 (Python version-independent) recipes that do not run ``abi3audit`` in their tests are now hinted to add it, so that accidental use of non-abi3 CPython API is caught at build time rather than at runtime on a later Python. Applies to both ``meta.yaml`` and ``recipe.yaml`` recipes. (#2640)
* New hint: abi3 (Python version-independent) v1 recipes that still carry the manual ``ignore_run_exports: {from_package: [cross-python_${{ target_platform }}]}`` workaround are now hinted to remove it, since recent rattler-build strips the ``cross-python`` ``python`` run-export automatically for abi3 recipes (prefix-dev/rattler-build#2252). (#2630)
* New hint ``R1-005``: Python version-independent v1 recipes (e.g. ``abi3``, via ``build.python.version_independent``) whose Python test only runs against a single Python version are now hinted to test against both ``${{ python_min }}.*`` and ``"*"`` (the latest supported Python), unless the ``run`` requirements cap the Python upper bound. (#2580)
* A check for a recipe's ``extra.feedstock-name`` not matching the feedstock repository name. (#2607)
* New hint ``R1-004``: ``noarch: python`` v1 recipes whose Python test only runs against a single Python version are now hinted to test against both ``${{ python_min }}.*`` and ``"*"`` (the latest supported Python), unless the ``run`` requirements cap the Python upper bound. (#2580)
* New hint ``R1-006``: v1 (rattler-build) recipes that define ``SP_DIR`` themselves (e.g. ``export SP_DIR=$(python -c "import site; ...")``) are hinted to remove it. This was a workaround for ``$SP_DIR`` previously being undefined in rattler-build, which now provides it. (#2619)
* Debug tasks for rattler-build in Pixi-enabled feedstocks. (#2598)
* New hint ``R-052``: recipes that redefine ``python_min`` (via ``context`` in v1 recipes or ``{% set %}`` in v0 recipes) to the same value as (or a lower value than) conda-forge's global pinning default are hinted to remove the redundant override. The global default is fetched from the pinning feedstock with the same cached, fail-quiet pattern used for ``hints.toml``. (#2581)
* Lints for incorrect values in ``workflow_settings``. (#2603)

**Changed:**

* Generated feedstock READMEs now group conda, mamba, and pixi install commands
  and package search instructions into foldable sections. (#2592)
* Github Actions is now the default platform for Windows builds. (#2601)
* Github Actions is now the default platform for native Linux ARM builds. (#2601)
* Widen ``py-rattler`` version constraints to ``>=0.22,<0.26.0a0``. (#2610, #2635)
* Update ``provider`` schema documentation to reflect latest defaults. (#2612)
* ``rattler-build`` and ``conda-build`` are now called explicit build platforms (via ``--build-platform`` and ``CONDA_SUBDIR``, respectively). (#2622)
* On Windows ARM machines, ``pixi`` will always provision ``win-64`` tooling while the ``win-arm64`` platform is being bootstrapped. (#2622)
* When ``yum_requirements`` is in use on AlmaLinux 10 and above, install the ``devel`` repository where some packages that used to be available by default are now located. (#2626)
* Sync'ed linter licenses/exceptions lists with latest SPDX sources and add a test to keep them up-to-date. (#2628)
* Use ``GITHUB_REF_NAME`` for simpler GHA upload branch checks. (#2632)
* Bump ``actions/checkout`` action to 7.0.1. (#2637)
* Update the PyPI URL lint to suggest switching to the canonical ``files.pythonhosted.org`` domain rather than ``pypi.org``. (#2604)
* Non-build ``pixi.toml`` tasks now rely on ``pixi exec`` instead of a workspace environment. (#2598)
* The tooling environment in Pixi-enabled feedstocks is ``build`` now. ``default`` is empty. (#2598, #2644)
* Updated the testing CI configuration and dependencies to match that of the feedstock. (#2588)
* Added a pin on ``rattler-build`` to the minor version to help avoid breakages. (#2588)

**Deprecated:**

* CI integrations for Appveyor, CircleCI, Cirrus Runners, Drone, Travis, and Woodpecker are now considered deprecated. All functions and functionality regarding these obsolete CI providers (see below) will be removed in 26.10. (#2627 via #2633)

    * ``conda_smithy.anaconda_token_rotation.rotate_token_in_azure()``
    * ``conda_smithy.anaconda_token_rotation.rotate_token_in_circle()``
    * ``conda_smithy.anaconda_token_rotation.rotate_token_in_circle()``
    * ``conda_smithy.anaconda_token_rotation.rotate_token_in_drone()``
    * ``conda_smithy.ci_register.add_project_to_appveyor()``
    * ``conda_smithy.ci_register.add_project_to_azure()``
    * ``conda_smithy.ci_register.add_project_to_drone()``
    * ``conda_smithy.ci_register.add_project_to_travis()``
    * ``conda_smithy.ci_register.add_token_to_circle()``
    * ``conda_smithy.ci_register.add_token_to_drone()``
    * ``conda_smithy.ci_register.add_token_to_travis()``
    * ``conda_smithy.ci_register.appveyor_configure()``
    * ``conda_smithy.ci_register.appveyor_encrypt_binstar_token()``
    * ``conda_smithy.ci_register.disable_cirrus_runners_app()``
    * ``conda_smithy.ci_register.drone_sync()``
    * ``conda_smithy.ci_register.enable_cirrus_runners_app()``
    * ``conda_smithy.ci_register.regenerate_drone_webhooks()``
    * ``conda_smithy.ci_register.travis_cleanup()``
    * ``conda_smithy.ci_register.travis_configure()``
    * ``conda_smithy.ci_register.travis_encrypt_binstar_token()``
    * ``conda_smithy.ci_register.travis_get_repo_info()``
    * ``conda_smithy.ci_register.travis_headers()``
    * ``conda_smithy.ci_register.travis_repo_writable()``
    * ``conda_smithy.ci_register.travis_token_update_conda_forge_config()``
    * ``conda_smithy.ci_register.travis_wait_until_synced()``
    * ``conda_smithy.configure_feedstock.render_appveyor()``
    * ``conda_smithy.configure_feedstock.render_circle()``
    * ``conda_smithy.configure_feedstock.render_drone()``
    * ``conda_smithy.configure_feedstock.render_travis()``
    * ``conda_smithy.configure_feedstock.render_woodpecker()``
    * ``conda_smithy.feedstock_tokens.add_feedstock_token_to_circle()``
    * ``conda_smithy.feedstock_tokens.add_feedstock_token_to_drone()``
    * ``conda_smithy.feedstock_tokens.add_feedstock_token_to_travis()``
    * Some entries in ``conda_smithy.schema.CIservices`` are now part of ``.DeprecatedCIservices``
* ``conda_smithy.linter.messages.recipe.UsePyPIOrg`` is now deprecated and will be removed in 2026.10. Use ``LegacyPyPIURL`` instead. (#2604)
* ``conda_smithy.linter.hints.hint_sources_should_not_mention_pypi_io_but_pypi_org()`` is now deprecated and will be removed in 2026.10. Use ``hint_legacy_pypi_url()`` instead. (#2604)
* ``conda_smithy.configure_feedstock.get_common_scripts()`` is now deprecated and will be removed in 2026.10. Raise an issue if you need this function. (#2623)
* ``conda_smithy.linter.utils.load_linter_toml_metdata()`` and ``load_linter_toml_metdata_internal()`` are now deprecated and will be removed in 2026.10. Use the correctly spelled ``load_linter_toml_metadata()`` instead. (#2581)

**Removed:**

* Raising exceptions while rerendering for incorrect values in ``workflow_settings``. (#2603)

**Fixed:**

* Fixed several small typing issues reported by Pyrefly. (#2593)
* Fixed ``run_conda_forge_specific`` failing when linter metadata omits the
  ``hints`` table. (#2611)
* Avoid mis-identifying ambient folders as recipe directories. (#2595)
* Added missing parenthesis in Azure's ``ARTIFACT_STAGING_DIR`` definition. (#2624)
* Fixed spurious executable bits on non-exectuable files (#2623).
* Use the feedstock name instead of ``meta.name`` to register feedstocks where the package name is dependent on a variant. (#2600)
* Corrected the deprecated ``free_disk_space`` hint to distinguish its values
  from the supported ``workflow_settings.free_disk_space`` values. (#2625)
* Fixed the v1 recipe ``stdlib`` lint not firing when ``${{ compiler(...) }}`` used double quotes instead of single quotes. (#2572)
* Fixed testing bugs where paths to files in the package were computed assuming a development
  installation layout. (#2588)

**Authors:**

* Jaime Rodríguez-Guerra
* H. Vetinari
* Michał Górny
* Uwe L. Korn
* pre-commit-ci[bot]
* John Kirkham
* Pavel Zwerschke
* Chris Burr
* dependabot[bot]
* killua156
* pb01ka
* Ben Williams
* Scott Wang



v2026.6.14
====================

**Added:**

* ``workflow_settings.pagefile_size`` to set page file (swap file) size consistently across CI providers, on Linux and Windows. (#2562)
* ``workflow_settings.free_disk_space`` to control freeing disk space consistently across CI providers. (#2568)
* ``workflow_settings.resize_partitions`` to control resizing partitions across CI providers. (#2584)
* Add support for Depot.dev Github Actions runners via ``--with-depot`` and ``--without-depot`` CLI flags. (#2573)
* The linter will now complain if both `meta.yaml` as well as `recipe.yaml` are found in the recipe folder (#2583)
* ``python build-locally.py --debug`` now works for ``rattler-build`` (v1
  ``recipe.yaml``) feedstocks. The Linux/Docker (``build_steps.sh``) and macOS
  (``run_osx_build.sh``) build scripts now invoke ``rattler-build debug setup``
  followed by ``rattler-build debug shell`` instead of printing
  "rattler-build currently doesn't support debug mode". This restores the
  interactive local-debugging workflow (the equivalent of ``conda debug``) that
  classic ``conda-build`` recipes already had. Requires ``rattler-build >=0.41``.
  (#2566)
* Set ``RATTLER_BUILD_ENABLE_GITHUB_INTEGRATION: true`` and ``RATTLER_BUILD_COLOR: always``
  environment variables in the generated GitHub Actions CI. For Linux builds, the
  ``$GITHUB_STEP_SUMMARY`` file is mounted into the build container so that
  rattler-build's GitHub integration can write its summary.

**Changed:**

* Freeing disk space now also works on Windows. (#2568)
* Environment variables in various templates have been put in alphabetical order (#2570, #2585)
* Split GitHub Actions setup into separate steps to ease reading output. (#2579)
* The recipe-maintainer existence lint no longer treats a transient GitHub
  failure (rate limit, server error, or network error) as "maintainer does not
  exist". Such checks are now retried and, if still inconclusive, the lint fails
  with a message (``CF-008``) asking for the linter to be re-run, instead of
  producing a false-positive "does not exist" lint. (#2575)

**Deprecated:**

* ``azure.settings_linux.swapfile_size`` and ``azure.settings_win.variables.SET_PAGEFILE`` are deprecated in favor of ``workflow_settings.pagefile_size``. (#2562)
* ``github_actions.resize_win_partitions`` was deprecated in favor of ``workflow_settings.resize_partitions``. (#2584)

**Fixed:**

* Swap file creation now works correctly on Namespace GHA runners. (#2577)
* Fixed false-positive ``Recipe maintainer "..." does not exist`` lints caused
  by unauthenticated GitHub rate limiting during linting. (#2575)

**Authors:**

* Jaime Rodríguez-Guerra
* H. Vetinari
* Michał Górny
* pre-commit-ci[bot]
* Mark Harfouche
* Chris Burr
* dependabot[bot]
* Pavel Zwerschke



v2026.5.29
====================

**Changed:**

* Github Actions runner images for macOS and Windows now match Azure Pipelines defaults (15 and 2022, respectively). (#2564)

**Fixed:**

* Make sure writable location checks are compatible with older macOS versions. (#2549)
* Fixed computation of path to linter messages json file so tests run OK in recipe. (#2560)
* Updated reference to bot documentation JSON blob. (#)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* Monson Shao



v3.62.0
====================

**Added:**

* Add ``workflow_settings.tools_install_dir`` and
  ``workflow_settings.build_workspace_dir`` settings to ``conda-forge.yml`` that
  provide per-platform and per-provider ability to override the paths used by
  workflows. (#2529) (#2538)
* Hint when dependency specifiers override pins (#2546, #2553)
* Badges for workflows using GitHub Actions are now included in ``README.md``. (#2547)
* Add ``docker.run_args`` to pass additional arguments to ``docker run`` on all CI providers. (#2551)
* Hint about deprecated variables in ``azure.settings_*.variables``. (#2556)
* Introduce deprecation machinery for the upcoming CalVer switch. (#2541)

**Changed:**

* Refactor linter messages as self-documenting dataclasses with automated JSON outputs. (#2478, #2548)
* Optimized the code to avoid unnecessary loading ``conda-forge.yml`` multiple times. (#2555)
* Update ``remote_ci_setup`` to use ``conda-build`` version ``26.3`` or newer. (#2558)
* IMPORTANT: This will be the last release of the ``3.x`` series.
  In the next release, we will switch from Semver to CalVer, following a ``YYYY.MM.DD`` scheme.
  The first CalVer will be identical to the last SemVer release, except for the introduction
  of a formal 60-day deprecation policy. (#2541)

**Fixed:**

* Deprecated schema fields that aren't top-level are now correctly reported as hints. (#2540)
* Azure badges for configs that are not run on Azure are no longer included in ``README.md``. (#2547)
* Fixed import of deprecated function ``ns_cfg`` from ``conda-build``. (#2559)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* Michał Górny
* pre-commit-ci[bot]
* John Kirkham



v3.61.2
====================

**Fixed:**

* Add ``.recipe_maintainers.json`` file to the ignore in the ``.gitignore``. (#2533)
* fix: check teams found by slug and default to a search if we do not find them (#2535)

**Authors:**

* Matthew R. Becker



v3.61.1
====================

**Fixed:**

* Always remove maintainers that do not match even if we can detect a user rename. (#2531)

**Authors:**

* Matthew R. Becker



v3.61.0
====================

**Added:**

* Add a new top-level ``workflow_settings`` configuration key for
  ``conda-forge.yml`` that provides more fine-grained configuration for
  workflows. Initially, it can be used to control ``store_build_artifacts``. (#2500)

**Changed:**

* Update Python project configuration to follow packaging and setuptools updates. (#2521)
* Bump minimum Python version to 3.11. (#2523)
* Update templates to use ``CONDA_BLD_PATH`` for build directory consistently. (#2528)
* Bumped the minimum ``rattler-build-conda-compat`` version to ``1.4.12`` for ``is_staging_output`` support. (#2524)

**Fixed:**

* Fixed the v1 recipe linter hinting about missing tests for staging outputs, which cannot declare tests. (#2524)

**Security:**

* Fixed a security issue where usernames relinquished by one person, and then picked up by another
  would cause the other person to get write access to feedstocks.

**Authors:**

* Matthew R. Becker
* Michał Górny
* Niklas Mertsch
* Christoph Deil
* Hofer-Julian



v3.60.0
====================

**Added:**

* CI registration now supports Blacksmith.sh and Namespace.so Github Actions runners. (#2514)

**Removed:**

* CI registration support for Cirrus Runners has been removed since the service will shut down in June. (#2514)

**Fixed:**

* Fixed duplicate log entries. (#2516)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra



v3.59.1
====================

**Fixed:**

* Fixed a bug where logging did not work with the ``conda smithy`` CLI entrypoint. (#2512)

**Authors:**

* Matthew R. Becker
* pre-commit-ci[bot]



v3.59.0
====================

**Added:**

* Register ``conda-smithy`` as a conda subcommand via conda's plugin system. (#2506)

**Fixed:**

* Fix inverted logic in Cirrus Runners registration. (#2508)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Jaime Rodríguez-Guerra
* H. Vetinari
* nichmor
* Wolf Vollprecht
* Uwe L. Korn
* pre-commit-ci[bot]
* Filipe Fernandes
* Min RK
* Michał Górny
* John Kirkham
* Amit Kumar
* Marcel Bargull
* Hadrien Mary
* Mark Harfouche
* Bastian Zimmermann
* Leo Fang
* Ryan Volz
* Johnny Willemsen
* Chris Burr
* Nicholas Bollweg
* Yannik Tausch
* Daniel Bast
* Daniel Ching
* dependabot[bot]
* Billy K. Poon
* vinicius douglas cerutti
* Tim Snyder
* Mike Henry
* Bela Stoyan
* Aman Srivastava
* Jan Lehnarsdt
* Peter Williams
* Pavel Zwerschke
* John Blischak
* Matthias Diener
* Antonio S. Cofiño
* Marius van Niekerk
* Philippe Blain
* Ben Mares
* Mervin Fansler
* David Hirschfeld
* Finn Womack
* M Bussonnier
* Duncan Macleod
* Jannis Leidel
* Matt Fisher
* Hugo Slepicka
* fhoehle
* Matthew W. Thompson
* Nehal J Wani
* conda-forge-admin
* Klaus Zimmermann
* Dominic Davis-Foster
* Anton Tetov
* Brandon Maier
* Ken Odegard
* Guillaume Fraux
* Lucas Colley
* Jakov Smolić
* Mike Taves
* Benjamin Tovar
* Sylvain Corlay
* Brandon Andersen
* Vincenzo Eduardo Padulano
* Bas Zalmstra
* Adam Ehlers Nyholm Thomsen
* Ralf Gommers
* Matt Chan
* Will Shanks
* Bas Nijholt
* Nils Homer
* Alfredo Luque
* Philipp A.
* Andreas Poehlmann
* James Myatt
* Dan Yeaw
* Mikhail Ryazanov
* Filippo Luca Ferretti



v3.58.1
====================

**Fixed:**

* Ensure ``github_actions_labels`` is always considered during rerenders without having to mention it in recipe files. (#2505)

**Authors:**

* Jaime Rodríguez-Guerra



v3.58.0
====================

**Added:**

* Add Podman support and SELinux volume handling to
  ``run_docker_build.sh`` template, enabling local builds on
  systems where Docker is unavailable. The container runtime can
  now be overridden using the ``DOCKER_EXECUTABLE`` environment
  variable for one-off builds without rerendering. (#2435)

**Fixed:**

* Fix ``KeyError`` seen on rerenders for feedstocks configured to use ``linux-ppc64le``. (#2501 via #2502)

**Authors:**

* Jaime Rodríguez-Guerra
* Aman Srivastava



v3.57.0
====================

**Added:**

* Support enabling or disable the Cirrus Runners app from the CLI. (#2493)

**Changed:**

* Re-enable Github Actions as default provider for Linux. (#2495, #2498)
* ``github_actions_labels`` field in ``conda_build_config.yaml`` can now mix Github-hosted and self-hosted runners. If absent, defaults to Github-hosted runners; this can be explicitly set with the ``default`` value too. (#2499)

**Deprecated:**

* ``github_actions.self_hosted`` configuration in ``conda-forge.yml`` doesn't have an effect anymore. Use ``github_actions_labels`` in ``conda_build_config.yaml`` to configure the ``runs-on`` field for each CI job. (#2499)

**Fixed:**

* Fix ``runs-on`` label for native Github-hosted ``win-arm64`` runners. (#2496)
* Fix default ``MINIFORGE_HOME`` value for native Github-hosted ``win-arm64`` runners. (#2497)

**Authors:**

* Jaime Rodríguez-Guerra



v3.56.3
====================

**Added:**

* Add dummy ``.github/workflows/conda-build.yml`` workflow to ensure that Github Actions is enabled for feedstocks. (#2494)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* Uwe L. Korn
* dependabot[bot]



v3.56.2
====================

**Changed:**

* Put default CI provider back to Azure. (#2488)

**Authors:**

* Matthew R. Becker



v3.56.1
====================

**Authors:**

* Isuru Fernando



v3.56.0
====================

**Added:**

* Add "feedstock-name must not end with -feedstock" linter (#2470)
* New linter that checks that no unquoted floating-point number is found in a recipe. (#2453)
* New conda-forge-specific linter rule will raise an error if custom Github Actions workflows are added to a feedstock. (#2469)

**Changed:**

* Changed default provider to ``github_actions`` for all feedstocks. (#2478)
* Improve path lengths calculation to avoid hitting max paths issues on windows (#2477).
* The long-deprecated `MACOSX_DEPLOYMENT_TARGET` will not be taken into account anymore when rerendering a recipe (#2473).
* The linter now raises an error if `MACOSX_DEPLOYMENT_TARGET` is found in recipe configuration files (#2473).
* The linter will now also raise issues found in `conda_build_config.yaml` for v1 recipes (#2473).
* The linter will now raise if two different recipe configuration files are found (#2473).
* Issues related to `c_stdlib_version` / `MACOSX_SDK_VERSION` and `MACOSX_DEPLOYMENT_TARGET` have been
  moved to the conda-forge-specific part of the linter (c.f. `conda smithy lint --conda-forge`) (#2473).
* Set rattler cache to `RATTLER_CACHE_DIR="${FEEDSTOCK_ROOT}/build_artifacts/pkg_cache"`
  so that it persists across builds. We already use this directory as the pkg_cache for
  conda-build.

**Fixed:**

* Derive the rerendered feedstock name from recipe metadata instead of the local checkout directory basename, so worktrees and custom checkout paths do not render names like `worktree1-feedstock`.
* Avoid creating variant paths that cannot be checkout out on a default windows machine (#2476).

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* H. Vetinari
* pre-commit-ci[bot]
* Michał Górny
* Daniel Ching
* Pavel Zwerschke
* Filippo Luca Ferretti



v3.55.1
====================

**Added:**

* More debugging hints for when to set CONDA_SMITHY_LOGLEVEL (#2468)

**Fixed:**

* Fixed broken rerender in the presence of `CONDA_*` environment variables (#2467)
* Don't rely on `%TEMP%` environment variable to be present on windows (#2468)

**Authors:**

* H. Vetinari



v3.55.0
====================

**Added:**

* Enable support for native Apple Silicon (``osx-arm64``) runners on Azure. (#2450)
* Provide a hint and additional logging in case of failures within conda-build, such that
  analysing intermediate variant configurations (e.g. after applying migrations) becomes
  more discoverable and accessible without hacking on smithy's source code. (#2464)

**Changed:**

* Support ``py-rattler 0.22`` new ``sources`` API. (#2463)
* Self-hosted runners in GHA are now using `actions/checkout@v6`. (#2462)

**Removed:**

* Removed "All rights reserved" notice in license files, as it is a historical leftover without relevance today. (#2466)

**Fixed:**

* Ensure that characters that aren't legal for filepaths are stripped from file names for variant configs. (#2465)
* Fixed a bug where feedstock team updates did not work if feedstock repo did not get added to the team on the first try. (#2460)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* H. Vetinari
* pre-commit-ci[bot]
* dependabot[bot]
* Pavel Zwerschke



v3.54.2
====================

**Added:**

* Allow `alma10` as an image tag for `os_version` (#2441)

**Changed:**

* Use ``ubuntu-latest`` in Azure Pipelines skip-control job. (#2449)
* Require ``conda-recipe-manager>=0.9``. This version rejects duplicate keys in ``recipe.yaml``. (#2452)
* Optimized ``get_most_recent_version`` for faster rerenders by using sharded repodata instead of Anaconda.org API. (#2451)

**Fixed:**

* Fix configuration generation by respecting additive ``skip`` statements properly. (#1617 via #2434)
* The linter no longer flags false positives for valid templating starting partway through the `version` field of v1 recipes
* Add ``hatchling`` bootstrap exception to python build backend hint (#2444)

**Authors:**

* Isuru Fernando
* Jaime Rodríguez-Guerra
* H. Vetinari
* pre-commit-ci[bot]
* Nicholas Bollweg
* Lucas Colley



v3.54.1
====================

**Fixed:**

* Binary files do not have encodings. (#2440)

**Authors:**

* Matthew R. Becker
* H. Vetinari



v3.54.0
====================

**Changed:**

* When running `operation: key_add` migrations, consider whether the variant being added exists already based on the full set of values in the `zip_keys:` involving `primary_key:`, not just based on the value of `primary_key:` itself. (#2438)
* macOS CI setup now sets ``OSX_SDK_DIR`` to a dedicated directory where SDKs can be downloaded without altering the system (see https://github.com/conda-forge/conda-forge-ci-setup-feedstock/issues/409).

**Fixed:**

* Version-independent python packages will not be flagged for unconstrained python requirements. (#2433)

**Authors:**

* H. Vetinari
* pre-commit-ci[bot]
* Michał Górny
* Nicholas Bollweg



v3.53.3
====================

**Changed:**

* Replace old ``{{ stdlib("c") }}`` meta issue links with doc links. ( #2429 )

**Authors:**

* John Kirkham



v3.53.2
====================

**Added:**

* Report new lint on empty ``conda_build_config.yaml`` file. (#2417, #2427)

**Fixed:**

* Fixed bug where linting failed on recipes with empty ``conda_build_config.yaml`` files. (#2417, #2427)
* Fixed a bug where v1 recipes contained non-existing outputs in README (#2418)

**Authors:**

* Matthew R. Becker
* H. Vetinari
* Jakov Smolić



v3.53.1
====================

**Added:**

* Allow CDTs to be linted using conda-forge-pinning-feedstock linter_hints (#2419).

**Fixed:**

* Fixed a bug where string quoting information was not preserved when load/linting v1 recipes. (#2422)

**Authors:**

* Isuru Fernando
* Matthew R. Becker



v3.53.0
====================

**Added:**

* ``github_actions.resize_win_partitions`` option to resize partitions
  on Windows GHA runners to use the whole available disk space. (#2394)

**Changed:**

* The minimum ``pixi`` version has been raised to ``0.59.0``. (#2395)
* In feedstocks with ``pixi`` integration, ``shellcheck`` will only be used if enabled in ``conda-forge.yml``. (#2395)
* Use ``macos-15-intel`` runners in Github Actions workflows. (#2405)
* Temporarily reverted ``actions/checkout`` to v4.x due to lack of NodeJS 24 on the conda-forge runners. (#2412)

**Fixed:**

* Fix ``pixi`` deprecation warning for `[project]` versus `[workspace]`. (#2395)
* `free_disk_space = [apt]` now properly works on native linux-aarch64 runner
  with GitHub Actions.
* Fix `pixi.toml` deprecation warning. (#2409)
* linter will ignore package versions that are jinja templated for v1 (#2402).

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Jaime Rodríguez-Guerra
* pre-commit-ci[bot]
* Michał Górny
* Nicholas Bollweg
* dependabot[bot]
* Pavel Zwerschke
* Guillaume Fraux



v3.52.3
====================

**Changed:**

* Feedstocks will use pixi installed from the docker image.

**Removed:**

* Remove cdt_name, cdt_arch, BUILD from being saved in every feedstock

**Fixed:**

* Fixed bug where variants loaded via ``parse_recipe_config_file`` had non-standard Python strings
  that did not serialize correctly when passed through ``yaml.dump``. (#)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Mikhail Ryazanov



v3.52.2
====================

**Fixed:**

* Avoid spuriously adding values for missing ``zip_keys`` for migrations using ``additional_zip_keys``.
* Excluded `go-licenses` from the `go-licenses` lint

**Authors:**

* H. Vetinari
* Nicholas Bollweg
* dependabot[bot]



v3.52.1
====================

**Changed:**

* Try harder to set up swap file, and fail early if this does not succeed. (#2384)
* Switched to `macOS-15` images for osx jobs by default, due to impending removal of `macOS-13`.

**Fixed:**

* Fixed issue where ``rattler-build-conda-compat`` makes global modifications to YAML
  parsing causing the linter for ``conda-forge.yml`` files to fail. (#2387)
* Fixed wrong lower bound on ``rattler-build-conda-compat``, increasing it to ``1.4.5``. (#358)
* Allow conda-smithy to run in an unactivated environment. (#2381)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* H. Vetinari
* pre-commit-ci[bot]



v3.52.0
====================

**Added:**

* Reformat commit messages in rerenders to show rattler-build and rattler-build-conda-compat versions. (#2359)
* In feedstocks with Pixi integrations, ``pixi run lint`` will include ``shellcheck`` lints if enabled in ``conda-forge.yml``. (#2360)
* Added hint to flag `bld.bat` files when using rattler-build (recipe v1). rattler-build uses `build.bat` instead of `bld.bat` for Windows builds (#2371).

**Changed:**

* Avoid using only timestamps to determine whether migrations should be applied. The logic for ``use_local`` and ``migration_number`` remains unchanged, but migrations now also require the name of the migrator file to match, avoiding spurious matches on timestamps between different migrations (#2374).

**Fixed:**

* Remove slashes from variant file names which caused problems due to being mis-handled as folders. Also remove commas, which can be similarly misinterpreted (#2366).

**Authors:**

* Jaime Rodríguez-Guerra
* H. Vetinari
* pre-commit-ci[bot]
* Chris Burr



v3.51.1
====================

**Changed:**

* ``pixi.toml`` files generated in feedstocks by setting ``conda_install_tool: pixi`` are now recognised by GitHub as generated.

**Fixed:**

* Fix artefact generation on windows failing spuriously due to enabling logging (#2351).
* Fix merging of variants for migrators using both `primary_key:` and `ordering:`.

**Authors:**

* H. Vetinari
* pre-commit-ci[bot]
* Lucas Colley



v3.51.0
====================

**Fixed:**

* Bug preventing rerender of v1 recipes with migrators that add zip keys
* Fixed artefact creation scripts for windows when using `provider: github_actions` (#2345).
* Avoid running artefact generation scripts (on GHA) for cancelled jobs.
* Ensure trailing newline in rendered template files.

**Authors:**

* H. Vetinari
* Min RK
* dependabot[bot]



v3.50.1
====================

**Fixed:**

* Rust license lint will no longer raise on ``cargo-bundle-licenses`` itself.
* Fix merging of variants in the presence of non-None ordering (#2335)
* Avoid problems with too-long paths on windows by lowering the threshold at which we replace variant filenames with hashes (#2233).

**Authors:**

* H. Vetinari
* Uwe L. Korn
* pre-commit-ci[bot]



v3.50.0
====================

**Changed:**

* When using GitHub Actions as a CI provider to build linux-aarch64; and using
  the GitHub hosted runners, CI will now use the native ARM64 runners
  (`ubuntu-24.04-arm`) instead of emulation.
* A v1 recipe ``tests`` item with a matrix-style ``python_version`` will not be
  flagged for CFEP-25 syntax as long it contains `at least` a
  ``${{ python_min }}.*`` item. Feedstocks may use this syntax to verify the
  package will at least solve, install, import, and ``pip_check`` on both the
  current CFEP-25 minimum and a later python.

**Fixed:**

* Run post-link scripts on Windows in order to fix a m2-git SSL issue.

**Authors:**

* Wolf Vollprecht
* pre-commit-ci[bot]
* Nicholas Bollweg
* Guillaume Fraux



v3.48.1
====================

**Fixed:**

* Dumping false into .ci_support is fixed now.

**Authors:**

* Isuru Fernando
* pre-commit-ci[bot]



v3.48.0
====================

**Added:**

* Add ``uv-build`` to the list of valid Python build backends. (#2303)
* Added a lint for ``is_abi3`` being handled as a boolean value and not a string. (#2312)
* Allow skipping the ``lint_stdlib`` check

**Changed:**

* Booleans are dumped as true/false instead of 'true'/'false' in .ci_support files
* Only show stdlib lint for go-cgo compilers, not go-nocgo

**Fixed:**

* Use ``powershell`` instead of ``certutil``to avoid virus scanners blocking downloads (#2299)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* H. Vetinari
* Uwe L. Korn
* James Myatt
* Dan Yeaw



v3.47.2
====================

**Added:**

* Added info-level logging statement printing which variables are used to distribute CI jobs. (#2300)
* Include Windows pagefile example (#2295)

**Fixed:**

* Fixed unstable rerenders in an edge case by using the intersection of top-leve loop vars over all outputs. (#2300)
* Removed extraneous print statement in rendering, turning it into a debug-level log statement. (#2300)
* Fixed linter false-positive for malformed specs on jinja2 ``pin_compatible`` and ``pin_subpackage`` statements. (#2301)
* Fixed hint for ``noarch: python`` min version pins for the ``tests`` section for v1 recipes. (#2302)
* Escape underscore in README output shields.io badges (#2298)

**Authors:**

* Matthew R. Becker
* pre-commit-ci[bot]
* John Kirkham
* dependabot[bot]
* Andreas Poehlmann



v3.47.1
====================

**Added:**

* Added linguist hooks for template files. (#2278)
* Pixi tasks have descriptions now. (#2280)
* ``pixi run lint`` will now run conda-forge specific logic too. (#2280)
* ``build-locally.py`` can now run Windows builds. (#2280)
* ``build-locally.py`` interactive choices can be filtered with a glob via ``--filter``. (#2280)
* Added ``ubi8`` to list of ``os_version``s linted on. (#2283)

**Changed:**

* Use a platform-specific name for Pixi-provisioned environments when run in a Docker container
  to avoid cross-operating-system ``default`` environment clobbering. (#2279)
* In V1 recipes, the hint for ``python_min`` usage in the host and test.requires section now uses ``python {{ python_min }}.*`` for compatibility with the latest versions of rattler-build used in conda-forge feedstocks. (#2281)
* Reduce false positives for space-separated ``MatchSpec`` syntax hints. (#2272 via #2282)
* Apply owner-only (``chmod 600``) permissions to token files written in ``~/.conda-smithy/`` (e.g. Travis CI token, feedstock tokens).
* Refuse to read ``~/.conda-smithy/*.token`` files if they have incorrect permissions. Users must apply ``chmod 600``.
* Use ``PKCS1_OAEP`` to encrypt payloads for Travis.

**Fixed:**

* Allow current directory to have whitespace in its path. (#2276)
* Fixed error in the JSON schema, no longer combining "$ref" and "properties" to support validation in all cases. (#2285)
* Fixed issue with bot schema description not showing by moving it to the bot repo. (#2288)
* Updated schema with pydantic 2.11 (#2289)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* H. Vetinari
* Min RK
* Yannik Tausch
* Alfredo Luque
* Philipp A.



v3.47.0
====================

**Added:**

* Print line number of selector for noarch recipes that contain runtime dependencies. (#2269)
* Added a hint for feedstocks using obsolete ``os_version``. (#2270)

**Changed:**

* Moved the bot schema to the bot code base. (#2260)

**Fixed:**

* Added ``.*`` to space-separated spec hint to help avoid hash mismatch errors. (#2264)
* Lint error in v1 recipes when `run_exports` is a dict

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* pre-commit-ci[bot]
* Min RK
* Michał Górny
* dependabot[bot]
* Nils Homer



v3.46.1
====================

**Changed:**

* Ensure newline at the end of ``pixi.toml``. (#2256)
* Use double quotes in ``platforms`` list in ``pixi.toml`` (like in the rest of the file). (#2256)

**Fixed:**

* Fixed bug in hinting for space-separated specs in recipes with outputs. (#2258)

**Authors:**

* Matthew R. Becker
* Bas Nijholt



v3.46.0
====================

**Added:**

* Allow ``={{ python_min }}`` and ``=={{ python_min }}`` in linter for ``noarch: python`` recipes. (#2167)
* Linter: Report hint if some of the requirements in a ``meta.yaml`` recipe are not using space-separated ``MatchSpec`` syntax. (#2232)
* Added documentation for new bot option ``update_static_libs``. (#2253)

**Changed:**

* Changed the ``noarch: python`` lint text to match the new syntax. (#2241)
* Add pixi environments to .gitignore.
* ``conda-smithy lint`` now can be run with the feedstock directory instead of
  the recipe subdirectory. (#2250)

**Fixed:**

* Fixed a false positive when a v1 recipe name refers to a variable from ``conda_build_config.yaml`` (#2248).
* rattler-build expects ``--test skip`` to skip tests instead of ``--no-test``. (#2254)
* Ensure generated ``pixi.toml`` is deterministic. (#2255)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* H. Vetinari
* pre-commit-ci[bot]
* Michał Górny
* Chris Burr
* dependabot[bot]
* Pavel Zwerschke



v3.45.4
====================

**Changed:**

* Add output to gitignore for rattler-build's outputs.
* Always populate variant configs with `python_min`, if present

**Fixed:**

* Fixed error in testing where tests fail for ``conda-recipe-manager >=0.4.1``. (#2223)

**Authors:**

* Matthew R. Becker
* H. Vetinari
* Pavel Zwerschke



v3.45.3
====================

**Added:**

* Added support for multi-output recipes in ``hint_noarch_python_use_python_min`` check. (#2218)
* Added a linter check for use of v0 selectors in v1 recipes. (#2214)

**Changed:**

* Due to persistent problems with Travis CI, it is not the default provider for non-x64 architectures on linux anymore.
  Builds will be emulated on azure by default, though it is recommended to switch recipes to cross-compilation
  where possible, by adding the following to `conda-forge.yml` (and rerendering):
  ```
  build_platform:
    linux_aarch64: linux_64
    linux_ppc64le: linux_64
  ```

**Fixed:**

* Fix `tests/test_feedstock_io.py::TestFeedstockIO::test_repo` path comparison to use `os.path.realpath`. (#2220)
* Fixed "missing package version" false positives for version "0". (#2217)
* Fixed flattening ``if / then / else`` clauses in v1 recipes with string values of ``then`` and ``else`` keys. (#2218)

**Authors:**

* H. Vetinari
* Michał Górny
* Ken Odegard



v3.45.2
====================

**Added:**

* Added ``sphinx-theme-builder`` as a valid ``pip`` build backend. (#2204)
* Added validation for ``schema_version`` key. (#2207)
* Add ``hint_python_min`` and ``hint_pip_no_build_backend`` values to ``linter.skip`` key, allowing to skip respective checks. (#2206)

**Fixed:**

* Fixed removing directories recursively from git index. (#2199)
* Fix handling ``if``/``else`` blocks in ``run`` and ``run_constraints`` requirements, for v1 recipes (#2197)
* Fix flattening nested ``if``/``else`` blocks in v1 recipes (#2197)
* Fix a test that uses `match` in skip to work with strict parsing (#2213)
* ``schema_version`` key no longer causes linting failures. (#2207)
* Fix a ``TypeError`` when either the ``linter`` key or the ``skip`` subkey is empty. (#2206)
* Fix more linter errors for v1 recipes with conditional dependencies (#2212)
* Fix linter error in check_pins for v1 recipes with conditional run_exports (#2211)
* Consider `tests[].python.python_version`` when linting for cfep25 on v1.

**Authors:**

* Matthew R. Becker
* Wolf Vollprecht
* Min RK
* pre-commit-ci[bot]
* Hadrien Mary
* Michał Górny
* dependabot[bot]
* Will Shanks



v3.45.1
====================

**Changed:**

* Try to be more specific in hints when different parsers fail (#2190)
* Add `flit` (previously only `flit-core`) to the list of valid build backends (#2187)

**Fixed:**

* Fix passing paths to ``pygit2`` on Windows. (#2192)

**Authors:**

* Min RK
* Michał Górny
* Ben Mares



v3.45.0
====================

**Authors:**




v3.45.0
====================

**Changed:**

* Replaced the ``GitPython`` dependency with ``pygit2`` (#2120).
* Added ``poetry`` as a valid ``pip`` build backend. (#2175)
* Set minimal Python version to 3.9. (#2180)
* The SPDX identifier list has been updated

**Fixed:**

* Fixed compatibility with git index versions 3 and 4 (#2120).
* Fixed a bug where ``$`` was not properly escaped in a regex and this caused false-positive hints for
  v1 recipes and ``noarch: python`` packages. (#2184)

**Authors:**

* Matthew R. Becker
* Uwe L. Korn
* pre-commit-ci[bot]
* Michał Górny
* dependabot[bot]
* Brandon Maier
* Matt Chan



v3.44.9
====================

**Fixed:**

* Fixed a bug in checking in recipe maintainers exist without a GitHub token
  where the anonymous API would run out of requests. (#2171)
* Ensure ``CONDA_BLD_PATH`` is properly exported in macOS. (#2145 via #2148)
* Close logging group for ``micromamba`` installs in Windows. (#2148)

**Authors:**

* Matthew R. Becker
* Hadrien Mary



v3.44.8
====================

**Changed:**

* Changed ``noarch-python`` hint to not require exactly one space between python and the Jinja2 expression. (#2151)
* Added linting for incorrect values under `os_version:` in `conda-forge.yml`

**Fixed:**

* Fixed a bug where the ``python_min`` hint failed on v1 recipes. (#2154)
* Fixed a bug that caused the linter to fail when a v1 recipe had the `ignore_run_exports` key. (#2157, #2153)
* Fixed a bug where legacy conda env vars caused test failues. (#2162)
* Fixed bugs in the linting of v1 recipes where requirements with conditional (if/else) statements were not properly flattened. (#2165)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* H. Vetinari
* Wolf Vollprecht
* pre-commit-ci[bot]
* Adam Ehlers Nyholm Thomsen
* Ralf Gommers



v3.44.7
====================

**Added:**

* Provide option `azure.settings_win.install_atl` (false by default), which can be used to install components that are necessary for some builds, but not present in the Azure images anymore
* Added new ``conda-forge``-only hint+lint for recipe be able to be parsed. (#2141, #2147)
* Set rattler cache to `RATTLER_CACHE_DIR=/tmp/rattler_cache` when building a linux package from a macOS machine with Docker. (#2124)

**Fixed:**

* Fixed a bug where the ``register-ci`` command fails for recipes with the ``python_min`` variable being used. (#2144)
* Make sure $MINIFORGE_HOME folder exists during build. (#2142) (#2146)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* H. Vetinari
* John Kirkham
* Hadrien Mary



v3.44.6
====================

**Added:**

* Add ``pymsbuild`` as another build backend

**Fixed:**

* Fixed a bug where creating feedstocks with `noarch: python` would not work correctly. (#2135. #2138)

**Authors:**

* Matthew R. Becker
* Uwe L. Korn



v3.44.4
====================

**Changed:**

* Make old GHA removal relative to forge_dir

**Fixed:**

* Fixed bug when linting for ``noarch: python`` syntax and using jinja2 set statements. (#2132)

**Authors:**

* Matthew R. Becker
* pre-commit-ci[bot]
* Nehal J Wani



v3.44.3
====================

**Changed:**

* Changed the language in the ``noarch: python`` hint to add instructions on override w/ Jinja2/contexts and use softer language. (#2126)
*  Add emojis to visually distinguish between hints and lints (#2128)

**Fixed:**

* Fixed a bug where v1 recipes were not properly linted for `noarch: python` hints. (#2126)
* Fixed linting of version 1 recipes where the version number was an integer (#2130)

**Authors:**

* Matthew R. Becker
* H. Vetinari
* Ben Mares
* Anton Tetov



v3.44.2
====================

**Fixed:**

* Fixed false positives in the ``noarch: python`` check. (#2123)

**Authors:**

* Matthew R. Becker



v3.44.1
====================

**Fixed:**

* Fixed ``noarch: python`` hint for v1 recipes. (#2119)
* Fixed ``noarch: python`` syntax to be more compatible. (#2122)

**Authors:**

* Matthew R. Becker



v3.44.0
====================

**Added:**

* Added ``pixi`` as valid ``conda_install_tool`` option.
  Includes several preconfigured tasks like ``build``,  ``debug``, ``rerender``, or ``lint``. (#2099)
* Added hints for new ``noarch: python`` syntax for CFEP-25. (#2115)

**Changed:**

* Moved automerge to a central repository. (#2112)
* Upgraded Github Actions ``actions/upload-artifact`` to v4.4.3. (#2113)

**Fixed:**

* Rerendering now removes old GHA service files. (#2112)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* pre-commit-ci[bot]
* dependabot[bot]



v3.43.2
====================

**Fixed:**

* Fixed a bug in linting rule for PyPI source urls. (#2111)

**Authors:**

* Matthew R. Becker
* Nicholas Bollweg



v3.43.1
====================

**Added:**

* Added more service feedstocks allowed to use GHA. (#2106)
* Hint: if source url contains ``pypi.io``, suggest ``pypi.org``. (#2104)

**Fixed:**

* Do not move ``micromamba`` cache to ``conda``'s location to avoid "permission denied" errors on Windows. (#2102 via #2107)
* Fixed a bug where azure would skip commits on main if previous commit had '[ci skip]' or similar. (#2110)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* pre-commit-ci[bot]
* M Bussonnier



v3.43.0
====================

**Added:**

* Added ``micromamba`` as the default install tool on Linux, macOS and Windows. (#2075, #2097)

**Changed:**

* Use the faster ``D:\`` drive for Miniforge installations on Windows and expose this path as the ``MINIFORGE_HOME`` variable. (#2076)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* pre-commit-ci[bot]



v3.42.2
====================

**Added:**

* Add whey to list of known python build backends for the linter
* Added check for team existence when linting. (#2092)

**Fixed:**

* Fix rerendering when migrators have multiple additional_zip_keys (#2083).
* Fixed whitespace in .azure-pipelines.yml (#2084).
* Pass explicit arguments/options when inspecting outputs. (#2087)
* Fix mojibake with rattler-build on Windows by calling the executable directly (#2091)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Wolf Vollprecht
* Dominic Davis-Foster



v3.42.0
====================

**Changed:**

* Bump Azure's ``vmImage`` to ``macOS-13``. (#2078)

**Removed:**

* Removed webservices GHA templates since they are not used anymore. (#2074)

**Fixed:**

* Azure Pipelines will now skip build jobs if the last commit message contains one of
  ``[skip ci]``, ``[ci skip]``, ``[skip azp]``, or ``[azp skip]``. (#2077)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* Min RK
* pre-commit-ci[bot]



v3.42.0
====================

**Authors:**




v3.41.1
====================

**Fixed:**

* Fixed a bug in processing CLI arguments for token expiration times. (#2073)

**Authors:**

* Matthew R. Becker



v3.41.0
====================

**Added:**

* Added expiration dates to tokens when rotating.

**Fixed:**

* fix cross-compilation with rattler-build by setting `--target-platform=${HOST_PLATFORM}`

**Authors:**

* Matthew R. Becker
* Wolf Vollprecht
* pre-commit-ci[bot]



v3.40.1
====================

**Fixed:**

* Fixed linter to use a GitHub Token if one is available. (#2064)

**Authors:**

* Matthew R. Becker



v3.40.0
====================

**Added:**

* Enabled branch protection for ``conda-forge`` feedstocks by default. (#2054)

**Removed:**

* Moved staged-recipes specific lints/hints that required a GitHub token to the `staged-recipes` repository. (#)

**Fixed:**

* Fixed the ``sh`` trampoline in the ``build-locally.py`` template (#2053)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* nichmor
* H. Vetinari
* Uwe L. Korn
* pre-commit-ci[bot]
* Peter Williams
* Bas Zalmstra



v3.39.1
====================

**Added:**

* Added bot feedstocks to the allowlist for service feedstocks on GHA. (#2041)

**Fixed:**

* Fixed a corner-case in stdlib-linting (#2042)
* Fixed error where some python build backends were flagged as not having a backend. (#2046)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* H. Vetinari
* Mark Harfouche
* dependabot[bot]



v3.39.0
====================

**Added:**

* Added hint for missing ``pip`` build backend in the ``host`` section of the recipe. (#2039)
* Added a lint for duplicate keys in the ``conda-forge.yml`` file. (#2040)

**Removed:**

* Removed lint for editing example recipes in staged-recipes since covered by CI already. (#2038)

**Authors:**

* Matthew R. Becker
* Uwe L. Korn
* pre-commit-ci[bot]
* dependabot[bot]



v3.38.0
====================

**Added:**

* make `stdlib` linting work for v2 recipe format (#1992)
* add lint for noarch and runtime deps (#2001)
* Added linting for go license bundling check in conda v2 recipes. (#2013)
* Added linting for rust license bundling for v2 recipe format (#2015)
* Added linting for Jinja expressions in the new v2 conda recipe format (#2017)
* Added proper linting for `pin_subpackage` and `pin_compatible` for conda v2 recipes. (#2018)
* Added more lints / hints for conda v2 recipes. (#2000, #2003, #2008, #2016, #2022)

**Changed:**

* Exclude ruff commits from git ( #2007 )
* The conda recipe version was renamed from ``{1, 2}`` to ``{0, 1}``. (#2031)

**Fixed:**

* Add upper bound for rattler-build-conda-compat. (#2009)
* Reenabled service feedstocks that were removed by accident in #1703. (#2025)

**Authors:**

* Matthew R. Becker
* nichmor
* Wolf Vollprecht
* John Kirkham
* pre-commit-ci[bot]



v3.37.2ls
====================

**Authors:**




v3.37.2
====================

**Added:**

* extended documentation for the ``bot.version_updates.sources`` field in ``conda-forge.yml``
* Added partial implementation of conda recipe format v2 linting. (#1984, #1985, #1987, #1988, #1988, #1991, #1999)

**Changed:**

* Introduced ``ruff`` as pre-commit linter. (#1919)
* Make sure to use ``Miniforge`` everywhere instead of ``Mambaforge`` (they are equivalent). (#1986)
* Use ``tlz`` namespace from ``toolz`` ( #2006 )
* Refactor ``lint_recipe.py`` and split some functions into separate modules (``linter/lints.py`` and ``linter/hints.py``). (#1981)

**Fixed:**

* Remove import of deprecated ``conda_build.conda_interface``
* When linting build_platform has a default value now (#1996).
* Generate correct URL for feedstock maintainer teams in feedstock READMEs. (#1990)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Jaime Rodríguez-Guerra
* nichmor
* Min RK
* John Kirkham
* pre-commit-ci[bot]
* Wolf Vollprecht
* Yannik Tausch
* Daniel Ching



v3.37.1
====================

**Changed:**

* ``c_stdlib``- and ``MACOSX_DEPLOYMENT_TARGET``-related hints are now lints. (#1978)

**Authors:**

* Matthew R. Becker



v3.37.0
====================

**Added:**

* Add support for rattler-build and the new recipe format. (#1876, #1977)
* Support ``githubreleases`` version updates provider in the schema. (#1976)
* Added new schema entries for the bot section of the ``conda-forge.yml``. (#1969)
* Linter now warns if go licenses are not bundled.
* Linter now warns if Rust licenses are not bundled.

**Changed:**

* Changed the build_steps.sh template so that it sets the number of maximum file
  descriptors to 1024. This is done to mitigate a bug in old rpm versions (such
  as the one shipped with the Centos7 container) that cause the yum install step
  to take tremendously longer than necessary. See https://bugzilla.redhat.com/show_bug.cgi?id=1537564

**Removed:**

* Removed setup.py file and remaining references in tests and CI

**Fixed:**

* Bug causing rerender to incorrectly set the runs-on github actions option in the workflow yaml when self_hosted is set to true
* Compatibility with conda-build 24.7, which removes HashableDict

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* nichmor
* Min RK
* Bastian Zimmermann
* pre-commit-ci[bot]
* Jan Lehnarsdt
* Finn Womack
* Matt Fisher
* Vincenzo Eduardo Padulano



v3.36.2
====================

**Added:**

* Report artifacts contents after building via ``cph list``. Requires ``conda-forge-ci-setup >=4.6.0``. (#1947)

**Fixed:**

* Avoid linter failing on recipes using requirements without build/host/run distinction. (#1946)

**Authors:**

* Jaime Rodríguez-Guerra
* H. Vetinari
* dependabot[bot]



v3.36.1
====================

**Added:**

* Enable Dependabot for Github Actions workflows and templates. (#1930)
* Lint / hint if a recipe uses Python wheels as its source. (#1935 via #1936)

**Changed:**

* Lint all outputs for required stdlib-fixes. (#1941)
* Make recommended changes to Travis CI template. (#1942)

**Fixed:**

* Avoid linter failing on more complicated selector patterns in `conda_build_config.yaml`. (#1939)

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* H. Vetinari
* Uwe L. Korn
* Mervin Fansler
* dependabot[bot]



v3.36.0
====================

**Added:**

* Added new lint for no ``.ci_support`` files which indicates no packages being built.

**Changed:**

* Provide linter hints if macOS quantities are misconfigured in `conda_build_config.yaml` (#1929)

**Fixed:**

* Ensure MACOSX_SDK_VERSION does not end up lower than `c_stdlib_version` in variant configs (#1927 via #1928)
* Only mark the toplevel LICENSE and README as generated files

**Authors:**

* Matthew R. Becker
* H. Vetinari
* Uwe L. Korn



v3.35.1
====================

**Removed:**

* ``automerge.yml`` workflow template no longer relies on ``actions/checkout``. (#1923)

**Fixed:**

* linter no longer mis-diagnoses constraint-less ``__osx`` as requiring change. (#1925)
* Fixed a bug where some keys in zips were not being rendered correctly into the ``.ci_support`` files
  under some hard-to-describe circumstances.
* Fixed source URL for rever releases.

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* H. Vetinari
* pre-commit-ci[bot]



v3.35.0
====================

**Changed:**

* Do not populate `c_stdlib{,_version}` in CI configs that don't need them (#1908)
* Added linter rules for providing hints about updating to new stdlib-functionality (#1909)
* Github Actions: Explicitly use ``macos-13`` for ``osx-64`` runners. (#1913)
* Github Actions: Bump to ``setup-miniconda@v3`` on Windows builds. (#1913)
* Azure Pipelines: bump default macOS runners ``vmImage`` value to ``macos-12``. (#1914)

**Authors:**

* Jaime Rodríguez-Guerra
* H. Vetinari



v3.34.1
====================

**Removed:**

* ``false`` is no longer a valid value for ``bot.inspection`` in the ``conda-forge.yml`` file. Use ``disabled`` instead.

**Fixed:**

* ``object`` is no longer an explicit base class of ``Subcommand`` (Python 3 class style)
* replace ``logger.warn`` (deprecated) with ``logger.warning``
* typo: `Usage` in ``update_conda_forge_config``
* Unexpected top-level ``conda-forge.yml`` keys should no longer fail with a traceback.

**Security:**

* Use sandboxed jinja2 environments. (#1902)

**Authors:**

* Matthew R. Becker
* pre-commit-ci[bot]
* Nicholas Bollweg
* Yannik Tausch



v3.34.0
====================

**Added:**

* ``disabled`` is now a supported option for ``bot.inspection`` in the ``conda-forge.yml`` file (previously: ``false``)
* Add ``github_actions.free_disk_space`` to schema ( #1882 )

**Changed:**

* Do not raise on ``conda-forge.yml`` validation errors during rerender. A warning will be printed instead. (#1879 via #1885)
* Adjust how the linter processes ``conda-forge.yml`` validation issues for prettier Markdown rendering. (#1860 via #1886)
* Ensure new ``{{ stdlib("c") }}`` correctly populates CI config. (#1840 via #1888)
* Ensure we populate MACOSX_DEPLOYMENT_TARGET for use in conda-forge-ci-setup also when using `c_stdlib_version` (#1884 via #1889)
* Update ``github_actions.free_disk_space`` to match Azure's ( #1882 )

**Authors:**

* Jaime Rodríguez-Guerra
* H. Vetinari
* John Kirkham
* Yannik Tausch



v3.33.0
====================

**Added:**

* Support Apple silicon runners on GHA hosted (#1872, #1874).

**Changed:**

* Stop using conda_build.conda_interface. (#1868)
* Allow any ``str`` in ``conda-forge.yml``'s ``skip_render`` key. (#1875 via #1878)

**Fixed:**

* Update ``BotConfig`` schema description with examples of all possible values. (#1861 via #1862)
* Added missing ``azure: build_id`` into the json schema. (#1871)
* Add more skip render choices (#1873).
* Allow ``str`` (in addition to list of ``str``) in ``conda-forge.yml``'s ``noarch_platforms`` and ``remote_ci_setup``. (#1869 via #1877)

**Authors:**

* Isuru Fernando
* Jaime Rodríguez-Guerra
* Marcel Bargull
* pre-commit-ci[bot]



v3.32.0
====================

**Added:**

* New JSON schema for ``conda-forge.yaml``. A Pydantic model is used to dynamically generate both a YAML document with the default values and the JSON schema itself. (#1756)
* Included ``jsonschema`` and ``pydantic`` as dependencies into the ``environment.yml``. (#1756)

**Changed:**

* Included extra ``jsonschema`` validation for conda-forge.yaml, under ``configure_feedstock``. (#1756)
* Moved legacy checks of old_file and providers into a new auxiliary ``_legacy_compatibility_checks`` function. (#1756)
* Use Azure owner in URL for missing token error message. (#1854)
* Invoke conda-{build,mambabuild} directly, not as conda subcommand. (#1859)

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Jaime Rodríguez-Guerra
* Marcel Bargull
* vinicius douglas cerutti
* pre-commit-ci[bot]
* John Blischak



v3.31.1
====================

**Changed:**

* Do not consider broken releases when checking if local version is up to date. (#1848 via #1849)
* Added rerendering support for additional mpi variants ``msmpi``, ``mpi_serial``, and ``impi``.

**Fixed:**

* Fixed regression where some variant keys were mismatched during rerendering.

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra



v3.31.0
====================

**Added:**

* Smithy now understand the new stdlib jinja function.
* Complete conda-build load data functions stubs PR #1829
* `noarch` packages can now include keys from their `conda_build_config.yaml` as selectors in their recipe.
This allows for building multiple variants of a `noarch` packages, e.g., to use different dependencies depending on the Python version as runtime.

**Changed:**

* Default build tool changed from conda-mambabuild to conda-build again. (#1844)
* Cleanup ``run_win_build.bat`` ( #1836 )

**Fixed:**

* Resolve warnings in Github Actions workflows by updating to ``actions/checkout@v4``. (#1839)
* Fix randomly mismatched zipped variant keys. (#1459 and #1782 via #1815)

**Authors:**

* Jaime Rodríguez-Guerra
* Marcel Bargull
* John Kirkham
* H. Vetinari
* Bela Stoyan
* pre-commit-ci[bot]
* Matthias Diener
* Antonio S. Cofiño



v3.30.4
====================

**Changed:**

* Fixed a typo in gitignore (#1822).

**Fixed:**

* Code refactoring for cirun. (#1812)

**Authors:**

* Isuru Fernando



v3.30.3
====================

**Changed:**

* Fixed gitignore so that maturin projects work.

**Fixed:**

* Fixed line endings of .ci_support/README on windows (#1824).
* Fix local builds of feedstocks submodules ( #1826 ).

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Marcel Bargull
* John Kirkham
* pre-commit-ci[bot]
* David Hirschfeld



v3.30.2
====================

**Added:**

*  <news item>

**Changed:**

* Updated `.gitignore` to exclude everything except recipe/ and conda-forge.yml (#1413)

**Fixed:**

* Fix linting with conda-build=3.28.2. (#1816)

**Authors:**

* Isuru Fernando
* Marcel Bargull
* pre-commit-ci[bot]
* David Hirschfeld



v3.30.1
====================

**Added:**

* Support setting teams, roles and users_from_json in cirun (#1809).
* Don't skip testing in win if there is an emulator.

**Authors:**

* Isuru Fernando



v3.30.0
====================

**Changed:**

* Set ``conda_build_tool: mambabuild`` as default again until
  https://github.com/conda/conda-libmamba-solver/issues/393 is fixed (#1807).
* Changes the xkcd comic in the README to 1319 ( #1802 ) ( #1803 )

**Authors:**

* Marcel Bargull
* John Kirkham



v3.29.0
====================

**Added:**

* Added an --without-all option to ci-register/register-feedstock-token to disable all CI
  and --with-<ci> would selectively enable the CI service (#1793, #1796).
* Added a lint to check that staged-recipes maintainers have
  commented on the PR that they are willing to maintain the recipe. (#1792)

**Changed:**

* Require pygithub>=2 as github actions secrets need that version. (#1797)
* When upload_on_branch is set, GHA is triggered only for that branch (#1687).

**Fixed:**

* The team name for cirun was fixed. Previously the team name passed had
  -feedstock in it and also did not support teams as maintainers.
  For teams like conda-forge/r, if they are added to a feedstock after
  Cirun is configured, the feedstock needs to be reconfigured (#1794).
* Fixed getting cirun installation id for non conda-forge orgs (#1795).
* Fix name of anaconda.org in README template, to prevent confusion with anaconda.cloud (#1798).
* Skip running some tests locally when GH_TOKEN is not set (#1797).

**Authors:**

* Isuru Fernando
* Jaime Rodríguez-Guerra
* Bastian Zimmermann
* pre-commit-ci[bot]
* Jannis Leidel



v3.28.0
====================

**Added:**

* For self-hosted github actions runs, a user can add custom labels
  by adding `github_actions_labels` yaml key in `recipe/conda_build_config.yaml`.
  The value `hosted` can be used for Microsoft hosted free runners
  and the value `self-hosted` can be used for the default self-hosted labels.

* `github_actions: timeout_minutes` option added to change the timeout in minutes.
  The default value is `360`.

* `github_actions: triggers` is a list of triggers which defaults to
  `push, pull_request` when not self-hosted and `push` when self-hosted.

* Added a `--cirun` argument to `conda-smithy ci-register` command to register
  `cirun` as a CI service. This makes `cirun` conda package a dependency of
  conda-smithy.

* Added support for `cirun` by generating a unique label when the self-hosted
  label starts with `cirun`.

* When a label is added that has the string with `gpu` or `GPU` for a self-hosted
  runner, the docker build will pass the GPUs to the docker instance.
* Add ``flow_run_id`` (CI provider specific), ``remote_url`` and ``sha`` as extra-meta data to packages.
  Enables tracing back packages to a specific commit in a feedstock and to a specific CI run.
  When packages are built using ``build-locally.py`` only ``sha`` will have a non-empty value.
  Requires ``conda-build >=3.21.8``. (#1577)

**Changed:**

* `github_actions: cancel_in_progress` option added to cancel in progress runs.
  The default value was changed to `true`.
* Use the channels defined in `conda_build_config.yaml` (instead of those in `conda-forge.yml`) to render `README.md`. (#897 via #1752, #1785)
*  Allow finer control over Azure disk cleaning ( #1783 )
* The default build tool changed from conda-mambabuild to conda-build with
  libmamba solver.

**Authors:**

* Isuru Fernando
* Jaime Rodríguez-Guerra
* Amit Kumar
* John Kirkham
* Daniel Bast
* Daniel Ching
* pre-commit-ci[bot]



v3.27.1
====================

**Fixed:**

* Crash when XDG_CACHE_DIR is defined

**Authors:**

* Min RK



v3.27.0
====================

**Added:**

* Cache the contents of ``conda-forge-pinning`` and only check every 15min for an updated version.
  The re-check interval can be configured via the ``CONDA_FORGE_PINNING_LIFETIME`` environment variable.

**Changed:**

* Do not strip version constraints for ``mamba update``. (#1773 via #1774)
* If one supplies ``--no-check-uptodate`` on the commandline, we will no longer check and print a warning if conda-smithy is outdated.

**Removed:**

* Removed the ``updatecb3`` command. It is advised to do this update manually if you still encounter a recipe using the old compiler ``toolchain``.

**Authors:**

* Jaime Rodríguez-Guerra
* Uwe L. Korn



v3.26.3
====================

**Changed:**

* The package hints of the linter are now taken from a location that doesn't require new smithy releases to change.
* Fix ``MatchSpec`` parsing when ``remote_ci_setup`` specs are quoted. (#1773 via #1775)

**Authors:**

* Jaime Rodríguez-Guerra
* H. Vetinari



v3.26.2
====================

**Fixed:**

* Fixed additional_zip_keys, so that subsequent migrations don't break.

**Authors:**

* Bela Stoyan



v3.26.1
====================

**Fixed:**

* Set ``FEEDSTOCK_NAME`` correctly on Windows in Azure Pipelines. (#1770)
* Always use ``conda`` to ``uninstall --force``. (#1771)

**Authors:**

* Jaime Rodríguez-Guerra



v3.26.0
====================

**Added:**

* ``conda_build_tool`` setting with four different options: ``conda-build``, ``mambabuild`` (default),
  ``conda-build+conda-libmamba-solver`` and ``conda-build+classic``. - #1732
* Add ``conda_install_tool`` and ``conda_solver`` configuration options to allow choosing between
  ``mamba`` and ``conda`` (with ``classic`` or ``libmamba`` solvers) as the dependency
  handling tools. (#1762, #1768)
* Add ``additional_zip_keys`` configuration option for migrations (#1764)

**Changed:**

* Unified Windows build scripts to avoid duplication of template logic in Github Actions and Azure Pipelines. (#1761)
* Use strict channel priority on Linux and macOS. (#1768)
* Use ``python-build`` to create ``sdist`` #1760

**Deprecated:**

* ``build_with_mambabuild`` boolean option is deprecated. Use ``conda_build_tool: mambabuild`` instead. - #1732

**Fixed:**

* Ensure undefined Jinja variables are rendered as the variable name, restoring Python 2-like behaviour. (#1726 via #1727)
* Use name-only specs in ``conda update`` and ``conda uninstall`` subcommands. (#1768)
* Catch negative exit codes on Windows. (#1763)
* Fixed bug in the display of grouping commands in the Travis CI logging utilities. (#1730)

**Authors:**

* Jaime Rodríguez-Guerra
* Uwe L. Korn
* John Kirkham
* Peter Williams
* Bela Stoyan
* Klaus Zimmermann



v3.25.1
====================

**Fixed:**

* Ensure ``swapfile_size`` is not added to the Azure job settings #1759

**Authors:**

* John Kirkham



v3.25.0
====================

**Added:**

* Added ability for select feedstocks (pinnings, smithy, repodata patches) to use GHA in conda-forge.
  Items can be added by setting the ``CONDA_SMITHY_SERVICE_FEEDSTOCKS`` environment variable to a
  comma-separated list of additional feedstocks.

**Changed:**

* Add option to cleanup GHA images - #1754
* Created option to create a swap file on the default linux image on Azure Pipelines

**Fixed:**

* Allow operators in noarch platform selectors

**Authors:**

* Matthew R. Becker
* Jaime Rodríguez-Guerra
* Mike Henry
* John Kirkham



v3.24.1
====================

**Added:**

* Add GHA option to limit number of parallel jobs - #1744

**Changed:**

* Free up more space on the default linux image on Azure Pipelines

**Fixed:**

* Avoid needing to activate environment to use conda-smithy

**Authors:**

* Matthew R. Becker
* Mark Harfouche
* Chris Burr
* Billy K. Poon
* John Kirkham



v3.24.0
====================

**Added:**

* Added linting for obsoleted outputs, e.g. those who have been renamed conda-forge-wide.
*  Support not running tests when cross compiling in win - #1742

**Fixed:**

* Fixed bug in codepath to allow debugging of cross compiled OSX configuratons using ``build-locally.py``.
* Fixed README headers for recipes with multiple outputs

**Authors:**

* Isuru Fernando
* Mark Harfouche
* H. Vetinari
* John Blischak



v3.23.1
====================

**Fixed:**

* Fix "prepare conda build artifacts" step failing on Azure + Windows with the error "The syntax of the command is incorrect" (#1723).

**Authors:**

* Ryan Volz



v3.23.0
====================

**Added:**

* Added capability to generate feedstock tokens per CI provider.
* Added token expiration timestamps.

**Changed:**

* Move pre-commit to its own CI test file.
* Added ``--no-build-isolation`` to pip commands for install.
* Remove ``py-lief<0.12`` from ``remote_ci_setup`` after LIEF 0.12.3 release
* Windows CI on azure uses python 3.10 in the base environment.
* Replaced deprecated use of ::set-output during conda artifact storage on GitHub Actions with the recommended redirect to $GITHUB_OUTPUT. See https://github.blog/changelog/2022-10-11-github-actions-deprecating-save-state-and-set-output-commands/.
* Default branch for github is now ``main`` instead of ``master``.
* Changed python packaging to use setuptools-scm instead of versioneer.
* Moved build system to only use ``pyproject.toml``.
* skip_render can match Path().parents of files being rendered
  i.e. '.github' in list prevents rendering .github in toplevel
  and any files below .github/
* Changed default image for windows to `windows-2022`.

**Fixed:**

* `README.md` of feedstocks with multiple outputs is now correctly rendered with all outputs's (about) information shown, unless they are a plain copy of the top-level about.
* skip_render can prevent github webservices from rendering
* Always check team membership even when making teams.

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Leo Fang
* Marcel Bargull
* Ryan Volz
* Mark Harfouche
* Tim Snyder
* H. Vetinari



v3.22.1
====================

**Changed:**

* Use a custom %TEMP% directory to avoid upload permission errors on Windows.

**Authors:**

* Marcel Bargull



v3.22.0
====================

**Changed:**

* Changed the pinning package extraction code to account for ``.conda`` files
  and to use ``conda-package-handling``.

**Authors:**

* Matthew R. Becker



v3.21.3
====================

**Added:**

* Added support for aarch64 native runners on circle CI

**Changed:**

* Upgrade to actions/checkout@v3
* Upgrade to actions/upload-artifact@v3
* Add ``py-lief<0.12`` to ``remote_ci_setup`` for now
  due to current ``osx-*`` segfault issues, ref:
  https://github.com/conda-forge/conda-forge.github.io/issues/1823
* recipes with ``noarch_platforms`` will no longer give a lint when selectors are used.

**Fixed:**

* Fix Azure urls in details

**Authors:**

* Isuru Fernando
* Johnny Willemsen
* Marcel Bargull
* Marius van Niekerk
* Brandon Andersen



v3.21.2
====================

**Changed:**

* ``conda-smithy`` will not check which ``conda`` version is installed anymore.
  ``conda`` follows CalVer now, which does not provide information about API guarantees,
  thus rendering this check moot.

**Fixed:**

* Fix ``pyproject.toml`` derived issues with CI tests

**Authors:**

* Jaime Rodríguez-Guerra



v3.21.1
====================

**Changed:**

* macOS jobs provided by Azure Pipelines will now use the ``macOS-11`` VM image (#1645).

**Fixed:**

* Fix spurious lint when using pin_subpackage or pin_compatible with a build string

**Authors:**

* Jaime Rodríguez-Guerra
* Min RK



v3.21.0
====================

**Added:**

* All conda packages will have the license file included alongside
  the rendered recipe.
* conda-smithy now reports lint if pin_compatible or pin_subpackage are used
  with the wrong package type.

**Changed:**

* build_locally now creates conda's shared package cache outside the container,
  so repeated builds of the same recipe do not need to redownload packages.
* ``mamba`` is now used in the CI tests for conda-smithy

**Fixed:**

* Fix the support of `idle_timeout_minutes` for Travis CI

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Leo Fang
* Tim Snyder
* Daniel Ching
* Nicholas Bollweg



v3.20.0
====================

**Changed:**

* circleci linux image to latest ubuntu for
  https://circleci.com/blog/ubuntu-14-16-image-deprecation/
* Switched to using Miniforge to setup CI environment in Azure

**Removed:**

* Removed vs2008 support in azure

**Fixed:**

* Fixed an error with downgrading conda

**Authors:**

* Isuru Fernando
* Tim Snyder
* Nicholas Bollweg



v3.19.0
====================

**Added:**

* noarch packages that cannot be built on ``linux_64`` can be configured to build
  on one or more ``noarch_platforms`` in ``conda-forge.yml``

**Changed:**

* Default provider for aarch64 and pcp64le is now Travis-CI

**Fixed:**

* Travis CI badge in readme uses correct url and linux image

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Nicholas Bollweg
* Sylvain Corlay



v3.18.0
====================

**Deprecated:**

* We have deprecated the usage of Travis CI for any platforms but linux_aarch64, linux_ppc64le, or
  linux_s390x. Conda-smithy will raise a RuntimeError if one attempts to render a recipe for a different platform.

**Fixed:**

* Fixed rotation token for gha
* Fixed a bug where mpich and openmpi pins were not appearing properly due non-recursive parsing in smithy.

**Authors:**

* Isuru Fernando
* Matthew R. Becker



v3.17.2
====================

**Fixed:**

* Fixed bug where remote ci setup removed boa too.

**Authors:**

* Isuru Fernando
* Matthew R. Becker



v3.17.1
====================

**Fixed:**

* Fixed issue with CLI argument for feedstock token commands.

**Authors:**

* Mervin Fansler



v3.17.0
====================

**Added:**

* When rotating tokens, update the token in GHA too
* The variable 'BUILD_WITH_CONDA_DEBUG' (and thus build-locally.py's '--debug' flag) is now honored on macOS.
* Users may now specify a list of packages as part of the ``remote_ci_setup``
  entry in ``conda-forge.yml`` to install more packages as part of the setup
  phase.

**Changed:**

* Drop ``defaults`` from ``channel_sources``
* The SPDX identifier list has been updated.
* Updated ``.ci_support/README`` for improved clarity.

**Fixed:**

Fixed a bug in run_docker_build.sh when finding the value of FEEDSTOCK_ROOT.
In some cases the cd command had output to stdout which was included in
FEEDSTOCK_ROOT. Now the value is computed as for THISDIR in the same script,
with the output of cd redirected to /dev/null.
*Clarify in build-locally.py that setting OSX_SDK_DIR implies agreement to the SDK license.
* Added .ci_support/README to generated file list

**Authors:**

* Isuru Fernando
* Uwe L. Korn
* Mark Harfouche
* John Kirkham
* Bastian Zimmermann
* Matthias Diener
* Philippe Blain
* Benjamin Tovar



v3.16.2
====================

**Changed:**

* Happy New Year! The license now includes 2022.
* Default provider for ppc64le was changed to azure with emulation using qemu.

**Authors:**

* Isuru Fernando
* Bastian Zimmermann



v3.16.1
====================

**Fixed:**

* Fixed error in linter for ``matplotlib-base`` for multioutput recipes where the requirements are a list.

**Authors:**

* Matthew R. Becker



v3.16.0
====================

**Added:**

* Added rerendering token input to webservices github action and automerge github action.

**Authors:**

* Matthew R. Becker



v3.15.1
====================

**Added:**

* Added a hint for recipes in conda-forge to depend on matplotlib-base as opposed to
  matplotlib.

**Changed:**

* use python 3.9 on github actions and use mambaforge
* When building with boa, use mamba to install conda-build, etc.  This assumes that
  we are using a Mambaforge based docker image / runtime environment.
* For azure pipelines, the default windows image is changed to windows-2019

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Marius van Niekerk



v3.15.0
====================

**Added:**

* Conda smithy will now detect if a recipe uses ``compiler('cuda')``
and set the ``CF_CUDA_ENABLED`` environment variable to ``True`` if
so. This can for example be useful to distinguish different options
for builds with or without GPUs in ``conda_build_config.yaml``.
* Introduce utility function to facilitate the use case of running conda smithy
  commands from any sub-directory in the git repo checkout of a feedstock.

**Fixed:**

* Fixed typo in GitHub Actions template, where ``DOCKERIMAGE`` was wrongly specified in the matrix configuration. The CI step and its corresponding script expect ``DOCKER_IMAGE``.

**Authors:**

* Isuru Fernando
* Jaime Rodríguez-Guerra
* H. Vetinari
* Nehal J Wani



v3.14.3
====================

**Changed:**

* linux-aarch64 builds default is changed from native (drone) to emulated (azure).

**Authors:**

* Isuru Fernando
* Mike Taves



v3.14.2
====================

**Authors:**

* Isuru Fernando



v3.14.2
====================

**Added:**

* Download SDK to local folder when build-locally.py instead of to the system dir
* Added support for woodpecker CI support

**Authors:**

* Isuru Fernando



v3.14.1
====================

**Fixed:**

* Call ``docker pull`` then ``docker run`` (sometimes ``--pull`` is unavailable)

**Authors:**

* Matthew R. Becker
* John Kirkham



v3.14.0
====================

**Added:**

* ``test`` option in ``conda-forge.yml`` can now be used to configure testing.
  By default testing is done for all platforms. ``native_and_emulated`` value
  will do testing only if native or if there is an emulator. ``native`` value
  will do testing only if native.

**Deprecated:**

* ``test_on_native_only`` is deprecated. This is mapped to
  ``test: native_and_emulated``.

**Fixed:**

* Always pull a new version of the image used in a build
* Add workaround for Travis CI network issues (courtesy of @pkgw)

**Authors:**

* Isuru Fernando
* Marcel Bargull
* Matthew W. Thompson



v3.13.0
====================

**Added:**

* Added the ability to store conda build artifacts using the Github Actions provider. To enable, set `github_actions: {store_build_artifacts: true}` in conda-forge.yml.
* It is possible to set the lifetime of the Github Actions artifacts by setting the the `github_actions: {artifact_retention_days: 14}` setting in conda-forge.yml to the desired value. The default is 14 days.
* Support for ppc64le on drone CI has been added
* Added support for registering at a custom drone server by adding --drone-endpoint cli argument
* Added explicit check to not upload packages on PR builds.
* Added key ``github:tooling_branch_name`` to ``conda-forge.yml`` to enable
  setting the default branch for tooling repos.
* The linter will now warn if allowed ``pyXY`` selectors are used (e.g. ``py27``, ``py34``, ``py35``, ``py36``). For other versions (e.g. Python 3.8 would be ``py38``), these selectors are *silently ignored*  by ``conda-build``, so the linter will throw an error to prevent situations that might be tricky to debug. We recommend using ``py`` and integer comparison instead. Note that ``py2k`` and ``py3k`` are still allowed.
* Added support for self-hosted github actions runners

  In conda-forge.yml, add ``github_actions: self_hosted: true`` to
  enable self-hosted github actions runner. Note that self-hosted
  runners are currently configured to run only on push events
  and pull requests will not be built.

* Allow multiple providers per platform

  In conda-forge.yml, add ``provider: <platform>: ['ci_1', 'ci_2']``
  to configure multiple providers per platform.

**Changed:**

* Uploads are now allowed when building with ``mambabuild``!
* Azure build artifacts are now zipped before being uploaded, with some cache directories and the conda build/host/test environments removed, to make user download smaller and faster.
* A separate Azure build artifact, including only the conda build/host/test environments, is additionally created for failed builds.
* Azure artifact names are now only shortened (uniquely) when necessary to keep the name below 80 characters.
* Updated CircleCI xcode version to 13.0.0 to prevent failures.
* The conda-smithy git repo now uses ``main`` as the default branch.
* conda mambabuild is now the default build mode.  To opt out of this change set ``build_with_mambabuild`` to false in your ``conda-forge.yml``.
* Bump Windows ``base`` environment Python version to 3.9
* Support using ``build-locally.py`` natively on ``osx-arm64``.

**Fixed:**

* Azure artifact names are now unique when a job needs to be restarted (#1430).
* Azure artifact uploads for failed builds that failed because of broken symbolic links have now been fixed.
* Test suite now runs correctly on pyyaml 6
* Remove the miniforge installation before building with ``./build-locally.py`` on MacOS so that
  ``./build-locally.py`` can be run more than once without an error regarding an exisiting miniforge installation.

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Jaime Rodríguez-Guerra
* Uwe L. Korn
* Ryan Volz
* John Kirkham
* Wolf Vollprecht
* Marius van Niekerk
* Matthias Diener



v3.12
====================

**Authors:**

* Marius van Niekerk



v3.12
====================

**Changed:**

* conda smithy init will now copy over the conda-forge.yml from the source recipe directory (if present)

**Authors:**

* Marius van Niekerk



v3.11.0
====================

**Added:**

* The maximum number of parallel jobs a feedstock can run at once will be limited
  to ``50``. This will ensure that all projects have a fair access to CI resources
  without job-hungry feedstocks hogging the build queue.

**Fixed:**

* Add --suppress-variables flag to conda-build command in Windows template

**Authors:**

* Jaime Rodríguez-Guerra
* Billy K. Poon



v3.10.3
====================

**Fixed:**

* Linting of recipes with multiple URLs was broken in last release and is fixed now

**Authors:**

* Isuru Fernando



v3.10.2
====================

**Added:**

* Add a "--feedstock_config" option to the regenerate/rerender, update-anaconda-token, azure-buildid subcommands for providing an alternative path to the feedstock configuration file (normally "conda-forge.yml"). This allows different names or to put the configuration outside the feedstock root.
* Linter will now check for duplicates of conda packages using pypi name
* Validate the value of ``noarch``. (Should be ``python`` or ``generic``.)

**Changed:**

* Use ``ubuntu-latest`` instead of ``ubuntu-16`` in the Azure pipeline template.

**Fixed:**

* `short_config_name` is used at azure pipelines artifact publishing step.
* Duplicate feedstocks with only '-' vs '_' difference is now correctly checked.
* correctly detect use of `test/script` in outputs

**Authors:**

* Isuru Fernando
* Uwe L. Korn
* Ryan Volz
* Duncan Macleod
* fhoehle
* Ben Mares



v3.10.1
====================

**Added:**

* Allow osx builds in build-locally.py

**Changed:**

* Focal is now used for Linux builds on Travis CI

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Chris Burr





v3.10.0
====================

**Added:**

* Added `clone_depth` parameter for use in conda-forge.yml that sets the feedstock git clone depth for all providers (except CircleCI). By default (`clone_depth: none`), current behavior is maintained by using the provider's default checkout/clone settings. A full clone with no depth limit can be specified by setting `clone_depth: 0`.
* Log groups support for GitHub Actions
* Added support for Github Actions as a CI provider. Provider name to use in conda-forge.yml
  is `github_actions`. Note that Github Actions cannot be enabled as a CI provider for conda-forge
  github organization to prevent a denial of service for other infrastructure.
* Add instructions to feedstock README template for configuring strict channel priority.

**Changed:**

* The `ci-skeleton` command now creates a default conda-forge.yml that sets `clone_depth: 0` for full depth clones on all providers. This default supports expected behavior when using `GIT_DESCRIBE_*` to set version and build numbers in the recipe by ensuring that tags are present. This effectively changes the default clone behavior for the Github Action and Travis providers, as all other providers do a full clone by default.

**Fixed:**

* Prevent duplicated log group tags when ``set -x`` is enabled.
* Fix run_osx_build not failing early on setup error.
* Fix too long filenames for build done canary files.

**Authors:**

* Isuru Fernando
* Jaime Rodríguez-Guerra
* Ryan Volz
* Marcel Bargull
* Philippe Blain
* Matthew R. Becker
* Marcel Bargull



v3.9.0
====================

**Added:**

* Enabled multiple entries for ``key_add`` operations.
* Define Bash functions ``startgroup()`` and ``endgroup()`` that provide a
  provider-agnostic way to group or fold log lines for quicker visual inspection.
  In principle, this only affects Linux and MacOS, since Windows pipelines
  use CI native steps. So far, only Azure and Travis support this. In the other
  providers a fallback ``echo "<group name>"`` statement is supplied.
* Support `os_version` in `conda-forge.yml`
* Add use_local option to use the migrator from the feedstock

**Changed:**

* To cross compile for  ``win-32`` from ``win-64``, using ``target_platform``
  is no longer supported. Use ``build_platform: win_32: win64`` in ``conda-forge.yml``.
* `run_osx_build.sh` had hardcoded handlers for Travis log folding. These have
  been replaced with the now equivalent Bash functions.
* A lower bound on python version for noarch python is now required

**Fixed:**

* Fix "File name too long" error for many zip keys
  Replace config filenames by their short versions if filesystem limits
  are approached.
* Fix running ``./build-locally.py --debug`` with cross-compilation
* Fixed dead conda-docs link to the ``build/number`` explanation in the README template.
* Fixed rendering error where the recipe's ``conda_build_config.yaml`` is
  applied again, removing some variants.
* Fixed list formatting in the README.
* migration_ts and migrator_ts were both used in conda-smithy and migration_ts was removed in favour of migrator_ts

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Jaime Rodríguez-Guerra
* Chris Burr
* Leo Fang
* Marcel Bargull
* Wolf Vollprecht
* Hugo Slepicka
* Bastian Zimmermann



v3.8.6
====================

**Changed:**

* Run docker builds using ``delegated`` volume mounts.

**Fixed:**

* All keys zipped with ``docker_image`` are now handled properly.
* Changed CI configuration to not run tests on ``push`` events to branches that
  are not ``master``.
* CI runs on PRs from forks now.
* ``#`` is not a valid comment symbol on Windows and using it as part of a pipeline Batch step will cause a (harmless) error in the logs. It has been replaced by ``::`` instead.

**Security:**

* Use latest ``conda-incubator/setup-miniconda`` version to circumvent the GH Actions deprecations on Nov 16th

**Authors:**

* Isuru Fernando
* Matthew R Becker
* Matthew R. Becker
* Uwe L. Korn
* John Kirkham
* Jaime Rodríguez-Guerra



v3.8.5
====================

**Changed:**

* Moved CI to GitHub actions and removed travis-ci
* Use the shorter build ID instead of job ID to name Azure artifacts when they are stored. This helps prevent the artifact name from being too long, which would result in being unable to download it.
* Replaced travis-ci status badge w/ GitHub actions one.

**Fixed:**

* Faulty ``migrator_ts`` type check prevented manual migrations from happening (those that are not yet merged to ``conda-forge-pinning``).
* Previous release accidentally included a commit that made noarch: python
  recipes without a lower bound error. This was changed to a hint

**Authors:**

* Isuru Fernando
* Matthew R. Becker
* Ryan Volz
* Marius van Niekerk
* Jaime Rodríguez-Guerra



v3.8.4
====================

**Fixed:**

* conda-build 3.20.5 compatibility for ``target_platform`` being always defined.

**Authors:**

* Isuru Fernando



v3.8.3
====================

**Added:**

* conda-build 3.20.5 compatiblity
* New ``choco`` top-level key in ``conda-forge.yml`` enables windows builds
  to use chocolatey to install needed system packages. Currently, only Azure
  pipelines is supported.

**Authors:**

* Isuru Fernando
* Anthony Scopatz



v3.8.2
====================

**Changed:**

* Reverted bugfix for each compiler getting a CI job.

**Authors:**

* Matthew R. Becker



v3.8.1
====================

**Changed:**

* Removed the default concurrency limits for azure

**Fixed:**

* Fixed rendering to make sure CI jobs are generated for each compiler version.

**Authors:**

* Matthew R Becker
* Filipe Fernandes
* Matthew R. Becker
* Marius van Niekerk



v3.8.0
====================

**Added:**

* Generate Documentation and Development links into the README.md based on doc_url and dev_url
* Add hyperlink to feedstock license file
* Generate license_url as hyperlink in the README.md when it has been defined in the meta.yaml
* Add ``--without-anaconda-token`` option to register-ci command, keep default behaviour of requiring the token
* ``remote_ci_setup`` field in conda-forge.yml, which defaults to ``conda-forge-ci-setup=3`` allowing the user to override

**Changed:**

* Variant algebra now supports two new operations for adding/remove a key

These new options allow for handling complex migrations cases needed for the python migrations.
* Add support to ``build-locall.py`` to call ``conda debug``.
* Added note about behaviour to README.md
* CI templates now expand ``remote_ci_setup`` string from config for the ci setup package

**Removed:**

* Remove unneeded set_defaults() for --without-$CI args, ``action="store_false"`` already defaults to True if not given

**Fixed:**

* Removed the warning for azure token when rerendering

**Authors:**

* Isuru Fernando
* Johnny Willemsen
* Uwe L. Korn
* Tom Pollard
* Marius van Niekerk



v3.7.10
====================

**Removed:**

* Remove unused ``forge_config["upload_script"]`` logic

**Fixed:**

* Error with linting check for deletion of ``recipes/example/meta.yaml`` in staged-recipes

**Authors:**

* Joshua L. Adelman
* Tom Pollard



v3.7.9
====================

**Added:**

* ``test_on_native_only`` is now supported on osx too.

**Deprecated:**

* Unparsed `"upload_packages": False` from default conda-forge.yml, as not parsed & no longer reflective of defaults

**Fixed:**

* re-enabled `upload_packages` per provider to conda-forge.yml, which when set to False overrides default upload logic

**Authors:**

* Isuru Fernando
* Tom Pollard
* Joshua L. Adelman



v3.7.8
====================

**Added:**

* ``MACOSX_SDK_VERSION`` is added as an always used key

**Authors:**

* Isuru Fernando



v3.7.7
====================

**Added:**

* Publish conda build artifacts on Azure as pipeline artifacts when azure.store_build_artifacts flag is True in conda-forge.yml. The default is False.
* Add an option ``test_on_native_only`` to not run tests when cross compiling

**Changed:**

* Handle NameError when anaconda_token isn't defined in ci_register.py, inline with rotate_anaconda_token()
* MacOS image in CI is bumped to macOS 10.15

**Fixed:**

* Re add travis_wait support via idle_timeout_minutes

**Authors:**

* Isuru Fernando
* Ryan Volz
* Tom Pollard



v3.7.6
====================

**Added:**

* Added partial support for cross compiling (Unixes can compile for other unixes only)

**Changed:**

* linux-64 configs were changed from prefix ``linux`` to ``linux-64``
* ``target_platform`` is now always defined for non-noarch  recipes
* Raise RuntimeError on empty travis repo_info requests, to guard against later KeyErrors
* Provide the name of the feedstock for which the update-anaconda-token command
  was performed.
* GitHub Teams are now added to feedstocks by their ``slug`` (i.e., the name
  used to ``@``-mention them on ``github.com``) as opposed to their names.

**Deprecated:**

* Setting ``provider: linux`` is deprecated in favor of ``provider: linux_64``

**Fixed:**

* Use `simplejson` to catch `JSONDecodeError` when available. Fix #1368.

**Security:**

* Members and teams are now properly removed from feedstocks and feedstock
  maintenance teams.

**Authors:**

* Isuru Fernando
* Matthew R Becker
* Matthew R. Becker
* Hadrien Mary
* Maksim Rakitin
* Tom Pollard



v3.7.4
====================

**Added:**

* Use the anaconda API to retrieve the latest version number of ``conda-smithy`` and ``conda-forge-pinning``.
* Pass ``CPU_COUNT`` from the host environment to the docker build.
  (Convenient when building locally.)
* Add a flag to `register-github` to create a private repository.
* Add a `private_upload` key in conda config file. If set to True Anaconda upload will use the `--private` flag.
* Removes ``/opt/ghc`` on Azure Linux images to free up space
* Additional secrets can be passed to the build by setting `secrets: ["BINSTAR_TOKEN", "ANOTHER_SECRET"]`
  in `conda-forge.yml`. These secrets are read from the CI configuration and
  then exposed as environment variables. To make them visible to build scripts,
  they need to be whitelisted in `build.script_env` of `meta.yaml`.
  This can, e.g., be used to collect coverage statistics during a build or test
  and upload them to sites such as coveralls.

**Changed:**

* Return type of ``feedstocks.clone_all()`` from ``None`` to list of repositories
* Link to list of SPDX licenses in lint message.

**Fixed:**

* Use ``AzureConfig`` in ``render_README`` instead of calling a raw requests. It allows rendering on a private Azure CI organization.
* CI skeleton properly sets the build number
* use SPDX identifier for feedstock license
* Allow an empty conda-forge.yml.
* The repo name for output validation is now extracted in the CI services to avoid
  issues with bad rerenders for clones to non-standard locations.

**Security:**

* Added --suppress-variables so that CI secrets cannot be leaked by conda-build into CI logs.

**Authors:**

* Matthew R Becker
* Christopher J. Wright
* Matthew R. Becker
* Hadrien Mary
* Julian Rüth
* Uwe L. Korn
* John Kirkham
* Duncan Macleod
* Axel Huebl
* Thomas Hopkins
* Stuart Berg



v3.7.3
====================

**Fixed:**

* Get feedstock name from meta when registering with CI services.
* CODEOWNERS file no longer treats GitHub team names as case-sensitive.

**Authors:**

* Matthew R Becker
* Uwe L. Korn



v3.7.2
====================

**Changed:**

* Changed the automerge configuration to use conda-forge/automerge-action.

**Authors:**

* Matthew R Becker



v3.7.1
====================

**Added:**

* Added ci skip statements during token registration to reduce loads.
* Added tar as a dependency
* Option to specify the generated feedstock name via ``extra.feedstock-name``.
* Support self-hosted Azure agents

**Changed:**

* Changed the docker mount to the recipe directory to have read-write permissions instead
  of read-only.
* conda-forge-pinning package is now downloaded on the fly

**Fixed:**

* Fix folding scripts file in GH PRs
* Error when linting recipes with ``license_file: `` (i.e. no file specified)
* PSF-2.0 is not a deprecated license
* Fixed whitespace additions

**Authors:**

* Isuru Fernando
* Matthew R Becker
* Matthew R. Becker
* Chris Burr
* Leo Fang
* Uwe L. Korn



v3.7.0
====================

**Added:**

Added a linter check for already existing feedstocks that are not exact match, but may have underscore instead of dash, and vice versa.
* Added code to rotate anaconda tokens.
* Added new `pip-install`-based hooks for using a local copy of the
  `conda-forge-ci-setup` package.

**Changed:**

* Refactored OSX CI scripts to be based off of a single global script on all CI platforms.
* Renamed the feedstock token output files to not munge "-feedstock" from
  the names.

* Bumped the default version of the `conda-forge-ci-setup` package to 3 to
  support the new output validation service.

**Fixed:**

* Fixed bug in feedstock token registration that deleted other secrets from azure.
* Fixed bugs in tests for feedstock tokens.

**Security:**

* Added code to call the feedstock output validation service. You must have
  `conda_forge_output_validation` set to true in the `conda-forge.yml` to use
  this feature.

**Authors:**

* Matthew R Becker
* Matthew R. Becker
* Natasha Pavlovikj



v3.6.17
====================

**Added:**

* Added a linter check for jinja2 variables to be of the form ``{{<one space><variable name><one space>}}``.

**Changed:**

* Change azure.force default to False in conda-forge.yml (#1252)
* Use a faster script for removing homebrew on osx.

**Removed:**

* Removed No azure token warning when rerendering
* Deleting strawberry perl was removed as conda-forge-ci-setup now filters the PATH
* Removed fast finish script for travis as we now set the setting on travis

**Fixed:**

* Re-rendering now cleans old contents in ``.azure-pipelines``
* Fixed the drone CI badge
* Made yaml loading in conda_smithy thread safe

**Authors:**

* Isuru Fernando
* Matthew R Becker
* Matthew R. Becker
* John Kirkham
* Tim Snyder
* Peter Williams



**Changed:**

* Allow people to pass extra arguments to ``docker run`` by setting
  ``$CONDA_FORGE_DOCKER_RUN_ARGS``.

**Authors:**

* Peter K. G. Williams



v3.6.16
====================

**Changed:**

* Windows conda environment is activated before conda calls
* Moved the appveyor image to Visual Studio 2017.

**Fixed:**

* Linter now properly allows ``LicenseRef`` and ``-License`` in the license section.

**Authors:**

* Isuru Fernando
* Matthew R Becker
* Matthew R. Becker



v3.6.15
====================

**Added:**

* Linter allows LicenseRef custom licenses.

**Removed:**

* Other is not a recognized license anymore.

* Deprecated SPDX license are not recognized anymore.

**Authors:**

* Isuru Fernando
* Matthew R Becker
* Filipe Fernandes
* Matthew R. Becker
* Tim Snyder
* Dave Hirschfeld
* Nils Wentzell



v3.6.14
====================

**Fixed:**

* Package MANIFEST did not include the ``license_exceptions.txt`` file properly.

**Authors:**

* Matthew R. Becker



v3.6.13
====================

**Added:**

* Added code to validate feedstock tokens
* Added code to register FEEDSTOCK_TOKENS per CFEP-13
* Linter will now recommend SPDX expression for license entry

**Fixed:**

* Rerender use forge_config["recipe_dir"] instead of hardcoding "recipe" (#1254 & #1257)
* Fixed bug where BINSTAR_TOKEN's were not properly patched if they already
  existed for TravisCI.

**Authors:**

* Isuru Fernando
* Matthew R Becker
* Tim Snyder



v3.6.12
====================

**Fixed:**

* Fix bug with conda 4.6.14 on Windows

**Authors:**

* Filipe Fernandes
* Dave Hirschfeld



v3.6.11
====================

**Added:**

* Added feature to upload the BINSTAR_TOKEN for travis-ci.com directly
  through the API

**Changed:**

* Updated the version of macOS image to 10.14 for Azure Pipelines.
* If conda-forge-pinning package has migrations installed, use those
  migration yaml files instead of the ones from the feedstock if the
  timestamp field match and remove if the migration yaml has a
  timestamp and there's no corresponding one in conda-forge-pinning
  which indicates that the migration is over.

**Deprecated:**

* Deprecated storing BINSTAR_TOKENs in the conda-forge.yml for travis

**Authors:**

* Isuru Fernando
* Matthew R Becker
* Maksim Rakitin



v3.6.10
====================

**Fixed:**

* Fixed variant comparisons when the variant has a space

**Authors:**

* Isuru Fernando



v3.6.9
====================

**Added:**

* Add automerge github actions when rerendering
* Added the configuration file for the webservices github action

**Fixed:**

* Fix crash of linter when requirements contains packages that start with python in name

**Authors:**

* Isuru Fernando
* Matthew R Becker
* Matthew R. Becker
* Tim Werner



v3.6.8
====================

**Changed:**

* Changed the config name to remove * and space characters

**Authors:**

* Isuru Fernando
* Min RK



v3.6.7
====================

**Added:**

Non-noarch recipes shouldn't use version constraints on python and r-base.
The linter only checked for python, this PR addes the check for r-base.
* Added an option to skip adding webhooks

**Fixed:**

* Azure builds for OSX and Windows only attempt to upload if builds succeeded
  and the BINSTAR_TOKEN is available.

**Authors:**

* Isuru Fernando
* Mark Harfouche
* Natasha Pavlovikj



v3.6.6
====================

**Added:**

* ``conda smithy rerender`` now adds an automerge action if ``conda-forge.yml`` has ``bot: {automerge: True}`` set.
  This action merges PRs that are opened by the ``regro-cf-autotick-bot``, are passing, and have the ``[bot-automerge]``
  slug in the title.

**Fixed:**

* Fixed problems rendering the ``README.md`` for some ``Jinja2`` variables (#1215)

**Authors:**

* Christopher J. Wright
* Matthew R Becker
* Matthew R. Becker



v3.6.5
====================

**Added:**

* Added ``.gitignore`` entries when running ``ci-skeleton``.

**Fixed:**

* Fixed Jinja syntax error in ``ci-skeleton``.

**Authors:**

* Anthony Scopatz



v3.6.4
====================

**Added:**

* New ``conda smithy ci-skeleton`` subcommand that generates ``conda-forge.yml``
  and ``recipe/meta.yaml`` files for using conda-forge / conda-smithy as
  the CI configuration outside of configuration. Calling ``rerender`` after
  ``ci-skeleton`` will generate the configuration files. This is a great way to
  either bootstrap CI for a repo or continue to keep CI up-to-date.
  The ``recipe/meta.yaml`` that is generated is just a stub, and will need to
  be filled out for CI to properly build and test.

**Fixed:**

* Fix an issue with empty host
* Fix python lint for recipes with outputs



v3.6.3
====================

**Added:**

* Added a lint for common mistakes in python requirements
* Use shellcheck to lint ``*.sh`` files and provide findings as hints. Can be
  enabled via conda-forge.yaml (shellcheck: enabled: True), default (no entry)
  is False.
* Support aarch64 on travis-ci.com
* Support ppc64le on travis-ci.com
* Check that the current working directory is a feedstock before re-rendering.

**Changed:**

* Update travis feedstock registration to no longer generate anything for
travis-ci.org.



v3.6.2
====================

**Changed:**

* Changed the pipeline names in drone to less than 50 characters
* .scripts folder is also hidden in PR diffs

**Fixed:**

* Fixed a bug in configuring appveyor.yml



v3.6.1
====================

**Fixed:**

* Drone changed their service to no longer send the same environment variables. Changed to use ``$DRONE_WORKSPACE``.



v3.6.0
====================

**Added:**

* Ignore Drone CI files in GitHub diffs
* Run ``black --check`` on CI to verify code is formatted correctly

**Changed:**

* Platform independent files like `run_docker_build.sh` are moved to `.scripts` folder
* Standardize and test support for multiple docker images.
* refactored ``conda_smithy.lint_recipe.NEEDED_FAMILIES`` to top level so external projects can access
* Rerun ``black`` on the codebase.

**Fixed:**

* fix crash when host section was present but empty
* fix build-locally.py in skip_render by not attempting to chmod +x it
* ship conf file for black so everyone uses the same settings



v3.5.0
====================

**Added:**

* conda-smithy will remove the ``.github/CODEOWNERS`` file in case the recipe
  maintainers list is empty

**Changed:**

* Default windows provider was changed to azure.



v3.4.8
====================

**Fixed:**

* Don't make assumptions in ``conda_smithy/variant_algebra.py`` about the metadata



v3.4.7
====================

**Added:**

* Added a method to sync user in drone

**Changed:**

* Check that a project is registered if registering fails on drone
* Check that a project has the secret if adding secret fails on drone



v3.4.6
====================

**Added:**

* conda-smithy can now register packages on drone.io.  We plan on using this to help out with the aarch64
  architecture builds.

**Changed:**

* drone.io is now the default platform for aarch64 builds
* migrations folder changed from <feedstock_root>/migrations to <feedstock_root>/.ci_support/migrations

**Fixed:**

* Fix render_README crash when azure api returns 404



v3.4.5
====================

**Fixed:**

* YAML ``dump()`` now used ``pathlib.Path`` object.



v3.4.4
====================

**Fixed:**

* Updated conda-smithy to work with ruamel.yaml v0.16+.



v3.4.3
====================

**Changed:**

* In linting pins allow more than one space

**Fixed:**

* Don't lint setting build number



v3.4.2
====================

**Added:**

* Generating feedstocks with support for the linux-armv7l platform.
* test of the downgrade functionality of the new pinning system
* Mark generated files as generated so that github collapses them by deafult in diffs.
* The linter will now recomend fixes for malformed pins,
  suggesting a single space is inserted. For instance, both ``python>=3`` and
  ``python >= 3`` will ought to be ``python >=3``.
* New key ``upload_on_branch`` added to conda-forge.yml the value of which is checked
  against the current git branch and upload will be skipped if they are not equal.
  This is optional and an empty key skips the test.
* Added `CONDA_SMITHY_LOGLEVEL` environment variable to change verbosity
  of rendering. This can be either `debug` or `info`.

**Changed:**

* Add skip_render option to conda-forge.yaml. One could specify one or more filenames telling conda-smithy to skip making change on them. Files that could skip rendering include .gitignore, .gitattributes, README.md and LICENCE.txt.
* Reduced verbosity of rendering

**Fixed:**

* recipe-lint compatibility with ruamel.yaml 0.16
* Mock PY_VER in recipe check
* Fixed badge rendering in readme template.
* yum_requirements will now work on Travis based linux builds.
* requirements: update to conda-build>=3.18.3
* fix non-public conda import, use conda.exports
* requirements: replace pycrypto with pycryptodome



v3.4.1
====================

**Added:**

* license_file is required for GPL, MIT, BSD, APACHE, PSF

**Changed:**

* ``build-locally.py`` now uses ``python3`` even if ``python`` is ``python2`` (Python 3.6+ was already required)

**Removed:**

* Github issue, PR and contributing files are removed as they are in https://github.com/conda-forge/.github
* Support for python 2 Removed

**Fixed:**

* Fix configuring appveyor on repos starting with an underscore
* Fixed an issue where conda system variants could be used after rendering migrations.
* Fixed issue where only the last maintainer is review requested
* Unlicense is allowed
* Support newer ``shyaml`` versions by checking whether ``shyaml -h`` succeeds.



v3.4.0
====================

**Fixed:**

* bumped conda version check in CLI to 5.0 (from 4.7)



v3.3.7
====================

**Added:**

* Added codeowners file

**Fixed:**

* Fixed checking in .pyc files



v3.3.6
====================

**Fixed:**

* Indentation error in ``github.py``



v3.3.5
====================

**Added:**

* Added native aarch64 support for builds using Drone.io. This can be enabled by
  either using `provider: {linux_aarch64: drone}` or `provider: {linux_aarch64:
  native}` in the conda-forge.yml.

  Currently, drone has to be enabled manually as there is no automatic CI
  registration for repos.
* export CI env variable with CI provider name
* New ``build-locally.py`` script that is added to the root feedstock directory when
  ``conda smithy rerender`` is run. This script runs conda build locally. Currently
  it only fully supports running docker builds.
* print when adding new team to maintiners of feedstock

**Removed:**

* `docker.image` in conda-forge.yml is removed
* Removed the need for shyaml in CI env.

**Fixed:**

* removed empty lines causing current build status table to render as code
* build setup script overriding is now supported on azure too



v3.3.4
====================



v3.3.3
====================

**Added:**

* Added native ppc64le support to for travis-ci.  This can be enabled by either using
  `provider: {linux_ppc64le: travis}` or `provider: {linux_ppc64le: native}` in the conda-forge.yml.
  These will be the new default behavior going forward for ppc64le builds.  If native builds are not needed the
  qemu based builds on azure will continue to function as before.
* Added `DOCKER_IMAGE` variable to `run_docker_build.sh`

**Changed:**

* Fallback to default image in `run_docker_build.sh` if `shyaml` is not installed.

**Fixed:**

* Fixed badges for noarch builds using azure



v3.3.2
====================



v3.3.1
====================

**Fixed:**

* Use `config.instance_base_url` instead of `config.azure_team_instance` when creating new feedstocks



v3.3.0
====================

**Added:**

* Added a utility to retrieve the azure buildid.  This is needed to make badges for non-conda forge users.
* Added badges for azure ci builds.

**Changed:**

* Bumped up the maximum build time on azure to 6 hours!
* Switched default provider for osx and linux to be azure.
* ``conda-smithy regenerate`` now supports ``--check`` to see if regeneration can be performed
* Bumped the license year to 2019.
* Only suggest noarch in linting staged-recipes pull requests, not feedstocks.
  Refer to issues #1021, #1030, #1031. Linter is not checking all prerequisites for noarch.



v3.2.14
====================

**Added:**

* hint to suggest using python noarch, when the build requirements include pip and no compiler is specified.

**Fixed:**

* qemu activation fixed so that we can use sudo.



v3.2.13
====================

**Added:**

* Allow enabling aarch64 and ppc64le using default provider

**Changed:**

* Appveyor will now use the conda python3.x executable to run the fast-finish script.
* Azure windows builds are no longer silent.
* Azure build definition updating now works.

**Fixed:**

* yum_requirements will now work on azure based linux builds.



v3.2.12
====================

**Fixed:**

* Removed ``v`` from release that prevented conda-smithy version check from
  working properly.



v3.2.11
====================

**Fixed:**

* Secrets weren't getting passed to Azure properly.



v3.2.10
====================

**Changed:**

* Ran ``black`` on the codebase
* Added a few more always included keys.  These are required by the aarch64 migration.
These in particular are: ``cdt_arch``, ``cdt_name``,  ``BUILD``.



v3.2.9
====================



v3.2.8
====================

**Fixed:**

* conda-clean --lock does nothing.  Remove it.



v3.2.7
====================

**Fixed:**

* Fixed azure conditions for osx and win64



v3.2.6
====================

**Fixed:**

* Bugfix for uploading packages.



v3.2.5
====================

**Fixed:**

* Fixed docker image name from ``gcc7`` to ``comp7``.



v3.2.4
====================

**Fixed:**

* Fixed issue where azure was deleting linux configs for noarch packages.



v3.2.3
====================

**Added:**

* Added `conda-build` version to git commit message produced by `conda smithy regenerate`
* Made idle timeouts on travisci and circleci configurable.  To set this add to your `conda-forge-config.yml`

    .. code-block:: yaml

    idle_timeout_minutes: 30
None

* Added preliminary multiarch builds for aarch64 and ppc64le using qemu on azure.  This will be enabled by
means of a migrator at a later point in time.
Command line options are now available for the command `conda smithy register-ci`
to disable registration on a per-ci level. `--without-azure`, `--without-circle`,
`--without-travis`, and `--without-appveyor` can now be used in conjunction with
`conda smithy register-ci`.

**Changed:**

conda-build is now specified along side `conda-forge-ci-setup` installs so that it gets updated to the latest version available during each build.
* Moved NumFOCUS badge to "About conda-forge" section in the feedstock README.
* Removed ``branch2.0`` for the finding the fast-finish script, and changed it
  back to ``master``.

**Fixed:**

* Linter no longer fails if meta.yaml uses `os.sep`
* Fixed azure linux rendering caused by bad jinja rendering
* Linting only fails noarch recipes with selectors for host and runtime dependencies.



v3.2.2
====================

**Added:**

* recipe-maintainers can now be a conda-forge github team


**Fixed:**

* Azure fixed incorrect build setup
* Use setup_conda_rc for azure on windows
* Fixed creating feedstocks with conda-build 3.17.x
* Fixed bug in appveyor where custom channels are not used
* Added conda-forge when installing conda-forge-ci-setup to prevent Circle from changing channel priority




v3.2.1
====================

**Added:**

* Added support for rendering feedstock recipes for Azure pipelines.
  Presently this is enabled globally for all feedstocks going forward by default.
  Azure builds are configured to not publish artifacts to anaconda.org
* PR template asking for news entries
  (aka, I heard you like news, so I put a news item about adding news items into
  your news item, so you can add news while you add news)
* Feedstock maintainers are now listed in the README file.


**Removed:**

* Python 2.7 support has been dropped.  Conda-smithy now requires python >= 3.5.


**Fixed:**

* Fixes issue with Circle job definition where "filters are incompatible with
  workflows" when Linux is skipped. This was causing Linux jobs to be created
  and then fail on feedstocks where Linux and Circle were not needed.




v3.2.0
====================

**Changed:**

* updated toolchain lint to error


**Fixed:**

* The ``extra-admin-users`` flag can be None which is the default case. So, we have to check that before to make a loop on the entries of ``extra-admin-users`` list.
* The ``update-cb3`` command now handles ``toolchain3`` in the same way that
  ``toolchain`` is handled.




v3.1.12
====================

**Fixed:**

* fixed lint by checking that recipe-maintainers is an instance of
  ``collections.abc.Sequence``




v3.1.11
====================

**Changed:**

* Upgrade links to HTTPS and update link targets where necessary (#866)


**Removed:**

* Drop `vendored` package/directory. A remnant that is no longer used.


**Fixed:**

None

* Linter: packages without a `name` aren't actually in bioconda. (#872)
* Linter: handle new versions of `ruamel.yaml` appropriately instead of complaining about `expected to be a dictionary, but got a CommentedMap`. (#871)
* Fix missing newline in last line of generated readmes and add unit test for it (#864)




v3.1.10
====================

**Changed:**

- Change conda-smithy rerender text in PR template so that it is not invoked. (#858)


**Fixed:**

- Fix OrderedDict order not being kept (#854)




v3.1.9
====================

**Added:**

* Add merge_build_host: True #[win] for R packages in update-cb3


**Changed:**

* Package the tests




v3.1.8
====================

**Fixed:**

* Linter issue with multiple outputs and unexpected subsection checks




v3.1.7
====================

**Added:**

* Allow appveyor.image in conda-forge.yml to set the `appveyor image <https://www.appveyor.com/docs/build-environment/#choosing-image-for-your-builds>`_. (#808)
* Temporary travis user for adding repos  #815
* More verbose output for ``update-cb3``  #818
* ``.zip`` file support for ``update-cb3``  #832


**Changed:**

* Move noarch pip error to hint  #807
* Move biocona duplicate from error to hint  #809


**Fixed:**

- Fix OrderedDict representation in dumped yaml files (#820).
- Fix travis-ci API permission error (#812)
* Linter: recognize when tests are specified in the `outputs` section. (#830)




v3.1.6
====================

**Fixed:**

- Fix sorting of values of packages in `zip_keys` (#800)
- Fix `pin_run_as_build` inclusion for packages with `-` in their names (#796)
- Fix merging of configs when there are variants in outputs (#786, #798)
- Add `conda smithy update-cb3` command to update a recipe from conda-build v2 to v3 (##781)




v3.1.2
====================

**Added:**

None

* Require ``conda-forge-pinnings`` to run
None

* Update conda-build in the docker build script


**Changed:**

None

* Included package badges in a table
