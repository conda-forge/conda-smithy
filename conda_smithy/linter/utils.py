from __future__ import annotations

import copy
import inspect
import logging
import os
import re
import time
import tomllib
from collections.abc import Generator, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache, wraps
from glob import glob
from typing import Any, Optional, Union

import requests
from conda.models.version import InvalidVersionSpec, VersionOrder
from conda_build.config import Config
from conda_build.metadata import (
    FIELDS as _CONDA_BUILD_FIELDS,
)
from conda_build.metadata import get_selectors, select_lines
from rattler_build_conda_compat import loader as rattler_loader
from rattler_build_conda_compat.recipe_sources import get_all_sources
from requests.exceptions import Timeout

from conda_smithy.deprecations import deprecated
from conda_smithy.linter import messages as msg
from conda_smithy.linter.messages.base import LinterMessage
from conda_smithy.utils import get_yaml

logger = logging.getLogger(__name__)

FIELDS = copy.deepcopy(_CONDA_BUILD_FIELDS)

# Just in case 'extra' moves into conda_build
if "extra" not in FIELDS.keys():
    FIELDS["extra"] = {}

FIELDS["extra"]["recipe-maintainers"] = ()
FIELDS["extra"]["feedstock-name"] = ""

EXPECTED_SECTION_ORDER = [
    "package",
    "source",
    "build",
    "requirements",
    "test",
    "app",
    "outputs",
    "about",
    "extra",
]

REQUIREMENTS_ORDER = ["build", "host", "run"]

TEST_KEYS = {"imports", "commands"}
TEST_FILES = ["run_test.py", "run_test.sh", "run_test.bat", "run_test.pl"]


sel_pat = re.compile(r"(.+?)\s*(#.*)?\[([^\[\]]+)\](?(2).*)$")
jinja_pat = re.compile(r"\s*\{%\s*(set)\s+[^\s]+\s*=\s*[^\s]+\s*%\}")
JINJA_VAR_PAT = re.compile(r"{{(.*?)}}")

CONDA_BUILD_TOOL = "conda-build"
RATTLER_BUILD_TOOL = "rattler-build"

VALID_PYTHON_BUILD_BACKENDS = [
    "setuptools",
    "flit",
    "flit-core",
    "hatchling",
    "poetry",
    "poetry-core",
    "pdm-backend",
    "pdm-pep517",
    "pymsbuild",
    "meson-python",
    "scikit-build-core",
    "sphinx-theme-builder",
    "maturin",
    "jupyter_packaging",
    "whey",
    "uv-build",
    "pbr",
]


@dataclass(kw_only=True)
class LinterContext:
    """Object holding recipe information for linters to use"""

    meta: dict[Any, Any]
    recipe_dir: str | None
    feedstock_config: Any
    recipe_version: int

    # TODO: replace with cached properties once we no longer yield lints
    # while getting them
    sources_section: dict[Any, Any]


class LegacyLints(StrEnum):
    LINT_CHECK_USAGE_OF_WHLS = "lint_check_usage_of_whls"
    LINT_NOARCH_SELECTORS = "lint_noarch_selectors"
    LINT_STDLIB = "lint_stdlib"
    HINT_OS_VERSION = "hint_os_version"
    HINT_PIP_NO_BUILD_BACKEND = "hint_pip_no_build_backend"
    HINT_PYTHON_MIN = "hint_python_min"
    HINT_NOARCH_PYTHON_TEST_LATEST = "hint_noarch_python_test_latest"
    HINT_PYTHON_VERSION_INDEPENDENT_TEST_LATEST = (
        "hint_python_version_independent_test_latest"
    )
    HINT_ABI3_CROSS_PYTHON_RUN_EXPORTS = "hint_abi3_cross_python_run_exports"
    HINT_ABI3_MISSING_ABI3AUDIT = "hint_abi3_missing_abi3audit"
    HINT_REDUNDANT_PYTHON_MIN = "hint_redundant_python_min"
    HINT_RATTLER_BUILD_SP_DIR = "hint_rattler_build_sp_dir"


