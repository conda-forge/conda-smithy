import copy
import json
import logging
import os
import sys
import time
from collections.abc import Generator, Mapping
from functools import lru_cache
from glob import glob
from inspect import cleandoc
from pathlib import Path
from textwrap import indent
from typing import Any, Optional

import github
import github.Auth
import github.Organization
import github.Team
import jsonschema
import requests
from conda_build.license_family import allowed_license_families
from conda_build.metadata import (
    ensure_valid_license_family,
)
from rattler_build_conda_compat import loader as rattler_loader
from ruamel.yaml.constructor import DuplicateKeyError

from conda_smithy.configure_feedstock import _read_forge_config
from conda_smithy.deprecations import deprecated
from conda_smithy.linter import conda_recipe_v1_linter
from conda_smithy.linter import messages as msg
from conda_smithy.linter.hints import (
    _hint_abi3_cross_python_run_exports,
    _hint_abi3_missing_abi3audit,
    _hint_check_spdx,
    _hint_dependency_pins,
    _hint_deprecated_environment_variables,
    _hint_legacy_pypi_url,
    _hint_license_files_missing_upstream,
    _hint_noarch_python_test_latest,
    _hint_noarch_python_use_python_min,
    _hint_os_version,
    _hint_pip_no_build_backend,
    _hint_pip_usage,
    _hint_python_version_independent_test_latest,
    _hint_rattler_build_bld_bat,
    _hint_rattler_build_sp_dir,
    _hint_redundant_python_min,
    _hint_shellcheck_usage,
    _hint_space_separated_specs,
    _hint_suggest_noarch,
)
from conda_smithy.linter.lints import (
    _lint_about_contents,
    _lint_build_section_should_be_before_run,
    _lint_build_section_should_have_a_number,
    _lint_check_usage_of_whls,
    _lint_feedstock_name,
    _lint_feedstock_name_not_end_with_feedstock,
    _lint_floats_quoted,
    _lint_go_licenses_are_bundled,
    _lint_invalid_workflow_settings,
    _lint_jinja_var_references,
    _lint_jinja_variables_definitions,
    _lint_legacy_usage_of_compilers,
    _lint_license_cannot_be_unknown,
    _lint_license_family_should_be_valid,
    _lint_license_should_not_have_license,
    _lint_no_comment_selectors,
    _lint_noarch,
    _lint_noarch_and_runtime_dependencies,
    _lint_non_noarch_builds,
    _lint_osx_pins,
    _lint_package_version,
    _lint_pin_subpackages,
    _lint_recipe_have_tests,
    _lint_recipe_is_abi3_bool,
    _lint_recipe_is_parsable,
    _lint_recipe_maintainers,
    _lint_recipe_v1_noarch_and_runtime_dependencies,
    _lint_require_lower_bound_on_python_version,
    _lint_rust_licenses_are_bundled,
    _lint_section_order,
    _lint_selectors_should_be_in_tidy_form,
    _lint_should_be_empty_line,
    _lint_single_space_in_pinned_requirements,
    _lint_sources_should_have_hash,
    _lint_stdlib,
    _lint_subheaders,
    _lint_usage_of_legacy_patterns,
    _lint_v1_malformed_sections,
)
from conda_smithy.linter.messages.base import LinterMessage
from conda_smithy.linter.utils import (
    CONDA_BUILD_TOOL,
    EXPECTED_SECTION_ORDER,
    RATTLER_BUILD_TOOL,
    _get_all_test_requirements,
    _get_section,
    _lint_recipe_name_str,
    find_local_config_file,
    flatten_v1_if_else,
    load_linter_toml_metadata,
    split_lints_hints,
)
from conda_smithy.utils import get_yaml, render_meta_yaml
from conda_smithy.validate_schema import validate_json_schema

NEEDED_FAMILIES = ["gpl", "bsd", "mit", "apache", "psf"]

LOGGER = logging.getLogger(__name__)

#: HTTP statuses that indicate a transient failure (rate limit / server error)
#: rather than a definitive answer about whether a maintainer exists.
_TRANSIENT_STATUS = frozenset({429, 500, 502, 503, 504})


def _get_feedstock_config(recipe_dir: Optional[str] = None) -> dict:
    feedstock_config_keys = {}
    if recipe_dir:
        feedstock_config_file = find_local_config_file(recipe_dir, "conda-forge.yml")
        if feedstock_config_file:
            with open(feedstock_config_file, encoding="utf-8") as fh:
                feedstock_config_keys = get_yaml().load(fh)

    return feedstock_config_keys


def _get_recipe_config_keys(recipe_dir: Optional[str] = None) -> dict:
    """
    This function maps the two different recipe config formats to their keys

    Currently, the content of variant.yaml files is not validated; the only
    relevant information in that case is whether the file has been found
    (i.e. the entry of the dict for "variant.yaml" is not None).
    """
    # mapping from possible filenames to their content; v1 recipes can use either format
    recipe_config_keys = {"conda_build_config.yaml": None, "variants.yaml": None}
    if recipe_dir:
        for config_filename in recipe_config_keys.copy().keys():
            config_file = find_local_config_file(recipe_dir, config_filename)
            if not config_file:
                # file not found, leave as None
                continue
            # otherwise, the file exists; content is definitely not None
            recipe_config_keys[config_filename] = {}
            # the linter currently does not analyze content of variants.yaml directly
            if config_filename == "conda_build_config.yaml":
                with open(config_file, encoding="utf-8") as fh:
                    fh_data = fh.read()
                    if fh_data:
                        recipe_config_keys[config_filename] = set(
                            get_yaml().load(fh_data).keys()
                        )

    return recipe_config_keys


