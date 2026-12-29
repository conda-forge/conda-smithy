"""
Messages concerning variants configuration (`conda_build_config.yaml`, `variants.yml`)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from conda_smithy.linter.messages.base import LinterMessage

CATEGORIES = {
    "RC": "All recipe variants files",
    # "CBC": "Recipe variants in `conda_build_config.yaml`",
    # None yet, but let's reserve the VC- prefix:
    # "VC": "Recipe variants in `variants.yaml`",
}

# region RC


@dataclass(kw_only=True)
class _ConfigFileMessage:
    """
    A message concerning recipe/{conda_build_config,variants}.yaml files
    """

    path: str = "recipe/(conda_build_config|variants).yaml"


@dataclass(kw_only=True)
class MacosDeploymentTargetRename(LinterMessage, _ConfigFileMessage):
    """
    https://github.com/conda-forge/conda-forge.github.io/issues/2102
    """

    kind = "lint"
    identifier = "RC-000"
    added_in = "<3.56"
    message = (
        "The `MACOSX_DEPLOYMENT_TARGET` key in ${recipe_config_file} needs to be "
        "removed or replaced by `c_stdlib_version`, appropriately restricted to macOS."
    )
    recipe_config_file: str


@dataclass(kw_only=True)
class MacosStdlibBelowPinning(LinterMessage, _ConfigFileMessage):
    """
    https://github.com/conda-forge/conda-forge.github.io/issues/2102
    """

    kind = "lint"
    identifier = "RC-001"
    added_in = "<3.56"
    message = (
        "You are setting `c_stdlib_version` on macOS below the current global "
        "baseline in conda-forge (${baseline})."
    )
    baseline: str


@dataclass(kw_only=True)
class MacosSdkBelowStdlib(LinterMessage, _ConfigFileMessage):
    """
    https://github.com/conda-forge/conda-forge.github.io/issues/2102
    """

    kind = "lint"
    identifier = "RC-002"
    added_in = "<3.56"
    message = (
        "You are setting `MACOSX_SDK_VERSION` below `c_stdlib_version`, "
        "in conda_build_config.yaml which is not possible! Please ensure "
        "`MACOSX_SDK_VERSION` is at least `c_stdlib_version` "
        "(you can leave it out if it is equal).\n"
        "If you are not setting `c_stdlib_version` yourself, this means "
        "you are requesting a version below the current global baseline in "
        "conda-forge (${baseline}). If this is the intention, you also need to "
        "override `c_stdlib_version` locally."
    )
    baseline: str


@dataclass(kw_only=True)
class MoreThanOneConfigFile(LinterMessage, _ConfigFileMessage):
    """
    Only one recipe variants file must be used in a feedstock.
    """

    kind = "lint"
    identifier = "RC-003"
    added_in = "<3.56"
    message = (
        "Found two recipe configuration files, but you may only use one! "
        "You may use `conda_build_config.yaml` for both v0 and v1 recipes, "
        "while `variants.yaml` may only be used with v1 recipes."
    )


@dataclass(kw_only=True)
class CompilerOverrideWithoutVersion(LinterMessage, _ConfigFileMessage):
    """
    The compiler package is built from two variant keys, e.g. `cxx_compiler`
    (the name) and `cxx_compiler_version`. If a recipe overrides only the name,
    the version still comes from conda-forge's global pinning, where it belongs
    to the default compiler. This produces specs that cannot be solved, such as
    `clang-cl_win-64 2022.*` or `vs2019_win-64 2022`.

    Set both keys when overriding the compiler, e.g.:

    ```yaml
    cxx_compiler:          # [win]
      - clang-cl           # [win]
    cxx_compiler_version:  # [win]
      - 22                 # [win]
    ```

    Visual Studio names with the year in them (`vs2019`, `vs2022`) are
    reported by `RC-006` instead.

    https://github.com/conda-forge/conda-smithy/issues/2778
    """

    kind = "lint"
    identifier = "RC-004"
    added_in = "2026.12"
    message = (
        "`${key}` is overridden to `${value}` on ${subdirs} in "
        "${recipe_config_file}, but `${key}_version` is not, so it gets the "
        "version of the global default compiler (`${default_version}`). "
        "Please set `${key}_version` as well."
    )
    recipe_config_file: str
    key: str
    value: str
    subdirs: str
    default_version: str

    @classmethod
    def examples(cls) -> list[Self]:
        return [
            cls(
                recipe_config_file="conda_build_config.yaml",
                key="cxx_compiler",
                value="clang-cl",
                subdirs="win-64, win-arm64",
                default_version="2022",
            )
        ]


@dataclass(kw_only=True)
class RedundantCompilerOverride(LinterMessage, _ConfigFileMessage):
    """
    The recipe sets a compiler (and possibly its version) to what
    conda-forge's global pinning already provides. Such overrides are
    redundant, and keep the feedstock on that compiler when the global
    pinning moves on. Remove them, and only override the compiler (name and
    version together) when the package needs a different one.

    https://github.com/conda-forge/conda-smithy/issues/2778
    """

    kind = "hint"
    identifier = "RC-005"
    added_in = "2026.12"
    message = (
        "`${key}` is overridden to `${value}` on ${subdirs} in "
        "${recipe_config_file}, which is already the default in conda-forge's "
        "global pinning. Please remove the override."
    )
    skippable = True
    recipe_config_file: str
    key: str
    value: str
    subdirs: str

    @classmethod
    def examples(cls) -> list[Self]:
        return [
            cls(
                recipe_config_file="conda_build_config.yaml",
                key="c_compiler",
                value="vs",
                subdirs="win-64, win-arm64",
            )
        ]


@dataclass(kw_only=True)
class VersionInCompilerName(LinterMessage, _ConfigFileMessage):
    """
    Visual Studio compilers are now selected with the `vs` compiler and the
    year as the compiler version. Names with the year in them, like `vs2019`,
    refer to the old `vs2019_win-64` packages, whose versions are `19.x`.
    Combined with a year as the version, whether from conda-forge's global
    pinning (`2022`) or set in the recipe, this results in specs like
    `vs2019_win-64 2022` or `vs2019_win-64 2019`, which cannot be solved.

    Use `vs` and set the version instead:

    ```yaml
    c_compiler:          # [win]
      - vs               # [win]
    c_compiler_version:  # [win]
      - 2019             # [win]
    ```

    If the year is the one in conda-forge's global pinning, remove both
    overrides instead.

    https://github.com/conda-forge/conda-smithy/issues/2778
    """

    kind = "lint"
    identifier = "RC-006"
    added_in = "2026.12"
    message = (
        "`${key}` is overridden to `${value}` on ${subdirs} in "
        "${recipe_config_file}, but Visual Studio versions are no longer part "
        "of the compiler name. Please use `vs` and set `${key}_version` to "
        "`${year}` instead, or remove both if that is the global default "
        "(`${default_version}`)."
    )
    recipe_config_file: str
    key: str
    value: str
    subdirs: str
    year: str
    default_version: str

    @classmethod
    def examples(cls) -> list[Self]:
        return [
            cls(
                recipe_config_file="conda_build_config.yaml",
                key="c_compiler",
                value="vs2019",
                subdirs="win-64, win-arm64",
                year="2019",
                default_version="2022",
            )
        ]


# endregion