LEGACY_LINT_MAPPING = {
    LegacyLints.LINT_CHECK_USAGE_OF_WHLS: (
        "CompiledWheelsNotAllowed",
        "PureWheelsNotAllowedNoarch",
        "PureWheelsNotAllowed",
    ),
    LegacyLints.LINT_NOARCH_SELECTORS: (
        "NoarchSelectorsV0",
        "NoarchSelectorsV1",
    ),
    LegacyLints.LINT_STDLIB: (
        "StdlibJinja",
        "StdlibSysroot",
        "StdlibMacos",
    ),
    LegacyLints.HINT_OS_VERSION: ("OsVersionLower",),
    LegacyLints.HINT_PIP_NO_BUILD_BACKEND: ("PythonBuildBackendHost",),
    LegacyLints.HINT_PYTHON_MIN: ("PythonMinPin",),
    LegacyLints.HINT_NOARCH_PYTHON_TEST_LATEST: ("NoarchPythonTestLatest",),
    LegacyLints.HINT_PYTHON_VERSION_INDEPENDENT_TEST_LATEST: (
        "PythonVersionIndependentTestLatest",
    ),
    LegacyLints.HINT_ABI3_CROSS_PYTHON_RUN_EXPORTS: ("Abi3CrossPythonRunExports",),
    LegacyLints.HINT_ABI3_MISSING_ABI3AUDIT: ("Abi3MissingAbi3Audit",),
    LegacyLints.HINT_REDUNDANT_PYTHON_MIN: ("RedundantPythonMin",),
    LegacyLints.HINT_RATTLER_BUILD_SP_DIR: ("RattlerSpdir",),
}


# TODO: Remove structured_lints arg here and below, once we have proper schema check in place.
def _get_section(
    parent: dict,
    name: str,
    structured_lints: list[LinterMessage],
    recipe_version: int = 0,
) -> dict:
    if recipe_version == 0:
        return _get_meta_section(parent, name, structured_lints)
    elif recipe_version == 1:
        return get_recipe_v1_section(parent, name)
    else:
        raise ValueError(f"Unknown recipe version: {recipe_version}")


@deprecated(
    "2026.11",
    "2027.2",
    addendum="Internal utility function.",
)
def get_section(parent, name, lints, recipe_version: int = 0) -> dict:
    structured_lints = []
    ret = _get_section(parent, name, structured_lints, recipe_version)
    lints.extend(x.as_string() for x in structured_lints)
    return ret


def _get_meta_section(
    parent: dict, name: str, structured_lints: list[LinterMessage]
) -> dict:
    if name == "source":
        return _get_list_section(parent, name, structured_lints, allow_single=True)
    elif name == "outputs":
        return _get_list_section(parent, name, structured_lints)

    section = parent.get(name, {})
    if not isinstance(section, Mapping):
        structured_lints.append(
            msg.r.SectionHasInvalidType(
                name=name,
                section_type=type(section).__name__,
                allowed_types=["dictionary"],
            )
        )
        section = {}
    return section


@deprecated(
    "2026.11",
    "2027.2",
    addendum="Internal utility function.",
)
def get_meta_section(parent, name, lints):
    structured_lints = []
    ret = _get_meta_section(parent, name, structured_lints)
    lints.extend(x.as_string() for x in structured_lints)
    return ret


def get_recipe_v1_section(meta, name) -> Union[dict, list[dict]]:
    if name == "requirements":
        return rattler_loader.load_all_requirements(meta)
    elif name == "tests":
        return rattler_loader.load_all_tests(meta)
    elif name == "source":
        sources = get_all_sources(meta)
        return list(sources)

    return meta.get(name, {})


def _get_list_section(
    parent: dict,
    name: str,
    structured_lints: list[LinterMessage],
    allow_single: bool = False,
) -> list:
    section = parent.get(name, [])
    if allow_single and isinstance(section, Mapping):
        return [section]
    elif isinstance(section, Sequence) and not isinstance(section, str):
        return section
    else:
        section_type = f"{type(section).__module__}.{type(section).__name__}"
        structured_lints.append(
            msg.r.SectionHasInvalidType(
                name=name,
                section_type=section_type,
                allowed_types=["dictionary", "list"] if allow_single else ["list"],
            )
        )
        return [{}]


@deprecated(
    "2026.11",
    "2027.2",
    addendum="Internal utility function.",
)
def get_list_section(parent, name, lints, allow_single=False):
    structured_lints = []
    ret = _get_list_section(parent, name, structured_lints, allow_single)
    lints.extend(x.as_string() for x in structured_lints)
    return ret