def lintify_forge_yaml(recipe_dir: Optional[str] = None) -> (list, list):
    feedstock_config_keys = _get_feedstock_config(recipe_dir)
    # This is where we validate against the jsonschema and execute our custom validators.
    return validate_json_schema(feedstock_config_keys)


def lint_recipe(
    meta: Any,
    recipe_dir: Optional[str] = None,
    conda_forge: bool = False,
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    major_sections = list(meta.keys())
    feedstock_config_keys = _get_feedstock_config(recipe_dir)
    lints_to_skip = feedstock_config_keys.get("linter", {}).get("skip", [])

    # If the recipe_dir exists (no guarantee within this function),
    # find the recipe(s) within it.
    recipe_dir = recipe_dir or ""
    recipe_fname_v0 = os.path.join(recipe_dir, "meta.yaml")
    recipe_fname_v1 = os.path.join(recipe_dir, "recipe.yaml")
    recipe_fname = recipe_fname_v0 if recipe_version == 0 else recipe_fname_v1

    # irrespective of the expected recipe_version, lint if both recipe types are present
    if os.path.exists(recipe_fname_v0) and os.path.exists(recipe_fname_v1):
        yield msg.r.DuplicateRecipes()
        return

    if recipe_version == 1:
        schema_version = meta.get("schema_version", 1)
        if schema_version != 1:
            yield msg.r.UnsupportedSchemaVersion(schema_version=schema_version)
            return

    structured_lints = []
    sources_section = _get_section(meta, "source", structured_lints, recipe_version)
    build_section = _get_section(meta, "build", structured_lints, recipe_version)
    requirements_section = _get_section(
        meta, "requirements", structured_lints, recipe_version
    )
    build_requirements = requirements_section.get("build", [])
    run_reqs = requirements_section.get("run", [])
    if recipe_version == 1:
        test_section = _get_section(meta, "tests", structured_lints, recipe_version)
    else:
        test_section = _get_section(meta, "test", structured_lints, recipe_version)
    about_section = _get_section(meta, "about", structured_lints, recipe_version)
    extra_section = _get_section(meta, "extra", structured_lints, recipe_version)
    package_section = _get_section(meta, "package", structured_lints, recipe_version)
    outputs_section = _get_section(meta, "outputs", structured_lints, recipe_version)
    yield from structured_lints

    recipe_dirname = os.path.basename(recipe_dir) if recipe_dir else "recipe"
    is_staged_recipes = recipe_dirname != "recipe"

    # 0: Top level keys should be expected
    unexpected_sections = []
    if recipe_version == 0:
        expected_keys = EXPECTED_SECTION_ORDER
    else:
        expected_keys = (
            conda_recipe_v1_linter.EXPECTED_MULTIPLE_OUTPUT_SECTION_ORDER
            if "outputs" in major_sections
            else conda_recipe_v1_linter.EXPECTED_SINGLE_OUTPUT_SECTION_ORDER
        )

    for section in major_sections:
        if section not in expected_keys:
            yield msg.r.UnexpectedSection(section=section)
            unexpected_sections.append(section)

    for section in unexpected_sections:
        major_sections.remove(section)

    # 1: Top level keys in recipe file should have a specific order.
    yield from _lint_section_order(major_sections, recipe_version)

    # 2: The about section should have a home, license and summary.
    yield from _lint_about_contents(about_section, recipe_version)

    # 3a: The recipe should have some maintainers.
    # 3b: Maintainers should be a list
    yield from _lint_recipe_maintainers(
        extra_section,
    )

    # 3c: feedstock-name should not end with "-feedstock"
    yield from _lint_feedstock_name_not_end_with_feedstock(
        extra_section,
    )

    # 4: The recipe should have some tests.
    yield from _lint_recipe_have_tests(
        recipe_dir,
        test_section,
        outputs_section,
        recipe_version,
    )

    # 5: License cannot be 'unknown.'
    yield from _lint_license_cannot_be_unknown(
        about_section,
    )

    # 6: Selectors should be in a tidy form.
    if recipe_version == 0:
        # v1 does not have selectors in comments form
        yield from _lint_selectors_should_be_in_tidy_form(
            recipe_fname,
        )

    # 6a: Comment-style selectors must not be used in v1 recipes.
    if recipe_version == 1:
        yield from _lint_no_comment_selectors(
            recipe_fname,
        )

    # 7: The build section should have a build number.
    yield from _lint_build_section_should_have_a_number(
        build_section,
    )

    # 8: The build section should be before the run section in requirements.
    yield from _lint_build_section_should_be_before_run(
        requirements_section,
    )

    # 9: Files downloaded should have a hash.
    yield from _lint_sources_should_have_hash(
        sources_section,
    )

    # 10: License should not include the word 'license'.
    yield from _lint_license_should_not_have_license(
        about_section,
    )

    # 11: There should be one empty line at the end of the file.
    yield from _lint_should_be_empty_line(
        recipe_fname,
    )

    # 12: License family must be valid (conda-build checks for that)
    # we skip it for v1 builds as it will validate it
    # See more: https://prefix-dev.github.io/rattler-build/latest/reference/recipe_file/#about-section
    if recipe_version == 0:
        try:
            ensure_valid_license_family(meta)
        except RuntimeError:
            yield msg.r.InvalidLicenseFamily(
                license_family=meta["about"].get("license_family", ""),
                allowed_license_families=allowed_license_families,
            )

    # 12a: License family must be valid (conda-build checks for that)
    license = about_section.get("license", "").lower()
    yield from _lint_license_family_should_be_valid(
        about_section, license, NEEDED_FAMILIES, recipe_version
    )

    # 13: Check that the recipe name is valid
    recipe_name = (
        conda_recipe_v1_linter.get_recipe_name(meta)
        if recipe_version == 1
        else package_section.get("name", "").strip()
    )
    yield from _lint_recipe_name_str(recipe_name, recipe_version=recipe_version)

    # 13b: Report v1 sections that had to be skipped for their shape
    if recipe_version == 1:
        yield from _lint_v1_malformed_sections(meta)

    # 14: Run conda-forge specific lints
    if conda_forge:
        yield from _run_conda_forge_specific(
            meta,
            recipe_dir,
            recipe_version=recipe_version,
            feedstock_config=feedstock_config_keys,
        )

    # 15: Check if we are using legacy patterns
    yield from _lint_usage_of_legacy_patterns(
        requirements_section,
    )

    # 16: Subheaders should be in the allowed subheadings
    if recipe_version == 0:
        yield from _lint_subheaders(
            major_sections,
            meta,
        )

    # 17: Validate noarch
    noarch_value = build_section.get("noarch")
    yield from _lint_noarch(noarch_value, recipe_version, meta)

    # Interlude: load recipe config
    recipe_config_keys = _get_recipe_config_keys(recipe_dir)

    # 18: noarch doesn't work with selectors for runtime dependencies
    noarch_platforms = len(feedstock_config_keys.get("noarch_platforms", [])) > 1
    if "lint_noarch_selectors" not in lints_to_skip:
        if recipe_version == 1:
            raw_requirements_section = meta.get("requirements", {})
            yield from _lint_recipe_v1_noarch_and_runtime_dependencies(
                noarch_value,
                raw_requirements_section,
                build_section,
                noarch_platforms,
                meta,
                recipe_config_keys["conda_build_config.yaml"],
            )
        else:
            yield from _lint_noarch_and_runtime_dependencies(
                noarch_value,
                recipe_fname,
                feedstock_config_keys,
                recipe_config_keys["conda_build_config.yaml"],
            )

    # 19: check version
    if recipe_version == 1:
        yield from conda_recipe_v1_linter._lint_package_version(
            meta,
        )
    else:
        yield from _lint_package_version(
            package_section,
        )

    # 20: Jinja2 variable definitions should be nice.
    yield from _lint_jinja_variables_definitions(
        recipe_fname,
    )

    # 21: Legacy usage of compilers
    yield from _lint_legacy_usage_of_compilers(
        build_requirements,
    )

    # 22: Single space in pinned requirements
    yield from _lint_single_space_in_pinned_requirements(
        requirements_section, recipe_version
    )

    # 23: non noarch builds shouldn't use version constraints on python and r-base
    yield from _lint_non_noarch_builds(
        requirements_section,
        outputs_section,
        build_section,
        noarch_value,
        recipe_version,
    )

    # 24: jinja2 variable references should be {{<one space>var<one space>}}
    yield from _lint_jinja_var_references(recipe_fname, recipe_version=recipe_version)

    # 25: require a lower bound on python version
    yield from _lint_require_lower_bound_on_python_version(
        run_reqs,
        outputs_section,
        noarch_value,
    )

    # 26: pin_subpackage is for subpackages and pin_compatible is for
    # non-subpackages of the recipe. Contact @carterbox for troubleshooting
    # this lint.
    yield from _lint_pin_subpackages(
        meta,
        outputs_section,
        package_section,
        recipe_version=recipe_version,
    )

    # 27: Check usage of whl files as a source
    if "lint_check_usage_of_whls" not in lints_to_skip:
        yield from _lint_check_usage_of_whls(
            recipe_fname,
            noarch_value,
        )

    # 28: Check that Rust licenses are bundled.
    yield from _lint_rust_licenses_are_bundled(
        recipe_name, build_requirements, recipe_version=recipe_version
    )

    # 29: Check that go licenses are bundled.
    yield from _lint_go_licenses_are_bundled(
        recipe_name, build_requirements, recipe_version=recipe_version
    )

    # 30: two configuration files present
    if sum(v is not None for v in recipe_config_keys.values()) > 1:
        yield msg.rv.MoreThanOneConfigFile()

    # 31: stdlib-related lints
    if "lint_stdlib" not in lints_to_skip:
        for config_fn in recipe_config_keys.keys():
            yield from _lint_stdlib(
                meta,
                requirements_section,
                recipe_dir,
                config_fn,
                # the version of the config file does not change the version of the recipe
                recipe_version=recipe_version,
            )

    # 32: floats should be quoted
    yield from _lint_floats_quoted(meta, recipe_version=recipe_version)

    # hints
    # 1: suggest pip
    yield from _hint_pip_usage(
        build_section,
    )

    # 2: suggest python noarch (skip on feedstocks)
    raw_requirements_section = meta.get("requirements", {})
    yield from _hint_suggest_noarch(
        noarch_value,
        build_requirements,
        raw_requirements_section,
        is_staged_recipes,
        conda_forge,
        recipe_fname,
        recipe_version=recipe_version,
    )

    # 3: suggest fixing all recipe/*.sh shellcheck findings
    yield from _hint_shellcheck_usage(
        recipe_dir, feedstock_config=feedstock_config_keys
    )

    # 4: Check for SPDX
    yield from _hint_check_spdx(
        about_section,
    )

    # 5: yield from _hint pypi.io -> files.pythonhosted.org
    yield from _hint_legacy_pypi_url(
        sources_section,
    )

    # 6: warn of `name =version=build` specs, suggest `name version build`
    # see https://github.com/conda/conda-build/issues/5571#issuecomment-2604505922
    if recipe_version == 0:
        yield from _hint_space_separated_specs(
            requirements_section,
            test_section,
            outputs_section,
        )

    # 7. check for obsolete os_version
    if "hint_os_version" not in lints_to_skip:
        yield from _hint_os_version(
            feedstock_config_keys,
        )

    # 8. check for bld.bat with rattler-build
    yield from _hint_rattler_build_bld_bat(recipe_dir, recipe_version)


@deprecated(
    "2026.11",
    "2027.2",
    addendum="Please use 'conda_smithy.lint_recipe.lint_recipe' instead.",
)
def lintify_meta_yaml(
    meta: Any,
    recipe_dir: Optional[str] = None,
    conda_forge: bool = False,
    recipe_version: int = 0,
) -> tuple[list[str], list[str]]:
    lints, hints = split_lints_hints(
        lint_recipe(meta, recipe_dir, conda_forge, recipe_version)
    )
    return tuple([x.as_string() for x in msgs] for msgs in (lints, hints))


# the two functions here allow the cache to refresh
# if some changes the value of os.environ["GH_TOKEN"]
# in the same Python process
@lru_cache(maxsize=1)
def _cached_gh_with_token(token: str) -> github.Github:
    return github.Github(auth=github.Auth.Token(token))


def _cached_gh() -> github.Github:
    return _cached_gh_with_token(os.environ["GH_TOKEN"])


def _head_with_retries(url: str, *, retries: int = 4) -> Optional[requests.Response]:
    """HEAD a URL, retrying transient/rate-limit statuses with backoff.

    Returns the last response received, or ``None`` if every attempt raised a
    network error. Redirects are not followed so the status code reflects the
    exact URL requested.
    """
    backoff = 1.0
    resp = None
    for attempt in range(retries):
        try:
            resp = requests.head(url, allow_redirects=False, timeout=30)
        except requests.RequestException as exc:
            LOGGER.warning(
                "HEAD %s failed (attempt %d/%d): %r",
                url,
                attempt + 1,
                retries,
                exc,
            )
            resp = None
        else:
            if resp.status_code not in _TRANSIENT_STATUS:
                return resp
            LOGGER.warning(
                "HEAD %s -> %d (attempt %d/%d), retrying",
                url,
                resp.status_code,
                attempt + 1,
                retries,
            )
        if attempt < retries - 1:
            time.sleep(backoff)
            backoff *= 2
    return resp


def _maintainer_exists(maintainer: str) -> Optional[bool]:
    """Check if a maintainer exists on GitHub.

    Returns ``True`` if the maintainer is a known GitHub user, ``False`` if they
    are definitively absent (no such account, or the username was renamed), and
    ``None`` if the check could not be completed due to a transient error (rate
    limit, server error, network failure) so callers can surface a hint instead
    of a false-positive lint.
    """
    if "GH_TOKEN" in os.environ:
        # use a token if we have one
        gh = _cached_gh()
        try:
            gh.get_user(maintainer)
            is_user = True
        except github.UnknownObjectException:
            is_user = False
        except github.GithubException as exc:
            # rate limit / server error / etc. - undetermined
            LOGGER.warning(
                "Could not confirm maintainer %r exists: %r", maintainer, exc
            )
            return None

        # for w/e reason, the user endpoint returns an entry for orgs
        # however the org endpoint does not return an entry for users
        # so we have to check both
        try:
            gh.get_organization(maintainer)
            is_org = True
        except github.UnknownObjectException:
            is_org = False
        except github.GithubException as exc:
            LOGGER.warning(
                "Could not confirm maintainer %r exists: %r", maintainer, exc
            )
            return None

        return is_user and not is_org
    else:
        # this API request has no token and so has a restrictive rate limit
        # return (
        #     requests.get(
        #         f"https://api.github.com/users/{maintainer}"
        #     ).status_code
        #     == 200
        # )
        # so we check two public URLs instead.
        # 1. github.com/<maintainer>?tab=repositories - this URL works for all users and all orgs
        # 2. https://github.com/orgs/<maintainer>/teams - this URL only works for
        #    orgs so we make sure it fails
        # we do not allow redirects to ensure we get the correct status code
        # for the specific URL we requested
        req_profile = _head_with_retries(f"https://github.com/{maintainer}")
        # Undetermined: network failure or a persistent rate-limit/5xx.
        if req_profile is None or req_profile.status_code in _TRANSIENT_STATUS:
            LOGGER.warning(
                "Could not confirm maintainer %r exists (status=%s)",
                maintainer,
                None if req_profile is None else req_profile.status_code,
            )
            return None
        # 200 -> exists; 404 or a 3xx redirect (renamed/invalid username) -> absent
        if req_profile.status_code != 200:
            return False
        # The account exists; make sure it is a user and not an org/team.
        req_org = _head_with_retries(f"https://github.com/orgs/{maintainer}/teams")
        if req_org is None or req_org.status_code in _TRANSIENT_STATUS:
            LOGGER.warning(
                "Could not confirm maintainer %r is a user (org status=%s)",
                maintainer,
                None if req_org is None else req_org.status_code,
            )
            return None
        is_org = req_org.status_code < 400
        return not is_org


@lru_cache(maxsize=1)
def _cached_gh_org(org: str) -> github.Organization.Organization:
    return _cached_gh().get_organization(org)


@lru_cache(maxsize=1)
def _cached_gh_team(org: str, team: str) -> github.Team.Team:
    return _cached_gh_org(org).get_team_by_slug(team)


def _team_exists(org_team: str) -> Optional[bool]:
    """Check if a team exists on GitHub.

    Returns ``True`` if the team exists, ``False`` if it does not, and ``None``
    if the check could not be completed (no token available, or a transient
    GitHub error).
    """
    if "GH_TOKEN" in os.environ:
        _res = org_team.split("/", 1)
        if len(_res) != 2:
            return False
        org, team = _res
        try:
            _cached_gh_team(org, team)
        except github.UnknownObjectException:
            return False
        except github.GithubException as exc:
            LOGGER.warning("Could not confirm team %r exists: %r", org_team, exc)
            return None
        return True
    else:
        # we cannot check without a token, so assume it exists to avoid
        # emitting a hint for every team on the unauthenticated linting path
        return True


@lru_cache(maxsize=32)
def _cached_upstream_top_level_files(token: str, repo: str) -> tuple[str, ...]:
    # only successful listings get cached; errors propagate
    contents = _cached_gh_with_token(token).get_repo(repo, lazy=True).get_contents("")
    if not isinstance(contents, list):
        contents = [contents]
    return tuple(c.name for c in contents if c.type == "file")


def _upstream_top_level_files(repo: str) -> Optional[tuple[str, ...]]:
    """List the top-level file names of a GitHub repository's default branch.

    Returns ``None`` if the listing could not be fetched (no token available,
    repository not found, or a transient GitHub error).
    """
    if "GH_TOKEN" not in os.environ:
        return None
    try:
        return _cached_upstream_top_level_files(os.environ["GH_TOKEN"], repo)
    except github.UnknownObjectException:
        return None
    except (github.GithubException, requests.RequestException) as exc:
        LOGGER.warning("Could not list files of upstream repo %r: %r", repo, exc)
        return None


def _run_conda_forge_specific(
    meta, recipe_dir, recipe_version: int = 0, feedstock_config=None
) -> Generator[LinterMessage]:
    if recipe_version == 1:
        recipe_fname = os.path.join(recipe_dir or "", "recipe.yaml")
    else:
        recipe_fname = os.path.join(recipe_dir or "", "meta.yaml")

    if feedstock_config is None:
        feedstock_config = _get_feedstock_config(recipe_dir)
    lints_to_skip = feedstock_config.get("linter", {}).get("skip", [])

    # Retrieve sections from meta
    structured_lints = []
    package_section = _get_section(
        meta, "package", structured_lints, recipe_version=recipe_version
    )
    extra_section = _get_section(
        meta, "extra", structured_lints, recipe_version=recipe_version
    )
    requirements_section = _get_section(
        meta, "requirements", structured_lints, recipe_version=recipe_version
    )
    outputs_section = _get_section(
        meta, "outputs", structured_lints, recipe_version=recipe_version
    )

    build_section = _get_section(meta, "build", structured_lints, recipe_version)
    noarch_value = build_section.get("noarch")
    test_section = _get_section(
        meta,
        "tests" if recipe_version == 1 else "test",
        structured_lints,
        recipe_version,
    )
    test_reqs = _get_all_test_requirements(meta, structured_lints, recipe_version)
    yield from structured_lints

    # Fetch list of recipe maintainers
    maintainers = extra_section.get("recipe-maintainers", [])

    recipe_dirname = os.path.basename(recipe_dir) if recipe_dir else "recipe"
    if recipe_version == 1:
        recipe_name = conda_recipe_v1_linter.get_recipe_name(meta)
    else:
        recipe_name = package_section.get("name", "").strip()
    is_staged_recipes = recipe_dirname != "recipe"

    # 1: Check that the recipe does not exist in conda-forge or bioconda
    # moved to staged-recipes directly

    # 2: Check that the recipe maintainers exists:
    for maintainer in maintainers:
        if "/" in maintainer:
            exists = _team_exists(maintainer)
        else:
            exists = _maintainer_exists(maintainer)
        if exists is False:
            yield msg.cf.MaintainerMissing(maintainer=maintainer, path=recipe_fname)
        elif exists is None:
            # the existence check could not be completed (e.g. GitHub rate
            # limit); fail the lint and ask for it to be retried rather than
            # risk a false-positive or false-negative
            yield msg.cf.InconclusiveMaintainerCheck(
                maintainer=maintainer, path=recipe_fname
            )

    # 3: if the recipe dir is inside the example dir
    # moved to staged-recipes directly

    # 4: Do not delete example recipe
    # removed in favor of direct check in staged-recipes CI

    # 5: Package-specific hints
    # (e.g. do not depend on matplotlib, only matplotlib-base)
    # we use a copy here since the += below modifies the original list
    build_reqs = copy.deepcopy(requirements_section.get("build") or [])
    host_reqs = copy.deepcopy(requirements_section.get("host") or [])
    run_reqs = copy.deepcopy(requirements_section.get("run") or [])
    for out in outputs_section:
        if recipe_version == 1:
            output_requirements = rattler_loader.load_all_requirements(out)
            build_reqs += output_requirements.get("build") or []
            host_reqs += output_requirements.get("host") or []
            run_reqs += output_requirements.get("run") or []
        else:
            _req = out.get("requirements") or {}
            if isinstance(_req, Mapping):
                build_reqs += _req.get("build") or []
                host_reqs += _req.get("host") or []
                run_reqs += _req.get("run") or []
            else:
                run_reqs += _req

    specific_hints = (load_linter_toml_metadata() or {}).get("hints", {})
    all_reqs = build_reqs + host_reqs + run_reqs
    if recipe_version == 1:
        all_reqs = flatten_v1_if_else(all_reqs)

    req_hints = []
    for rq in all_reqs:
        # A malformed conditional can flatten to None or to a mapping.
        if not isinstance(rq, str):
            continue
        dep = rq.split(" ")[0].strip()
        dep_hint = specific_hints.get(dep)
        if dep_hint:
            msg.cf.PackageToAvoid(
                package_hint=dep_hint, path=recipe_fname
            ).append_if_absent(req_hints, as_string=False)
    yield from req_hints

    # 6: Check if all listed maintainers have commented:
    # moved to staged recipes directly

    # 7: Ensure that the recipe has some .ci_support files
    if not is_staged_recipes and recipe_dir is not None:
        ci_support_files = glob(os.path.join(recipe_dir, "..", ".ci_support", "*.yaml"))
        if not ci_support_files:
            yield msg.cf.NoVariantConfigs()
    else:
        ci_support_files = []

    # 8: Ensure the recipe specifies a Python build backend if needed
    if "hint_pip_no_build_backend" not in lints_to_skip:
        host_or_build_reqs = (requirements_section.get("host") or []) or (
            requirements_section.get("build") or []
        )
        if recipe_version == 1:
            host_or_build_reqs = flatten_v1_if_else(host_or_build_reqs)
        yield from _hint_pip_no_build_backend(host_or_build_reqs, recipe_name)
        for out in outputs_section:
            if recipe_version == 1:
                output_requirements = rattler_loader.load_all_requirements(out)
                build_reqs = output_requirements.get("build") or []
                host_reqs = output_requirements.get("host") or []
            else:
                _req = out.get("requirements") or {}
                if isinstance(_req, Mapping):
                    build_reqs = _req.get("build") or []
                    host_reqs = _req.get("host") or []
                else:
                    build_reqs = []
                    host_reqs = []

            name = out.get("name", "").strip()
            yield from _hint_pip_no_build_backend(host_reqs or build_reqs, name)

    # 9: No duplicates in conda-forge.yml
    if (
        not is_staged_recipes
        and recipe_dir is not None
        and os.path.exists(
            cfyml_pth := os.path.join(recipe_dir, "..", "conda-forge.yml")
        )
    ):
        try:
            with open(cfyml_pth, encoding="utf-8") as fh:
                get_yaml(allow_duplicate_keys=False).load(fh)
        except DuplicateKeyError:
            yield msg.fc.NoDuplicateKeys()

    # 10: check for proper noarch python syntax
    if "hint_python_min" not in lints_to_skip:
        yield from _hint_noarch_python_use_python_min(
            requirements_section.get("host") or [],
            requirements_section.get("run") or [],
            test_reqs,
            outputs_section,
            noarch_value,
            recipe_version,
        )

    # 10b: noarch python recipes should test the minimum AND latest python
    if "hint_noarch_python_test_latest" not in lints_to_skip and recipe_version == 1:
        yield from _hint_noarch_python_test_latest(
            test_section,
            requirements_section.get("run") or [],
            outputs_section,
            noarch_value,
            recipe_version,
        )

    # 10c: python version-independent (abi3) recipes should test latest too
    if (
        "hint_python_version_independent_test_latest" not in lints_to_skip
        and recipe_version == 1
    ):
        yield from _hint_python_version_independent_test_latest(
            test_section,
            requirements_section.get("run") or [],
            outputs_section,
            build_section,
            recipe_version,
        )

    # 10d: abi3 recipes no longer need the manual cross-python
    # `ignore_run_exports` workaround; rattler-build handles it natively
    if (
        "hint_abi3_cross_python_run_exports" not in lints_to_skip
        and recipe_version == 1
    ):
        yield from _hint_abi3_cross_python_run_exports(
            requirements_section,
            outputs_section,
            build_section,
            recipe_version,
        )

    # 10e: abi3 recipes should verify their extension modules with abi3audit
    if "hint_abi3_missing_abi3audit" not in lints_to_skip:
        yield from _hint_abi3_missing_abi3audit(
            test_section,
            outputs_section,
            build_section,
            requirements_section,
            recipe_version,
        )

    # 10f: license_file should cover the license files upstream ships
    if "hint_license_files_missing_upstream" not in lints_to_skip:
        yield from _hint_license_files_missing_upstream(
            _get_section(meta, "about", [], recipe_version),
            _get_section(meta, "source", [], recipe_version),
            outputs_section,
            _upstream_top_level_files,
        )

    if os.path.exists(recipe_fname):
        with open(recipe_fname, encoding="utf-8") as fh:
            recipe_text = fh.read()

        # 11: ensure we can parse the recipe
        yield from _lint_recipe_is_parsable(
            recipe_text,
            recipe_version=recipe_version,
        )

        # 11b: redefining python_min to the global pinning default is redundant
        if "hint_redundant_python_min" not in lints_to_skip:
            yield from _hint_redundant_python_min(
                meta,
                recipe_text,
                recipe_version,
            )

        # 12: ensure is_abi3 is boolean
        yield from _lint_recipe_is_abi3_bool(
            recipe_text,
        )

        # 12b: defining SP_DIR is an obsolete rattler-build workaround
        if "hint_rattler_build_sp_dir" not in lints_to_skip:
            yield from _hint_rattler_build_sp_dir(
                recipe_text,
                recipe_version,
            )

    # 13: no empty conda_build_config.yaml files
    cbc_pth = os.path.join(recipe_dir or "", "conda_build_config.yaml")
    if os.path.exists(cbc_pth):
        with open(cbc_pth, encoding="utf-8") as fh:
            data = fh.read()
        if not data or not data.strip():
            yield msg.cf.NoEmptyVariantsFile(path=cbc_pth)

    # 14: incorrect configuration on osx for c_stdlib_version, MACOSX_SDK_VERSION etc.
    # get recipe config files (we don't care about the content, only if it's non-None)
    recipe_config_keys = _get_recipe_config_keys(recipe_dir)
    for config_fn, content in recipe_config_keys.items():
        if content is not None:
            yield from _lint_osx_pins(recipe_dir, config_fn, recipe_version)

    # 15: Do not allow custom Github Actions workflows
    gha_workflows_dir = Path(recipe_dir or "", "..", ".github", "workflows")
    gha_workflows = [
        *gha_workflows_dir.glob("*.yml"),
        *gha_workflows_dir.glob("*.yaml"),
    ]
    if gha_workflows and (
        len(gha_workflows) > 1 or gha_workflows[0].name != "conda-build.yml"
    ):
        yield msg.cf.NoCustomGhaWorkflows(path=f"{gha_workflows}/*.yaml")

    # 16: Check for requirements overriding dependency pins
    yield from _hint_dependency_pins(
        requirements_section, outputs_section, ci_support_files, recipe_version
    )

    # 17: Check for deprecated conda-forge.yml variables (that cannot be caught
    # via the schema)
    yield from _hint_deprecated_environment_variables(feedstock_config)

    # 18: Check for invalid values in workflow_settings in conda-forge.yml
    yield from _lint_invalid_workflow_settings(feedstock_config)

    # 19: Check for missing feedstock-name (if necessary).
    yield from _lint_feedstock_name(meta, feedstock_config, recipe_version, recipe_dir)


def _format_validation_msg(error: jsonschema.ValidationError):
    """Use the data on the validation error to generate improved reporting.

    If available, get the help URL from the first level of the JSON path:

        $(.top_level_key.2nd_level_key)
    """
    help_url = "https://conda-forge.org/docs/maintainer/conda_forge_yml"
    path = error.json_path.split(".")
    descriptionless_schema = {}
    subschema_text = ""

    if error.schema:
        descriptionless_schema = {
            k: v for (k, v) in error.schema.items() if k != "description"
        }

    if len(path) > 1:
        help_url += f"""/#{path[1].split("[")[0].replace("_", "-")}"""
        subschema_text = json.dumps(descriptionless_schema, indent=2)

    return cleandoc(f"""
        In conda-forge.yml: [`{error.json_path}`]({help_url}) `=` `{error.instance}`.
{indent(error.message, " " * 12 + "> ")}
            <details>
            <summary>Schema</summary>

            ```json
{indent(subschema_text, " " * 12)}
            ```

            </details>
        """)


@deprecated(
    "2026.11",
    "2027.2",
    addendum="Please use 'conda_smithy.lint_recipe.lint_recipe(conda_forge=true)' instead.",
)
def run_conda_forge_specific(
    meta, recipe_dir, lints, hints, recipe_version: int = 0, feedstock_config=None
):
    lints_list, hints_list = split_lints_hints(
        _run_conda_forge_specific(meta, recipe_dir, recipe_version, feedstock_config)
    )
    lints.extend(x.as_string() for x in lints_list)
    hints.extend(x.as_string() for x in hints_list)


def find_recipe_directory(
    recipe_dir: str,
    feedstock_dir: Optional[str],
) -> tuple[str, str]:
    """Find recipe directory and build tool"""

    recipe_dir = os.path.abspath(recipe_dir)
    build_tool = CONDA_BUILD_TOOL

    # The logic below:
    # 1. If `--feedstock-dir` is not specified, try looking for `recipe.yaml`
    #    or `meta.yaml` in the specified recipe directory.
    # 2. If there is none, look for `conda-forge.yml` -- perhaps the user
    #    passed feedstock directory instead.  In that case, obtain
    #    the recipe directory from `conda-forge.yml`.

    if feedstock_dir is None:
        if os.path.exists(os.path.join(recipe_dir, "recipe.yaml")):
            return (recipe_dir, RATTLER_BUILD_TOOL)
        elif os.path.exists(os.path.join(recipe_dir, "meta.yaml")):
            return (recipe_dir, CONDA_BUILD_TOOL)
        elif os.path.exists(os.path.join(recipe_dir, "conda-forge.yml")):
            # passthrough to the feedstock_dir logic below
            feedstock_dir = recipe_dir
            recipe_dir = None

    if feedstock_dir is not None:
        feedstock_dir = os.path.abspath(feedstock_dir)
        forge_config = _read_forge_config(feedstock_dir)
        if forge_config.get("conda_build_tool", "") == RATTLER_BUILD_TOOL:
            build_tool = RATTLER_BUILD_TOOL
        if recipe_dir is None:
            recipe_dir = os.path.join(
                feedstock_dir, forge_config.get("recipe_dir", "recipe")
            )

    return (recipe_dir, build_tool)


def main(recipe_dir, conda_forge=False, return_hints=False, feedstock_dir=None):
    recipe_dir, build_tool = find_recipe_directory(recipe_dir, feedstock_dir)

    if build_tool == RATTLER_BUILD_TOOL:
        recipe_file = os.path.join(recipe_dir, "recipe.yaml")
    else:
        recipe_file = os.path.join(recipe_dir, "meta.yaml")

    if not os.path.exists(recipe_file):
        raise OSError(f"No recipe file found in {recipe_dir}")

    if build_tool == CONDA_BUILD_TOOL:
        with open(recipe_file, encoding="utf-8") as fh:
            content = render_meta_yaml("".join(fh))
            meta = get_yaml().load(content)
    else:
        # we have to preserve the string quoting information for properly
        # rendering the context section of the recipe
        yl = get_yaml(preserve_quotes=True)
        with open(recipe_file, encoding="utf-8") as fp:
            meta = yl.load(fp.read())

    recipe_version = 1 if build_tool == RATTLER_BUILD_TOOL else 0

    # this call to lint the confa-forge.yml has to come before the
    # actual recipe linter is called
    # rattler-build-conda-compat
    # is setting a global option to force yaml to be parsed as a string
    # see https://github.com/prefix-dev/rattler-build-conda-compat/issues/88
    validation_errors, validation_hints = lintify_forge_yaml(recipe_dir=recipe_dir)

    lints, hints = split_lints_hints(
        lint_recipe(meta, recipe_dir, conda_forge, recipe_version=recipe_version)
    )

    results = [x.as_string() for x in lints]
    results.extend([_format_validation_msg(err) for err in validation_errors])

    if return_hints:
        hint_strings = [x.as_string() for x in hints]
        hint_strings.extend(validation_hints)
        return results, hint_strings
    else:
        return results


if __name__ == "__main__":
    # This block is supposed to help debug how the rendered version
    # of the linter bot would look like in Github. Taken from
    # https://github.com/conda-forge/conda-forge-webservices/blob/747f75659/conda_forge_webservices/linting.py#L138C1-L146C72
    rel_path = sys.argv[1]
    lints, hints = main(rel_path, False, True)
    messages = []
    if lints:
        all_pass = False
        messages.append(
            "\nFor **{}**:\n\n{}".format(
                rel_path, "\n".join(f"* ❌ {lint}" for lint in lints)
            )
        )
    if hints:
        messages.append(
            "\nFor **{}**:\n\n{}".format(
                rel_path, "\n".join(f"* ℹ️ {hint}" for hint in hints)
            )
        )

    print(*messages, sep="\n")
