"""
Messages concerning recipe files (`meta.yaml`, `recipe.yaml`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar, Literal, Self, TypeAlias

from rattler_build_conda_compat.jinja.jinja import render_recipe_with_context

from conda_smithy.linter.messages.base import LinterMessage

CATEGORIES = {
    "R": "All recipe versions",
    "R0": "Recipe v0 (`meta.yaml`)",
    "R1": "Recipe v1 (`recipe.yaml`)",
}
RECIPE_VERSIONS: TypeAlias = Literal[0, 1]


@dataclass(kw_only=True)
class _AnyRecipeMessage:
    """
    A message concerning a recipe file
    """

    path: str = "recipe/(meta|recipe).yaml"


@dataclass(kw_only=True)
class _MetaYamlMessage:
    """
    A message concerning a meta.yaml file
    """

    path: str = "recipe/meta.yaml"


@dataclass(kw_only=True)
class _RecipeYamlMessage:
    """
    A message concerning a recipe.yaml file
    """

    path: str = "recipe/recipe.yaml"


# region All recipes


@dataclass(kw_only=True)
class UnexpectedSection(LinterMessage, _AnyRecipeMessage):
    """
    Recipe files must not contain unknown top-level keys.

    For recipe version 0, the allowed keys are (in this order):

    ${version_0_list}

    For recipe version 1, it depends if you are generating one or
    multiple artifacts. For single artifacts, the expected keys are
    (in this order):

    ${single_output_list}

    For multiple artifacts, the expected keys are (in this order):

    ${multiple_output_list}
    """

    kind = "lint"
    identifier = "R-000"
    added_in = "<3.56"
    message = "The top level meta key ${section} is unexpected"
    section: str

    @classmethod
    def _documentation_variables(cls) -> str:
        from conda_smithy.linter.conda_recipe_v1_linter import (
            EXPECTED_MULTIPLE_OUTPUT_SECTION_ORDER,
            EXPECTED_SINGLE_OUTPUT_SECTION_ORDER,
        )
        from conda_smithy.linter.utils import EXPECTED_SECTION_ORDER

        version_0_list = "\n- ".join(
            f"`{section}`" for section in EXPECTED_SECTION_ORDER
        )
        single_output_list = "\n- ".join(
            f"`{section}`" for section in EXPECTED_SINGLE_OUTPUT_SECTION_ORDER
        )
        multiple_output_list = "\n- ".join(
            f"`{section}`" for section in EXPECTED_MULTIPLE_OUTPUT_SECTION_ORDER
        )
        return {
            "version_0_list": f"- {version_0_list}",
            "single_output_list": f"- {single_output_list}",
            "multiple_output_list": f"- {multiple_output_list}",
        }


@dataclass(kw_only=True)
class SectionOrder(LinterMessage, _AnyRecipeMessage):
    """
    The top-level sections of a recipe file must always follow the same order.

    Please refer to linter rule [`R-000`](#R-000) (`RecipeUnexpectedSection`) for more
    details.
    """

    kind = "lint"
    identifier = "R-001"
    added_in = "<3.56"
    message = "The top level meta keys are in an unexpected order. Expecting ${order}."
    order: list[str]

    def _render_attributes(self) -> dict[str, str]:
        sections = ", ".join([f"'{section}'" for section in self.order])
        return {"order": f"[{sections}]"}


@dataclass(kw_only=True)
class MissingAboutItem(LinterMessage, _AnyRecipeMessage):
    """
    The `about` section requires three fields: homepage (`home` in v1), license, and summary.
    """

    kind = "lint"
    identifier = "R-002"
    added_in = "<3.56"
    message = "The ${item} item is expected in the about section."
    item: str


@dataclass(kw_only=True)
class NoMaintainers(LinterMessage, _AnyRecipeMessage):
    """
    All recipes must list at least one maintainer under `extra/recipe-maintainers`.
    """

    kind = "lint"
    identifier = "R-003"
    added_in = "<3.56"
    message = (
        "The recipe could do with some maintainers listed in "
        "the `extra/recipe-maintainers` section."
    )
    skippable = True


@dataclass(kw_only=True)
class MaintainersMustBeList(LinterMessage, _AnyRecipeMessage):
    """
    The `extra/recipe-maintainers` only accepts a list of strings as a value.
    """

    kind = "lint"
    identifier = "R-004"
    added_in = "<3.56"
    message = "Recipe maintainers should be a json list."


@dataclass(kw_only=True)
class RequiredTests(LinterMessage, _AnyRecipeMessage):
    """
    All recipes must have a non-empty `test` section.
    """

    kind = "lint"
    identifier = "R-005"
    added_in = "<3.56"
    message = "The recipe must have some tests."


@dataclass(kw_only=True)
class RecommendedTests(LinterMessage, _AnyRecipeMessage):
    """
    All recipes must have a non-empty `test` section.
    """

    kind = "hint"
    identifier = "R-006"
    added_in = "<3.56"
    message = "It looks like the '${output}' output doesn't have any tests."
    output: str
    skippable = True


@dataclass(kw_only=True)
class UnknownLicense(LinterMessage, _AnyRecipeMessage):
    """
    All recipes must have a license identifier, but it can't be "unknown".
    """

    kind = "lint"
    identifier = "R-007"
    added_in = "<3.56"
    message = "The recipe license cannot be unknown."


@dataclass(kw_only=True)
class BuildNumberMissing(LinterMessage, _AnyRecipeMessage):
    """
    All recipes must define a `build.number` value.
    """

    kind = "lint"
    identifier = "R-008"
    added_in = "<3.56"
    message = "The recipe must have a `build/number` section."


@dataclass(kw_only=True)
class RequirementsOrder(LinterMessage, _AnyRecipeMessage):
    """
    The different subcategories of the `requirements` section must follow
    a strict order: `build`, `host`, `run`, `run_constrained`.
    """

    kind = "lint"
    identifier = "R-009"
    added_in = "<3.56"
    message = (
        "The `requirements/` sections should be defined "
        "in the following order: ${expected}; instead saw: ${seen}."
    )
    expected: list[str]
    seen: list[str]

    def _render_attributes(self):
        return {
            "expected": ", ".join(self.expected),
            "seen": ", ".join(self.seen),
        }


@dataclass(kw_only=True)
class LicenseFieldMentionsLicense(LinterMessage, _AnyRecipeMessage):
    """
    Licenses should omit the term 'License' in its name.
    """

    kind = "lint"
    identifier = "R-010"
    added_in = "<3.56"
    message = 'The recipe `license` should not include the word "License".'


@dataclass(kw_only=True)
class TooManyEmptyLines(LinterMessage, _AnyRecipeMessage):
    """
    Recipe files should end with a single empty line, not more.
    """

    kind = "lint"
    identifier = "R-011"
    added_in = "<3.56"
    message = (
        "There are ${n_lines} too many lines.  "
        "There should be one empty line at the end of the "
        "file."
    )
    n_lines: int


@dataclass(kw_only=True)
class TooFewEmptyLines(LinterMessage, _AnyRecipeMessage):
    """
    Recipe files should end with a single empty line.
    """

    kind = "lint"
    identifier = "R-012"
    added_in = "<3.56"
    message = (
        "There are too few lines.  There should be one empty "
        "line at the end of the file."
    )


@dataclass(kw_only=True)
class LicenseFamily(LinterMessage, _AnyRecipeMessage):
    """
    The field `license_file` must be always present.
    """

    kind = "lint"
    identifier = "R-013"
    added_in = "<3.56"
    message = "license_file entry is missing, but is required."


@dataclass(kw_only=True)
class InvalidPackageName(LinterMessage, _AnyRecipeMessage):
    """
    The recipe `name` can only contain certain characters:

    - lowercase ASCII letters (`a-z`)
    - digits (`0-9`)
    - underscores, hyphens and dots (`_`, `-`, `.`)
    """

    kind = "lint"
    identifier = "R-014"
    added_in = "<3.56"
    message = (
        "Recipe name has invalid characters. only lowercase alpha, "
        "numeric, underscores, hyphens and dots allowed"
    )


@dataclass(kw_only=True)
class MissingVersion(LinterMessage, _AnyRecipeMessage):
    """
    The package `version` field is required.
    """

    kind = "lint"
    identifier = "R-015"
    added_in = "<3.56"
    message = "Package version is missing."


@dataclass(kw_only=True)
class InvalidVersion(LinterMessage, _AnyRecipeMessage):
    """
    The package `version` field must be a valid version string.
    """

    kind = "lint"
    identifier = "R-016"
    added_in = "<3.56"
    message = "Package version ${version} doesn't match conda spec: ${error}"
    version: str
    error: str


@dataclass(kw_only=True)
class PinnedNumpy(LinterMessage, _AnyRecipeMessage):
    """
    See <https://conda-forge.org/docs/maintainer/knowledge_base.html#linking-numpy>
    """

    kind = "lint"
    identifier = "R-017"
    added_in = "<3.56"
    message = (
        "Using pinned numpy packages is a deprecated pattern. Consider "
        "using the method outlined "
        "[conda-forge.org > Docs > Maintainer Documentation > "
        "Knowledge Base > Building Against NumPy]"
        "(https://conda-forge.org/docs/maintainer/knowledge_base.html#linking-numpy)."
    )


@dataclass(kw_only=True)
class UnexpectedSubsection(LinterMessage, _AnyRecipeMessage):
    """
    This check ensures that the passed recipe conforms to the expected recipe v0 schema.

    See schema in [`conda_build.metadata.FIELDS`](
    https://github.com/conda/conda-build/blob/25.9.0/conda_build/metadata.py#L619)
    """

    kind = "lint"
    identifier = "R-018"
    added_in = "<3.56"
    message = (
        "The ${section} section contained an unexpected subsection name. "
        "${subsection} is not a valid subsection name."
    )
    section: str
    subsection: str


@dataclass(kw_only=True)
class SourceHash(LinterMessage, _AnyRecipeMessage):
    """
    All recipe source URLs must have a hash checksum for integrity checks.
    """

    kind = "lint"
    identifier = "R-019"
    added_in = "<3.56"
    message = (
        "When defining a source/url please add a sha256, sha1 "
        "or md5 checksum (sha256 preferably)."
    )


@dataclass(kw_only=True)
class NoarchValue(LinterMessage, _AnyRecipeMessage):
    """
    The `build.noarch` field can only take `python` or `generic` as a value.
    Recipe v1 also accepts a jinja expression that renders to an empty value, none, "null" or "~" to leave `noarch` unset."
    """

    kind = "lint"
    identifier = "R-020"
    added_in = "<3.56"
    valid: ClassVar[list[str]] = ["python", "generic"]
    # Note that null and none literals are accepted by rattler-build, but not by the linter
    # A jinja expression is required outside python and generic
    valid_v1: ClassVar[list[str]] = [
        *valid,
        "a jinja expression that renders to an empty value, none, 'null' or '~'",
    ]
    message = "Invalid `noarch` value `${given}`. Should be one of `${valid}`."
    given: str
    recipe_version: RECIPE_VERSIONS

    @classmethod
    def valid_values(cls, recipe_version: RECIPE_VERSIONS) -> list[str]:
        if recipe_version == 1:
            return cls.valid_v1
        return cls.valid

    @classmethod
    def rendered_value(
        cls,
        given: object,
        recipe_version: RECIPE_VERSIONS,
        meta: dict[str, Any] | None = None,
    ) -> object | None:
        """
        Render the value when a jinja expression is given in v1 recipe
        Return the given input otherwise
        """
        from conda_smithy.linter import conda_recipe_v1_linter

        if (
            recipe_version == 1
            and isinstance(given, str)
            and conda_recipe_v1_linter.JINJA_VAR_PAT.search(given)
        ):
            # Note that render_recipe_with_context will treat undefined variables as False
            # due to _MissingUndefined used in jinja_env
            rendered_value = (
                render_recipe_with_context(meta).get("build", {}).get("noarch")
            )
            # An expression that renders to an empty or null-like value (`none`, `null`,
            # `~`, or the empty string) is treated the same as omitting the `noarch`
            # key entirely by rattler-build.
            # The linter allows:
            # - empty string (no else) -> rendered as None
            # - none or None -> rendered as "None"
            # - "none" -> rendered as "none"
            # - "null" -> rendered as None
            #  - "~" -> rendered as None
            return None if rendered_value in ("none", "None") else rendered_value
        return given

    @classmethod
    def is_valid(
        cls,
        given: object,
        recipe_version: RECIPE_VERSIONS,
        meta: dict[str, Any],
    ) -> bool:
        given = cls.rendered_value(given, recipe_version, meta)
        return given is None or given in cls.valid

    def _render_attributes(self):
        return {
            "given": self.given,
            "valid": ", ".join(self.valid_values(self.recipe_version)),
        }


@dataclass(kw_only=True)
class RequirementJoinVersionOperator(LinterMessage, _AnyRecipeMessage):
    """
    conda recipes should use the three-field matchspec syntax to express requirements:
    `name [version [build]]`. This means having no spaces between operator and version
    literals.
    """

    kind = "lint"
    identifier = "R-021"
    added_in = "<3.56"
    message = (
        "``requirements: ${section}: ${requirement}`` should not "
        "contain a space between relational operator and the version, i.e. "
        "``${name} ${pin}``"
    )
    section: str
    requirement: str
    name: str
    pin: str


@dataclass(kw_only=True)
class RequirementSeparateNameVersion(LinterMessage, _AnyRecipeMessage):
    """
    conda recipes should use the three-field matchspec syntax to express requirements:
    `name [version [build]]`. This means having a space between name and version.
    """

    kind = "lint"
    identifier = "R-022"
    added_in = "<3.56"
    message = (
        "``requirements: ${section}: ${requirement}`` must "
        "contain a space between the name and the pin, i.e. "
        "``${name} ${pin}``"
    )
    section: str
    requirement: str
    name: str
    pin: str


@dataclass(kw_only=True)
class LanguageHostRun(LinterMessage, _AnyRecipeMessage):
    """
    Packages may depend on certain languages (e.g. Python, R) that require depending
    on the language runtime both in `host` and `run`.
    """

    kind = "lint"
    identifier = "R-023"
    added_in = "<3.56"
    message = "If ${language} is a host requirement, it should be a run requirement."
    language: str


@dataclass(kw_only=True)
class LanguageHostRunUnpinned(LinterMessage, _AnyRecipeMessage):
    """
    Packages may depend on certain languages (e.g. Python, R) that require depending
    on the language runtime both in `host` and `run`. They should not pin it to a
    particular version when the package is not `noarch`.
    """

    kind = "lint"
    identifier = "R-024"
    added_in = "<3.56"
    message = (
        "Non noarch packages should have ${language} requirement "
        "without any version constraints."
    )
    language: str


@dataclass(kw_only=True)
class JinjaExpression(LinterMessage, _AnyRecipeMessage):
    """
    Jinja expressions should add a space between the double curly braces.
    """

    kind = "hint"
    identifier = "R-025"
    added_in = "<3.56"
    message = (
        "Jinja2 variable references are suggested to "
        "take a ``${dollar}{{<one space><variable name><one space>}}`` "
        "form. See lines ${lines}."
    )
    recipe_version: RECIPE_VERSIONS
    lines: list[int]

    def _render_attributes(self):
        return {"dollar": "$" if self.recipe_version == 1 else "", "lines": self.lines}


@dataclass(kw_only=True)
class PythonLowerBound(LinterMessage, _AnyRecipeMessage):
    """
    Noarch Python recipes should always pin the lower bound on their `python` requirement.
    """

    kind = "lint"
    identifier = "R-026"
    added_in = "<3.56"
    message = (
        "noarch: python recipes are required to have a lower bound "
        "on the python version. Typically this means putting "
        "`python >={{ python_min }}` in the `run` section of your "
        "recipe. You may also want to check the upstream source "
        "for the package's Python compatibility."
    )


@dataclass(kw_only=True)
class PinSubpackagePinCompatible(LinterMessage, _AnyRecipeMessage):
    """
    The Jinja functions `pin_subpackage` and `pin_compatible` may be confused
    because both would add version constraints to a package name. However, they
    have different purposes.

    - `pin_subpackage()` must be used when the package to be pinned is a known output
      in the current recipe.
    - `pin_compatible()` must be used when the package to be pinned is _not_ an output
      of the current recipe.
    """

    kind = "lint"
    identifier = "R-027"
    added_in = "<3.56"
    message = (
        "${should_use} should be used instead of ${in_use} for `${pin}` "
        "because it is ${what} known outputs of this recipe: ${subpackages}."
    )
    in_use: str
    should_use: str
    pin: str
    subpackages: list[str]
    is_output: bool

    def _render_attributes(self):
        attrs = asdict(self)
        is_output = attrs.pop("is_output")
        attrs["what"] = "one of the" if is_output else "not a"
        return attrs


@dataclass(kw_only=True)
class CompiledWheelsNotAllowed(LinterMessage, _AnyRecipeMessage):
    """
    Python wheels are often discouraged as package sources. This is especially the case
    for compiled wheels, which are forbidden.
    """

    kind = "lint"
    identifier = "R-028"
    added_in = "<3.56"
    message = (
        "Detected compiled wheel(s) in source: ${urls}. "
        "This is disallowed. All packages should be built from source except in "
        "rare and exceptional cases."
    )
    urls: list[str]
    skippable = True

    def _render_attributes(self):
        return {"urls": ", ".join([f"`{url}`" for url in self.urls])}


@dataclass(kw_only=True)
class PureWheelsNotAllowed(LinterMessage, _AnyRecipeMessage):
    """
    Python wheels are often discouraged as package sources. This is also the case
    for pure Python wheels when building non-noarch packages.
    """

    kind = "lint"
    identifier = "R-029"
    added_in = "<3.56"
    message = (
        "Detected pure Python wheel(s) in source: ${urls}. "
        "This is discouraged. Please consider using a source distribution (sdist) instead."
    )
    urls: list[str]
    skippable = True

    def _render_attributes(self):
        return {"urls": ", ".join([f"`{url}`" for url in self.urls])}


@dataclass(kw_only=True)
class PureWheelsNotAllowedNoarch(LinterMessage, _AnyRecipeMessage):
    """
    Python wheels are often discouraged as package sources. However, pure Python
    wheels may be used as a source for noarch Python packages, although sdists are preferred.
    """

    kind = "hint"
    identifier = "R-030"
    added_in = "<3.56"
    message = (
        "Detected pure Python wheel(s) in source: ${urls}. "
        "This is generally ok for pure Python wheels and noarch=python "
        "packages but it's preferred to use a source distribution (sdist) if possible."
    )
    urls: list[str]
    skippable = True

    def _render_attributes(self):
        return {"urls": ", ".join([f"`{url}`" for url in self.urls])}


@dataclass(kw_only=True)
class RustLicenses(LinterMessage, _AnyRecipeMessage):
    """
    <https://conda-forge.org/docs/maintainer/adding_pkgs/#rust>
    """

    kind = "lint"
    identifier = "R-031"
    added_in = "<3.56"
    message = (
        "Rust packages must include the licenses of the Rust dependencies. "
        "For more info, visit: https://conda-forge.org/docs/maintainer/adding_pkgs/#rust"
    )


@dataclass(kw_only=True)
class GoLicenses(LinterMessage, _AnyRecipeMessage):
    """
    <https://conda-forge.org/docs/maintainer/adding_pkgs/#go>
    """

    kind = "lint"
    identifier = "R-032"
    added_in = "<3.56"
    message = (
        "Go packages must include the licenses of the Go dependencies. "
        "For more info, visit: https://conda-forge.org/docs/maintainer/adding_pkgs/#go"
    )


@dataclass(kw_only=True)
class StdlibJinja(LinterMessage, _AnyRecipeMessage):
    """
    https://github.com/conda-forge/conda-forge.github.io/issues/2102
    """

    kind = "lint"
    identifier = "R-033"
    added_in = "<3.56"
    message = (
        "This recipe is using a compiler, which now requires adding a build "
        'dependence on `${dollar}{{ stdlib("c") }}` as well. Note that this rule applies to '
        "each output of the recipe using a compiler. For further details, please "
        "see https://github.com/conda-forge/conda-forge.github.io/issues/2102."
    )
    recipe_version: RECIPE_VERSIONS
    skippable = True

    def _render_attributes(self):
        return {"dollar": "$" if self.recipe_version == 1 else ""}


@dataclass(kw_only=True)
class StdlibSysroot(LinterMessage, _AnyRecipeMessage):
    """
    https://github.com/conda-forge/conda-forge.github.io/issues/2102
    """

    kind = "lint"
    identifier = "R-034"
    added_in = "<3.56"
    message = (
        "You're setting a requirement on sysroot_linux-<arch> directly; this should "
        'now be done by adding a build dependence on `${dollar}{{ stdlib("c") }}`, and '
        "overriding `c_stdlib_version` in `recipe/conda_build_config.yaml` for the "
        "respective platform as necessary. For further details, please see "
        "https://github.com/conda-forge/conda-forge.github.io/issues/2102."
    )
    recipe_version: RECIPE_VERSIONS
    skippable = True

    def _render_attributes(self):
        return {"dollar": "$" if self.recipe_version == 1 else ""}


@dataclass(kw_only=True)
class StdlibMacos(LinterMessage, _AnyRecipeMessage):
    """
    https://github.com/conda-forge/conda-forge.github.io/issues/2102
    """

    kind = "lint"
    identifier = "R-035"
    added_in = "<3.56"
    message = (
        "You're setting a constraint on the `__osx` virtual package directly; this "
        'should now be done by adding a build dependence on `${dollar}{{ stdlib("c") }}`, '
        "and overriding `c_stdlib_version` in `recipe/conda_build_config.yaml` for "
        "the respective platform as necessary. For further details, please see "
        "https://conda-forge.org/docs/maintainer/knowledge_base/#requiring-newer-macos-sdks."
    )
    recipe_version: RECIPE_VERSIONS
    skippable = True

    def _render_attributes(self):
        return {"dollar": "$" if self.recipe_version == 1 else ""}


@dataclass(kw_only=True)
class NotParsableLint(LinterMessage, _AnyRecipeMessage):
    """
    The conda recipe should be parsable by at least one backend.
    If none can parse it, this constitutes an error that needs to be remediated.
    """

    kind = "lint"
    identifier = "R-036"
    added_in = "<3.56"
    message = (
        "The recipe is not parsable by any of the known "
        "recipe parsers (${parsers}). Please "
        "check the logs for more information and ensure your "
        "recipe can be parsed."
    )
    parsers: list[str]
    skippable = True

    def _render_attributes(self):
        return {"parsers": sorted(self.parsers)}


@dataclass(kw_only=True)
class NotParsableHint(LinterMessage, _AnyRecipeMessage):
    """
    The conda recipe should be parsable by at least one backend.
    Sometimes, only some backends fail, which is not critical, but should be looked into.
    """

    kind = "hint"
    identifier = "R-037"
    added_in = "<3.56"
    parser: str
    skippable = True

    @property
    def message(self):
        msg = f"The recipe is not parsable by parser `{self.parser}`. "
        if self.parser == "conda-souschef (grayskull)":
            msg += (
                "This parser is not currently used by conda-forge, but may be in the future. "
                "We are collecting information to see which recipes are compatible with grayskull."
            )
        elif self.parser == "conda-recipe-manager":
            msg += (
                "The recipe can only be automatically migrated to the new v1 format "
                "if it is parseable by conda-recipe-manager."
            )
        else:
            msg += (
                "Your recipe may not receive automatic updates and/or may not be compatible "
                "with conda-forge's infrastructure. Please check the logs for "
                "more information and ensure your recipe can be parsed."
            )
        return msg

    @classmethod
    def examples(cls) -> list[Self]:
        return [cls(parser="conda-recipe-manager"), cls(parser="other")]


@dataclass(kw_only=True)
class PythonIsAbi3Bool(LinterMessage, _AnyRecipeMessage):
    """
    https://github.com/conda-forge/conda-forge.github.io/issues/2102
    """

    kind = "lint"
    identifier = "R-038"
    added_in = "<3.56"
    message = (
        "The `is_abi3` variant variable is now a boolean value instead of a "
        "string (i.e., 'true' or 'false'). Please change syntax like "
        "`is_abi3 == 'true' to `is_abi3`."
    )


@dataclass(kw_only=True)
class ExtraFeedstockNameSuffix(LinterMessage, _AnyRecipeMessage):
    """
    https://github.com/conda-forge/conda-forge.github.io/issues/2102
    """

    kind = "lint"
    identifier = "R-039"
    added_in = "<3.56"
    message = (
        "The feedstock-name in the `extra` section must not end with "
        "'-feedstock'. The '-feedstock' suffix is automatically appended "
        "during feedstock creation."
    )


@dataclass(kw_only=True)
class VersionParsedAsFloat(LinterMessage, _AnyRecipeMessage):
    """
    https://github.com/conda-forge/conda-forge.github.io/issues/2102
    """

    kind = "lint"
    identifier = "R-040"
    added_in = "<3.56"
    key: str
    value: float
    recipe_version: RECIPE_VERSIONS
    message = (
        "${key} has a value that is interpreted as a floating-point "
        'number. Please quote it (like `"${value}"`${v0_hint}) to '
        "ensure that it is interpreted as string and preserved exactly."
    )

    def _render_attributes(self):
        return {
            "key": self.key,
            "value": self.value,
            "v0_hint": ' or `"{{ var }}"`' if self.recipe_version == 0 else "",
        }


@dataclass(kw_only=True)
class SuggestNoarch(LinterMessage, _AnyRecipeMessage):
    """
    `noarch` packages are strongly preferred when possible.
    See https://conda-forge.org/docs/maintainer/knowledge_base.html#noarch-builds.
    """

    kind = "hint"
    identifier = "R-041"
    added_in = "<3.56"
    message = (
        "Whenever possible python packages should use noarch. "
        "See https://conda-forge.org/docs/maintainer/knowledge_base.html#noarch-builds"
    )
    skippable = True


@dataclass(kw_only=True)
class ScriptShellcheckReport(LinterMessage):
    """
    This issue is raised when `shellcheck` is enabled and detects problems
    in your build `.sh` scripts.

    See https://www.shellcheck.net/wiki/ for details on the shellcheck error codes.
    """

    kind = "hint"
    identifier = "R-042"
    added_in = "<3.56"
    max_lines: ClassVar[int] = 50
    command: list[str] | None = None
    output_lines: list[str] | None = None
    path: str = "recipe/*.sh"
    skippable = True

    @property
    def message(self):
        # All files successfully scanned with some issues.
        joined_cmd = " ".join(self.command or ["shellcheck"])
        output_lines = self.output_lines or []
        lines = [
            "Whenever possible fix all shellcheck findings "
            f"('{joined_cmd} recipe/*.sh -f diff | git apply' helps)",
            "",
            "```text",
            *output_lines[: self.max_lines],
            "```",
        ]
        if len(output_lines) > self.max_lines:
            lines.append(
                "\nOutput restricted, there are "
                f"'{len(output_lines) - self.max_lines}' more lines."
            )
        return "\n".join(lines)

    @classmethod
    def examples(cls):
        return [
            cls(
                command=[
                    "shellcheck",
                    "--enable=all",
                    "--shell=bash",
                    "--exclude=SC2154",
                ],
                output_lines=[
                    "In ./recipe/build.sh line 337:",
                    "ln -sf $PREFIX/$f $PWD/$f",
                    "        ^-----^ SC2086 (info): Double quote to prevent globbing and word splitting.",
                    "                ^-- SC2086 (info): Double quote to prevent globbing and word splitting.",
                    "                ^--^ SC2086 (info): Double quote to prevent globbing and word splitting.",
                    "                        ^-- SC2086 (info): Double quote to prevent globbing and word splitting.",
                    "",
                    "Did you mean:",
                    '          ln -sf "$PREFIX"/"$f" "$PWD"/"$f"',
                ],
            )
        ]


@dataclass(kw_only=True)
class ScriptShellcheckFailure(LinterMessage):
    """
    This issue is raised when `shellcheck` is enabled but could not
    run successfully (something went wrong).
    """

    kind = "hint"
    identifier = "R-043"
    added_in = "<3.56"
    message = "There have been errors while scanning with shellcheck."
    path: str = "recipe/*.sh"


@dataclass(kw_only=True)
class LicenseSpdx(LinterMessage, _AnyRecipeMessage):
    """
    The `license` field must be a valid SPDX identifier.

    See the [SPDX License List](https://spdx.org/licenses/), as shipped by the
    `spdx-license-list-data` conda package.
    """

    kind = "hint"
    identifier = "R-044"
    added_in = "<3.56"
    message = (
        "License is not an SPDX identifier (or a custom LicenseRef) "
        "nor an SPDX license expression.\n\n"
        "Documentation on acceptable licenses can be found "
        "[conda-forge.org > Docs > Maintainer Documentation "
        "> Contributing packages > SPDX Identifiers and Expressions]"
        "(https://conda-forge.org/docs/maintainer/adding_pkgs.html#spdx-identifiers-and-expressions)."
    )


@dataclass(kw_only=True)
class InvalidLicenseException(LinterMessage, _AnyRecipeMessage):
    """
    The `license` field may accept some SPDX exception expressions, as controlled
    by the [SPDX exceptions list](https://spdx.org/licenses/exceptions-index.html),
    as shipped by the `spdx-license-list-data` conda package.
    """

    kind = "hint"
    identifier = "R-045"
    added_in = "<3.56"
    message = (
        "License exception is not an SPDX exception.\n\n"
        "Documentation on acceptable licenses can be found "
        "[conda-forge.org > Docs > Maintainer Documentation "
        "> Contributing packages > SPDX Identifiers and Expressions]"
        "(https://conda-forge.org/docs/maintainer/adding_pkgs.html#spdx-identifiers-and-expressions)."
    )


@dataclass(kw_only=True)
class PythonBuildBackendHost(LinterMessage, _AnyRecipeMessage):
    """
    `pip` needs a build backend to build a Python package from source.
    Look for the backend package in `requires` under `[build-system]` in the
    project's `pyproject.toml`. For example, if `build-backend` is `hatchling.build`,
    add `- hatchling` alongside `- pip` in the recipe's `requirements.host` list.
    """

    kind = "hint"
    identifier = "R-046"
    added_in = "<3.56"
    message = (
        "No recognized Python build backend found for `${package_name}`. "
        "Add the backend package alongside `pip` in the recipe's "
        "[`host` list under `requirements`]"
        "(https://conda-forge.org/docs/maintainer/adding_pkgs/#use-pip). "
        "Check `[build-system]` in the project's `pyproject.toml`. "
        "For projects that previously built with only `pip`, try adding `- setuptools`."
    )
    package_name: str
    skippable = True

    @classmethod
    def examples(cls) -> list[Self]:
        return [cls(package_name="example-package")]


@dataclass(kw_only=True)
class PythonMinPin(LinterMessage, _AnyRecipeMessage):
    """
    Python packages should depend on certain `>={min_version}` at runtime,
    but build and test against `{min_version}.*`.
    """

    kind = "hint"
    identifier = "R-047"
    added_in = "<3.56"
    message = (
        "`noarch: python` recipes should usually follow the syntax in "
        "our [documentation](https://conda-forge.org/docs/maintainer/knowledge_base/#noarch-python) "
        "for specifying the Python version.\n"
        "${recommendations}\n"
        "- If the package requires a newer Python version than the currently supported minimum "
        "version on `conda-forge`, you can override the `python_min` variable by adding a "
        "Jinja2 `set` statement at the top of your recipe (or using an equivalent `context` "
        "variable for v1 recipes)."
    )
    recommendations: list[tuple[str, str, str, str]]
    skippable = True

    def _render_attributes(self):
        recommendations = []
        for (
            report_section_name,
            section_desc,
            report_syntax,
            report_entry,
        ) in self.recommendations:
            recommendations.append(
                f"\n   - For the {report_section_name} section of {section_desc}, you "
                f"should usually use the pin {report_syntax} for the {report_entry} entry."
            )
        return {"recommendations": "".join(recommendations)}


@dataclass(kw_only=True)
class SpaceSeparatedSpecs(LinterMessage, _AnyRecipeMessage):
    """
    Prefer `name [version [build]]` match spec syntax.
    """

    kind = "hint"
    identifier = "R-048"
    added_in = "<3.56"
    message = (
        "${output} output has some malformed specs:\n"
        "${bad_specs_list}\n"
        "Requirement spec fields should match the syntax `name [version [build]]`"
        "to avoid known issues in conda-build. For example, instead of "
        "`name =version=build`, use `name version.* build`. "
        "There should be no spaces between version operators and versions either: "
        "`python >= 3.8` should be `python >=3.8`."
    )
    output: str
    bad_specs: dict[str, list[str]]

    def _render_attributes(self):
        bad_specs_list = []
        for req_type, specs in self.bad_specs.items():
            specs = [f"`{spec}`" for spec in specs]
            bad_specs_list.append(f"- In section {req_type}: {', '.join(specs)}")
        return {"output": self.output, "bad_specs_list": bad_specs_list}


@dataclass(kw_only=True)
class UsePip(LinterMessage, _AnyRecipeMessage):
    """
    Python packages should be built with `pip install ...`, not `python setup.py install`,
    which is deprecated.
    """

    kind = "hint"
    identifier = "R-049"
    added_in = "<3.56"
    message = (
        "Whenever possible python packages should use pip. "
        "See https://conda-forge.org/docs/maintainer/adding_pkgs.html#use-pip"
    )
    skippable = True


@dataclass(kw_only=True)
class LegacyPypiUrl(LinterMessage, _AnyRecipeMessage):
    """
    Grayskull and the conda-forge example recipe used to have pypi.io as a default,
    but the canonical URL is now files.pythonhosted.org.

    See https://github.com/conda-forge/staged-recipes/pull/27946.
    """

    kind = "hint"
    identifier = "R-050"
    added_in = "<3.56"
    message = (
        "PyPI default URL is now files.pythonhosted.org, and not pypi.io."
        " You may want to update the default source url."
    )


@dataclass(kw_only=True)
class DuplicateRecipes(LinterMessage, _AnyRecipeMessage):
    """
    If recipe folder contains both meta.yaml and recipe.yaml
    """

    kind = "lint"
    identifier = "R-051"
    added_in = "2026.6.14"
    message = (
        "Recipe folder contains both `meta.yaml` and `recipe.yaml`. "
        "Only one recipe file at a time is allowed."
    )


@dataclass(kw_only=True)
class RedundantPythonMin(LinterMessage, _AnyRecipeMessage):
    """
    conda-forge's global pinning already provides the `python_min` variable,
    so recipes should not redefine it to the same (or a lower) value. Doing so
    is redundant and unintentionally overrides platforms where the global
    default differs. Only override `python_min` when the package needs a
    higher floor than the global default.
    """

    kind = "hint"
    identifier = "R-052"
    added_in = "2026.8"
    message = (
        "The recipe sets `python_min` to ${value}, which is equal or lower "
        "than the default provided by conda-forge's global pinning. Please "
        "remove the redefinition."
    )
    value: str
    skippable = True

    @classmethod
    def examples(cls) -> list[Self]:
        return [cls(value="3.9")]


@dataclass(kw_only=True)
class Abi3MissingAbi3Audit(LinterMessage, _AnyRecipeMessage):
    """
    abi3 (Python version-independent) packages are built once against
    `python_min` but install on every later Python version. An extension
    module that accidentally links against non-abi3 CPython API therefore
    only fails at runtime, on a Python version the feedstock never tested.

    [`abi3audit`](https://github.com/pypa/abi3audit) checks the built
    extension modules against the declared abi3 level, so the problem is
    caught at build time instead.
    """

    kind = "hint"
    identifier = "R-053"
    added_in = "2026.8"
    message = (
        "This recipe builds a Python version-independent (abi3) package but "
        "does not run `abi3audit` in its tests. abi3 extension modules are "
        "built once and installed on every later Python, so accidental use of "
        "non-abi3 CPython API is only caught at runtime. Consider auditing the "
        "built extension modules, as in the "
        "[abi3 example recipe](https://github.com/conda-forge/"
        "python-abi3-feedstock/blob/main/recipe/example-recipe.yaml):\n"
        "```yaml\n"
        "tests:\n"
        "  - requirements:\n"
        "      run:\n"
        "        - abi3audit\n"
        "    script:\n"
        "      - if: unix\n"
        "        then: abi3audit $SP_DIR/mypackage.abi3.so -s -v "
        "--assume-minimum-abi3 ${{ python_min }}\n"
        "        else: abi3audit %SP_DIR%/mypackage.pyd -s -v "
        "--assume-minimum-abi3 ${{ python_min }}\n"
        "```"
    )
    skippable = True


@dataclass(kw_only=True)
class SourceHashEmptyFile(LinterMessage, _AnyRecipeMessage):
    """
    A source's checksum matches the checksum of an empty (zero-byte) file.
    This almost always indicates that the file was not actually downloaded
    when the checksum was computed -- for example because a redirect was
    not followed, or an error page was saved in place of the real archive
    -- rather than the source being intentionally empty.
    """

    kind = "lint"
    identifier = "R-054"
    added_in = "2026.12"
    message = (
        "The ${algorithm} checksum given for this source is the checksum "
        "of an empty file. This usually happens when the source was not "
        "downloaded correctly (e.g. a redirect was not followed, or an "
        "error page was saved instead of the real file). Please verify "
        "the URL and recompute the checksum from the actual downloaded "
        "file."
    )
    algorithm: str

    @classmethod
    def examples(cls) -> list[Self]:
        return [cls(algorithm="sha256")]


# endregion
# region Recipe v0


@dataclass(kw_only=True)
class FormattedSelectors(LinterMessage, _MetaYamlMessage):
    """
    Recipe format v0 (`meta.yaml`) supports the notion of line selectors
    as trailing comments:

    ```yaml
    build:
      skip: true  # [not win]
    ```

    These must be formatted with two spaces before the `#` symbol, followed
    by one space before the opening square bracket `[`, followed by no spaces.
    The closing bracket must not be surrounded by spaces either.
    """

    kind = "lint"
    identifier = "R0-001"
    added_in = "<3.56"
    message = (
        "Selectors are suggested to take a "
        "``<two spaces>#<one space>[<expression>]`` form."
        " See lines ${lines}"
    )
    lines: list[str]


@dataclass(kw_only=True)
class OldPythonSelectorsLint(LinterMessage, _MetaYamlMessage):
    """
    Recipe v0 selectors used to include one Python version selector
    per release, like `py27` for Python 2.7 and `py35` for Python 3.5.
    This was deprecated in favor of the `py` integer, which is preferred.
    """

    kind = "lint"
    identifier = "R0-002"
    added_in = "<3.56"
    message = (
        "Old-style Python selectors (py27, py35, etc) are only available "
        "for Python 2.7, 3.4, 3.5, and 3.6. Please use explicit comparisons "
        "with the integer ``py``, e.g. ``# [py==37]`` or ``# [py>=37]``. "
        "See lines ${lines}"
    )
    lines: list[str]


@dataclass(kw_only=True)
class OldPythonSelectorsHint(LinterMessage, _MetaYamlMessage):
    """
    Recipe v0 selectors (see [`R0-002`](#r0-002)) used to include one Python
    version selector per release, like `py27` for Python 2.7 and `py35` for Python 3.5.
    This was deprecated in favor of the `py` integer, which is preferred.
    """

    kind = "hint"
    identifier = "R0-003"
    added_in = "<3.56"
    message = (
        "Old-style Python selectors (py27, py34, py35, py36) are "
        "deprecated. Instead, consider using the int ``py``. For "
        "example: ``# [py>=36]``. See lines ${lines}"
    )
    lines: list[str]


@dataclass(kw_only=True)
class NoarchSelectorsV0(LinterMessage, _MetaYamlMessage):
    """
    Noarch packages are not generally compatible with v0 selectors
    """

    kind = "lint"
    identifier = "R0-004"
    added_in = "<3.56"
    message = (
        "`noarch` packages can't have ${skips}selectors. If "
        "the selectors are necessary, please remove "
        "`noarch: ${noarch}`, or selector on line ${line_number}:"
        "\n${line}"
    )
    noarch: str
    line_number: int
    line: str
    skips: bool = False
    skippable = True

    def _render_attributes(self):
        attrs = asdict(self)
        attrs["skips"] = "skips with " if self.skips else ""
        return attrs


@dataclass(kw_only=True)
class JinjaDefinitions(LinterMessage, _MetaYamlMessage):
    """
    In v0 recipes, Jinja definitions must follow a particular style.
    """

    kind = "lint"
    identifier = "R0-005"
    added_in = "<3.56"
    message = (
        "Jinja2 variable definitions are suggested to "
        "take a ``{%<one space>set<one space>"
        "<variable name><one space>=<one space>"
        "<expression><one space>%}`` form. See lines ${lines}"
    )
    lines: list[int]


@dataclass(kw_only=True)
class LegacyToolchain(LinterMessage, _MetaYamlMessage):
    """
    The `toolchain` package is deprecated. Use compilers as outlined in
    <https://conda-forge.org/docs/maintainer/knowledge_base.html#compilers>.
    """

    kind = "lint"
    identifier = "R0-006"
    added_in = "<3.56"
    message = (
        "Using toolchain directly in this manner is deprecated. Consider "
        "using the compilers outlined "
        "[conda-forge.org > Docs > Maintainer Documentation > "
        "Knowledge Base > Compilers]"
        "(https://conda-forge.org/docs/maintainer/knowledge_base.html#compilers)."
    )


@dataclass(kw_only=True)
class InvalidLicenseFamily(LinterMessage, _MetaYamlMessage):
    """
    conda-build checks for valid license families in v0 recipes.
    """

    kind = "lint"
    identifier = "R0-007"
    added_in = "<3.56"
    message = (
        "about/license_family '${license_family}' not allowed. "
        "Allowed families are ${allowed_license_families}."
    )
    allowed_license_families: list[str]
    license_family: str
    # This lint existed before 2026.9, but is introduced into the
    # LinterMessage framework in 2026.9.
    added_in = "2026.9"

    def _render_attributes(self):
        return {
            "allowed_license_families": ", ".join(self.allowed_license_families),
            "license_family": self.license_family,
        }


@dataclass(kw_only=True)
class SectionHasInvalidType(LinterMessage, _MetaYamlMessage):
    """
    The given section must be a dictionary, a list, or either.
    """

    kind = "lint"
    identifier = "R0-008"
    added_in = "<3.56"
    message = (
        'The "${name}" section was expected to be a ${allowed_types_formatted}, but '
        "got a ${section_type}."
    )
    name: str
    section_type: str
    allowed_types: list[str]
    # This lint existed before 2026.9, but is introduced into the
    # LinterMessage framework in 2026.9.
    added_in = "2026.9"

    def _render_attributes(self):
        if len(self.allowed_types) == 1:
            allowed_types_formatted = self.allowed_types[0]
        else:
            allowed_types_formatted = (
                ", ".join(self.allowed_types[:-1]) + " or a " + self.allowed_types[-1]
            )
        return {
            "name": self.name,
            "allowed_types_formatted": allowed_types_formatted,
            "section_type": self.section_type,
        }

    @classmethod
    def examples(cls) -> list[Self]:
        return [
            cls(name="build", section_type="str", allowed_types=["dictionary"]),
            cls(
                name="source", section_type="str", allowed_types=["dictionary", "list"]
            ),
            cls(name="outputs", section_type="dict", allowed_types=["list"]),
        ]


# endregion
# region Recipe v1


@dataclass(kw_only=True)
class NoCommentSelectors(LinterMessage, _RecipeYamlMessage):
    """
    Recipe v0 selectors (see [`R0-002`](#r0-002)) are not supported in v1 recipes.
    """

    kind = "lint"
    identifier = "R1-001"
    added_in = "<3.56"
    message = (
        "Selectors in comment form no longer work in v1 recipes. Instead,"
        " if / then / else maps must be used. See lines ${lines}."
    )
    lines: list[str]


@dataclass(kw_only=True)
class NoarchSelectorsV1(LinterMessage, _RecipeYamlMessage):
    """
    Noarch packages are not generally compatible with v1 conditional blocks.
    """

    kind = "lint"
    identifier = "R1-002"
    added_in = "<3.56"
    message = (
        "`noarch` packages can't have ${skips}selectors. If "
        "the selectors are necessary, please remove "
        "`noarch: ${noarch}`."
    )
    noarch: str
    skips: bool = False
    skippable = True

    def _render_attributes(self):
        return {"noarch": self.noarch, "skips": "skips with " if self.skips else ""}


@dataclass(kw_only=True)
class RattlerBldBat(LinterMessage, _RecipeYamlMessage):
    """
    `rattler-build` does not use `bld.bat` scripts, but `build.bat`.
    """

    kind = "hint"
    identifier = "R1-003"
    added_in = "<3.56"
    message = (
        "Found `bld.bat` in recipe directory, but this is a recipe v1 "
        "(rattler-build recipe). rattler-build uses `build.bat` instead of `bld.bat` "
        "for Windows builds. Consider renaming `bld.bat` to `build.bat`."
    )


@dataclass(kw_only=True)
class NoarchPythonTestLatest(LinterMessage, _RecipeYamlMessage):
    """
    `noarch: python` packages install on every Python version at or above
    `python_min`, so every `python` test must cover both ends of that range.
    A single version is fine when `python` in `run` has an upper bound, since
    that caps the test environment anyway.
    """

    kind = "lint"
    identifier = "R1-004"
    added_in = "2026.8"
    message = (
        "`noarch: python` packages install on every Python version at or "
        "above `python_min`, but at least one `python` test only runs against "
        "a single `python_version`. Test against both the minimum "
        "and a latest supported Python:\n\n"
        "```yaml\n"
        "tests:\n"
        "  - python:\n"
        "      python_version:\n"
        "        - ${{ python_min }}.*\n"
        "        # check any solveable python; usually latest...\n"
        '        - "*"\n'
        "        # ... or the latest closed python migration\n"
        "        # - ${{ python_check_max }}.*\n"
        "```"
    )
    skippable = True


@dataclass(kw_only=True)
class PythonVersionIndependentTestLatest(LinterMessage, _RecipeYamlMessage):
    """
    Python version-independent packages (e.g. `abi3`) are built once against
    `python_min` but should install on every Python version at or above it, so
    tests should cover both ends of that range.
    """

    kind = "hint"
    identifier = "R1-005"
    added_in = "2026.8"
    message = (
        "This package is Python version-independent (e.g. `abi3`): it is built "
        "once but installs on every Python version at or above `python_min`, "
        "yet a `python` test only runs against a single `python_version`. "
        "Consider testing against both the minimum and a latest supported "
        "Python:\n\n"
        "```yaml\n"
        "tests:\n"
        "  - python:\n"
        "      python_version:\n"
        "        - ${{ python_min }}.*\n"
        "        # check any solveable python; usually latest...\n"
        '        - "*"\n'
        "        # ... or the latest closed python migration\n"
        "        # - ${{ python_check_max }}.*\n"
        "```"
    )
    skippable = True


@dataclass(kw_only=True)
class RattlerSpdir(LinterMessage, _RecipeYamlMessage):
    """
    rattler-build defines `$SP_DIR` (the environment's site-packages
    directory, `%SP_DIR%` on Windows), so recipes no longer need to set it
    themselves or hardcode the path. Older abi3 recipes exported it manually
    as a workaround for it being undefined, or hardcoded a Windows path such
    as `%PREFIX%\\Lib\\site-packages`.
    """

    kind = "hint"
    identifier = "R1-006"
    added_in = "2026.8"
    message = (
        "This recipe handles the site-packages directory manually, either by "
        "defining `SP_DIR` itself or by hardcoding a path such as "
        "`%PREFIX%\\Lib\\site-packages`. rattler-build now defines `$SP_DIR` "
        "(`%SP_DIR%` on Windows), so the manual definition can be removed and "
        "hardcoded paths replaced with `$SP_DIR` / `%SP_DIR%`."
    )
    skippable = True


@dataclass(kw_only=True)
class Abi3CrossPythonRunExports(LinterMessage, _RecipeYamlMessage):
    """
    abi3 (Python version-independent) recipes used to carry a manual
    workaround for a rattler-build limitation: they ignored the `python`
    run-export coming from the `cross-python_<target_platform>` build
    dependency, which would otherwise pin the package to a single Python
    version and defeat the purpose of abi3.

    ```yaml
    requirements:
      ignore_run_exports:
        from_package:
          - cross-python_${{ target_platform }}
    ```

    Recent rattler-build filters this run-export automatically for abi3 /
    `build.python.version_independent` recipes (see
    prefix-dev/rattler-build#2252), so the manual `ignore_run_exports` entry
    is now redundant and should be removed.
    """

    kind = "hint"
    identifier = "R1-007"
    added_in = "2026.8"
    message = (
        "This recipe manually ignores the `python` run-export from "
        "`cross-python` via `ignore_run_exports`. This used to be required so "
        "that abi3 (Python version-independent) packages were not pinned to a "
        "single Python version. Recent rattler-build strips this run-export "
        "automatically for abi3 recipes, so the workaround is no longer needed "
        "and should be removed:\n"
        "```yaml\n"
        "requirements:\n"
        "  ignore_run_exports:\n"
        "    from_package:\n"
        "      - cross-python_${{ target_platform }}\n"
        "```"
    )
    skippable = True


@dataclass(kw_only=True)
class UnsupportedSchemaVersion(LinterMessage, _AnyRecipeMessage):
    """
    Recipe v1 (`recipe.yaml`) has a `schema_version` field that must be an integer.
    The recipe must use a supported schema version.
    """

    kind = "lint"
    identifier = "R1-008"
    message = "Unsupported recipe.yaml schema version ${schema_version}"
    schema_version: int
    # This lint existed before 2026.9, but is introduced into the
    # LinterMessage framework in 2026.9.
    added_in = "2026.9"


@dataclass(kw_only=True)
class MalformedSectionV1(LinterMessage, _RecipeYamlMessage):
    """
    A section has a shape the linter cannot read, so it was skipped.
    """

    kind = "lint"
    identifier = "R1-009"
    message = (
        "The `${section}` section is malformed: ${detail}. It was skipped, so the"
        " rest of the recipe was still linted, but rattler-build will not read it"
        " either."
    )
    section: str
    detail: str
    added_in = "2026.12"


@dataclass(kw_only=True)
class MissingSourceAttestations(LinterMessage, _RecipeYamlMessage):
    """
    Upstream sources published from PyPI or uploaded as GitHub release assets
    may have verifiable Sigstore provenance. Recording the expected publisher
    identity in `source.attestations.publishers` lets rattler-build verify
    source provenance during the build.

    This hint follows bundle discovery in the source-attestation CEP draft
    (https://github.com/conda/ceps/pull/168) and is emitted when a source URL is:

    - a PyPI file (`https://files.pythonhosted.org/...`, or `https://pypi.org`
      / `https://pypi.io` with a path starting with `/packages/`),
    - a GitHub release asset
      (`https://github.com/<owner>/<repo>/releases/download/<tag>/<asset>`),

    and `source.attestations` or the `publishers` list of an attestation entry
    is missing. Every attestation entry is verified independently by
    rattler-build, and entries without `publishers` accept any signer. GitHub's
    generated `/archive/...` source archives are not covered by release
    attestations and are skipped by this hint, as are `git` and `path` sources.
    The legacy `pypi.io` host may also be reported separately by `R-050`.

    The linter checks presence/shape only; it does not verify Sigstore bundles.
    Invalid `source.attestations` shapes on any URL source, and missing
    `bundle_url` where bundle discovery cannot derive a bundle, are reported
    separately by `R1-011`. It can be skipped independently of `R1-011` via
    `linter.skip` with `MissingSourceAttestations`.

    For PyPI sources, a pinned attestation block can be generated with:

        rattler-build generate-recipe pypi --add-attestations <package>

    For GitHub release assets, add the expected publisher manually, e.g.:

        source:
          url: ...
          sha256: ...
          attestations:
            publishers:
              - github:owner/repo
    """

    kind = "hint"
    identifier = "R1-010"
    added_in = "2026.12"
    skippable = True
    message = (
        "Source URL `${url}` is ${source_kind} with no "
        "`source.attestations.publishers` declared. ${guidance}"
    )
    url: str
    source_kind: Literal["pypi", "github"]

    def _render_attributes(self) -> dict[str, str]:
        attributes = asdict(self)
        if self.source_kind == "pypi":
            attributes["source_kind"] = "a PyPI download"
            attributes["guidance"] = (
                "Run `rattler-build generate-recipe pypi "
                "--add-attestations <package>` (replace `<package>` with the "
                "PyPI package name) to emit pinned attestation publishers."
            )
        else:
            attributes["source_kind"] = "a GitHub release asset"
            attributes["guidance"] = (
                "If upstream publishes a release attestation, record the "
                "expected publisher manually under "
                "`source.attestations.publishers` (e.g. `github:owner/repo`)."
            )
        return attributes

    @classmethod
    def examples(cls) -> list[Self]:
        return [
            cls(
                url="https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz",
                source_kind="pypi",
            ),
            cls(
                url="https://github.com/owner/repo/releases/download/v1.0.0/example-1.0.0.tar.gz",
                source_kind="github",
            ),
        ]


@dataclass(kw_only=True)
class InvalidSourceAttestations(LinterMessage, _RecipeYamlMessage):
    """
    The source-attestation CEP draft (https://github.com/conda/ceps/pull/168)
    requires `source.attestations` for URL sources to be either one attestation
    mapping or a non-empty list of attestation mappings.

    Each entry must have `bundle_url` (a non-empty string) and/or a non-empty
    `publishers` list. An empty `attestations` list is not allowed.

    This lint applies to any URL source that declares `attestations` (`git` and
    `path` sources do not take `attestations`). It also checks bundle discovery:
    when a source URL or mirror is not a PyPI file or GitHub release asset,
    every attestation entry needs a `bundle_url`, otherwise rattler-build fails
    at build time.

    The linter checks presence/shape only; rattler-build performs the full
    validation and Sigstore verification at build time. It can be skipped
    independently of `R1-010` via `linter.skip` with `InvalidSourceAttestations`.
    """

    kind = "lint"
    identifier = "R1-011"
    added_in = "2026.12"
    skippable = True
    message = (
        "Source URL `${url}` has invalid `source.attestations` metadata: " "${detail}."
    )
    url: str
    detail: str

    @classmethod
    def examples(cls) -> list[Self]:
        return [
            cls(
                url="https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz",
                detail="`attestations` is an empty list",
            ),
            cls(
                url="https://example.org/releases/example-1.0.0.tar.gz",
                detail=(
                    "`bundle_url` is required for every attestation entry "
                    "when a source URL (or mirror) is not a PyPI file or "
                    "GitHub release asset"
                ),
            ),
        ]


# endregion
