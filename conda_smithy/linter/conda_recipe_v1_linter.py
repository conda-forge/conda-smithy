from __future__ import annotations

import os
import re
from collections.abc import Generator
from typing import Any, Optional

from rattler_build_conda_compat.jinja.jinja import (
    RecipeWithContext,
    render_recipe_with_context,
)
from rattler_build_conda_compat.outputs import is_staging_output

from conda_smithy.deprecations import deprecated
from conda_smithy.linter import messages as msg
from conda_smithy.linter.messages.base import LinterMessage
from conda_smithy.linter.utils import (
    _find_rattler_build,
    _lint_package_version_str,
    _lint_recipe_name_str,
    _rattler_build_unknown_field_error,
    _wrap_hint,
    _wrap_lint,
    flatten_v1_if_else,
)

REQUIREMENTS_ORDER = ["build", "host", "run"]

EXPECTED_SINGLE_OUTPUT_SECTION_ORDER = [
    "schema_version",
    "context",
    "package",
    "source",
    "build",
    "requirements",
    "tests",
    "about",
    "extra",
]

EXPECTED_MULTIPLE_OUTPUT_SECTION_ORDER = [
    "schema_version",
    "context",
    "recipe",
    "source",
    "build",
    "tests",
    "outputs",
    "about",
    "extra",
]
JINJA_VAR_PAT = re.compile(r"\${{(.*?)}}")


def _lint_recipe_tests(
    recipe_dir: Optional[str],
    test_section: list[dict[str, Any]],
    outputs_section: list[dict[str, Any]],
) -> list[LinterMessage]:
    if not test_section:
        if not outputs_section:
            yield msg.r.RequiredTests()
        else:
            has_outputs_test = False
            no_test_hints = []
            for output in outputs_section:
                if is_staging_output(output):
                    # Staging outputs produce no artifact and have no `tests:`.
                    continue
                o_test_section = output.get("tests", [])
                if o_test_section:
                    has_outputs_test = True
                else:
                    no_test_hints.append(
                        msg.r.RecommendedTests(
                            output=output.get("package", {}).get("name", "???")
                        )
                    )
            if has_outputs_test:
                yield from no_test_hints
            else:
                yield msg.r.RequiredTests()


def _hint_noarch_usage(
    build_section: dict[str, Any],
    requirement_section: dict[str, Any],
) -> Generator[LinterMessage]:
    # An `if`/`then` conditional is valid here, so flatten it rather than
    # reading it raw: a mapping has no `startswith` and the hint raised.
    build_reqs = flatten_v1_if_else(requirement_section.get("build") or [])
    if (
        build_reqs
        and not any(
            [
                b.startswith("${{") and ("compiler('c')" in b or 'compiler("c")' in b)
                for b in build_reqs
            ]
        )
        and ("pip" in build_reqs)
    ):
        no_arch_possible = True
        if "skip" in build_section:
            no_arch_possible = False

        for _, section_requirements in requirement_section.items():
            if any(
                isinstance(requirement, dict)
                for requirement in section_requirements or []
            ):
                no_arch_possible = False
                break

        if no_arch_possible:
            yield msg.r.SuggestNoarch()


def get_recipe_name(recipe_content: RecipeWithContext) -> str:
    rendered_context_recipe = render_recipe_with_context(recipe_content)
    package_name = rendered_context_recipe.get("package", {}).get("name", "").strip()
    recipe_name = rendered_context_recipe.get("recipe", {}).get("name", "").strip()
    return package_name or recipe_name


def get_recipe_version(recipe_content: RecipeWithContext) -> Optional[str]:
    rendered_context_recipe = render_recipe_with_context(recipe_content)
    package_version = rendered_context_recipe.get("package", {}).get("version")
    recipe_version = rendered_context_recipe.get("recipe", {}).get("version")

    if package_version is not None:
        return str(package_version).strip()
    if recipe_version is not None:
        return str(recipe_version).strip()
    return None


@deprecated(
    "2026.11",
    "2027.2",
    addendum="Please use 'conda_smithy.lint_recipe.lint_recipe' to get all the lints and hints for a recipe.",
)
def lint_recipe_name(
    recipe_content: RecipeWithContext,
    lints: list[str],
) -> str | None:
    name = get_recipe_name(recipe_content)
    lints.extend(x.as_string() for x in _lint_recipe_name_str(name, recipe_version=1))
    return name


def _lint_package_version(
    recipe_content: RecipeWithContext,
) -> Generator[LinterMessage]:
    version = get_recipe_version(recipe_content)
    yield from _lint_package_version_str(version)


def _lint_usage_of_selectors_for_noarch(
    noarch_value: str,
    requirements_section: dict[str, Any],
    build_section: dict[str, Any],
    noarch_platforms: bool,
    conda_build_config_keys: Optional[set[str]] = None,
) -> Generator[LinterMessage]:
    # cbc keys select a variant, not a platform, so allow them too. v0 has done
    # this since gh-1843. See gh-2337.
    allowed_nouns = ({"win", "linux", "osx", "unix"} if noarch_platforms else set()) | (
        conda_build_config_keys or set()
    )

    for section in requirements_section:
        section_requirements = requirements_section[section]

        if not section_requirements:
            continue

        has_bad_selector = False

        if any(isinstance(req, dict) for req in section_requirements):
            for req in section_requirements:
                if not isinstance(req, dict):
                    continue
                if section in ("host", "run") and "if" in req:
                    if_selectors = {
                        selector
                        for selector in req["if"].split()
                        if selector not in ("not", "and", "or")
                    }
                    if if_selectors.issubset(allowed_nouns):
                        continue
                    has_bad_selector = True
                    break
                if not noarch_platforms:
                    has_bad_selector = True
                    break

            if has_bad_selector:
                yield msg.r.NoarchSelectorsV1(noarch=noarch_value)
                break

    if "skip" in build_section:
        yield msg.r.NoarchSelectorsV1(noarch=noarch_value, skips=True)


def _lint_recipe_renders_with_rattler_build(
    recipe_dir: Optional[str],
) -> Generator[LinterMessage]:
    """
    Render the recipe with `rattler-build build --render-only` and report it
    if rattler-build rejects a field that none of our own checks inspect
    (e.g. a typo'd key such as `run_constraint` in gh-2445).
    """
    if not recipe_dir:
        return
    recipe_fname = os.path.join(recipe_dir, "recipe.yaml")
    if not os.path.exists(recipe_fname):
        return

    executable = _find_rattler_build()
    if executable is None:
        yield msg.r.RattlerBuildNotFound()
        return

    detail = _rattler_build_unknown_field_error(executable, recipe_dir)
    if detail:
        yield msg.r.RattlerBuildUnknownField(detail=detail)


lint_recipe_tests = _wrap_lint(_lint_recipe_tests, hints=True)
hint_noarch_usage = _wrap_hint(_hint_noarch_usage)
# TODO: lint_package_name
lint_package_version = _wrap_lint(_lint_package_version)
lint_usage_of_selectors_for_noarch = _wrap_lint(
    _lint_usage_of_selectors_for_noarch, args_after_lints_hints=1
)