def find_local_config_file(recipe_dir: str, filename: str) -> Optional[str]:
    # support
    # 1. feedstocks
    # 2. staged-recipes with custom conda-forge.yaml in recipe
    # 3. staged-recipes
    found_filesname = (
        glob(os.path.join(recipe_dir, filename))
        or glob(
            os.path.join(recipe_dir, "..", filename),
        )
        or glob(
            os.path.join(recipe_dir, "..", "..", filename),
        )
    )

    return found_filesname[0] if found_filesname else None


def is_selector_line(
    line, allow_platforms=False, allow_keys=set(), only_in_comment=False
):
    # Using the same pattern defined in conda-build (metadata.py),
    # we identify selectors.
    line = line.rstrip()
    if line.lstrip().startswith("#"):
        # Don't bother with comment only lines
        return False
    m = sel_pat.match(line)
    if m:
        if only_in_comment and not m.group(2):
            return False
        nouns = {w for w in m.group(3).split() if w not in ("not", "and", "or")}
        allowed_nouns = (
            {"win", "linux", "osx", "unix"} if allow_platforms else set()
        ) | allow_keys

        if nouns.issubset(allowed_nouns):
            # the selector only contains (a boolean chain of) platform selectors
            # and/or keys from the conda_build_config.yaml
            return False
        else:
            return True
    return False


def is_jinja_line(line):
    line = line.rstrip()
    m = jinja_pat.match(line)
    if m:
        return True
    return False


def selector_lines(lines, only_in_comment=False):
    for i, line in enumerate(lines):
        if is_selector_line(line, only_in_comment=only_in_comment):
            yield line, i


def jinja_lines(lines):
    for i, line in enumerate(lines):
        if is_jinja_line(line):
            yield line, i


def _lint_recipe_name_str(
    recipe_name: str, recipe_version: int
) -> Generator[LinterMessage]:
    # Avoid false positives if the recipe is using variables
    # from conda_build_config.yaml.
    # https://github.com/conda-forge/conda-smithy/issues/2224
    if recipe_version == 1 and "${{" in recipe_name:
        return
    if re.match(r"^[a-z0-9_\-.]+$", recipe_name) is None:
        yield msg.r.InvalidPackageName()


# TODO: when we remove deprecated lint functions, let's redo this into a single lint.
def _lint_package_version_str(version: Optional[str]) -> Generator[LinterMessage]:
    if version is None:
        yield msg.r.MissingVersion()

    ver = str(version)

    if "${{" in ver:
        # version is templatised. skip the lint
        return

    try:
        VersionOrder(ver)
    except InvalidVersionSpec as e:
        yield msg.r.InvalidVersion(version=ver, error=str(e))


PINNING_FEEDSTOCK_RAW = (
    "https://raw.githubusercontent.com/conda-forge/conda-forge-pinning-feedstock/main"
)


# cache size should be >= number of urls in use; old epochs are never needed again
@lru_cache(maxsize=5)
def _try_fetch_url_content(url: str, epoch_hour: int) -> Optional[str]:
    """private helper for _try_fetch_url_content_cached"""
    try:
        payload = requests.get(url, timeout=5)
    except Timeout:
        return None
    if payload.status_code != 200:
        # too bad, but not important enough to throw an error;
        # linter will rerun on the next commit anyway
        return None
    return payload.content.decode("utf-8")


def _try_fetch_url_content_cached(url: str) -> Optional[str]:
    """self-limited to update only once per hour"""
    epoch_hour = int(time.time() / 3600)  # time.time() is in seconds
    return _try_fetch_url_content(url, epoch_hour)


def load_linter_toml_metadata():
    url = f"{PINNING_FEEDSTOCK_RAW}/recipe/linter_hints/hints.toml"
    if (hints_toml_str := _try_fetch_url_content_cached(url)) is None:
        return None
    return tomllib.loads(hints_toml_str)


def _try_get_global_pinning_yaml() -> Optional[str]:
    """conda-forge's global pinning file, or None if it cannot be fetched."""
    url = f"{PINNING_FEEDSTOCK_RAW}/recipe/conda_build_config.yaml"
    return _try_fetch_url_content_cached(url)


def get_global_pinning_python_min() -> Optional[str]:
    """The default `python_min` from conda-forge's global pinning, as a
    string, or None if it cannot be fetched."""
    if (pinning_yaml := _try_get_global_pinning_yaml()) is None:
        return None
    python_min = get_yaml().load(pinning_yaml).get("python_min")
    if isinstance(python_min, Sequence) and not isinstance(python_min, str):
        # the first entry is the default; later entries are platform
        # exceptions gated by selector comments (e.g. win-arm64)
        python_min = python_min[0] if python_min else None
    return str(python_min) if python_min is not None else None


