from __future__ import annotations

import itertools
import logging
import os
import re
import tempfile
from collections.abc import Generator, Mapping, Sequence
from typing import Any, Literal, Optional
from urllib.parse import urlsplit

from conda.models.version import VersionOrder
from rattler_build_conda_compat.jinja.jinja import render_recipe_with_context
from rattler_build_conda_compat.loader import parse_recipe_config_file
from ruamel.yaml import CommentedSeq

from conda_smithy.configure_feedstock import ALL_PLATFORMS
from conda_smithy.deprecations import deprecated
from conda_smithy.feedstock_io import get_repo
from conda_smithy.linter import conda_recipe_v1_linter
from conda_smithy.linter import messages as msg
from conda_smithy.linter.messages.base import LinterMessage
from conda_smithy.linter.utils import (
    EXPECTED_SECTION_ORDER,
    FIELDS,
    JINJA_VAR_PAT,
    REQUIREMENTS_ORDER,
    TEST_FILES,
    TEST_KEYS,
    _get_section,
    _lint_package_version_str,
    _lint_recipe_name_str,
    _python_tests_cover_latest,
    _try_get_global_pinning_for_subdir,
    _try_load_recipe_config_for_subdir,
    _wrap_hint,
    _wrap_lint,
    flatten_v1_if_else,
    get_version_independent,
    is_selector_line,
    jinja_lines,
    selector_lines,
)
from conda_smithy.utils import (
    ensure_standard_strings,
    filter_conditional_values,
    get_yaml,
)

logger = logging.getLogger(__name__)