def _get_selector_namespace(subdir: str) -> dict[str, Any]:
    """Selector namespace for `subdir`, e.g. `win-arm64`."""
    platform, arch = subdir.split("-", 1)
    return get_selectors(Config(host_platform=platform, host_arch=arch))


def _drop_empty_values(variant_config: Any) -> dict[str, Any]:
    if not isinstance(variant_config, Mapping):
        return {}
    # keys whose values were all removed by selectors are loaded as None
    return {k: v for k, v in variant_config.items() if v is not None}


def _try_load_recipe_config_for_subdir(
    recipe_config_file: str, subdir: str
) -> Optional[dict[str, Any]]:
    """Variant config of `recipe/{conda_build_config,variants}.yaml` with the
    selectors evaluated for `subdir`, or None if the file cannot be parsed.

    As in conda-build, variant keys used in selectors count as False."""
    namespace = _get_selector_namespace(subdir)
    try:
        if os.path.basename(recipe_config_file) == "variants.yaml":
            return rattler_loader.parse_recipe_config_file(
                recipe_config_file, namespace, allow_missing_selector=True
            )
        with open(recipe_config_file, encoding="utf-8") as fh:
            text = fh.read()
        content = get_yaml().load(
            select_lines(text, namespace, variants_in_place=False)
        )
        return _drop_empty_values(content)
    except Exception as e:
        logger.debug("Could not evaluate %s for %s: %r", recipe_config_file, subdir, e)
        return None


def _try_get_global_pinning_for_subdir(subdir: str) -> Optional[dict[str, Any]]:
    """conda-forge's global pinning with the selectors evaluated for
    `subdir`, or None if it cannot be fetched."""
    if (pinning_yaml := _try_get_global_pinning_yaml()) is None:
        return None
    namespace = _get_selector_namespace(subdir)
    return _drop_empty_values(
        get_yaml().load(select_lines(pinning_yaml, namespace, variants_in_place=False))
    )


def flatten_v1_if_else(requirements: list[str | dict] | str) -> list[str]:
    flattened_requirements = []
    for req in requirements:
        if isinstance(req, Mapping):
            # A mapping that is not an `if`/`then` conditional, or one whose `then`
            # is missing, is malformed. Skip it so the rest of the recipe still gets
            # linted; raising here loses every other lint for the whole recipe.
            if "then" not in req:
                continue
            then = req["then"]
            flattened_requirements.extend(
                flatten_v1_if_else(then) if isinstance(then, list) else [then]
            )
            otherwise = req.get("else", [])
            flattened_requirements.extend(
                flatten_v1_if_else(otherwise)
                if isinstance(otherwise, list)
                else [otherwise]
            )
        elif req is not None:
            # A conditional that resolves to nothing (an `if` with no `then`) is
            # rendered as None. The declared return type is list[str], so drop it
            # here rather than letting every consumer guard against None.
            flattened_requirements.append(req)
    return flattened_requirements


def _python_tests_cover_latest(tests_section, run_reqs):
    """Whether ``tests.*.python`` include a "latest" Python.

    Checking ``python_min`` is handled separately.
    """
    for req in flatten_v1_if_else(run_reqs or []):
        if isinstance(req, str) and req.strip().split()[0] == "python" and "<" in req:
            return True

    for test in tests_section or []:
        if not isinstance(test, Mapping) or "python" not in test:
            continue
        python_version = test["python"].get("python_version", [])
        if isinstance(python_version, str):
            python_version = [python_version]
        if len(set(flatten_v1_if_else(python_version))) < 2:
            return False
        if all("python_min" in pv for pv in python_version):
            return False
    return True


def _get_all_test_requirements(
    meta: dict, structured_lints: list[LinterMessage], recipe_version: int
) -> list[str]:
    if recipe_version == 1:
        test_section = _get_section(meta, "tests", structured_lints, recipe_version)
        test_reqs = []
        for test_element in test_section:
            # `tests` written as a mapping, or an entry written as a bare string,
            # both iterate to something without `.get`. Skip rather than raise.
            if not isinstance(test_element, Mapping):
                continue
            test_reqs += (test_element.get("requirements") or {}).get("run") or []

            python_element = test_element.get("python")
            if isinstance(python_element, Mapping):
                py_version = python_element.get("python_version")

                if isinstance(py_version, str):
                    py_version = [py_version]

                if isinstance(py_version, list):
                    test_reqs += [f"python {pv}" for pv in py_version]
                else:
                    test_reqs.append("python")
    else:
        test_section = _get_section(meta, "test", structured_lints, recipe_version)
        test_reqs = test_section.get("requires") or []
    return test_reqs