def _lint_section_order(
    major_sections: list[str],
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    if recipe_version == 0:
        order = EXPECTED_SECTION_ORDER
    else:
        if "outputs" in major_sections:
            order = conda_recipe_v1_linter.EXPECTED_MULTIPLE_OUTPUT_SECTION_ORDER
        else:
            order = conda_recipe_v1_linter.EXPECTED_SINGLE_OUTPUT_SECTION_ORDER
    known_sections = [x for x in major_sections if x in order]
    section_order_sorted = sorted(known_sections, key=order.index)

    if known_sections != section_order_sorted:
        yield msg.r.SectionOrder(order=section_order_sorted)


def _lint_about_contents(
    about_section, recipe_version: int = 0
) -> Generator[LinterMessage]:
    expected_section = [
        "homepage" if recipe_version == 1 else "home",
        "license",
        "summary",
    ]
    for about_item in expected_section:
        # if the section doesn't exist, or is just empty, lint it.
        if not about_section.get(about_item, ""):
            yield msg.r.MissingAboutItem(item=about_item)


def _lint_feedstock_name_not_end_with_feedstock(
    extra_section,
) -> Generator[LinterMessage]:
    feedstock_name = extra_section.get("feedstock-name", "")
    if feedstock_name and feedstock_name.endswith("-feedstock"):
        yield msg.r.ExtraFeedstockNameSuffix()


def _lint_recipe_maintainers(extra_section) -> Generator[LinterMessage]:
    if not extra_section.get("recipe-maintainers", []):
        yield msg.r.NoMaintainers()
    if not (
        isinstance(extra_section.get("recipe-maintainers", []), Sequence)
        and not isinstance(extra_section.get("recipe-maintainers", []), str)
    ):
        yield msg.r.MaintainersMustBeList()


def _lint_recipe_have_tests(
    recipe_dir: str,
    test_section: list[dict[str, Any]],
    outputs_section: list[dict[str, Any]],
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    if recipe_version == 1:
        yield from conda_recipe_v1_linter._lint_recipe_tests(
            recipe_dir, test_section, outputs_section
        )
        return

    section_lints = []
    if not any(key in TEST_KEYS for key in test_section):
        a_test_file_exists = bool(recipe_dir) and any(
            os.path.exists(os.path.join(recipe_dir, test_file))
            for test_file in TEST_FILES
        )
        if not a_test_file_exists:
            has_outputs_test = False
            no_test_hints = []
            if outputs_section:
                for out in outputs_section:
                    test_out = _get_section(out, "test", section_lints)
                    if any(key in TEST_KEYS for key in test_out):
                        has_outputs_test = True
                    elif test_out.get("script", "").endswith((".bat", ".sh")):
                        has_outputs_test = True
                    else:
                        no_test_hints.append(
                            msg.r.RecommendedTests(output=out.get("name", "???"))
                        )

            if has_outputs_test:
                yield from no_test_hints
            else:
                yield msg.r.RequiredTests()
    yield from section_lints


def _lint_license_cannot_be_unknown(about_section) -> Generator[LinterMessage]:
    license = about_section.get("license", "").lower()
    if "unknown" == license.strip():
        yield msg.r.UnknownLicense()


def _lint_selectors_should_be_in_tidy_form(recipe_fname) -> Generator[LinterMessage]:
    bad_selectors, bad_lines = [], []
    python_selectors_lint, py_selector_lines_lint = [], []
    python_selectors_hint, py_selector_lines_hint = [], []
    # Good selectors look like ".*\s\s#\s[...]"
    good_selectors_pat = re.compile(r"(.+?)\s{2,}#\s\[(.+)\](?(2).*)$")
    # Look out for py27, py35 selectors; we prefer py==35
    python_selectors_pat = re.compile(r".+#\s*\[.*?(py\d{2,3}).*\]")
    if os.path.exists(recipe_fname):
        with open(recipe_fname, encoding="utf-8") as fh:
            for selector_line, line_number in selector_lines(fh):
                if not good_selectors_pat.match(selector_line):
                    bad_selectors.append(selector_line)
                    bad_lines.append(line_number)
                python_matches = python_selectors_pat.match(selector_line)
                if python_matches:
                    for py_selector in python_matches.groups():
                        if int(py_selector[2:]) in (27, 34, 35, 36):
                            # py27, py35 and so on are ok up to py36 (included); only warn
                            python_selectors_hint.append(selector_line)
                            py_selector_lines_hint.append(line_number)
                        else:
                            python_selectors_lint.append(selector_line)
                            py_selector_lines_lint.append(line_number)
    if bad_selectors:
        yield msg.r.FormattedSelectors(lines=bad_lines)
    if python_selectors_hint:
        yield msg.r.OldPythonSelectorsHint(lines=py_selector_lines_hint)
    if python_selectors_lint:
        yield msg.r.OldPythonSelectorsLint(lines=py_selector_lines_lint)


def _lint_no_comment_selectors(recipe_fname) -> Generator[LinterMessage]:
    bad_lines = []
    if os.path.exists(recipe_fname):
        with open(recipe_fname, encoding="utf-8") as fh:
            for selector_line, line_number in selector_lines(fh, only_in_comment=True):
                bad_lines.append(line_number)
    if bad_lines:
        yield msg.r.NoCommentSelectors(lines=bad_lines)


def _lint_build_section_should_have_a_number(build_section) -> Generator[LinterMessage]:
    if build_section.get("number", None) is None:
        yield msg.r.BuildNumberMissing()


def _lint_build_section_should_be_before_run(
    requirements_section,
) -> Generator[LinterMessage]:
    seen_requirements = [k for k in requirements_section if k in REQUIREMENTS_ORDER]
    requirements_order_sorted = sorted(seen_requirements, key=REQUIREMENTS_ORDER.index)
    if seen_requirements != requirements_order_sorted:
        yield (
            msg.r.RequirementsOrder(expected=REQUIREMENTS_ORDER, seen=seen_requirements)
        )


def _lint_sources_should_have_hash(
    sources_section: list[dict[str, Any]],
) -> Generator[LinterMessage]:
    for source_section in sources_section:
        if "url" in source_section and not (
            {"sha1", "sha256", "md5"} & set(source_section.keys())
        ):
            yield msg.r.SourceHash()


#: Checksums of an empty (zero-byte) input, keyed by algorithm name. A
#: source whose declared checksum matches one of these almost certainly
#: was not downloaded correctly (e.g. a redirect was not followed).
_EMPTY_FILE_HASHES = {
    "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "sha1": "da39a3ee5e6b4b0d3255bfef95601890afd80709",
    "md5": "d41d8cd98f00b204e9800998ecf8427e",
}


def _lint_sources_should_not_have_empty_file_hash(
    sources_section: list[dict[str, Any]],
) -> Generator[LinterMessage]:
    for source_section in sources_section:
        if "url" not in source_section:
            continue
        for algorithm, empty_hash in _EMPTY_FILE_HASHES.items():
            value = source_section.get(algorithm)
            if isinstance(value, str) and value.lower() == empty_hash:
                yield msg.r.SourceHashEmptyFile(algorithm=algorithm)


def _lint_license_should_not_have_license(about_section) -> Generator[LinterMessage]:
    license = about_section.get("license", "").lower()
    if (
        "license" in license.lower()
        and "unlicense" not in license.lower()
        and "licenseref" not in license.lower()
        and "-license" not in license.lower()
    ):
        yield msg.r.LicenseFieldMentionsLicense()


def _lint_should_be_empty_line(meta_fname) -> Generator[LinterMessage]:
    if os.path.exists(meta_fname):
        with open(meta_fname, encoding="utf-8") as f:
            lines = f.read().split("\n")
        # Count the number of empty lines from the end of the file
        empty_lines = itertools.takewhile(lambda x: x == "", reversed(lines))
        end_empty_lines_count = len(list(empty_lines))
        if end_empty_lines_count > 1:
            yield msg.r.TooManyEmptyLines(n_lines=end_empty_lines_count - 1)
        elif end_empty_lines_count < 1:
            yield msg.r.TooFewEmptyLines()


def _lint_license_family_should_be_valid(
    about_section: dict[str, Any],
    license: str,
    needed_families: list[str],
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    license_file = about_section.get("license_file", None)
    if not license_file:
        if recipe_version == 1:
            yield msg.r.LicenseFamily()
        else:
            license_family = about_section.get("license_family", license).lower()
            if any(f for f in needed_families if f in license_family):
                yield msg.r.LicenseFamily()


@deprecated(
    "2026.11",
    "2027.2",
    addendum="Please use 'conda_smithy.lint_recipe.lint_recipe' to get all the lints and hints for a recipe.",
)
def lint_recipe_name(
    package_section: dict[str, Any],
    lints: list[str],
) -> str:
    recipe_name = package_section.get("name", "").strip()
    lints.extend(
        x.as_string() for x in _lint_recipe_name_str(recipe_name, recipe_version=0)
    )
    return recipe_name


def _lint_usage_of_legacy_patterns(requirements_section) -> Generator[LinterMessage]:
    build_reqs = requirements_section.get("build", None)
    if build_reqs and ("numpy x.x" in build_reqs):
        yield msg.r.PinnedNumpy()


def _lint_subheaders(major_sections, meta) -> Generator[LinterMessage]:
    section_lints = []
    for section in major_sections:
        expected_subsections = FIELDS.get(section, [])
        if not expected_subsections:
            continue
        for subsection in _get_section(meta, section, section_lints):
            if (
                section != "source"
                and section != "outputs"
                and subsection not in expected_subsections
            ):
                yield msg.r.UnexpectedSubsection(section=section, subsection=subsection)
            elif section == "source" or section == "outputs":
                for source_subsection in subsection:
                    if source_subsection not in expected_subsections:
                        yield msg.r.UnexpectedSubsection(
                            section=section, subsection=source_subsection
                        )
    yield from section_lints


def _lint_noarch(
    noarch_value: Optional[str],
    recipe_version: msg.r.RECIPE_VERSIONS,
    meta: dict[str, Any],
) -> Generator[LinterMessage]:
    if noarch_value is not None:
        if not msg.r.NoarchValue.is_valid(
            noarch_value,
            recipe_version,
            meta,
        ):
            yield (
                msg.r.NoarchValue(
                    given=noarch_value,
                    recipe_version=recipe_version,
                )
            )


def _lint_recipe_v1_noarch_and_runtime_dependencies(
    noarch_value: Optional[Literal["python", "generic"]],
    raw_requirements_section: dict[str, Any],
    build_section: dict[str, Any],
    noarch_platforms: bool,
    meta: Optional[dict[str, Any]] = None,
    conda_build_config_keys: Optional[set[str]] = None,
) -> Generator[LinterMessage]:
    # Only run this test if noarch_value is a literal
    # Skip if it's a jinja conditional as it's expected to be not noarch depending on the context
    if noarch_value in msg.r.NoarchValue.valid:
        yield from conda_recipe_v1_linter._lint_usage_of_selectors_for_noarch(
            noarch_value,
            raw_requirements_section,
            build_section,
            noarch_platforms,
            conda_build_config_keys,
        )


def _lint_noarch_and_runtime_dependencies(
    noarch_value, meta_fname, forge_yaml, conda_build_config_keys
) -> Generator[LinterMessage]:
    """Lints `noarch` recipes where the meta file exists.

    `noarch` recipes may not have runtime dependencies.  They are checked
    for skips with selectors, and for packages with selectors.
    """
    if noarch_value is None or not os.path.exists(meta_fname):
        return
    noarch_platforms = len(forge_yaml.get("noarch_platforms", [])) > 1
    with open(meta_fname, encoding="utf-8") as fh:
        runreqs_spacing = None
        for line_number, line in enumerate(fh, 1):
            line_s = line.strip()
            if line_s == "host:" or line_s == "run:":
                runreqs_spacing = line[: -len(line.lstrip())]
                continue
            if line_s.startswith("skip:") and is_selector_line(line):
                yield (
                    msg.r.NoarchSelectorsV0(
                        noarch=noarch_value,
                        line_number=line_number,
                        line=line,
                        skips=True,
                    )
                )
                break
            if runreqs_spacing is not None:
                if runreqs_spacing == line[: -len(line.lstrip())]:
                    runreqs_spacing = None
                    continue
                if is_selector_line(
                    line,
                    allow_platforms=noarch_platforms,
                    allow_keys=conda_build_config_keys or set(),
                ):
                    yield (
                        msg.r.NoarchSelectorsV0(
                            noarch=noarch_value,
                            line_number=line_number,
                            line=line,
                        )
                    )
                    break


def _lint_package_version(package_section) -> Generator[LinterMessage]:
    version = package_section.get("version")
    yield from _lint_package_version_str(str(version) if version is not None else None)


def _lint_jinja_variables_definitions(meta_fname) -> Generator[LinterMessage]:
    bad_jinja = []
    bad_lines = []
    # Good Jinja2 variable definitions look like "{% set .+ = .+ %}"
    good_jinja_pat = re.compile(r"\s*\{%\s(set)\s[^\s]+\s=\s[^\s]+\s%\}")
    if os.path.exists(meta_fname):
        with open(meta_fname, encoding="utf-8") as fh:
            for jinja_line, line_number in jinja_lines(fh):
                if not good_jinja_pat.match(jinja_line):
                    bad_jinja.append(jinja_line)
                    bad_lines.append(line_number)
        if bad_jinja:
            yield msg.r.JinjaDefinitions(lines=bad_lines)


def _lint_legacy_usage_of_compilers(build_reqs) -> Generator[LinterMessage]:
    if build_reqs and ("toolchain" in build_reqs):
        yield msg.r.LegacyToolchain()


def _lint_single_space_in_pinned_requirements(
    requirements_section,
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    for section, requirements in requirements_section.items():
        if recipe_version == 1 and section == "ignore_run_exports" and requirements:
            # v1 ignore_run_exports is a dict, but
            # rattler-build-conda-compat returns it inside a list
            # instead of the dict itself
            # check for this case to protect against rattler-build-conda-compat fixing the bug
            if isinstance(requirements, list):
                requirements = requirements[0]
            requirements = requirements.get("from_package", [])
        if recipe_version == 1 and section == "run_exports" and requirements:
            # v1 run_exports may be a list of requirements
            # or a dict of `weak:, strong:` etc. lists.
            # The dict case may arrive as a length-1 list containing the dict
            # this is a bug in rattler-build-conda-compat
            # handle this case, but make sure it's not
            # run_exports:
            #   - if: something
            #     then: ...
            # which is _correctly_ a length-1 list containing a dict
            if (
                isinstance(requirements, list)
                and len(requirements) == 1
                and isinstance(requirements[0], dict)
                and "if" not in requirements[0]
            ):
                requirements = requirements[0]
            if isinstance(requirements, dict):
                requirements = list(itertools.chain(*requirements.values()))

        # we can have `if` statements in the v1 requirements and we need to
        # flatten them
        if recipe_version == 1:
            requirements = flatten_v1_if_else(requirements)

        for requirement in requirements or []:
            if recipe_version == 1:
                req = requirement
                symbol_to_check = "${{"
            else:
                req, _, _ = requirement.partition("#")
                symbol_to_check = "{{"

            if symbol_to_check in req:
                continue
            parts = req.split()
            if len(parts) > 2 and parts[1] in [
                "!=",
                "=",
                "==",
                ">",
                "<",
                "<=",
                ">=",
            ]:
                # check for too many spaces
                yield (
                    msg.r.RequirementJoinVersionOperator(
                        section=section,
                        requirement=requirement,
                        name=parts[0],
                        pin="".join(parts[1:]),
                    )
                )
                continue
            # check that there is a space if there is a pin
            bad_char_idx = [(parts[0].find(c), c) for c in "><="]
            bad_char_idx = [bci for bci in bad_char_idx if bci[0] >= 0]
            if bad_char_idx:
                bad_char_idx.sort()
                i = bad_char_idx[0][0]
                yield (
                    msg.r.RequirementSeparateNameVersion(
                        section=section,
                        requirement=requirement,
                        name=parts[0][:i],
                        pin=parts[0][i:] + "".join(parts[1:]),
                    )
                )
                continue


def _lint_non_noarch_builds(
    requirements_section,
    outputs_section,
    build_section,
    noarch_value,
    recipe_version,
) -> Generator[LinterMessage]:
    check_languages = ["python", "r-base"]
    host_reqs = requirements_section.get("host") or []
    run_reqs = requirements_section.get("run") or []
    if recipe_version == 1:
        host_reqs = flatten_v1_if_else(host_reqs)
        run_reqs = flatten_v1_if_else(run_reqs)
    for language in check_languages:
        if noarch_value is None and not outputs_section:
            filtered_host_reqs = [
                req for req in host_reqs if req.partition(" ")[0] == str(language)
            ]
            filtered_run_reqs = [
                req for req in run_reqs if req.partition(" ")[0] == str(language)
            ]
            if filtered_host_reqs and not filtered_run_reqs:
                yield msg.r.LanguageHostRun(language=language)
            if get_version_independent(build_section, language, recipe_version):
                continue
            for reqs in [filtered_host_reqs, filtered_run_reqs]:
                if str(language) in reqs:
                    continue
                for req in reqs:
                    constraint = req.split(" ", 1)[1]
                    if constraint.startswith((">", "<")):
                        yield msg.r.LanguageHostRunUnpinned(language=language)


def _lint_jinja_var_references(
    meta_fname, recipe_version: int = 0
) -> Generator[LinterMessage]:
    bad_vars = []
    bad_lines = []
    jinja_pattern = (
        JINJA_VAR_PAT if recipe_version == 0 else conda_recipe_v1_linter.JINJA_VAR_PAT
    )
    if os.path.exists(meta_fname):
        with open(meta_fname, encoding="utf-8") as fh:
            for i, line in enumerate(fh.readlines()):
                for m in jinja_pattern.finditer(line):
                    if m.group(1) is not None:
                        var = m.group(1)
                        if var != f" {var.strip()} ":
                            bad_vars.append(m.group(1).strip())
                            bad_lines.append(i + 1)
        if bad_vars:
            yield (
                msg.r.JinjaExpression(recipe_version=recipe_version, lines=bad_lines)
            )


def _lint_require_lower_bound_on_python_version(
    run_reqs, outputs_section, noarch_value
) -> Generator[LinterMessage]:
    if noarch_value == "python" and not outputs_section:
        for req in run_reqs:
            if (req.strip().split()[0] == "python") and (req != "python"):
                break
        else:
            yield msg.r.PythonLowerBound()


def _pinned_name(pin: str, filter_pin: str) -> str:
    """Recover the pinned package name from a rendered pin.

    `pin_subpackage` and `pin_compatible` render to `"<filter_pin><name>"`, so
    the name is the whole remainder. It cannot be recovered by splitting on
    whitespace: a name built from a variant variable is still an unrendered
    `${{ ... }}` template at lint time, and those contain spaces. Output names
    in `subpackage_names` carry the same unresolved template, so the two still
    compare equal.
    """
    return pin[len(filter_pin) :].strip()


def _lint_pin_subpackages(
    meta,
    outputs_section,
    package_section,
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    if recipe_version == 1:
        meta = render_recipe_with_context(meta)
        # use the rendered versions here
        package_section = meta.get("package", {})
        outputs_section = meta.get("outputs", [])

    subpackage_names = []
    for out in outputs_section:
        if recipe_version == 1:
            if out.get("package", {}).get("name"):
                subpackage_names.append(out["package"]["name"])
        elif "name" in out:
            subpackage_names.append(out["name"])  # explicit

    if "name" in package_section:
        subpackage_names.append(package_section["name"])  # implicit

    def check_pins(pinning_section) -> Generator[LinterMessage]:
        if pinning_section is None:
            return
        all_pins = flatten_v1_if_else(pinning_section)

        filter_pin = "compatible_pin "
        for pin in (pin for pin in all_pins if pin.startswith(filter_pin)):
            name = _pinned_name(pin, filter_pin)
            if name in subpackage_names:
                yield msg.r.PinSubpackagePinCompatible(
                    in_use="pin_compatible",
                    should_use="pin_subpackage",
                    pin=name,
                    subpackages=subpackage_names,
                    is_output=True,
                )

        filter_pin = "subpackage_pin "
        for pin in (pin for pin in all_pins if pin.startswith(filter_pin)):
            name = _pinned_name(pin, filter_pin)
            if name not in subpackage_names:
                yield msg.r.PinSubpackagePinCompatible(
                    in_use="pin_subpackage",
                    should_use="pin_compatible",
                    pin=name,
                    subpackages=subpackage_names,
                    is_output=False,
                )

    def check_pins_build_and_requirements(top_level) -> Generator[LinterMessage]:
        if recipe_version == 0:
            if "build" in top_level and "run_exports" in top_level["build"]:
                yield from check_pins(top_level["build"]["run_exports"])
            if "requirements" in top_level and "run" in top_level["requirements"]:
                yield from check_pins(top_level["requirements"]["run"])
            if "requirements" in top_level and "host" in top_level["requirements"]:
                yield from check_pins(top_level["requirements"]["host"])
        else:
            if (
                "requirements" in top_level
                and "run_exports" in top_level["requirements"]
            ):
                run_export_section = top_level["requirements"]["run_exports"]
                # the dictionary might have strong / weak / noarch etc. keys
                if isinstance(run_export_section, dict):
                    for key in run_export_section:
                        yield from check_pins(run_export_section[key])
                # or it can be just a list
                else:
                    yield from check_pins(run_export_section)

    yield from check_pins_build_and_requirements(meta)
    for out in outputs_section:
        yield from check_pins_build_and_requirements(out)


def _lint_check_usage_of_whls(meta_fname, noarch_value) -> Generator[LinterMessage]:
    pure_python_wheel_urls = []
    compiled_wheel_urls = []
    # We could iterate on `sources_section`, but that might miss platform specific selector lines
    # ... so raw meta.yaml and regex it is...
    pure_python_wheel_re = re.compile(r".*[:-]\s+(http.*-none-any\.whl)\s+.*")
    wheel_re = re.compile(r".*[:-]\s+(http.*\.whl)\s+.*")
    if os.path.exists(meta_fname):
        with open(meta_fname, encoding="utf-8") as f:
            for line in f:
                if match := pure_python_wheel_re.search(line):
                    pure_python_wheel_urls.append(match.group(1))
                elif match := wheel_re.search(line):
                    compiled_wheel_urls.append(match.group(1))
        if compiled_wheel_urls:
            yield msg.r.CompiledWheelsNotAllowed(urls=compiled_wheel_urls)
        if pure_python_wheel_urls:
            if noarch_value == "python":  # this is ok, just hint
                yield msg.r.PureWheelsNotAllowedNoarch(urls=pure_python_wheel_urls)
            else:
                yield msg.r.PureWheelsNotAllowed(urls=pure_python_wheel_urls)


def _lint_rust_licenses_are_bundled(
    recipe_name: str | None,
    build_reqs: Optional[list[str]],
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    if not build_reqs:
        return

    if recipe_name == "cargo-bundle-licenses":
        # cargo-bundle-licenses itself bundles its own licenses
        return

    if recipe_version == 1:
        has_rust = "${{ compiler('rust') }}" in build_reqs
    else:
        has_rust = "{{ compiler('rust') }}" in build_reqs

    if has_rust and "cargo-bundle-licenses" not in build_reqs:
        yield msg.r.RustLicenses()


def _lint_go_licenses_are_bundled(
    recipe_name: str,
    build_reqs: Optional[list[str]],
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    if not build_reqs:
        return

    if recipe_version == 1:
        has_go = "${{ compiler('go') }}" in build_reqs
    else:
        has_go = "{{ compiler('go') }}" in build_reqs

    if has_go:
        if "go-licenses" not in [*build_reqs, recipe_name]:
            yield msg.r.GoLicenses()


def _lint_osx_pins(
    recipe_dir, recipe_config_filename, recipe_version
) -> Generator[LinterMessage]:
    cbc_osx = {}
    if recipe_dir is None or recipe_config_filename is None:
        # nothing left to do
        return

    recipe_config_file = os.path.join(recipe_dir, recipe_config_filename)

    if recipe_config_filename == "variants.yaml":
        # definitely v1 recipe
        platform_namespace = {
            "unix": True,
            "osx": True,
            "linux": False,
            "win": False,
        }

        if os.path.exists(recipe_config_file):
            cbc_osx = parse_recipe_config_file(
                recipe_config_file,
                platform_namespace,
                allow_missing_selector=True,
            )
            cbc_osx = ensure_standard_strings(cbc_osx)
    else:
        # may be v0 or v1 recipe, but recipe config is conda_build_config.yaml
        cbc_lines = []
        if os.path.exists(recipe_config_file):
            with open(recipe_config_file, encoding="utf-8") as fh:
                cbc_lines = fh.readlines()

        # filter on osx-relevant lines
        pat = re.compile(
            r"^([^:\#]*?)\s+\#\s\[.*(not\s(osx|unix)|(?<!not\s)(linux|win)).*\]\s*$"
        )
        # remove lines with selectors that don't apply to osx, i.e. if they contain
        # "not osx", "not unix", "linux" or "win"; this also removes trailing newlines.
        # the regex here doesn't handle `or`-conjunctions, but the important thing for
        # having a valid yaml after filtering below is that we avoid filtering lines with
        # a colon (`:`), meaning that all yaml keys "survive". As an example, keys like
        # c_stdlib_version can have `or`'d selectors, even if all values are arch-specific.
        cbc_lines_osx = [pat.sub("", x) for x in cbc_lines]
        cbc_content_osx = "\n".join(cbc_lines_osx)
        cbc_osx = get_yaml().load(cbc_content_osx) or {}

    # filter None values out of cbc_osx dict, can appear for example with
    # ```
    # c_stdlib_version:  # [unix]
    #   - 2.17           # [linux]
    #   # note lack of osx
    # ```
    cbc_osx = dict(filter(lambda item: item[1] is not None, cbc_osx.items()))
    if not cbc_osx:
        # nothing left to do
        return

    if "MACOSX_DEPLOYMENT_TARGET" in cbc_osx:
        yield msg.rv.MacosDeploymentTargetRename(recipe_config_file=recipe_config_file)

    def sort_osx(versions):
        # we need to have a known order for [x64, arm64]; in the absence of more
        # complicated regex processing, we assume that if there are two versions
        # being specified, the higher one is osx-arm64.
        if len(versions) == 2:
            if VersionOrder(str(versions[0])) > VersionOrder(str(versions[1])):
                versions = versions[::-1]
        return versions

    baseline_version = ["11.0", "11.0"]
    v_stdlib = sort_osx(cbc_osx.get("c_stdlib_version", baseline_version))
    sdk = sort_osx(cbc_osx.get("MACOSX_SDK_VERSION", baseline_version))

    if "c_stdlib_version" in cbc_osx.keys():
        # only warn if version is below baseline
        outdated_lint = msg.rv.MacosStdlibBelowPinning(baseline=baseline_version[0])
        if len(v_stdlib) == len(baseline_version):
            # if length matches, compare individually
            for v_std, v_base in zip(v_stdlib, baseline_version):
                if VersionOrder(str(v_std)) < VersionOrder(str(v_base)):
                    yield outdated_lint
                    break
        elif len(v_stdlib) == 1:
            # compare against first value (same baseline for x64/arm64)
            if VersionOrder(str(v_stdlib[0])) < VersionOrder(str(baseline_version[0])):
                yield outdated_lint

    # warn if SDK is lower than v_stdlib
    sdk_lint = msg.rv.MacosSdkBelowStdlib(baseline=baseline_version[0])
    if len(sdk) == len(v_stdlib):
        # if length matches, compare individually
        for v_sdk, v_std in zip(sdk, v_stdlib):
            # versions with a single dot may have been read as floats
            if VersionOrder(str(v_sdk)) < VersionOrder(str(v_std)):
                yield sdk_lint
                break
    elif len(sdk) == 1:
        # if length doesn't match, only warn if a single SDK version
        # is lower than _all_ merged deployment targets
        if all(
            VersionOrder(str(sdk[0])) < VersionOrder(str(v_std)) for v_std in v_stdlib
        ):
            yield sdk_lint


_VS_YEAR_RE = re.compile(r"^vs(20\d\d)$")


def _as_str_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        # drop duplicates (e.g. one entry per arch); sort for stable messages
        return sorted(set(map(str, value)))
    return [str(value)]


def _lint_compiler_overrides(
    recipe_dir, recipe_config_filename
) -> Generator[LinterMessage]:
    """
    Overriding a compiler name without its version picks up the version of the
    global default compiler (e.g. `clang-cl` with MSVC's `2022`); see
    https://github.com/conda-forge/conda-smithy/issues/2778
    """
    if recipe_dir is None or recipe_config_filename is None:
        return
    recipe_config_file = os.path.join(recipe_dir, recipe_config_filename)
    if not os.path.exists(recipe_config_file):
        return

    # the same finding usually applies to several subdirs; report it once
    findings: dict[tuple, list[str]] = {}
    for platform in ALL_PLATFORMS:
        subdir = platform.replace("_", "-")
        local = _try_load_recipe_config_for_subdir(recipe_config_file, subdir)
        if not local or not any(
            f"{lang}_compiler" in local for lang in ("c", "cxx", "fortran")
        ):
            continue
        global_pinning = _try_get_global_pinning_for_subdir(subdir)
        if global_pinning is None:
            # cannot compare against the global pinning; don't guess
            return

        for lang in ("c", "cxx", "fortran"):
            key = f"{lang}_compiler"
            names = _as_str_list(local.get(key))
            if not names:
                continue
            versions = _as_str_list(local.get(f"{key}_version"))
            default_names = _as_str_list(global_pinning.get(key))
            default_versions = _as_str_list(global_pinning.get(f"{key}_version"))
            value = ", ".join(names)
            default_version = ", ".join(default_versions)

            vs_years = [m.group(1) for n in names if (m := _VS_YEAR_RE.match(n))]
            if vs_years:
                # wrong with or without a version, so check this first
                finding = (
                    msg.rv.VersionInCompilerName,
                    key,
                    value,
                    (
                        ("year", ", ".join(vs_years)),
                        ("default_version", default_version),
                    ),
                )
            elif set(names) <= set(default_names):
                if not set(versions) <= set(default_versions):
                    continue
                finding = (msg.rv.RedundantCompilerOverride, key, value, ())
            elif not versions and default_versions:
                finding = (
                    msg.rv.CompilerOverrideWithoutVersion,
                    key,
                    value,
                    (("default_version", default_version),),
                )
            else:
                continue
            findings.setdefault(finding, []).append(subdir)

    for (message_cls, key, value, extra), subdirs in findings.items():
        yield message_cls(
            recipe_config_file=recipe_config_filename,
            key=key,
            value=value,
            subdirs=", ".join(subdirs),
            **dict(extra),
        )


def _lint_stdlib(
    meta,
    requirements_section,
    recipe_dir,
    recipe_config_filename,
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    global_build_reqs = requirements_section.get("build") or []
    global_run_reqs = requirements_section.get("run") or []
    if recipe_version == 1:
        global_constraints = requirements_section.get("run_constraints") or []
    else:
        global_constraints = requirements_section.get("run_constrained") or []

    if recipe_version == 0:
        pat_compiler_stub = re.compile(
            "(m2w64_)?(c|cxx|fortran|rust|go-cgo|ocaml)_compiler_stub"
        )
    else:
        pat_compiler_stub = re.compile(
            r"^\${{ compiler\(['\"](m2w64_)?(c|cxx|fortran|rust|go-cgo|ocaml)"
        )

    lints = []
    outputs = _get_section(meta, "outputs", lints, recipe_version)
    output_reqs = [x.get("requirements", {}) for x in outputs]

    # deal with cb2 recipes (no build/host/run distinction)
    if recipe_version == 0:
        output_reqs = [
            {"host": x, "run": x} if isinstance(x, CommentedSeq) else x
            for x in output_reqs
        ]

    # collect output requirements
    output_build_reqs = [x.get("build", []) or [] for x in output_reqs]
    output_run_reqs = [x.get("run", []) or [] for x in output_reqs]
    if recipe_version == 1:
        output_contraints = [x.get("run_constraints", []) or [] for x in output_reqs]
    else:
        output_contraints = [x.get("run_constrained", []) or [] for x in output_reqs]

    # aggregate as necessary
    all_build_reqs = [global_build_reqs] + output_build_reqs
    all_build_reqs_flat = global_build_reqs
    all_run_reqs_flat = global_run_reqs
    all_contraints_flat = global_constraints

    def flatten_reqs(reqs):
        return itertools.chain.from_iterable(reqs)

    all_build_reqs_flat += flatten_reqs(output_build_reqs)
    all_run_reqs_flat += flatten_reqs(output_run_reqs)
    all_contraints_flat += flatten_reqs(output_contraints)

    if recipe_version == 1:
        all_build_reqs = [flatten_v1_if_else(reqs) for reqs in all_build_reqs]
        all_build_reqs_flat = flatten_v1_if_else(all_build_reqs_flat)
        all_run_reqs_flat = flatten_v1_if_else(all_run_reqs_flat)
        all_contraints_flat = flatten_v1_if_else(all_contraints_flat)

    # this check needs to be done per output --> use separate (unflattened) requirements
    for build_reqs in all_build_reqs:
        has_compiler = any(pat_compiler_stub.match(rq) for rq in build_reqs)
        stdlib_regex = (
            # we need the C stdlib, not just any invocation of the stdlib jinja
            "^(m2w64_)?c_stdlib_stub$"
            if recipe_version == 0
            else r"\$\{\{ stdlib\(['\"](m2w64_)?c['\"]\)"
        )
        if has_compiler and not any(re.search(stdlib_regex, x) for x in build_reqs):
            msg.r.StdlibJinja(recipe_version=recipe_version).append_if_absent(
                lints, as_string=False
            )

    pat_sysroot = re.compile(r"sysroot_linux.*")
    if any(pat_sysroot.match(req) for req in all_build_reqs_flat):
        msg.r.StdlibSysroot(recipe_version=recipe_version).append_if_absent(
            lints, as_string=False
        )

    to_check = all_run_reqs_flat + all_contraints_flat
    if any(req.startswith("__osx >") for req in to_check):
        msg.r.StdlibMacos(recipe_version=recipe_version).append_if_absent(
            lints, as_string=False
        )

    yield from lints


def _lint_v1_malformed_sections(meta: dict[str, Any]) -> Generator[LinterMessage]:
    """Report v1 sections the linter had to skip because of their shape.

    The guards in `flatten_v1_if_else` and `get_all_test_requirements` stop these
    from raising, which would otherwise lose every other lint for the recipe. This
    reports what was skipped so the author still learns what is wrong, since
    rattler-build will not read those sections either.
    """
    tests = meta.get("tests")
    if tests is not None:
        if not isinstance(tests, list):
            yield msg.r.MalformedSectionV1(
                section="tests",
                detail="expected a list of test elements",
            )
        else:
            for element in tests:
                if not isinstance(element, Mapping):
                    yield msg.r.MalformedSectionV1(
                        section="tests",
                        detail=f"`{element}` is not a test element mapping",
                    )
                    break

    requirements = meta.get("requirements")
    if isinstance(requirements, Mapping):
        for name, entries in requirements.items():
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, Mapping):
                    continue
                if "if" in entry and "then" not in entry:
                    yield msg.r.MalformedSectionV1(
                        section=f"requirements.{name}",
                        detail="an `if` has no `then`",
                    )
                    break
                if "if" not in entry:
                    key = next(iter(entry), "?")
                    yield msg.r.MalformedSectionV1(
                        section=f"requirements.{name}",
                        detail=f"`{key}` is a mapping but not an `if`/`then` conditional",
                    )
                    break


def _lint_recipe_is_parsable(
    recipe_text: str,
    recipe_version: int = 0,
) -> Generator[LinterMessage]:
    parse_results = {}

    if recipe_version == 0:
        parse_name = "conda-forge-tick (the bot)"
        try:
            from conda_forge_feedstock_ops.recipe_parser import CondaMetaYAML
        except ImportError:
            parse_results[parse_name] = None
            pass
        else:
            try:
                CondaMetaYAML(recipe_text)
            except Exception as e:
                logger.warning(
                    "Error parsing recipe with conda-forge-tick (the bot): %s",
                    repr(e),
                    exc_info=e,
                )
                parse_results[parse_name] = False
            else:
                parse_results[parse_name] = True

        parse_name = "conda-souschef (grayskull)"
        try:
            from souschef.recipe import Recipe
        except ImportError:
            parse_results[parse_name] = None
            pass
        else:
            with tempfile.TemporaryDirectory() as tmpdir:
                recipe_file = os.path.join(tmpdir, "meta.yaml")
                with open(recipe_file, "w", encoding="utf-8") as f:
                    f.write(recipe_text)

                try:
                    Recipe(load_file=recipe_file)
                except Exception as e:
                    logger.warning(
                        "Error parsing recipe with conda-souschef: %s",
                        repr(e),
                        exc_info=e,
                    )
                    parse_results[parse_name] = False
                else:
                    parse_results[parse_name] = True
    elif recipe_version == 1:
        parse_name = "ruamel.yaml"
        try:
            get_yaml(allow_duplicate_keys=False).load(recipe_text)
        except Exception as e:
            logger.warning(
                "Error parsing recipe with ruamel.yaml: %s",
                repr(e),
                exc_info=e,
            )
            parse_results[parse_name] = False
        else:
            parse_results[parse_name] = True

    parse_name = "conda-recipe-manager"
    try:
        from conda_recipe_manager.parser.recipe_parser import RecipeParser
    except ImportError:
        parse_results[parse_name] = None
    else:
        try:
            RecipeParser(recipe_text)
        except Exception as e:
            logger.warning(
                "Error parsing recipe with conda-recipe-manager: %s",
                repr(e),
                exc_info=e,
            )
            parse_results[parse_name] = False
        else:
            parse_results[parse_name] = True

    if parse_results:
        if any(pv is not None for pv in parse_results.values()):
            if not any(parse_results.values()):
                yield msg.r.NotParsableLint(parsers=list(parse_results))
            for parser_name, pv in parse_results.items():
                if pv is False:
                    yield msg.r.NotParsableHint(parser=parser_name)


IS_AB3_BOOL_RE = re.compile(r"is_abi3\s*(==|!=)\s*('|\")(true|false)('|\")")


def _lint_recipe_is_abi3_bool(
    recipe_text: str,
) -> Generator[LinterMessage]:
    if IS_AB3_BOOL_RE.search(recipe_text):
        yield msg.r.PythonIsAbi3Bool()


def _lint_floats_quoted(
    meta: dict,
    recipe_version: int,
) -> Generator[LinterMessage]:
    def process_recursively(key: str, value: Any) -> Generator[LinterMessage]:
        if isinstance(value, dict):
            for subkey, subvalue in value.items():
                yield from process_recursively(f"{key}.{subkey}", subvalue)
        elif isinstance(value, list):
            for i, subvalue in enumerate(value):
                yield from process_recursively(f"{key}[{i}]", subvalue)
        elif isinstance(value, float):
            yield msg.r.VersionParsedAsFloat(
                key=key, value=value, recipe_version=recipe_version
            )

    for key, value in meta.items():
        yield from process_recursively(key, value)


def _lint_invalid_workflow_settings(
    forge_config: dict,
) -> Generator[LinterMessage]:
    """Lint for invalid values in `workflow_settings`"""

    workflow_settings = forge_config.get("workflow_settings", {})

    # generic checks for conditions
    for key, value in workflow_settings.items():
        # normalize the values
        value = filter_conditional_values(workflow_settings.get(key, []))

        # (os, platform, provider)
        covered_tuples = {}

        for index, wf_setting in enumerate(value):
            oses = wf_setting.os
            platforms = wf_setting.platform
            providers = wf_setting.provider

            # we need to explode the lists and check every os/platform/provider combination separately
            covered_keys = []
            for os_val in oses or [""]:
                for platform in platforms or [""]:
                    for provider in providers or [""]:
                        covered_keys.append((os_val, platform, provider))

            # first, make a list of all the conditions that we have entries for
            for covered_key in covered_keys:
                covered_tuples.setdefault(covered_key, []).append((index, wf_setting))

            # check for mismatched platform/os combinations
            if platforms is not None and oses is not None:
                oses_from_platforms = {x.split("_")[0] for x in platforms}
                if oses_from_platforms != set(oses):
                    yield msg.cf.WorkflowSettingsPlatformOsMismatch(
                        setting=key,
                        index=index,
                        os=oses,
                        platform=platforms,
                    )

        # determine if any of the conditions actually overlap with any other
        overlaps_found = []
        for os_entry, platform, provider in covered_tuples:
            # we're covering both direct overlap and superset
            # (e.g. provider condition may overlap with os condition)
            potential_overlap_keys = {
                (a, b, c)
                for a in (os_entry, "")
                for b in (platform, "")
                for c in (provider, "")
            }

            entries = sorted(
                itertools.chain.from_iterable(
                    covered_tuples.get(k, []) for k in potential_overlap_keys
                )
            )
            # deduplicate since the same overlap can be found from different keys
            if len(entries) > 1 and entries not in overlaps_found:
                overlaps_found.append(entries)

        for entries in overlaps_found:
            yield msg.cf.WorkflowSettingsOverlappingEntries(
                setting=key,
                entries=entries,
            )

    # check for path variables without platform differentiation
    for key in ("tools_install_dir", "build_workspace_dir"):
        # normalize the values
        value = filter_conditional_values(workflow_settings.get(key, []))
        for index, wf_setting in enumerate(value):
            os = wf_setting.applicable_os
            unix = bool(os.intersection({"linux", "osx"}))
            win = "win" in os
            if unix and win:
                yield msg.cf.WorkflowSettingsNonPlatformSpecificPath(
                    setting=key,
                    index=index,
                    value=wf_setting.value,
                    os=sorted(os),
                )

    # check for variables that are applicable only to a subset of workflows
    applicable = {"resize_partitions": {"os": {"win"}, "provider": {"github_actions"}}}
    for key, restrictions in applicable.items():
        # normalize the values
        value = filter_conditional_values(workflow_settings.get(key, []))
        for index, wf_setting in enumerate(value):
            mismatched = []
            if (os_restriction := restrictions.get("os")) is not None:
                os = wf_setting.applicable_os
                if os != os_restriction:
                    mismatched.append("os")
            if (provider_restriction := restrictions.get("provider")) is not None:
                if set(wf_setting.provider or []) != provider_restriction:
                    mismatched.append("provider")
            if mismatched:
                yield msg.cf.WorkflowSettingsSpecificEntryTooLoose(
                    setting=key,
                    index=index,
                    mismatched=mismatched,
                    restrictions=restrictions,
                )


def _get_feedstock_name(recipe_dir: str, user_or_org: str) -> str | None:
    """
    Find the git repository containing recipe_dir and return the feedstock name
    (without the ``-feedstock`` suffix) from its ``upstream`` or ``origin`` remote,
    provided it is a ``github.com/{user_or_org}/*-feedstock`` URL.
    Returns None if nothing could be found.
    """
    repo = get_repo(recipe_dir)
    # If we have no repo, we have nothing to check against.
    if repo is None:
        return

    # Try upstream first, origin second, and skip check if neither is available.
    available_remotes = list(repo.remotes.names())
    if "upstream" in available_remotes:
        remote = repo.remotes["upstream"]
    elif "origin" in available_remotes:
        remote = repo.remotes["origin"]
    else:
        return
    if remote.url is None:
        return

    parsed_url = urlsplit(remote.url)
    if not parsed_url.netloc:
        # Maybe it's ssh-style netloc:path.
        parsed_url = urlsplit(f"git+ssh://{remote.url.replace(':', '/')}")
    feedstock_name_re = re.compile(rf"/{user_or_org}/([^/]+)-feedstock(?:\.git)?/?")
    if (
        parsed_url.hostname != "github.com"
        or (match := feedstock_name_re.fullmatch(parsed_url.path)) is None
    ):
        return
    return match.group(1)


def _lint_feedstock_name(
    meta,
    feedstock_config,
    recipe_version: int,
    recipe_dir: str,
) -> Generator[LinterMessage]:
    """Lint that feedstock-name is specified when it doesn't match the recipe name"""
    # v1 recipes use "recipe" or "package", v0 just "package"
    recipe_section = (
        meta["recipe"]
        if recipe_version == 1 and "recipe" in meta
        else meta.get("package", {})
    )
    recipe_name = recipe_section.get("name")
    feedstock_name = meta.get("extra", {}).get("feedstock-name") or recipe_name
    user_or_org = feedstock_config.get("github", {}).get("user_or_org", "conda-forge")

    # If we have no feedstock_name (which falls back to recipe name) or no
    # recipe dir, something is wrong. Return early not to raise exceptions.
    if feedstock_name is None or recipe_dir is None:
        return

    expected_name = _get_feedstock_name(recipe_dir, user_or_org)
    # No suitable repository or remote found: nothing to check against.
    if expected_name is None:
        return

    if feedstock_name != expected_name:
        yield msg.cf.MismatchedFeedstockName(
            current=feedstock_name, expected=expected_name
        )


def _lint_noarch_python_test_latest(
    tests_section,
    run_reqs,
    outputs_section,
    noarch_value,
    recipe_version,
) -> Generator[LinterMessage]:
    if recipe_version != 1:
        return

    scopes = []
    if outputs_section:
        for output in outputs_section:
            requirements = output.get("requirements", {})
            output_run_reqs = (
                requirements.get("run")
                if isinstance(requirements, Mapping)
                else requirements
            )
            scopes.append(
                (
                    output.get("tests"),
                    output_run_reqs,
                    output.get("build", {}).get("noarch"),
                )
            )
    else:
        scopes.append((tests_section, run_reqs, noarch_value))

    for tests, run, noarch in scopes:
        if noarch == "python" and not _python_tests_cover_latest(tests, run):
            yield msg.r.NoarchPythonTestLatest()
            return


lint_section_order = _wrap_lint(_lint_section_order, args_after_lints_hints=1)
lint_about_contents = _wrap_lint(_lint_about_contents, args_after_lints_hints=1)
lint_feedstock_name_not_end_with_feedstock = _wrap_lint(
    _lint_feedstock_name_not_end_with_feedstock
)
lint_recipe_maintainers = _wrap_lint(_lint_recipe_maintainers)
lint_recipe_have_tests = _wrap_lint(
    _lint_recipe_have_tests, hints=True, args_after_lints_hints=1
)
lint_license_cannot_be_unknown = _wrap_lint(_lint_license_cannot_be_unknown)
lint_selectors_should_be_in_tidy_form = _wrap_lint(
    _lint_selectors_should_be_in_tidy_form, hints=True
)
lint_no_comment_selectors = _wrap_lint(_lint_no_comment_selectors, hints=True)
lint_build_section_should_have_a_number = _wrap_lint(
    _lint_build_section_should_have_a_number
)
lint_build_section_should_be_before_run = _wrap_lint(
    _lint_build_section_should_be_before_run
)
lint_sources_should_have_hash = _wrap_lint(_lint_sources_should_have_hash)
lint_license_should_not_have_license = _wrap_lint(_lint_license_should_not_have_license)
lint_should_be_empty_line = _wrap_lint(_lint_should_be_empty_line)
lint_license_family_should_be_valid = _wrap_lint(
    _lint_license_family_should_be_valid, args_after_lints_hints=1
)
lint_usage_of_legacy_patterns = _wrap_lint(_lint_usage_of_legacy_patterns)
lint_subheaders = _wrap_lint(_lint_subheaders)
lint_noarch = _wrap_lint(_lint_noarch, args_after_lints_hints=2)
lint_recipe_v1_noarch_and_runtime_dependencies = _wrap_lint(
    _lint_recipe_v1_noarch_and_runtime_dependencies, args_after_lints_hints=2
)
lint_noarch_and_runtime_dependencies = _wrap_lint(_lint_noarch_and_runtime_dependencies)
lint_package_version = _wrap_lint(_lint_package_version)
lint_jinja_variables_definitions = _wrap_lint(_lint_jinja_variables_definitions)
lint_legacy_usage_of_compilers = _wrap_lint(_lint_legacy_usage_of_compilers)
lint_single_space_in_pinned_requirements = _wrap_lint(
    _lint_single_space_in_pinned_requirements, args_after_lints_hints=1
)
lint_non_noarch_builds = _wrap_lint(_lint_non_noarch_builds, args_after_lints_hints=1)
lint_jinja_var_references = _wrap_hint(_lint_jinja_var_references, args_after_hints=1)
lint_require_lower_bound_on_python_version = _wrap_lint(
    _lint_require_lower_bound_on_python_version
)
lint_pin_subpackages = _wrap_lint(_lint_pin_subpackages, args_after_lints_hints=1)
lint_check_usage_of_whls = _wrap_lint(_lint_check_usage_of_whls, hints=True)
lint_rust_licenses_are_bundled = _wrap_lint(
    _lint_rust_licenses_are_bundled, args_after_lints_hints=1
)
lint_go_licenses_are_bundled = _wrap_lint(
    _lint_go_licenses_are_bundled, args_after_lints_hints=1
)
lint_osx_pins = _wrap_lint(_lint_osx_pins, args_after_lints_hints=1)
lint_stdlib = _wrap_lint(_lint_stdlib, args_after_lints_hints=1)
lint_recipe_is_parsable = _wrap_lint(
    _lint_recipe_is_parsable, hints=True, args_after_lints_hints=1
)
lint_recipe_is_abi3_bool = _wrap_lint(_lint_recipe_is_abi3_bool)
lint_floats_quoted = _wrap_lint(_lint_floats_quoted, args_after_lints_hints=1)
lint_invalid_workflow_settings = _wrap_lint(_lint_invalid_workflow_settings)
lint_feedstock_name = _wrap_lint(_lint_feedstock_name)