@deprecated(
    "2026.11",
    "2027.2",
    addendum="Internal utility function.",
)
def get_all_test_requirements(
    meta: dict, lints: list[str], recipe_version: int
) -> list[str]:
    structured_lints = []
    ret = _get_all_test_requirements(meta, structured_lints, recipe_version)
    lints.extend(x.as_string() for x in structured_lints)
    return ret


def get_version_independent(
    build_section: dict[str, Any], language: str, recipe_version: int
) -> bool:
    version_independent = False
    if language == "python":
        if recipe_version == 1:
            version_independent = build_section.get(language, {}).get(
                "version_independent", False
            )
        else:
            version_independent = build_section.get(
                f"{language}_version_independent", False
            )
    return version_independent


def split_lints_hints(
    lints_and_hints: Iterable[LinterMessage],
) -> tuple[list[LinterMessage], list[LinterMessage]]:
    """Split an iterable of ``LinterMessage``s into lists of lints and hints"""
    lints = []
    hints = []
    for lint_or_hint in lints_and_hints:
        if lint_or_hint.kind == "lint":
            lints.append(lint_or_hint)
        elif lint_or_hint.kind == "hint":
            hints.append(lint_or_hint)
        else:
            assert False, f"{lint_or_hint} neither lint or hint"
    return lints, hints


def _wrap_lint(
    func, *, lints: bool = True, hints: bool = False, args_after_lints_hints: int = 0
):
    @deprecated(
        "2026.11",
        "2027.2",
        prefix=f"{func.__module__}.{func.__qualname__.lstrip('_')}",
        addendum="Please use 'conda_smithy.lint_recipe.lint_recipe' to get all the lints and hints for a recipe.",
    )
    @wraps(func)
    def wrapper(*args, **kwargs):
        # Determine the position where "hints" used to be based on the total
        # number of positional arguments.
        wrapped_sig = inspect.signature(func)
        params = list(wrapped_sig.parameters.values())
        assert all(
            param.kind in (param.POSITIONAL_ONLY, param.POSITIONAL_OR_KEYWORD)
            for param in params
        )
        lints_pos = len(params) - args_after_lints_hints
        if hints:
            params.insert(
                lints_pos,
                inspect.Parameter(
                    "hints",
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                    annotation=list[str],
                ),
            )
        if lints:
            params.insert(
                lints_pos,
                inspect.Parameter(
                    "lints",
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                    annotation=list[str],
                ),
            )
        legacy_sig = wrapped_sig.replace(parameters=params)
        bound_args = legacy_sig.bind(*args, **kwargs)
        if lints:
            lints_list = bound_args.arguments.pop("lints")
        if hints:
            hints_list = bound_args.arguments.pop("hints")
        lints_found, hints_found = split_lints_hints(
            func(*bound_args.args, **bound_args.kwargs)
        )
        if lints:
            lints_list.extend(x.as_string() for x in lints_found)
        if hints:
            hints_list.extend(x.as_string() for x in hints_found)

    return wrapper


def _wrap_hint(func, *, args_after_hints: int = 0):
    return _wrap_lint(
        func, lints=False, hints=True, args_after_lints_hints=args_after_hints
    )


def convert_legacy_lints(lints_to_skip: list[str]) -> Generator[str, None, None]:
    """Replace legacy ``linter.skip`` values with new ones"""
    for x in lints_to_skip:
        replacements = LEGACY_LINT_MAPPING.get(x)
        if replacements is not None:
            yield msg.fc.LegacyLinterSkip(legacy_value=x, replacement=replacements)
            yield from replacements
        else:
            yield x


def filter_lints(
    lints: Iterable[LinterMessage], lints_to_skip: list[str]
) -> Generator[LinterMessage, None, None]:
    """Remove ``LinterMessage`` classes listed in ``lints_to_skip``"""
    lints_to_skip = list(convert_legacy_lints(lints_to_skip))
    for x in lints:
        if not x.skippable or x.__class__.__name__ not in lints_to_skip:
            yield x
