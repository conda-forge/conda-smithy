#!/usr/bin/env python
from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from collections import OrderedDict
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from itertools import count
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

import conda_smithy.lint_recipe as linter
from conda_smithy.linter import hints
from conda_smithy.linter import messages as msg
from conda_smithy.linter.conda_recipe_v1_linter import _lint_recipe_tests
from conda_smithy.linter.messages import _collect_messages
from conda_smithy.linter.messages.base import LinterMessage
from conda_smithy.linter.utils import (
    CONDA_BUILD_TOOL,
    LEGACY_LINT_MAPPING,
    RATTLER_BUILD_TOOL,
    VALID_PYTHON_BUILD_BACKENDS,
    filter_lints,
    split_lints_hints,
)
from conda_smithy.utils import get_yaml, render_meta_yaml

_thisdir = os.path.abspath(os.path.dirname(__file__))


@contextmanager
def get_recipe_in_dir(recipe_name: str) -> Iterator[Path]:
    base_dir = Path(__file__).parent
    recipe_path = base_dir / "recipes" / recipe_name
    assert recipe_path.exists(), f"Recipe {recipe_name} does not exist"

    # create a temporary directory to copy the recipe into
    with tmp_directory() as tmp_dir:
        # copy the file into the temporary directory
        recipe_folder = Path(tmp_dir) / "recipe"
        recipe_folder.mkdir()
        shutil.copy(recipe_path, recipe_folder / "recipe.yaml")

        try:
            yield recipe_folder
        finally:
            pass


@contextmanager
def tmp_directory():
    tmp_dir = tempfile.mkdtemp("recipe_")
    yield tmp_dir
    shutil.rmtree(tmp_dir)


@pytest.mark.parametrize(
    "comp_lang",
    [
        "c",
        "cxx",
        "fortran",
        "rust",
        "m2w64_c",
        "m2w64_cxx",
        "m2w64_fortran",
        "go-cgo",
        "go-nocgo",
        "ocaml",
    ],
)
def test_stdlib_lint(comp_lang):
    expected_message = "This recipe is using a compiler"

    with tmp_directory() as recipe_dir:
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write(f"""
                package:
                   name: foo
                requirements:
                  build:
                    # since we're in an f-string: double up braces (2->4)
                    - {{{{ compiler("{comp_lang}") }}}}
                """)

        lints, _ = linter.main(recipe_dir, return_hints=True)
        if comp_lang == "go-nocgo":
            # This doesn't need a stdlib
            assert not any(lint.startswith(expected_message) for lint in lints)
        else:
            assert any(lint.startswith(expected_message) for lint in lints)


def test_m2w64_stdlib_legal():
    # allow recipes that _only_ depend on {{ stdlib("m2w64_c") }}
    avoid_message = "stdlib"

    with tmp_directory() as recipe_dir:
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write("""
                package:
                   name: foo
                requirements:
                  build:
                    - {{ stdlib("m2w64_c") }}
                    - {{ compiler("m2w64_c") }}
                """)

        lints, _ = linter.main(recipe_dir, return_hints=True)
        assert not any(avoid_message in lint for lint in lints)


@pytest.mark.parametrize(
    "comp_lang",
    [
        "c",
        "cxx",
        "fortran",
        "rust",
        "m2w64_c",
        "m2w64_cxx",
        "m2w64_fortran",
        "go-cgo",
        "go-nocgo",
        "ocaml",
    ],
)
@pytest.mark.parametrize("quote", ["'", '"'])
def test_v1_stdlib_hint(comp_lang, quote):
    expected_message = "This recipe is using a compiler"

    with tmp_directory() as recipe_dir:
        Path(recipe_dir).joinpath("recipe.yaml").write_text(f"""
                package:
                   name: foo
                requirements:
                  build:
                    # since we're in an f-string: double up braces (2->4)
                    - ${{{{ compiler({quote}{comp_lang}{quote}) }}}}
                """)
        Path(recipe_dir).joinpath("conda-forge.yml").write_text(
            "conda_build_tool: rattler-build"
        )

        lints, _ = linter.main(recipe_dir, feedstock_dir=recipe_dir, return_hints=True)
        if comp_lang == "go-nocgo":
            assert not any(lint.startswith(expected_message) for lint in lints)
        else:
            assert any(lint.startswith(expected_message) for lint in lints)


def test_sysroot_lint():
    expected_message = "You're setting a requirement on sysroot"

    with tmp_directory() as recipe_dir:
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write("""
                package:
                   name: foo
                requirements:
                  build:
                    - sysroot_{{ target_platform }} 2.17
                """)

        lints, _ = linter.main(recipe_dir, return_hints=True)
        assert any(lint.startswith(expected_message) for lint in lints)


@pytest.mark.parametrize("where", ["run", "run_constrained"])
def test_osx_lint(where):
    expected_message = "You're setting a constraint on the `__osx` virtual"

    with tmp_directory() as recipe_dir:
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write(f"""
                package:
                   name: foo
                requirements:
                  {where}:
                    # since we're in an f-string: double up braces (2->4)
                    - __osx >={{{{ MACOSX_DEPLOYMENT_TARGET|default("10.9") }}}}  # [osx and x86_64]
                """)

        lints, _ = linter.main(recipe_dir, return_hints=True)
        assert any(lint.startswith(expected_message) for lint in lints)


def test_stdlib_lints_multi_output():
    with tmp_directory() as recipe_dir:
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write("""
                package:
                   name: foo
                requirements:
                  build:
                    - {{ compiler("c") }}
                    # global build reqs intentionally correct; want to check outputs
                    - {{ stdlib("c") }}
                outputs:
                  - name: bar
                    requirements:
                      build:
                        # missing stdlib
                        - {{ compiler("c") }}
                  - name: baz
                    requirements:
                      build:
                        - {{ compiler("c") }}
                        - {{ stdlib("c") }}
                        - sysroot_linux-64
                  - name: quux
                    requirements:
                      run:
                        - __osx >=10.13
                  # test that cb2-style requirements don't break linter
                  - name: boing
                    requirements:
                      - bar
                """)

        lints, _ = linter.main(recipe_dir, return_hints=True)
        exp_stdlib = "This recipe is using a compiler"
        exp_sysroot = "You're setting a requirement on sysroot"
        exp_osx = "You're setting a constraint on the `__osx`"
        assert any(lint.startswith(exp_stdlib) for lint in lints)
        assert any(lint.startswith(exp_sysroot) for lint in lints)
        assert any(lint.startswith(exp_osx) for lint in lints)


@pytest.mark.parametrize("where", ["run", "run_constrained"])
def test_osx_noarch_hint(where):
    # don't warn on packages that are using __osx as a noarch-marker, see
    # https://conda-forge.org/docs/maintainer/knowledge_base/#noarch-packages-with-os-specific-dependencies
    avoid_message = "You're setting a constraint on the `__osx` virtual"

    with tmp_directory() as recipe_dir:
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write(f"""
                package:
                   name: foo
                requirements:
                  {where}:
                    - __osx  # [osx]
                """)

        _, hints = linter.main(recipe_dir, return_hints=True)
        assert not any(h.startswith(avoid_message) for h in hints)


def test_recipe_v1_osx_noarch_hint():
    # don't warn on packages that are using __osx as a noarch-marker, see
    # https://conda-forge.org/docs/maintainer/knowledge_base/#noarch-packages-with-os-specific-dependencies
    avoid_message = "You're setting a constraint on the `__osx` virtual"

    with tmp_directory() as recipe_dir:
        with open(os.path.join(recipe_dir, "recipe.yaml"), "w") as fh:
            fh.write("""
                package:
                   name: foo
                requirements:
                  run:
                    - if: osx
                      then: __osx
                """)

        with open(os.path.join(recipe_dir, "conda-forge.yml"), "w") as fh:
            fh.write("conda_build_tool: rattler-build")

        _, hints = linter.main(recipe_dir, return_hints=True, feedstock_dir=recipe_dir)
        assert not any(h.startswith(avoid_message) for h in hints)


@pytest.mark.parametrize("recipe_version", [0, 1])
@pytest.mark.parametrize(
    "std_selector",
    ["unix", "linux or (osx and x86_64)"],
    ids=["plain", "or-conjunction"],
)
@pytest.mark.parametrize("with_linux", [True, False])
@pytest.mark.parametrize(
    "reverse_arch",
    # we reverse x64/arm64 separately per deployment target, stdlib & sdk
    [(False, False, False), (True, True, True), (False, True, False)],
    ids=["False", "True", "mixed"],
)
@pytest.mark.parametrize(
    "v_std,sdk,exp_lint",
    [
        # only stdlib -> no warning
        (["11.0", "11.0"], None, None),
        (["11.1"], None, None),
        # only stdlib, but outdated -> warn
        (["10.9", "11.0"], None, "below the current"),
        (["10.9"], None, "below the current"),
        # sdk below stdlib -> warn
        (["11.0", "12.0"], ["10.12"], "below `c_stdlib_version`"),
        (["11.0", "12.0"], ["10.12", "12.0"], "below `c_stdlib_version`"),
        # sdk above stdlib -> no warning
        (["11.0", "12.0"], ["12.0", "12.0"], None),
        # only sdk -> no warning
        (None, ["11.0"], None),
        (None, ["11.1", "12.0"], None),
        # only sdk, but below global baseline -> warning
        (None, ["10.12"], "below `c_stdlib_version`"),
        (None, ["10.12", "11.0"], "below `c_stdlib_version`"),
    ],
)
def test_cbc_osx_lints(
    recipe_version, std_selector, with_linux, reverse_arch, v_std, sdk, exp_lint
):
    with tmp_directory() as rdir:
        rdir = Path(rdir)
        if recipe_version == 1:
            rdir.joinpath("recipe.yaml").write_text("package:\n  name: foo")
            rdir.joinpath("conda-forge.yml").write_text(
                "conda_build_tool: rattler-build"
            )
        else:
            rdir.joinpath("meta.yaml").write_text("package:\n  name: foo")

        # conda_build_config can be used with both v0 and v1 recipes
        with open(os.path.join(rdir, "conda_build_config.yaml"), "a") as fh:
            if v_std is not None or with_linux:
                arch1 = "arm64" if reverse_arch[1] else "x86_64"
                arch2 = "x86_64" if reverse_arch[1] else "arm64"
                fh.write(f"c_stdlib_version:          # [{std_selector}]")
                if v_std is not None:
                    fh.write(f"\n  - {v_std[0]}       # [osx and {arch1}]")
                if v_std is not None and len(v_std) > 1:
                    fh.write(f"\n  - {v_std[1]}       # [osx and {arch2}]")
                if with_linux:
                    # to check that other stdlib specifications don't mess us up
                    fh.write("\n  - 2.17              # [linux]")
            if sdk is not None:
                # often SDK is set uniformly for osx; test this as well
                fh.write(
                    f"""
MACOSX_SDK_VERSION:         # [osx]
  - {sdk[0]}                # [osx and {"arm64" if reverse_arch[2] else "x86_64"}]
  - {sdk[1]}                # [osx and {"x86_64" if reverse_arch[2] else "arm64"}]
"""
                    if len(sdk) == 2
                    else f"""
MACOSX_SDK_VERSION:         # [osx]
  - {sdk[0]}                # [osx]
"""
                )
        # run the linter
        lints = linter.main(rdir, conda_forge=True)
        # show CBC/hints for debugging
        with open(os.path.join(rdir, "conda_build_config.yaml")) as fh:
            print("".join(fh.readlines()))
            print(lints)
        # validate against expectations
        if exp_lint is None:
            for slug in [
                "Conflicting spec",
                "below the current",
                "below `c_stdlib_version`",
                "In your conda_build_config.yaml",
            ]:
                assert not any(slug in lint for lint in lints)
        else:
            assert any(exp_lint in lint for lint in lints)


@pytest.mark.parametrize(
    "std_selector",
    ["unix", "linux or (osx and x86_64)"],
    ids=["plain", "or-conjunction"],
)
@pytest.mark.parametrize(
    "reverse_arch",
    # we reverse x64/arm64 separately per deployment target, stdlib & sdk
    [(False, False, False), (True, True, True), (False, True, False)],
    ids=["False", "True", "mixed"],
)
@pytest.mark.parametrize(
    "v_std,sdk,exp_lint",
    [
        # only stdlib -> no warning
        (["11.0", "11.0"], None, None),
        (["11.1"], None, None),
        # only stdlib, but outdated -> warn
        (["10.9", "11.0"], None, "below the current"),
        (["10.9"], None, "below the current"),
        # sdk below stdlib -> warn
        (["11.0", "12.0"], ["10.12"], "below `c_stdlib_version`"),
        (["11.0", "12.0"], ["10.12", "12.0"], "below `c_stdlib_version`"),
        # sdk above stdlib -> no warning
        (["11.0", "12.0"], ["12.0", "12.0"], None),
        # only sdk -> no warning
        (None, ["11.0"], None),
        (None, ["11.1", "12.0"], None),
        # only sdk, but below global baseline -> warning
        (None, ["10.12"], "below `c_stdlib_version`"),
        (None, ["10.12", "11.0"], "below `c_stdlib_version`"),
    ],
)
def test_cbc_osx_lints_variants(std_selector, reverse_arch, v_std, sdk, exp_lint):
    with tmp_directory() as rdir:
        rdir = Path(rdir)
        rdir.joinpath("recipe.yaml").write_text("package:\n  name: foo")
        rdir.joinpath("conda-forge.yml").write_text("conda_build_tool: rattler-build")

        with open(os.path.join(rdir, "variants.yaml"), "a") as fh:
            if v_std is not None:
                arch1 = "arm64" if reverse_arch[1] else "x86_64"
                arch2 = "x86_64" if reverse_arch[1] else "arm64"
                fh.write("c_stdlib_version:")
                if v_std is not None:
                    fh.write(f"\n  - if: osx and {arch1}")
                    fh.write(f"\n    then: {v_std[0]}")
                if v_std is not None and len(v_std) > 1:
                    fh.write(f"\n  - if: osx and {arch2}")
                    fh.write(f"\n    then: {v_std[1]}")
            if sdk is not None:
                # often SDK is set uniformly for osx; test this as well
                fh.write(
                    f"""
MACOSX_SDK_VERSION:
  - if: osx and {"arm64" if reverse_arch[2] else "x86_64"}
    then: {sdk[0]}
  - if: osx and {"x86_64" if reverse_arch[2] else "arm64"}
    then: {sdk[1]}
"""
                    if len(sdk) == 2
                    else f"""
MACOSX_SDK_VERSION:
  - {sdk[0]}
"""
                )
        # run the linter
        lints = linter.main(rdir, conda_forge=True)
        # show CBC/hints for debugging
        with open(os.path.join(rdir, "variants.yaml")) as fh:
            print("".join(fh.readlines()))
            print(lints)
        # validate against expectations
        if exp_lint is None:
            for slug in [
                "Conflicting spec",
                "below the current",
                "below `c_stdlib_version`",
                "In your conda_build_config.yaml",
            ]:
                assert not any(slug in lint for lint in lints)
        else:
            assert any(exp_lint in lint for lint in lints)


@pytest.mark.parametrize("recipe_version", [0, 1])
def test_license_file_required(recipe_version: int):
    meta = {
        "about": {
            "home": "a URL",
            "summary": "A test summary",
            "license": "MIT",
        }
    }
    lints = linter.lint_recipe(meta, recipe_version=recipe_version)
    assert_lint(lints, msg.r.LicenseFamily)


@pytest.mark.parametrize("recipe_version", [0, 1])
def test_license_file_empty(recipe_version: int):
    meta = {
        "about": {
            "home": "a URL",
            "summary": "A test summary",
            "license": "LicenseRef-Something",
            "license_family": "LGPL",
            "license_file": None,
        }
    }
    lints = linter.lint_recipe(meta, recipe_version=recipe_version)
    assert_lint(lints, msg.r.LicenseFamily)


@pytest.mark.parametrize(
    "std_selector",
    ["unix", "linux or (osx and x86_64)"],
    ids=["plain", "or-conjunction"],
)
@pytest.mark.parametrize("with_linux", [True, False])
@pytest.mark.parametrize(
    "reverse_arch",
    # we reverse x64/arm64 separately per deployment target, stdlib & sdk
    [(False, False, False), (True, True, True), (False, True, False)],
    ids=["False", "True", "mixed"],
)
@pytest.mark.parametrize(
    "v_std,sdk,exp_lint",
    [
        # only stdlib -> no warning
        (["11.0", "11.0"], None, None),
        (["11.1"], None, None),
        # only stdlib, but outdated -> warn
        (["10.9", "11.0"], None, "You are"),
        (["10.9"], None, "You are"),
        # sdk below stdlib -> warn
        (["11.0", "12.0"], ["10.12"], "You are"),
        (["11.0", "12.0"], ["10.12", "12.0"], "You are"),
        # sdk above stdlib -> no warning
        (["11.0", "12.0"], ["12.0", "12.0"], None),
        # only sdk -> no warning
        (None, ["11.0"], None),
        (None, ["11.1", "12.0"], None),
        # only sdk, but below global baseline -> warning
        (None, ["10.12"], "You are"),
        (None, ["10.12", "11.0"], "You are"),
    ],
)
def test_cbc_osx_lints_variants_yaml(
    std_selector, with_linux, reverse_arch, v_std, sdk, exp_lint
):
    # v1 recipes using conda_build_config.yaml are covered by test_cbc_osx_lints
    with tmp_directory() as recipe_dir:
        recipe_dir = Path(recipe_dir)
        recipe_dir.joinpath("recipe.yaml").write_text("package:\n  name: foo")

        recipe_dir.joinpath("conda-forge.yml").write_text(
            "conda_build_tool: rattler-build"
        )

        with open(recipe_dir / "variants.yaml", "a") as fh:
            if v_std is not None or with_linux:
                arch1 = "arm64" if reverse_arch[1] else "x86_64"
                arch2 = "x86_64" if reverse_arch[1] else "arm64"

                fh.write(textwrap.dedent("c_stdlib_version:\n"))

                if v_std is not None:
                    fh.write(textwrap.dedent(f"""\
                            - if: {std_selector} and {arch1}
                              then: {v_std[0]}
                        """))
                if v_std is not None and len(v_std) > 1:
                    fh.write(textwrap.dedent(f"""\
                            - if: {std_selector} and {arch2}
                              then: {v_std[1]}
                        """))
                if with_linux:
                    fh.write(textwrap.dedent("""\
                            - if: linux
                              then: 2.17
                        """))
            if sdk is not None:
                # often SDK is set uniformly for osx; test this as well
                if len(sdk) == 2:
                    fh.write(textwrap.dedent(f"""\
                            MACOSX_SDK_VERSION:
                              - if: osx and {"arm64" if reverse_arch[2] else "x86_64"}
                                then: {sdk[0]}
                              - if: osx and {"x86_64" if reverse_arch[2] else "arm64"}
                                then: {sdk[1]}
                        """))
                else:
                    fh.write(textwrap.dedent(f"""\
                            MACOSX_SDK_VERSION:
                              - if: osx
                                then: {sdk[0]}
                        """))
        # run the linter
        lints = linter.main(recipe_dir, conda_forge=True)
        # show CBC/hints for debugging
        lines = recipe_dir.joinpath("variants.yaml").read_text().splitlines()
        print("\n".join(lines))
        print(lints)

        # validate against expectations
        if exp_lint is None:
            for slug in [
                "Conflicting spec",
                "You are",
                "In your conda_build_config.yaml",
            ]:
                assert not any(lint.startswith(slug) for lint in lints)
        else:
            assert any(lint.startswith(exp_lint) for lint in lints)


_DUMMY_GLOBAL_COMPILERS = {
    "linux": {
        "c_compiler": ["gcc"],
        "c_compiler_version": [15],
        "cxx_compiler": ["gxx"],
        "cxx_compiler_version": [15],
    },
    "osx": {
        "c_compiler": ["clang"],
        "c_compiler_version": [22],
        "cxx_compiler": ["clangxx"],
        "cxx_compiler_version": [22],
    },
    "win": {
        "c_compiler": ["vs"],
        "c_compiler_version": [2022],
        "cxx_compiler": ["vs"],
        "cxx_compiler_version": [2022],
    },
}

_WIN = "win-64, win-arm64"
_LINUX = "linux-64, linux-aarch64, linux-ppc64le, linux-riscv64, linux-s390x"
_COMPILER_OVERRIDE_MESSAGES = (
    msg.rv.CompilerOverrideWithoutVersion,
    msg.rv.RedundantCompilerOverride,
    msg.rv.VersionInCompilerName,
)


@pytest.mark.parametrize(
    "config_fn,config,expected",
    [
        pytest.param(
            "conda_build_config.yaml",
            """
            cxx_compiler:         # [win]
              - clang-cl          # [win]
            """,
            [
                (
                    msg.rv.CompilerOverrideWithoutVersion,
                    dict(
                        key="cxx_compiler",
                        value="clang-cl",
                        subdirs=_WIN,
                        default_version="2022",
                    ),
                )
            ],
            id="clang-cl-without-version",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            cxx_compiler:         # [win]
              - clang-cl          # [win]
            cxx_compiler_version: # [win]
              - 22                # [win]
            """,
            [],
            id="clang-cl-with-version",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            cxx_compiler:         # [win and arm64]
              - clang-cl          # [win and arm64]
            """,
            [
                (
                    msg.rv.CompilerOverrideWithoutVersion,
                    dict(
                        key="cxx_compiler",
                        value="clang-cl",
                        subdirs="win-arm64",
                        default_version="2022",
                    ),
                )
            ],
            id="clang-cl-win-arm64-only",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            c_compiler:           # [win]
              - vs2019            # [win]
            c_compiler_version:   # [win]
              - 2019              # [win]
            """,
            [
                (
                    msg.rv.VersionInCompilerName,
                    dict(
                        key="c_compiler",
                        value="vs2019",
                        subdirs=_WIN,
                        year="2019",
                        default_version="2022",
                    ),
                )
            ],
            id="vs2019-with-version",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            cxx_compiler:         # [win]
              - vs2022            # [win]
            cxx_compiler_version: # [win]
              - 2022              # [win]
            """,
            [
                (
                    msg.rv.VersionInCompilerName,
                    dict(
                        key="cxx_compiler",
                        value="vs2022",
                        subdirs=_WIN,
                        year="2022",
                        default_version="2022",
                    ),
                )
            ],
            id="vs2022-with-version",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            c_compiler:
              - clang             # [unix]
              - vs2019            # [win]
            c_compiler_version:
              - 18                # [unix]
            """,
            [
                (
                    msg.rv.VersionInCompilerName,
                    dict(
                        key="c_compiler",
                        value="vs2019",
                        subdirs=_WIN,
                        year="2019",
                        default_version="2022",
                    ),
                )
            ],
            id="version-only-for-other-platforms",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            c_compiler:           # [linux]
              - clang             # [linux]
            """,
            [
                (
                    msg.rv.CompilerOverrideWithoutVersion,
                    dict(
                        key="c_compiler",
                        value="clang",
                        subdirs=_LINUX,
                        default_version="15",
                    ),
                )
            ],
            id="clang-on-linux-without-version",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            c_compiler:           # [win]
              - vs                # [win]
            """,
            [
                (
                    msg.rv.RedundantCompilerOverride,
                    dict(key="c_compiler", value="vs", subdirs=_WIN),
                )
            ],
            id="same-as-global",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            cxx_compiler:         # [linux]
              - gxx               # [linux]
            cxx_compiler_version: # [linux]
              - 15                # [linux]
            """,
            [
                (
                    msg.rv.RedundantCompilerOverride,
                    dict(key="cxx_compiler", value="gxx", subdirs=_LINUX),
                )
            ],
            id="same-as-global-with-same-version",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            cxx_compiler:         # [linux]
              - gxx               # [linux]
            cxx_compiler_version: # [linux]
              - 14                # [linux]
            """,
            [],
            id="same-name-older-version",
        ),
        pytest.param(
            "conda_build_config.yaml",
            """
            cxx_compiler:         # [win and cuda_compiler_version != "None"]
              - clang-cl          # [win and cuda_compiler_version != "None"]
            """,
            # like conda-build, unknown variant keys in selectors count as False
            [
                (
                    msg.rv.CompilerOverrideWithoutVersion,
                    dict(
                        key="cxx_compiler",
                        value="clang-cl",
                        subdirs=_WIN,
                        default_version="2022",
                    ),
                )
            ],
            id="selector-on-variant-key",
        ),
        pytest.param(
            "variants.yaml",
            """
            cxx_compiler:
              - if: win
                then: clang-cl
            """,
            [
                (
                    msg.rv.CompilerOverrideWithoutVersion,
                    dict(
                        key="cxx_compiler",
                        value="clang-cl",
                        subdirs=_WIN,
                        default_version="2022",
                    ),
                )
            ],
            id="variants-yaml-without-version",
        ),
        pytest.param(
            "variants.yaml",
            """
            cxx_compiler:
              - if: win
                then: clang-cl
            cxx_compiler_version:
              - if: win
                then: 22
            """,
            [],
            id="variants-yaml-with-version",
        ),
        pytest.param(
            "variants.yaml",
            """
            c_compiler:
              - if: win
                then: vs2022
            """,
            [
                (
                    msg.rv.VersionInCompilerName,
                    dict(
                        key="c_compiler",
                        value="vs2022",
                        subdirs=_WIN,
                        year="2022",
                        default_version="2022",
                    ),
                )
            ],
            id="variants-yaml-vs2022",
        ),
        pytest.param(
            "variants.yaml",
            """
            c_compiler:
              - if: unix
                then: clang
              - if: win
                then: vs2019
            c_compiler_version:
              - if: unix
                then: 18
            """,
            [
                (
                    msg.rv.VersionInCompilerName,
                    dict(
                        key="c_compiler",
                        value="vs2019",
                        subdirs=_WIN,
                        year="2019",
                        default_version="2022",
                    ),
                )
            ],
            id="variants-yaml-version-only-for-unix",
        ),
        pytest.param(
            "variants.yaml",
            """
            c_compiler:
              - if: win
                then: vs
            """,
            [
                (
                    msg.rv.RedundantCompilerOverride,
                    dict(key="c_compiler", value="vs", subdirs=_WIN),
                )
            ],
            id="variants-yaml-same-as-global",
        ),
    ],
)
def test_compiler_overrides(config_fn, config, expected, monkeypatch):
    monkeypatch.setattr(
        "conda_smithy.linter.lints._try_get_global_pinning_for_subdir",
        lambda subdir: _DUMMY_GLOBAL_COMPILERS[subdir.split("-")[0]],
    )
    with tmp_directory() as rdir:
        rdir = Path(rdir)
        recipe_version = 1 if config_fn == "variants.yaml" else 0
        recipe_fn = "recipe.yaml" if recipe_version == 1 else "meta.yaml"
        rdir.joinpath(recipe_fn).write_text("package:\n  name: foo\n")
        rdir.joinpath(config_fn).write_text(textwrap.dedent(config))
        lints = list(
            linter.lint_recipe(
                {}, str(rdir), conda_forge=True, recipe_version=recipe_version
            )
        )

    found = [x for x in lints if isinstance(x, _COMPILER_OVERRIDE_MESSAGES)]
    assert found == [
        message_cls(recipe_config_file=config_fn, **conditions)
        for message_cls, conditions in expected
    ]


def test_compiler_overrides_without_global_pinning(monkeypatch):
    monkeypatch.setattr(
        "conda_smithy.linter.lints._try_get_global_pinning_for_subdir",
        lambda subdir: None,
    )
    with tmp_directory() as rdir:
        rdir = Path(rdir)
        rdir.joinpath("meta.yaml").write_text("package:\n  name: foo\n")
        rdir.joinpath("conda_build_config.yaml").write_text(
            "cxx_compiler:  # [win]\n  - clang-cl  # [win]\n"
        )
        lints = linter.lint_recipe({}, str(rdir), conda_forge=True)
        assert_no_lint(lints, _COMPILER_OVERRIDE_MESSAGES)


def test_duplicated_recipes():
    recipe_content = "package:\n  name: foo"
    with tmp_directory() as recipe_dir:
        recipe_dir = Path(recipe_dir)
        recipe_dir.joinpath("recipe.yaml").write_text(recipe_content)
        recipe_dir.joinpath("meta.yaml").write_text(recipe_content)

        # run the linter
        lints = linter.main(recipe_dir)
        assert any(lint.startswith("Recipe folder contains both") for lint in lints)


@pytest.mark.parametrize("recipe_version", [0, 1])
def test_duplicated_recipe_configs(recipe_version):
    recipe_content = "package:\n  name: foo"
    config_content = "c_stdlib_version:\n - 2.17"
    with tmp_directory() as recipe_dir:
        recipe_dir = Path(recipe_dir)
        if recipe_version == 1:
            recipe_dir.joinpath("recipe.yaml").write_text(recipe_content)
            recipe_dir.joinpath("conda-forge.yml").write_text(
                "conda_build_tool: rattler-build"
            )
        else:
            recipe_dir.joinpath("meta.yaml").write_text(recipe_content)

        # write both config formats
        recipe_dir.joinpath("conda_build_config.yaml").write_text(config_content)
        recipe_dir.joinpath("variants.yaml").write_text(config_content)

        # run the linter
        lints = linter.main(recipe_dir)
        assert any(lint.startswith("Found two recipe config") for lint in lints)


@pytest.mark.parametrize(
    "recipe_version,config_file",
    [(0, "conda_build_config.yaml"), (0, "variants.yaml"), (1, "variants.yaml")],
)
def test_lint_macdt(recipe_version, config_file):
    recipe_content = "package:\n  name: foo"
    with tmp_directory() as recipe_dir:
        recipe_dir = Path(recipe_dir)
        if recipe_version == 1:
            recipe_dir.joinpath("recipe.yaml").write_text(recipe_content)
            recipe_dir.joinpath("conda-forge.yml").write_text(
                "conda_build_tool: rattler-build"
            )
        else:
            recipe_dir.joinpath("meta.yaml").write_text(recipe_content)

        if config_file == "conda_build_config.yaml":
            payload = "MACOSX_DEPLOYMENT_TARGET:\n  - 10.13  # [osx]"
        else:
            payload = "MACOSX_DEPLOYMENT_TARGET:\n  - if: osx\n    then: 10.13"

        recipe_dir.joinpath(config_file).write_text(payload)

        # run the linter
        lints = linter.main(recipe_dir, conda_forge=True)
        assert any(lint.startswith("The `MACOSX_DEPLOYMENT_TARGET`") for lint in lints)


def assert_lint(
    lints: Iterable[LinterMessage],
    types: type | tuple[type, ...],
    /,
    *,
    _present: bool = True,
    **conditions: dict[str, Any],
):
    """
    Verify whether lints match the specified condition.

    Check whether the lints iterable contains at least one lint of the specified
    type and having attributes specified as kwargs.
    """

    def match_conditions(lint: LinterMessage) -> bool:
        return all(getattr(lint, key) == value for key, value in conditions.items())

    all_lints = list(lints)
    lints_by_type = [x for x in all_lints if isinstance(x, types)]
    lints_by_condition = [x for x in lints_by_type if match_conditions(x)]
    if not _present:
        assert (
            not lints_by_condition
        ), f"Lints unexpectedly matched: {lints_by_condition}"
    else:
        assert all_lints, "No lints produced"
        assert lints_by_type, f"No lints are of {types} types; found {all_lints}"
        assert (
            lints_by_condition
        ), f"No lints have expected parameters: {conditions}; found {lints_by_type}"


def assert_no_lint(
    lints: Iterable[LinterMessage],
    types: type | tuple[type, ...],
    /,
    **conditions: dict[str, Any],
):
    """
    Verify whether no lints matching the specified condition were triggered.

    Check whether the lints iterable contains no lints of the specified type
    and having attributes specified as kwargs.
    """
    assert_lint(lints, types, _present=False, **conditions)


@pytest.mark.parametrize("noarch_value", [True, "true", "foo", "null", "none"])
@pytest.mark.parametrize("recipe_version", [0, 1])
def test_noarch_value_invalid(recipe_version, noarch_value):
    meta = {"build": {"noarch": noarch_value}}
    lints = linter.lint_recipe(meta, recipe_version=recipe_version)
    assert_lint(lints, msg.r.NoarchValue)


@pytest.mark.parametrize("noarch_value", ["python", "generic"])
@pytest.mark.parametrize("recipe_version", [0, 1])
def test_noarch_value_valid(recipe_version, noarch_value):
    meta = {"build": {"noarch": noarch_value}}
    lints = linter.lint_recipe(meta, recipe_version=recipe_version)
    assert_no_lint(lints, msg.r.NoarchValue)


def test_noarch_value_recipe_v0_rejects_conditional():
    meta = {"build": {"noarch": '{{ "python" if use_noarch }}'}}
    lints = linter.lint_recipe(meta)
    assert_lint(lints, msg.r.NoarchValue, given=meta["build"]["noarch"])


def test_noarch_value_recipe_v1_allows_conditional_no_context():
    # unknown variables are rendered as False by render_recipe_with_context
    meta = {"build": {"noarch": '${{ "python" if unknown_var }}'}}
    lints = linter.lint_recipe(meta, recipe_version=1)
    assert_no_lint(lints, msg.r.NoarchValue)


@pytest.mark.parametrize("use_noarch", [True, False])
@pytest.mark.parametrize("value", ["~", "null", "none", None])
def test_noarch_value_recipe_v1_allows_rendered_conditional(use_noarch, value):
    meta = {
        "context": {"use_noarch": use_noarch},
        "build": {"noarch": f'${{{{ "python" if use_noarch else "{value}" }}}}'},
    }
    lints = linter.lint_recipe(meta, recipe_version=1)
    assert_no_lint(lints, msg.r.NoarchValue)


@pytest.mark.parametrize("use_noarch", [True, False])
@pytest.mark.parametrize("value", ["none", None])
def test_noarch_value_recipe_v1_allows_rendered_conditional_value_not_quoted(
    use_noarch, value
):
    meta = {
        "context": {"use_noarch": use_noarch},
        "build": {"noarch": f'${{{{ "python" if use_noarch else {value} }}}}'},
    }
    lints = linter.lint_recipe(meta, recipe_version=1)
    assert_no_lint(lints, msg.r.NoarchValue)


@pytest.mark.parametrize("use_noarch", [True, False])
def test_noarch_value_recipe_v1_allows_rendered_conditional_no_else(use_noarch):
    meta = {
        "context": {"use_noarch": use_noarch},
        "build": {"noarch": '${{ "python" if use_noarch }}'},
    }
    lints = linter.lint_recipe(meta, recipe_version=1)
    assert_no_lint(lints, msg.r.NoarchValue)


def test_noarch_value_recipe_v1_rejects_invalid_rendered_conditional():
    meta = {
        "context": {"use_noarch": True},
        "build": {"noarch": '${{ "banana" if use_noarch else none }}'},
    }
    lints = linter.lint_recipe(meta, recipe_version=1)
    assert_lint(lints, msg.r.NoarchValue, given=meta["build"]["noarch"])


@pytest.mark.parametrize("recipe_version", [0, 1])
def test_bad_top_level(recipe_version: int):
    meta = OrderedDict([["package", {}], ["build", {}], ["sources", {}]])
    lints = linter.lint_recipe(meta, recipe_version=recipe_version)
    assert_lint(lints, msg.r.UnexpectedSection, section="sources")


class TestLinter(unittest.TestCase):
    def test_recipe_v1_bad_top_level_single_output(self):
        meta = OrderedDict([["recipe", {}], ["build", {}], ["source", {}]])
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_lint(lints, msg.r.UnexpectedSection, section="recipe")

    def test_recipe_v1_bad_top_level_multi_output(self):
        meta = OrderedDict(
            [["package", {}], ["build", {}], ["source", {}], ["outputs", []]]
        )
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_lint(lints, msg.r.UnexpectedSection, section="package")

    def test_bad_order(self):
        meta = OrderedDict([["package", {}], ["build", {}], ["source", {}]])
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.SectionOrder, order=["package", "source", "build"])

    def test_missing_about_license_and_summary(self):
        meta = {"about": {"home": "a URL"}}
        lints = list(linter.lint_recipe(meta))
        assert_lint(lints, msg.r.MissingAboutItem, item="license")
        assert_lint(lints, msg.r.MissingAboutItem, item="summary")

    def test_bad_about_license(self):
        meta = {
            "about": {
                "home": "a URL",
                "summary": "A test summary",
                "license": "unknown",
            }
        }
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.UnknownLicense)

    def test_bad_about_license_family(self):
        meta = {
            "about": {
                "home": "a URL",
                "summary": "A test summary",
                "license": "BSD 3-clause",
                "license_family": "BSD3",
            }
        }
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.InvalidLicenseFamily, license_family="BSD3")

    def test_missing_about_home(self):
        meta = {"about": {"license": "BSD", "summary": "A test summary"}}
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.MissingAboutItem, item="home")

    def test_missing_about_homepage_empty(self):
        meta = {"about": {"homepage": "", "summary": "", "license": ""}}
        lints = list(linter.lint_recipe(meta, recipe_version=1))
        assert_lint(lints, msg.r.MissingAboutItem, item="homepage")
        assert_lint(lints, msg.r.MissingAboutItem, item="license")
        assert_lint(lints, msg.r.MissingAboutItem, item="summary")

    def test_missing_about_home_empty(self):
        meta = {"about": {"home": "", "summary": "", "license": ""}}
        lints = list(linter.lint_recipe(meta))
        assert_lint(lints, msg.r.MissingAboutItem, item="home")
        assert_lint(lints, msg.r.MissingAboutItem, item="license")
        assert_lint(lints, msg.r.MissingAboutItem, item="summary")

    def test_maintainers_section(self):
        lints = linter.lint_recipe({"extra": {"recipe-maintainers": []}})
        assert_lint(lints, msg.r.NoMaintainers)

        # No extra section at all.
        lints = linter.lint_recipe({})
        assert_lint(lints, msg.r.NoMaintainers)

        lints = linter.lint_recipe({"extra": {"recipe-maintainers": ["a"]}})
        assert_no_lint(lints, msg.r.NoMaintainers)

        lints = linter.lint_recipe({"extra": ["recipe-maintainers"]})
        assert_lint(lints, msg.r.SectionHasInvalidType, name="extra")

        lints = linter.lint_recipe({"extra": {"recipe-maintainers": "Luke"}})
        assert_lint(lints, msg.r.MaintainersMustBeList)

    def test_feedstock_name_endswith_feedstock(self):
        # Should lint when feedstock-name ends with "-feedstock"
        lints = linter.lint_recipe({"extra": {"feedstock-name": "foo-feedstock"}})
        assert_lint(lints, msg.r.ExtraFeedstockNameSuffix)

        # Should not lint when feedstock-name doesn't end with "-feedstock"
        lints = linter.lint_recipe({"extra": {"feedstock-name": "foo"}})
        assert_no_lint(lints, msg.r.ExtraFeedstockNameSuffix)

        # Should not lint when feedstock-name is absent
        lints = linter.lint_recipe({"extra": {"recipe-maintainers": ["a"]}})
        assert_no_lint(lints, msg.r.ExtraFeedstockNameSuffix)

    def test_test_section(self):
        lints = linter.lint_recipe({})
        assert_lint(lints, msg.r.RequiredTests)

        lints = linter.lint_recipe({"test": {"files": "foo"}})
        assert_lint(lints, msg.r.RequiredTests)

        lints = linter.lint_recipe({"test": {"imports": "sys"}})
        assert_no_lint(lints, msg.r.RequiredTests)

        lints = linter.lint_recipe({"outputs": [{"name": "foo"}]})
        assert_lint(lints, msg.r.RequiredTests)

        lints = linter.lint_recipe(
            {"outputs": [{"name": "foo", "test": {"files": "foo"}}]}
        )
        assert_lint(lints, msg.r.RequiredTests)

        lints = linter.lint_recipe(
            {"outputs": [{"name": "foo", "test": {"imports": "sys"}}]}
        )
        assert_no_lint(lints, msg.r.RequiredTests)

        lints = list(
            linter.lint_recipe(
                {
                    "outputs": [
                        {"name": "foo", "test": {"imports": "sys"}},
                        {"name": "foobar", "test": {"files": "hi"}},
                    ]
                }
            )
        )
        assert_no_lint(lints, msg.r.RequiredTests)
        assert_lint(lints, msg.r.RecommendedTests, output="foobar")

        lints = list(
            linter.lint_recipe(
                {
                    "outputs": [
                        {"name": "foo", "test": {"script": "test-foo.sh"}},
                        {"name": "foobar", "test": {"script": "test-foobar.pl"}},
                    ]
                }
            )
        )
        assert_no_lint(lints, msg.r.RequiredTests)
        assert_lint(lints, msg.r.RecommendedTests, output="foobar")

    def test_recipe_v1_test_section(self):
        lints = linter.lint_recipe({}, recipe_version=1)
        assert_lint(lints, msg.r.RequiredTests)

        lints = linter.lint_recipe({"tests": [{"script": "sys"}]}, recipe_version=1)
        assert_no_lint(lints, msg.r.RequiredTests)

        lints = linter.lint_recipe(
            {"outputs": [{"package": {"name": "foo"}}]}, recipe_version=1
        )
        assert_lint(lints, msg.r.RequiredTests)

        lints = linter.lint_recipe(
            {
                "outputs": [
                    {
                        "package": {"name": "foo"},
                        "tests": [{"python": {"imports": ["sys"]}}],
                    }
                ]
            },
            recipe_version=1,
        )
        assert_no_lint(lints, msg.r.RequiredTests)

        lints = list(
            linter.lint_recipe(
                {
                    "outputs": [
                        {"package": {"name": "foo"}, "tests": {"script": "sys"}},
                        {"package": {"name": "foobar"}},
                    ]
                },
                recipe_version=1,
            )
        )
        assert_no_lint(lints, msg.r.RequiredTests)
        assert_lint(lints, msg.r.RecommendedTests, output="foobar")

    def test_test_section_with_recipe(self):
        # If we have a run_test.py file, we shouldn't need to provide
        # other tests.

        with tmp_directory() as recipe_dir:
            lints = linter.lint_recipe({}, recipe_dir)
            assert_lint(lints, msg.r.RequiredTests)

            with open(os.path.join(recipe_dir, "run_test.py"), "w") as fh:
                fh.write("# foo")
            lints = linter.lint_recipe({}, recipe_dir)
            assert_no_lint(lints, msg.r.RequiredTests)

    def test_recipe_v1_test_section_with_recipe(self):
        with tmp_directory() as recipe_dir:
            lints = linter.lint_recipe({}, recipe_dir, recipe_version=1)
            assert_lint(lints, msg.r.RequiredTests)

            # Note: v1 recipes have no implicit "run_test.py" support
            with open(os.path.join(recipe_dir, "run_test.py"), "w") as fh:
                fh.write("# foo")
            lints = linter.lint_recipe({}, recipe_dir, recipe_version=1)
            assert_lint(lints, msg.r.RequiredTests)

    def test_jinja2_vars(self):
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write("""
                    package:
                       name: foo
                    requirements:
                      run:
                        - {{name}}
                        - {{ x.update({4:5}) }}
                        - {{ name}}
                        - {{ name }}
                        - {{name|lower}}
                        - {{ name|lower}}
                        - {{name|lower }}
                        - {{ name|lower }}
                    """)

            lints = linter.lint_recipe({}, recipe_dir)
            assert_lint(lints, msg.r.JinjaExpression, lines=[6, 8, 10, 11, 12])

    def test_recipe_v1_jinja2_vars(self):
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "recipe.yaml"), "w") as fh:
                fh.write("""
                    package:
                       name: foo
                    requirements:
                      run:
                        - ${{name}}
                        - ${{ x.update({4:5}) }}
                        - ${{ name}}
                        - ${{ name }}
                        - ${{name|lower}}
                        - ${{ name|lower}}
                        - ${{name|lower }}
                        - ${{ name|lower }}
                    """)

            lints = linter.lint_recipe({}, recipe_dir, recipe_version=1)
            assert_lint(lints, msg.r.JinjaExpression, lines=[6, 8, 10, 11, 12])

    def test_selectors(self):
        with tmp_directory() as recipe_dir:

            def assert_selector(selector, is_good=True):
                with self.subTest(selector):
                    with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                        fh.write(f"""
                                package:
                                   name: foo_py2  # [py2k]
                                   {selector}
                                 """)
                    lints = linter.lint_recipe({}, recipe_dir)
                    if is_good:
                        assert_no_lint(lints, msg.r.FormattedSelectors)
                    else:
                        assert_lint(lints, msg.r.FormattedSelectors, lines=[3])

            assert_selector("name: foo_py3      # [py3k]")
            assert_selector("name: foo_py3  [py3k]", is_good=False)
            assert_selector("name: foo_py3  #[py3k]", is_good=False)
            assert_selector("name: foo_py3 # [py3k]", is_good=False)

    def test_python_selectors(self):
        with tmp_directory() as recipe_dir:

            def assert_python_selector(meta_string, is_good=False, kind="lint"):
                with self.subTest(meta_string):
                    assert kind in ("lint", "hint")
                    with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                        fh.write(meta_string)
                    lints = linter.lint_recipe({}, recipe_dir)
                    if is_good:
                        assert_no_lint(
                            lints,
                            (
                                msg.r.OldPythonSelectorsHint,
                                msg.r.OldPythonSelectorsLint,
                            ),
                        )
                    else:
                        if kind == "hint":
                            expected = msg.r.OldPythonSelectorsHint
                        else:
                            expected = msg.r.OldPythonSelectorsLint
                        assert_lint(lints, expected, lines=[4])

            assert_python_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello" # [py27]
                            """,
                kind="hint",
            )
            assert_python_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello" # [py310]
                            """,
                kind="lint",
            )
            assert_python_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello" # [py38]
                            """,
                kind="lint",
            )
            assert_python_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello"   #   [py36]
                            """,
                kind="hint",
            )
            assert_python_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello"  # [win or py37]
                            """,
                kind="lint",
            )
            assert_python_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello"  # [py37 or win]
                            """,
                kind="lint",
            )
            assert_python_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello"  # [unix or py37 or win]
                            """,
                kind="lint",
            )
            assert_python_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello"  # [unix or py37 or py27]
                            """,
                kind="lint",
            )
            assert_python_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello"  # [py==37]
                            """,
                is_good=True,
            )

    def test_noarch_selectors(self):
        expected_start = "`noarch` packages can't have"

        with tmp_directory() as recipe_dir:

            def assert_noarch_selector(
                meta_string, line_number=None, is_good=False, skip=False
            ):
                with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                    fh.write(meta_string)
                if skip:
                    with open(os.path.join(recipe_dir, "conda-forge.yml"), "w") as fh:
                        fh.write("""
linter:
  skip:
    - lint_noarch_selectors
""")
                lints = linter.main(recipe_dir)
                if skip:
                    os.remove(os.path.join(recipe_dir, "conda-forge.yml"))

                if is_good:
                    message = (
                        "Found lints when there shouldn't have "
                        f"been a lint for '{meta_string}'."
                    )
                else:
                    message = f"Expected lints for '{meta_string}', but didn't get any."
                self.assertEqual(
                    not is_good,
                    any(lint.startswith(expected_start) for lint in lints),
                    message,
                )
                self.assertEqual(
                    not is_good,
                    any(
                        lint.startswith(expected_start)
                        and f"or selector on line {line_number}" in lint
                        for lint in lints
                    ),
                )

            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              skip: true  # [py2k]
                            """,
                line_number=4,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: generic
                              skip: true  # [win]
                            """,
                line_number=4,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: generic
                              skip: true  # [win]
                            """,
                is_good=True,
                skip=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              skip: true  #
                            """,
                is_good=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello" # [unix]
                                - echo "hello" # [win]
                            """,
                is_good=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello" # [unix]
                                - echo "hello" # [win]
                              requirements:
                                build:
                                  - python
                            """,
                is_good=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello" # [unix]
                                - echo "hello" # [win]
                              requirements:
                                build:
                                  - python
                                host: # empty sections are allowed and ignored
                                run: # empty sections are allowed and ignored
                              tests:
                                commands:
                                  - cp asd qwe  # [unix]
                            """,
                is_good=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello" # [unix]
                                - echo "hello" # [win]
                              requirements:
                                build:
                                  - python
                                  - enum34     # [py2k]
                              tests:
                                commands:
                                  - cp asd qwe  # [unix]
                            """,
                is_good=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              requirements:
                                build: # empty sections are allowed and ignored
                                run:
                                  - python
                                  - enum34     # [py2k]
                            """,
                line_number=8,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              requirements:
                                host:
                                  - python
                                  - enum34     # [py2k]
                            """,
                line_number=7,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              requirements:
                                host:
                                  - enum34     # [py2k]
                                run:
                                  - python
                            """,
                line_number=6,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              requirements:
                                host:
                                  - python
                                run:
                                  - enum34     # [py2k]
                            """,
                line_number=8,
            )

    def test_recipe_v1_noarch_selector_allows_cbc_variant_keys(self):
        # gh-2337
        expected_start = "`noarch` packages can't have"
        recipe = """
package:
  name: test
  version: "1.0"
build:
  noarch: generic
requirements:
  run:
    - if: build_win
      then: __win
      else: __unix
"""

        def run(with_cbc):
            with tmp_directory() as recipe_dir:
                with open(os.path.join(recipe_dir, "recipe.yaml"), "w") as fh:
                    fh.write(recipe)
                with open(os.path.join(recipe_dir, "conda-forge.yml"), "w") as fh:
                    fh.write("conda_build_tool: rattler-build\n")
                if with_cbc:
                    with open(
                        os.path.join(recipe_dir, "conda_build_config.yaml"), "w"
                    ) as fh:
                        fh.write("build_win:\n  - true\n  - false\n")
                lints = linter.main(recipe_dir, feedstock_dir=recipe_dir)
                return [lint for lint in lints if lint.startswith(expected_start)]

        self.assertEqual(run(with_cbc=True), [])
        # build_win is an unknown noun without the cbc file, so it should still lint
        self.assertTrue(run(with_cbc=False))

    def test_recipe_v1_noarch_selectors(self):
        expected_start = "`noarch` packages can't have"

        with tmp_directory() as recipe_dir:

            def assert_noarch_selector(
                meta_string,
                is_good=False,
                has_noarch=False,
                skip=False,
            ):
                with open(os.path.join(recipe_dir, "recipe.yaml"), "w") as fh:
                    fh.write(meta_string)

                with open(os.path.join(recipe_dir, "conda-forge.yml"), "w") as fh:
                    fh.write("conda_build_tool: rattler-build\n")
                    if has_noarch:
                        fh.write("""
noarch_platforms:
  - win_64
  - linux_64
""")
                    if skip:
                        fh.write("""
linter:
  skip:
    - lint_noarch_selectors
""")

                lints = linter.main(recipe_dir, feedstock_dir=recipe_dir)
                os.remove(os.path.join(recipe_dir, "conda-forge.yml"))
                if is_good:
                    message = (
                        "Found lints when there shouldn't have "
                        f"been a lint for '{meta_string}'."
                    )
                else:
                    message = f"Expected lints for '{meta_string}', but didn't get any."
                self.assertEqual(
                    not is_good,
                    any(lint.startswith(expected_start) for lint in lints),
                    message,
                )

            assert_noarch_selector("""
                            build:
                              noarch: python
                              skip:
                                - win
                """)
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              skip:
                                - win
                """,
                is_good=True,
                skip=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                            """,
                is_good=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              requirements:
                                build:
                                  - python
                            """,
                is_good=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                              script:
                                - if: unix
                                  then: echo "hello"
                                - if: win
                                  then: echo "hello"
                              requirements:
                                build:
                                  - python
                                  - if: win
                                    then:
                                      - enum34
                            """,
                is_good=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: python
                            requirements:
                                run:
                                  - python
                                  - if: win
                                    then:
                                      - enum34
                            """,
                is_good=True,
                has_noarch=True,
            )
            assert_noarch_selector(
                """
                            build:
                              noarch: ${{ "python" if use_noarch }}
                            requirements:
                              host:
                                - if: use_noarch
                                  then: python ${{ python_min }}.*
                                  else: python
                              run:
                                - if: use_noarch
                                  then: python >=${{ python_min }}
                                  else: python
                            """,
                is_good=True,
            )
            assert_noarch_selector("""
                            build:
                              noarch: python
                            requirements:
                              host:
                                - python
                                - if: win
                                  then:
                                    - enum34
                            """)

    def test_suggest_noarch(self):
        expected_start = "Whenever possible python packages should use noarch."

        with tmp_directory() as recipe_dir:

            def assert_noarch_hint(meta_string, is_good=False):
                with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                    fh.write(meta_string)
                lints, hints = linter.main(recipe_dir, return_hints=True)
                if is_good:
                    message = (
                        "Found hints when there shouldn't have "
                        f"been a lint for '{meta_string}'."
                    )
                else:
                    message = f"Expected hints for '{meta_string}', but didn't get any."
                self.assertEqual(
                    not is_good,
                    any(lint.startswith(expected_start) for lint in hints),
                    message,
                )

            assert_noarch_hint(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello"
                            requirements:
                              build:
                                - python
                                - pip
                            """,
                is_good=True,
            )
            assert_noarch_hint("""
                            build:
                              script:
                                - echo "hello"
                            requirements:
                              build:
                                - python
                                - pip
                            """)
            assert_noarch_hint(
                """
                            build:
                              script:
                                - echo "hello"
                            requirements:
                              build:
                                - python
                            """,
                is_good=True,
            )
            assert_noarch_hint(
                """
                            build:
                              script:
                                - echo "hello"
                            requirements:
                              build:
                                - python
                                - {{ compiler('c') }}
                                - pip
                            """,
                is_good=True,
            )

    def test_suggest_v1_noarch(self):
        expected_start = "Whenever possible python packages should use noarch."
        with tmp_directory() as recipe_dir:

            def assert_noarch_hint(meta_string, is_good=False):
                with open(os.path.join(recipe_dir, "recipe.yaml"), "w") as fh:
                    fh.write(meta_string)

                with open(os.path.join(recipe_dir, "conda-forge.yml"), "w") as fh:
                    fh.write("conda_build_tool: rattler-build")

                lints, hints = linter.main(
                    recipe_dir, return_hints=True, feedstock_dir=recipe_dir
                )
                if is_good:
                    message = (
                        "Found hints when there shouldn't have "
                        f"been a hint for '{meta_string}'."
                    )
                else:
                    message = f"Expected hints for '{meta_string}', but didn't get any."
                self.assertEqual(
                    not is_good,
                    any(lint.startswith(expected_start) for lint in hints),
                    message,
                )

            assert_noarch_hint(
                """
                            build:
                              noarch: python
                              script:
                                - echo "hello"
                            requirements:
                              build:
                                - python
                                - pip
                            """,
                is_good=True,
            )
            assert_noarch_hint("""
                            build:
                              script:
                                - echo "hello"
                            requirements:
                              build:
                                - python
                                - pip
                            """)
            assert_noarch_hint(
                """
                            build:
                              script:
                                - echo "hello"
                            requirements:
                              build:
                                - python
                            """,
                is_good=True,
            )
            assert_noarch_hint(
                """
                            build:
                              script:
                                - echo "hello"
                            requirements:
                              build:
                                - python
                                - ${{ compiler('c') }}
                                - pip
                            """,
                is_good=True,
            )

    def test_jinja_os_environ(self):
        # Test that we can use os.environ in a recipe. We don't care about
        # the results here.
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write("""
                        {% set version = os.environ.get('WIBBLE') %}
                        package:
                           name: foo
                           version: {{ version }}
                         """)
            linter.main(recipe_dir)

    def test_jinja_load_file_regex(self):
        # Test that we can use load_file_regex in a recipe. We don't care about
        # the results here.
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "sha256"), "w") as fh:
                fh.write("""
                        d0e46ea5fca7d4c077245fe0b4195a828d9d4d69be8a0bd46233b2c12abd2098  iwftc_osx.zip
                        8ce4dc535b21484f65027be56263d8b0d9f58e57532614e1a8f6881f3b8fe260  iwftc_win.zip
                        """)
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write("""
                        {% set sha256_osx = load_file_regex(load_file="sha256",
                                                        regex_pattern="(?m)^(?P<sha256>[0-9a-f]+)\\s+iwftc_osx.zip$",
                                                        from_recipe_dir=True)["sha256"] %}
                        package:
                          name: foo
                          version: {{ version }}
                        """)
            linter.main(recipe_dir)

    def test_jinja_load_file_data(self):
        # Test that we can use load_file_data in a recipe. We don't care about
        # the results here and/or the actual file data because the recipe linter
        # renders conda-build functions to just function stubs to pass the linting.
        # TODO: add *args and **kwargs for functions used to parse the file.
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write("""
                        {% set data = load_file_data("IDONTNEED", from_recipe_dir=True, recipe_dir=".") %}
                        package:
                          name: foo
                          version: {{ version }}
                        """)
            linter.main(recipe_dir)

    def test_jinja_load_setup_py_data(self):
        # Test that we can use load_setup_py_data in a recipe. We don't care about
        # the results here and/or the actual file data because the recipe linter
        # renders conda-build functions to just function stubs to pass the linting.
        # TODO: add *args and **kwargs for functions used to parse the file.
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write("""
                        {% set data = load_setup_py_data("IDONTNEED", from_recipe_dir=True, recipe_dir=".") %}
                        package:
                          name: foo
                          version: {{ version }}
                        """)
            linter.main(recipe_dir)

    def test_jinja_load_str_data(self):
        # Test that we can use load_str_data in a recipe. We don't care about
        # the results here and/or the actual file data because the recipe linter
        # renders conda-build functions to just function stubs to pass the linting.
        # TODO: add *args and **kwargs for functions used to parse the data.
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write("""
                        {% set data = load_str_data("IDONTNEED", "json") %}
                        package:
                          name: foo
                          version: {{ version }}
                        """)
            linter.main(recipe_dir)

    def test_jinja_os_sep(self):
        # Test that we can use os.sep in a recipe.
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write("""
                        package:
                           name: foo_
                           version: 1.0
                        build:
                          script: {{ os.sep }}
                         """)
            linter.main(recipe_dir)

    def test_target_platform(self):
        # Test that we can use target_platform in a recipe. We don't care about
        # the results here.
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write("""
                        package:
                           name: foo_{{ target_platform }}
                           version: 1.0
                         """)
            linter.main(recipe_dir)

    def test_missing_build_number(self):
        meta = {
            "build": {
                "skip": "True",
                "script": "python setup.py install",
                "number": 0,
            }
        }
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.BuildNumberMissing)

        meta = {"build": {"skip": "True", "script": "python setup.py install"}}
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.BuildNumberMissing)

    def test_bad_requirements_order(self):
        meta = {"requirements": OrderedDict([["run", ["a"]], ["build", ["a"]]])}
        lints = linter.lint_recipe(meta)
        assert_lint(
            lints,
            msg.r.RequirementsOrder,
            expected=["build", "host", "run"],
            seen=["run", "build"],
        )

        meta = {
            "requirements": OrderedDict(
                [["run", ["a"]], ["invalid", ["a"]], ["build", ["a"]]]
            )
        }
        lints = linter.lint_recipe(meta)
        assert_lint(
            lints,
            msg.r.RequirementsOrder,
            expected=["build", "host", "run"],
            seen=["run", "build"],
        )

        meta = {"requirements": OrderedDict([["build", ["a"]], ["run", ["a"]]])}
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.RequirementsOrder)

    def test_noarch_python_bound(self):
        meta = {
            "build": {"noarch": "python"},
            "requirements": {
                "host": [
                    "python",
                ],
                "run": [
                    "python",
                ],
            },
        }
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.PythonLowerBound)

        meta = {
            "build": {"noarch": "python"},
            "requirements": {
                "host": [
                    "python",
                ],
                "run": [
                    "python >=2.7",
                ],
            },
        }
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.PythonLowerBound)

        meta = {
            "build": {"noarch": "generic"},
            "requirements": {
                "host": [
                    "python",
                ],
                "run": [
                    "python",
                ],
            },
        }
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.PythonLowerBound)

    def test_no_sha_with_dl(self):
        lints = linter.lint_recipe({"source": {"url": None}})
        assert_lint(lints, msg.r.SourceHash)

        lints = linter.lint_recipe({"source": {"url": None, "sha1": None}})
        assert_no_lint(lints, msg.r.SourceHash)

        lints = linter.lint_recipe({"source": {"url": None, "sha256": None}})
        assert_no_lint(lints, msg.r.SourceHash)

        meta = {"source": {"url": None, "md5": None}}
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.SourceHash)

    def test_source_hash_empty_file(self):
        url = "http://example.com/a.tar.gz"

        for algorithm in ("sha256", "sha1", "md5"):
            meta = {
                "source": {
                    "url": url,
                    algorithm: hashlib.new(algorithm).hexdigest(),
                }
            }
            lints = linter.lint_recipe(meta)
            assert_lint(lints, msg.r.SourceHashEmptyFile, algorithm=algorithm)
            # a hash is present, so the "missing hash" lint must not also fire
            assert_no_lint(lints, msg.r.SourceHash)

        # matching should be case-insensitive
        meta = {"source": {"url": url, "sha256": hashlib.sha256(b"").hexdigest()}}
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.SourceHashEmptyFile, algorithm="sha256")

        # a real checksum must not trigger it
        meta = {
            "source": {
                "url": url,
                "sha256": "3a6943c75a0d292ab6e008bce58ee6503776969479f991f5ad03a5d877af29ae",
            }
        }
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.SourceHashEmptyFile)

        # without a url the check does not apply
        meta = {"source": {"sha256": hashlib.sha256(b"").hexdigest()}}
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.SourceHashEmptyFile)

    def test_redundant_license(self):
        meta = {
            "about": {
                "home": "a URL",
                "summary": "A test summary",
                "license": "MIT License",
            }
        }
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.LicenseFieldMentionsLicense)

    def test_spdx_license(self):
        licenses = {
            "BSD-100": False,
            "GPL-2.0": False,
            "GPL-2.0-only": True,
            "Other": False,
            "GPL-2.0-or-later or MIT": True,
            "LGPL-2.0-only | MIT": False,
            "LLVM-exception": False,
            "LicenseRef-kebab-case-2--with.dots OR MIT": True,
            "LicenseRef-HDF5": True,
            "LicenseRef-@HDF5": False,
        }
        for license, good in licenses.items():
            with self.subTest(license):
                meta = {"about": {"license": license}}
                lints = linter.lint_recipe(meta)
                if good:
                    assert_no_lint(lints, msg.r.LicenseSpdx)
                else:
                    assert_lint(lints, msg.r.LicenseSpdx)

    def test_spdx_license_exception(self):
        licenses = {
            "Apache 2.0 WITH LLVM-exception": True,
            "Apache 2.0 WITH LLVM2-exception": False,
        }
        for license, good in licenses.items():
            with self.subTest(license):
                meta = {"about": {"license": license}}
                lints = linter.lint_recipe(meta)
                if good:
                    assert_no_lint(lints, msg.r.InvalidLicenseException)
                else:
                    assert_lint(lints, msg.r.InvalidLicenseException)

    def test_recipe_name(self):
        meta = {"package": {"name": "mp++"}}
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.InvalidPackageName)

    def test_recipe_v1_recipe_name(self):
        meta = {"package": {"name": "mp++"}}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_lint(lints, msg.r.InvalidPackageName)

        meta_with_context = {
            "context": {"blah": "mp++"},
            "package": {"name": "${{ blah }}"},
        }  # noqa
        lints = linter.lint_recipe(meta_with_context, recipe_version=1)
        assert_lint(lints, msg.r.InvalidPackageName)

        meta_with_context = {"recipe": {"name": "mp++"}, "outputs": []}  # noqa
        lints = linter.lint_recipe(meta_with_context, recipe_version=1)
        assert_lint(lints, msg.r.InvalidPackageName)

        # variable may be defined e.g. in conda_build_config.yaml
        # https://github.com/conda-forge/conda-smithy/issues/2224
        meta = {"package": {"name": "${{ variant_name }}"}}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_no_lint(lints, msg.r.InvalidPackageName)

    @pytest.mark.skipif(platform.system() == "Windows", reason="Line-ending confusion")
    def test_end_empty_line(self):
        bad_contents = [
            # No empty lines at the end of the file
            "extra:\n  recipe-maintainers:\n    - goanpeca",
            "extra:\r  recipe-maintainers:\r    - goanpeca",
            "extra:\r\n  recipe-maintainers:\r\n    - goanpeca",
            # Two empty lines at the end of the file
            "extra:\n  recipe-maintainers:\n    - goanpeca\n\n",
            "extra:\r  recipe-maintainers:\r    - goanpeca\r\r",
            "extra:\r\n  recipe-maintainers:\r\n    - goanpeca\r\n\r\n",
            # Three empty lines at the end of the file
            "extra:\n  recipe-maintainers:\n    - goanpeca\n\n\n",
            "extra:\r  recipe-maintainers:\r    - goanpeca\r\r\r",
            "extra:\r\n  recipe-maintainers:\r\n    - goanpeca\r\n\r\n\r\n",
        ]
        # Exactly one empty line at the end of the file
        valid_content = "extra:\n  recipe-maintainers:\n    - goanpeca\n"

        for content, lines in zip(
            bad_contents + [valid_content], [0, 0, 0, 2, 2, 2, 3, 3, 3, 1]
        ):
            with tmp_directory() as recipe_dir:
                with open(os.path.join(recipe_dir, "meta.yaml"), "w") as f:
                    f.write(content)
                lints = linter.lint_recipe({}, recipe_dir=recipe_dir)
                if content == valid_content:
                    assert_no_lint(
                        lints,
                        (msg.r.TooManyEmptyLines, msg.r.TooFewEmptyLines),
                    )
                elif lines > 1:
                    assert_lint(lints, msg.r.TooManyEmptyLines, n_lines=lines - 1)
                else:
                    assert_lint(lints, msg.r.TooFewEmptyLines)

    def test_cb3_jinja2_functions(self):
        lints = linter.main(
            os.path.join(_thisdir, "recipes", "cb3_jinja2_functions", "recipe")
        )
        assert not lints

    def test_maintainer_exists(self):
        lints = linter.lint_recipe(
            {"extra": {"recipe-maintainers": ["support"]}}, conda_forge=True
        )
        assert_lint(lints, msg.cf.MaintainerMissing, maintainer="support")

        lints = linter.lint_recipe(
            {"extra": {"recipe-maintainers": ["isuruf"]}}, conda_forge=True
        )
        assert_no_lint(lints, msg.cf.MaintainerMissing)

        lints = linter.lint_recipe(
            {"extra": {"recipe-maintainers": ["conda-forge"]}},
            conda_forge=True,
        )
        assert_lint(lints, msg.cf.MaintainerMissing, maintainer="conda-forge")

    def test_maintainer_exists_no_token(self):
        gh_token = os.environ.get("GH_TOKEN", None)
        try:
            if "GH_TOKEN" in os.environ:
                del os.environ["GH_TOKEN"]
            self.test_maintainer_exists()
        finally:
            if gh_token is not None:
                os.environ["GH_TOKEN"] = gh_token

    def test_maintainer_team_exists(self):
        if "GH_TOKEN" not in os.environ:
            self.skipTest("GH_TOKEN required")  # skip if not present, test requires it

        lints = linter.lint_recipe(
            {"extra": {"recipe-maintainers": ["conda-forge/blahblahblah-foobarblah"]}},
            conda_forge=True,
        )
        assert_lint(
            lints,
            msg.cf.MaintainerMissing,
            maintainer="conda-forge/blahblahblah-foobarblah",
        )

        lints = linter.lint_recipe(
            {"extra": {"recipe-maintainers": ["conda-forge/core"]}},
            conda_forge=True,
        )
        assert_lint(lints, msg.cf.MaintainerMissing, maintainer="conda-forge/core")

    def test_bad_subheader(self):
        meta = {
            "build": {
                "skip": "True",
                "script": "python setup.py install",
                "number": 0,
            }
        }
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.UnexpectedSubsection)

        meta = {
            "build": {
                "ski": "True",
                "script": "python setup.py install",
                "number": 0,
            }
        }
        lints = linter.lint_recipe(meta)
        assert_lint(
            lints, msg.r.UnexpectedSubsection, section="build", subsection="ski"
        )

        meta = {"source": {"urll": "http://test"}}
        lints = linter.lint_recipe(meta)
        assert_lint(
            lints, msg.r.UnexpectedSubsection, section="source", subsection="urll"
        )

        meta = {"source": [{"urll": "http://test"}, {"url": "https://test"}]}
        lints = linter.lint_recipe(meta)
        assert_lint(
            lints, msg.r.UnexpectedSubsection, section="source", subsection="urll"
        )

    def test_outputs(self):
        meta = OrderedDict([["outputs", [{"name": "asd"}]]])
        # Test that this doesn't crash
        for _ in linter.lint_recipe(meta):
            pass

    def test_version(self):
        meta = {"package": {"name": "python", "version": "3.6.4"}}
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.InvalidVersion)

        meta = {"package": {"name": "python", "version": "2.0.0~alpha0"}}
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.InvalidVersion, version="2.0.0~alpha0")

    def test_recipe_v1_version(self):
        meta = {"package": {"name": "python", "version": "3.6.4"}}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_no_lint(lints, msg.r.InvalidVersion)

        meta = {"package": {"name": "python", "version": "2.0.0~alpha0"}}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_lint(lints, msg.r.InvalidVersion, version="2.0.0~alpha0")

        # when having multiple outputs it should use recipe keyword
        meta = {"recipe": {"version": "2.0.0~alpha0"}, "outputs": []}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_lint(lints, msg.r.InvalidVersion, version="2.0.0~alpha0")

        meta = {"package": {"name": "python"}}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_lint(lints, msg.r.MissingVersion)

        # should handle integer versions
        meta = {"package": {"name": "python", "version": 2}}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_no_lint(lints, msg.r.InvalidVersion)

    def test_recipe_v1_version_with_context(self):
        meta = {
            "context": {"foo": "3.6.4"},
            "package": {"name": "python", "version": "${{ foo }}"},
        }
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_no_lint(lints, msg.r.InvalidVersion)

        meta = {
            "context": {"bar": "2.0.0~alpha0"},
            "package": {"name": "python", "version": "${{ bar }}"},
        }
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_lint(lints, msg.r.InvalidVersion, version="2.0.0~alpha0")

        meta = {
            "context": {"foo": 2},
            "package": {"name": "python", "version": "${{ foo }}"},
        }
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_no_lint(lints, msg.r.InvalidVersion)

    def test_multiple_sources(self):
        lints = linter.main(os.path.join(_thisdir, "recipes", "multiple_sources"))
        assert not lints

    def test_noarch_platforms(self):
        lints = linter.main(
            os.path.join(_thisdir, "recipes", "noarch_platforms", "recipe")
        )
        assert not lints

    def test_noarch_selector_variants(self):
        lints = linter.main(
            os.path.join(_thisdir, "recipes", "noarch_selector_variants")
        )
        assert not lints

    def test_string_source(self):
        url = "http://mistake.com/v1.0.tar.gz"
        lints = linter.lint_recipe({"source": url})
        assert_lint(
            lints,
            msg.r.SectionHasInvalidType,
            name="source",
            section_type=f"{type(url).__module__}.{type(url).__name__}",
        )

    def test_single_space_pins(self):
        meta = {
            "requirements": {
                "build": ["{{ compilers('c') }}", "python >=3", "pip   19"],
                "host": ["python >= 2", "libcblas 3.8.* *netlib"],
                "run": ["xonsh>1.0", "conda= 4.*", "conda-smithy<=54.*"],
            }
        }
        lints = sorted(
            (
                x
                for x in linter.lint_recipe(meta)
                if isinstance(
                    x,
                    (
                        msg.r.RequirementJoinVersionOperator,
                        msg.r.RequirementSeparateNameVersion,
                    ),
                )
            ),
            key=lambda x: x.as_string(),
        )

        assert lints == [
            msg.r.RequirementJoinVersionOperator(
                section="host", requirement="python >= 2", name="python", pin=">=2"
            ),
            msg.r.RequirementSeparateNameVersion(
                section="run",
                requirement="conda-smithy<=54.*",
                name="conda-smithy",
                pin="<=54.*",
            ),
            msg.r.RequirementSeparateNameVersion(
                section="run", requirement="conda= 4.*", name="conda", pin="=4.*"
            ),
            msg.r.RequirementSeparateNameVersion(
                section="run", requirement="xonsh>1.0", name="xonsh", pin=">1.0"
            ),
        ]

    def test_recipe_v1_single_space_pins(self):
        meta = {
            "requirements": {
                "build": ["${{ compiler('c') }}", "python >=3", "pip   19"],
                "host": ["python >= 2", "libcblas 3.8.* *netlib"],
                "run": ["xonsh>1.0", "conda= 4.*", "conda-smithy<=54.*"],
            }
        }
        lints = sorted(
            (
                x
                for x in linter.lint_recipe(meta, recipe_version=1)
                if isinstance(
                    x,
                    (
                        msg.r.RequirementJoinVersionOperator,
                        msg.r.RequirementSeparateNameVersion,
                    ),
                )
            ),
            key=lambda x: x.as_string(),
        )

        assert lints == [
            msg.r.RequirementJoinVersionOperator(
                section="host", requirement="python >= 2", name="python", pin=">=2"
            ),
            msg.r.RequirementSeparateNameVersion(
                section="run",
                requirement="conda-smithy<=54.*",
                name="conda-smithy",
                pin="<=54.*",
            ),
            msg.r.RequirementSeparateNameVersion(
                section="run", requirement="conda= 4.*", name="conda", pin="=4.*"
            ),
            msg.r.RequirementSeparateNameVersion(
                section="run", requirement="xonsh>1.0", name="xonsh", pin=">1.0"
            ),
        ]

    def test_empty_host(self):
        meta = {"requirements": {"build": None, "host": None, "run": None}}
        # Test that this doesn't crash
        for _ in linter.lint_recipe(meta):
            pass

    def test_python_requirements(self):
        meta = {"requirements": {"host": ["python >=3"]}}
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.LanguageHostRun, language="python")

        meta = {
            "requirements": {"host": ["python >=3"]},
            "outputs": [{"name": "foo"}],
        }
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.LanguageHostRun)

        meta = {"requirements": {"host": ["python >=3", "python"]}}
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.LanguageHostRunUnpinned)

        meta = {"requirements": {"host": ["python >=3"]}}
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.LanguageHostRunUnpinned, language="python")

        meta = {"requirements": {"host": ["python >=3"]}}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_lint(lints, msg.r.LanguageHostRunUnpinned, language="python")

        meta = {
            "build": {"python_version_independent": True},
            "requirements": {"host": ["python >=3"]},
        }
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.LanguageHostRunUnpinned)

        meta = {
            "build": {"python": {"version_independent": True}},
            "requirements": {"host": ["python >=3"]},
        }
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_no_lint(lints, msg.r.LanguageHostRunUnpinned)

        meta = {"requirements": {"host": ["python"], "run": ["python-dateutil"]}}
        # Test that this doesn't crash
        for _ in linter.lint_recipe(meta):
            pass

    def test_r_base_requirements(self):
        meta = {"requirements": {"host": ["r-base >=3.5"]}}
        lints = linter.lint_recipe(meta)
        assert_lint(lints, msg.r.LanguageHostRun, language="r-base")

        meta = {
            "requirements": {"host": ["r-base >=3.5"]},
            "outputs": [{"name": "foo"}],
        }
        lints = linter.lint_recipe(meta)
        assert_no_lint(lints, msg.r.LanguageHostRun)

        meta = {"requirements": {"host": ["r-base >=3.5", "r-base"]}}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_no_lint(lints, msg.r.LanguageHostRunUnpinned)

        meta = {"requirements": {"host": ["r-base >=3.5"]}}
        lints = linter.lint_recipe(meta, recipe_version=1)
        assert_lint(lints, msg.r.LanguageHostRunUnpinned, language="r-base")

    @pytest.mark.skipif(
        shutil.which("shellcheck") is None, reason="shellcheck not found"
    )
    def test_build_sh_with_shellcheck_findings(self):
        lints, hints = linter.main(
            os.path.join(_thisdir, "recipes", "build_script_with_findings"),
            return_hints=True,
        )
        assert any("Whenever possible fix all shellcheck findings" in h for h in hints)
        assert len(hints) < 100

    def test_cdt_hint(self):
        lints, hints = linter.main(
            os.path.join(_thisdir, "recipes", "cb3_jinja2_functions", "recipe"),
            return_hints=True,
            conda_forge=True,
        )
        expected = "Use of `cdt(mesa-libgl-devel)` is deprecated"
        self.assertTrue(any(hint.startswith(expected) for hint in hints))

    def test_mpl_base_hint(self):
        meta = {
            "requirements": {
                "run": ["matplotlib >=2.3"],
            },
        }
        lints = linter.lint_recipe(meta, conda_forge=True)
        assert_lint(
            lints,
            msg.cf.PackageToAvoid,
            package_hint="Recipes should usually depend on `matplotlib-base` as opposed to `matplotlib` so that runtime environments do not require large packages like `qt`.",
        )

    def test_mpl_base_hint_outputs(self):
        meta = {
            "outputs": [
                {
                    "requirements": {
                        "run": ["matplotlib >=2.3"],
                    },
                },
            ],
        }
        lints = linter.lint_recipe(meta, conda_forge=True)
        assert_lint(
            lints,
            msg.cf.PackageToAvoid,
            package_hint="Recipes should usually depend on `matplotlib-base` as opposed to `matplotlib` so that runtime environments do not require large packages like `qt`.",
        )


@pytest.mark.parametrize("recipe_version", [0, 1])
def test_rust_license_bundling(recipe_version: int):
    # Case where go-licenses is missing
    compiler = (
        "${{ compiler('rust') }}" if recipe_version == 1 else "{{ compiler('rust') }}"
    )
    meta_missing_license = {
        "requirements": {"build": [compiler]},
    }

    lints = linter.lint_recipe(meta_missing_license, recipe_version=recipe_version)
    assert_lint(lints, msg.r.RustLicenses)

    # Case where cargo-bundle-licenses is present
    meta_with_license = {
        "requirements": {"build": [compiler, "cargo-bundle-licenses"]},
    }

    lints = linter.lint_recipe(meta_with_license, recipe_version=recipe_version)
    assert_no_lint(lints, msg.r.RustLicenses)

    # cargo-bundle-licenses itself should not be linted
    meta_cargo_bundle_licenses = {
        "requirements": {"build": [compiler]},
        "package": {"name": "cargo-bundle-licenses"},
    }
    lints = linter.lint_recipe(
        meta_cargo_bundle_licenses, recipe_version=recipe_version
    )
    assert_no_lint(lints, msg.r.RustLicenses)


@pytest.mark.parametrize("recipe_version", [0, 1])
def test_go_license_bundling(recipe_version: int):
    # Case where go-licenses is missing
    compiler = (
        "${{ compiler('go') }}" if recipe_version == 1 else "{{ compiler('go') }}"
    )
    meta_missing_license = {
        "requirements": {"build": [compiler]},
    }

    lints = linter.lint_recipe(meta_missing_license, recipe_version=recipe_version)
    assert_lint(lints, msg.r.GoLicenses)

    # Case where go-licenses is present
    meta_with_license = {
        "requirements": {"build": [compiler, "go-licenses"]},
    }

    lints = linter.lint_recipe(meta_with_license, recipe_version=recipe_version)
    assert_no_lint(lints, msg.r.GoLicenses)


@pytest.mark.cli
class TestCliRecipeLint(unittest.TestCase):
    def test_cli_fail(self):
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write(textwrap.dedent("""
                    package:
                        name: 'test_package'
                    build: []
                    requirements: []
                    """))
            child = subprocess.Popen(
                ["conda-smithy", "recipe-lint", recipe_dir],
                stdout=subprocess.PIPE,
            )
            out, _ = child.communicate()
            self.assertEqual(child.returncode, 1, out)

    def test_cli_success(self):
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write(textwrap.dedent("""
                    package:
                        name: 'test_package'
                        version: 1.0.0
                    build:
                        number: 0
                    test:
                        imports:
                            - foo
                    about:
                        home: something
                        license: MIT
                        license_file: LICENSE
                        summary: a test recipe
                    extra:
                        recipe-maintainers:
                            - a
                            - b
                    """))
            child = subprocess.Popen(
                ["conda-smithy", "recipe-lint", recipe_dir],
                stdout=subprocess.PIPE,
            )
            out, _ = child.communicate()
            self.assertEqual(child.returncode, 0, out)

    def test_cli_environ(self):
        with tmp_directory() as recipe_dir:
            with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                fh.write(textwrap.dedent("""
                    package:
                        name: 'test_package'
                        version: 1.0.0
                    build:
                        number: 0
                    test:
                        requires:
                            - python {{ environ['PY_VER'] + '*' }}  # [win]
                        imports:
                            - foo
                    about:
                        home: something
                        license: MIT
                        license_file: LICENSE
                        summary: a test recipe
                    extra:
                        recipe-maintainers:
                            - a
                            - b
                    """))
            child = subprocess.Popen(
                ["conda-smithy", "recipe-lint", recipe_dir],
                stdout=subprocess.PIPE,
            )
            out, _ = child.communicate()
            self.assertEqual(child.returncode, 0, out)

    def test_unicode(self):
        """
        Tests that unicode does not confuse the linter.
        """
        with tmp_directory() as recipe_dir:
            with open(
                os.path.join(recipe_dir, "meta.yaml"), "w", encoding="utf-8"
            ) as fh:
                fh.write("""
                    package:
                        name: 'test_package'
                    build:
                        number: 0
                    about:
                        home: something
                        license: something else
                        summary: αβɣ
                        description: moɿɘ uniɔobɘ!
                         """)
            # Just run it and make sure it does not raise.
            linter.main(recipe_dir)

    def test_jinja_variable_def(self):
        with tmp_directory() as recipe_dir:

            def assert_jinja(jinja_var, is_good=True):
                with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
                    fh.write(f"""
                             {{% set name = "conda-smithy" %}}
                             {jinja_var}
                             """)
                lints = linter.lint_recipe({}, recipe_dir)
                if is_good:
                    assert_no_lint(lints, msg.r.JinjaDefinitions)
                else:
                    assert_lint(lints, msg.r.JinjaDefinitions, lines=[2])

            assert_jinja('{% set version = "0.27.3" %}')
            assert_jinja('{% set version="0.27.3" %}', is_good=False)
            assert_jinja('{%set version = "0.27.3" %}', is_good=False)
            assert_jinja('{% set version = "0.27.3"%}', is_good=False)
            assert_jinja('{% set version= "0.27.3"%}', is_good=False)

    def test_lint_recipe_empty_cbc(self):
        """
        Test that checks linting on empty conda build config file
        """
        expected_message = (
            "The recipe should not have an empty `conda_build_config.yaml` file."
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, "meta.yaml"), "w") as f:
                f.write(textwrap.dedent("""
                        package:
                          name: foo
                          version: 0


                        build:
                          number: 0


                        test:
                          imports:
                            - foo


                        about:
                          home: something
                          license: MIT
                          license_file: LICENSE
                          summary: a test recipe


                        extra:
                          recipe-maintainers:
                            - a
                            - b
                        """))

            open(os.path.join(tmpdir, "conda_build_config.yaml"), "w").close()

            lints = linter.main(tmpdir, conda_forge=True)
            assert any(lint.startswith(expected_message) for lint in lints)


def test_lint_no_builds():
    expected_message = "The feedstock has no `.ci_support` files and "

    with tmp_directory() as feedstock_dir:
        ci_support_dir = os.path.join(feedstock_dir, ".ci_support")
        os.makedirs(ci_support_dir, exist_ok=True)
        with open(os.path.join(ci_support_dir, "README"), "w") as fh:
            fh.write("blah")
        recipe_dir = os.path.join(feedstock_dir, "recipe")
        os.makedirs(recipe_dir, exist_ok=True)
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write("""
                package:
                   name: foo
                """)

        lints = linter.main(recipe_dir, conda_forge=True)
        assert any(lint.startswith(expected_message) for lint in lints)

        with open(os.path.join(ci_support_dir, "blah.yaml"), "w") as fh:
            fh.write("blah:\n- foo")

        lints = linter.main(recipe_dir, conda_forge=True)
        assert not any(lint.startswith(expected_message) for lint in lints)


def test_lint_duplicate_cfyml():
    expected_message = (
        "The ``conda-forge.yml`` file is not allowed to have duplicate keys."
    )

    with tmp_directory() as feedstock_dir:
        cfyml = os.path.join(feedstock_dir, "conda-forge.yml")
        recipe_dir = os.path.join(feedstock_dir, "recipe")
        os.makedirs(recipe_dir, exist_ok=True)
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write("""
                package:
                   name: foo
                """)

        with open(cfyml, "w") as fh:
            fh.write(textwrap.dedent("""
                    blah: 1
                    blah: 2
                    """))

        lints = linter.main(recipe_dir, conda_forge=True)
        assert any(lint.startswith(expected_message) for lint in lints)

        with open(cfyml, "w") as fh:
            fh.write(textwrap.dedent("""
                    blah: 1
                    """))

        lints = linter.main(recipe_dir, conda_forge=True)
        assert not any(lint.startswith(expected_message) for lint in lints)


def test_cfyml_wrong_os_version():
    expected_message = (
        "{'linux_64': 'wrong'} is not valid under any of the given schemas"
    )

    with tmp_directory() as feedstock_dir:
        cfyml = os.path.join(feedstock_dir, "conda-forge.yml")
        recipe_dir = os.path.join(feedstock_dir, "recipe")
        os.makedirs(recipe_dir, exist_ok=True)
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write("""
                package:
                  name: foo
                """)

        with open(cfyml, "w") as fh:
            fh.write(textwrap.dedent("""
                    os_version:
                      linux_64: wrong
                    """))

        lints = linter.main(recipe_dir, conda_forge=True)
        assert any(expected_message in lint for lint in lints)


@pytest.mark.parametrize(
    "yaml_block,expected_message",
    [
        pytest.param(
            """
            {% set name = "libconeangle" %}
            {% set version = "0.1.1" %}

            package:
              name: {{ name|lower }}
              version: {{ version }}

            source:
              url: https://pypi.io/packages/source/{{ name[0] }}/{{ name }}/libconeangle-{{ version }}.tar.gz  # [unix]
              sha256: bc828be92fdf2d2d353b5e8bb95644068220d92809276312ff2d7bca0aa8b2d1  # [unix]
              url: https://pypi.org/packages/cp{{ CONDA_PY }}/{{ name[0] }}/{{ name }}/{{ name }}-{{ version }}-cp{{ CONDA_PY }}-cp{{ CONDA_PY }}-win_amd64.whl  # [win]
              sha256: 467a444ca9a46675b12d43b00462052dc00a16bc322944df8053b1573a492dce  # [win and py==38]
              sha256: b35c0643c9f1dd1c933c0a6d91b7368c32a3255e76594dea27d918b71c1166ed  # [win and py==39]
              sha256: a32e28b3e321bdb802f28a5f04d1df65071ab42eef06a6dc15ed656780c0361e  # [win and py==310]
            build:
              skip: true  # [py<38 or python_impl == 'pypy' or (win and py==311)]
              script: {{ PYTHON }} -m pip install . -vv  # [unix]
              script_env:  # [osx and arm64]
                - SKBUILD_CONFIGURE_OPTIONS=-DWITH_CBOOL_EXITCODE=0 -DWITH_CBOOL_EXITCODE__TRYRUN_OUTPUT='' -Df03real128_EXITCODE=1 -Df03real128_EXITCODE__TRYRUN_OUTPUT='' -Df18errorstop_EXITCODE=1 -Df18errorstop_EXITCODE__TRYRUN_OUTPUT=''  # [osx and arm64]
              script: {{ PYTHON }} -m pip install {{ name }}-{{ version }}-cp{{ CONDA_PY }}-cp{{ CONDA_PY }}-win_amd64.whl -vv  # [win]
              number: 3
            """,
            "PyPI default URL is now files.pythonhosted.org",
            id="pypi.io",
        )
    ],
)
def test_hint_recipe(tmp_path, yaml_block: str, expected_message: str):
    (tmp_path / "meta.yaml").write_text(yaml_block)

    _, hints = linter.main(tmp_path, conda_forge=False, return_hints=True)
    assert any(list(expected_message in hint for hint in hints))


@pytest.mark.parametrize(
    "yaml_block,annotation",
    [
        pytest.param(
            """
            {% set name = "libconeangle" %}
            {% set version = "0.1.1" %}

            package:
              name: {{ name|lower }}
              version: {{ version }}

            source:
              url: https://pypi.org/packages/source/{{ name[0] }}/{{ name }}/libconeangle-{{ version }}.tar.gz  # [unix]
              sha256: bc828be92fdf2d2d353b5e8bb95644068220d92809276312ff2d7bca0aa8b2d1  # [unix]
              url: https://pypi.org/packages/cp{{ CONDA_PY }}/{{ name[0] }}/{{ name }}/{{ name }}-{{ version }}-cp{{ CONDA_PY }}-cp{{ CONDA_PY }}-win_amd64.whl  # [win]
              sha256: 467a444ca9a46675b12d43b00462052dc00a16bc322944df8053b1573a492dce  # [win and py==38]
              sha256: b35c0643c9f1dd1c933c0a6d91b7368c32a3255e76594dea27d918b71c1166ed  # [win and py==39]
              sha256: a32e28b3e321bdb802f28a5f04d1df65071ab42eef06a6dc15ed656780c0361e  # [win and py==310]
            build:
              skip: true  # [py<38 or python_impl == 'pypy' or (win and py==311)]
              script: {{ PYTHON }} -m pip install . -vv  # [unix]
              script_env:  # [osx and arm64]
                - SKBUILD_CONFIGURE_OPTIONS=-DWITH_CBOOL_EXITCODE=0 -DWITH_CBOOL_EXITCODE__TRYRUN_OUTPUT='' -Df03real128_EXITCODE=1 -Df03real128_EXITCODE__TRYRUN_OUTPUT='' -Df18errorstop_EXITCODE=1 -Df18errorstop_EXITCODE__TRYRUN_OUTPUT=''  # [osx and arm64]
              script: {{ PYTHON }} -m pip install {{ name }}-{{ version }}-cp{{ CONDA_PY }}-cp{{ CONDA_PY }}-win_amd64.whl -vv  # [win]
              number: 3
            """,
            "lint",
            id="libconeangle",
        ),
        pytest.param(
            """
            {% set name = "junit-xml" %}
            {% set version = "1.9" %}
            {% set python_tag = 'py2.py3' %}
            {% set use_wheel = True %}

            package:
              name: {{ name|lower }}
              version: {{ version }}

            source:
            {% if use_wheel %}
            - url: https://pypi.org/packages/{{ python_tag }}/{{ name[0] }}/{{ name }}/{{ name | replace('-', '_') }}-{{ version }}-{{ python_tag }}-none-any.whl
              sha256: "ec5ca1a55aefdd76d28fcc0b135251d156c7106fa979686a4b48d62b761b4732"
            {% else %}
            - url: https://pypi.org/packages/source/{{ name[0] }}/{{ name }}/{{ name }}-{{ version }}.tar.gz
              sha256: ""
            {% endif %}

            build:
              noarch: python
              number: 0
              {% if use_wheel %}
              script: "{{ PYTHON }} -m pip install --no-deps --ignore-installed --no-cache-dir -vvv *.whl"
              {% else %}
              script: "{{ PYTHON }} -m pip install --no-deps --ignore-installed --no-cache-dir -vvv ."
              {% endif %}
            """,
            "hint",
            id="junit-xml",
        ),
        pytest.param(
            """
            {% set name = "WeasyPrint" %}
            {% set version = "62.1" %}

            package:
              name: {{ name|lower }}
              version: {{ version }}

            source:
              url: https://files.pythonhosted.org/packages/py3/{{ (name|lower)[0] }}/{{ name|lower }}/{{ name|lower }}-{{ version }}-py3-none-any.whl
              sha256: 654d4c266336cbf9acc4da118c7778ef5839717e6055d5b8f995cf50be200c46

            build:
              number: 0
              noarch: python
              entry_points:
                - weasyprint = weasyprint.__main__:main
              script: {{ PYTHON }} -m pip install {{ name|lower }}-{{ version }}-py3-none-any.whl -vv
            """,
            "hint",
            id="weasyprint",
        ),
    ],
)
def test_lint_wheels(tmp_path, yaml_block, annotation):
    (tmp_path / "meta.yaml").write_text(yaml_block)
    expected_message = "wheel(s) in source"

    lints, hints = linter.main(tmp_path, conda_forge=False, return_hints=True)
    if annotation == "lint":
        assert any(expected_message in lint for lint in lints)
    else:
        assert any(expected_message in hint for hint in hints)


@pytest.mark.parametrize("recipe_version", [0, 1])
def test_pin_compatible_in_run_exports(recipe_version: int):
    meta = {
        "package": {
            "name": "apackage",
        }
    }

    if recipe_version == 1:
        meta["requirements"] = {
            "run_exports": ['${{ pin_compatible("apackage") }}'],
        }
    else:
        meta["build"] = {
            "run_exports": ["compatible_pin apackage"],
        }

    lints = linter.lint_recipe(meta, recipe_version=recipe_version)
    assert_lint(lints, msg.r.PinSubpackagePinCompatible, should_use="pin_subpackage")


@pytest.mark.parametrize("recipe_version", [0, 1])
def test_pin_compatible_in_run_exports_output(recipe_version: int):
    if recipe_version == 1:
        meta = {
            "recipe": {
                "name": "apackage",
            },
            "outputs": [
                {
                    "package": {"name": "anoutput", "version": "0.1.0"},
                    "requirements": {
                        "run_exports": ['${{ pin_subpackage("notanoutput") }}'],
                    },
                }
            ],
        }
    else:
        meta = {
            "package": {
                "name": "apackage",
            },
            "outputs": [
                {
                    "name": "anoutput",
                    "build": {
                        "run_exports": ["subpackage_pin notanoutput"],
                    },
                }
            ],
        }

    lints = linter.lint_recipe(meta, recipe_version=recipe_version)
    assert_lint(lints, msg.r.PinSubpackagePinCompatible, should_use="pin_compatible")


def _variant_dependent_meta(pin_function: str, pinned: str) -> dict:
    """Recipe whose output names are built from a variant variable.

    ``vc_major`` is only defined in ``conda_build_config.yaml``, so at lint time
    the output names and the pin all keep their ``${{ ... }}`` template.
    """
    return {
        "recipe": {"name": "vc-feedstock"},
        "outputs": [
            {"package": {"name": "vcomp${{ vc_major }}", "version": "1.0"}},
            {
                "package": {"name": "vc${{ vc_major }}_runtime", "version": "1.0"},
                "requirements": {
                    "run_exports": [f"${{{{ {pin_function}({pinned}) }}}}"],
                },
            },
        ],
    }


def test_pin_subpackage_with_variant_dependent_output_name():
    """A pin naming an existing output must not be linted, unresolved or not."""
    meta = _variant_dependent_meta("pin_subpackage", '"vcomp" ~ vc_major')
    lints = linter.lint_recipe(meta, recipe_version=1)
    assert_no_lint(lints, msg.r.PinSubpackagePinCompatible)


def test_pin_subpackage_with_variant_dependent_name_not_an_output():
    """A pin naming no output is still linted, even while unresolved.

    Its name is exactly as unresolved as in the test above, so the two are only
    told apart by comparing the templates rather than giving up on them.
    """
    meta = _variant_dependent_meta("pin_subpackage", '"notanoutput" ~ vc_major')

    # the whole name is reported, not the `notanoutput${{` fragment that
    # splitting on whitespace produces
    lints = linter.lint_recipe(meta, recipe_version=1)
    assert_lint(
        lints,
        msg.r.PinSubpackagePinCompatible,
        should_use="pin_compatible",
        pin="notanoutput${{ vc_major }}",
    )


def test_pin_compatible_with_variant_dependent_output_name():
    """The same, in the other direction: pin_compatible on a real output lints."""
    meta = _variant_dependent_meta("pin_compatible", '"vcomp" ~ vc_major')
    lints = linter.lint_recipe(meta, recipe_version=1)
    assert_lint(
        lints,
        msg.r.PinSubpackagePinCompatible,
        should_use="pin_subpackage",
        pin="vcomp${{ vc_major }}",
    )


def test_pin_compatible_with_variant_dependent_name_not_an_output():
    """pin_compatible on a name that is no output is correct, so it must not lint."""
    meta = _variant_dependent_meta("pin_compatible", '"notanoutput" ~ vc_major')
    lints = linter.lint_recipe(meta, recipe_version=1)
    assert_no_lint(lints, msg.r.PinSubpackagePinCompatible)


def test_v1_recipes():
    with get_recipe_in_dir("v1_recipes/recipe-no-lint.yaml") as recipe_dir:
        lints, hints = linter.main(str(recipe_dir), return_hints=True)
        assert not lints

    with get_recipe_in_dir("v1_recipes/torchaudio.yaml") as recipe_dir:
        lints, hints = linter.main(str(recipe_dir), return_hints=True)
        assert not lints

    with get_recipe_in_dir("v1_recipes/torchvision.yaml") as recipe_dir:
        lints, hints = linter.main(str(recipe_dir), return_hints=True)
        assert not lints

    with get_recipe_in_dir("v1_recipes/ada-url.yaml") as recipe_dir:
        lints, hints = linter.main(str(recipe_dir), return_hints=True)
        assert not lints


def test_v1_recipes_conda_forge():
    with get_recipe_in_dir("v1_recipes/recipe-fenics-dolfinx.yaml") as recipe_dir:
        lints, hints = linter.main(str(recipe_dir), return_hints=True, conda_forge=True)
        assert lints == [
            "The feedstock has no `.ci_support` files and thus will not build any packages."
        ]


def test_v1_recipes_ignore_run_exports():
    with get_recipe_in_dir(
        "v1_recipes/recipe-ignore_run_exports-no-lint.yaml"
    ) as recipe_dir:
        lints, hints = linter.main(str(recipe_dir), return_hints=True)
        assert not lints


def test_v1_no_test():
    with get_recipe_in_dir("v1_recipes/recipe-no-tests.yaml") as recipe_dir:
        lints, hints = linter.main(str(recipe_dir), return_hints=True)
        assert "The recipe must have some tests." in lints


def test_v1_lint_recipe_tests_skips_staging_outputs():
    outputs = [
        {"staging": {"name": "libfoo-build"}},
        {
            "package": {"name": "libfoo"},
            "name": "libfoo",
            "tests": [{"script": ["test -f $PREFIX/lib/libfoo.so"]}],
        },
    ]
    assert (
        list(
            _lint_recipe_tests(
                recipe_dir=None,
                test_section=[],
                outputs_section=outputs,
            )
        )
        == []
    )


def test_v1_lint_recipe_tests_still_flags_missing_tests_on_package_outputs():
    outputs = [
        {"staging": {"name": "libfoo-build"}},
        {"package": {"name": "libfoo"}},
        {"package": {"name": "libfoo-dev"}, "tests": [{"script": ["true"]}]},
    ]
    assert list(
        _lint_recipe_tests(
            recipe_dir=None,
            test_section=[],
            outputs_section=outputs,
        )
    ) == [msg.r.RecommendedTests(output="libfoo")]


def test_v1_package_name_version():
    with get_recipe_in_dir("v1_recipes/recipe-lint-name-version.yaml") as recipe_dir:
        lints, hints = linter.main(str(recipe_dir), return_hints=True)
        lint_1 = "Recipe name has invalid characters. only lowercase alpha, numeric, underscores, hyphens and dots allowed"
        lint_2 = "Package version $!@# doesn't match conda spec: Invalid version '$!@#': invalid character(s)"
        assert lint_1 in lints
        assert lint_2 in lints


@pytest.mark.parametrize("remove_top_level", [True, False])
@pytest.mark.parametrize(
    "outputs_to_add, outputs_expected_hints",
    [
        (
            textwrap.dedent("""
                - name: python-output
                  requirements:
                    run:
                      - python
                """),
            [],
        ),
        (
            textwrap.dedent("""
                - name: python-output
                  requirements:
                    - python
                """),
            [],
        ),
        (
            textwrap.dedent("""
                - name: python-output
                  requirements:
                    host:
                      - pip
                    run:
                      - python
                """),
            [msg.r.PythonBuildBackendHost(package_name="python-output")],
        ),
        (
            textwrap.dedent("""
                - name: python-output
                  requirements:
                    build:
                      - pip
                    run:
                      - python
                - name: python-output2
                  requirements:
                    run:
                      - python
                """),
            [msg.r.PythonBuildBackendHost(package_name="python-output")],
        ),
        (
            textwrap.dedent("""
                - name: python-output
                  requirements:
                    build:
                      - blah
                    host:
                      - pip
                    run:
                      - python
                """),
            [msg.r.PythonBuildBackendHost(package_name="python-output")],
        ),
        (
            textwrap.dedent("""
                - name: python-output
                  requirements:
                    host:
                      - pip
                      - @@backend@@
                    run:
                      - python
                """),
            [],
        ),
        (
            textwrap.dedent("""
                - name: python-output
                  requirements:
                    build:
                      - pip
                      - @@backend@@
                    run:
                      - python
                - name: python-output2
                  requirements:
                    host:
                      - pip
                    run:
                      - python
                """),
            [msg.r.PythonBuildBackendHost(package_name="python-output2")],
        ),
        (
            textwrap.dedent("""
                - name: python-output
                  requirements:
                    build:
                      - pip
                    run:
                      - python
                - name: python-output2
                  requirements:
                    host:
                      - pip
                    run:
                      - python
                """),
            [
                msg.r.PythonBuildBackendHost(package_name="python-output"),
                msg.r.PythonBuildBackendHost(package_name="python-output2"),
            ],
        ),
        (
            textwrap.dedent("""
                - name: python-output
                  requirements:
                    build:
                      - pip
                      - setuptools
                    run:
                      - python
                - name: python-output2
                  requirements:
                    host:
                      - pip
                      - @@backend@@
                    run:
                      - python
                """),
            [],
        ),
    ],
)
@pytest.mark.parametrize("backend", VALID_PYTHON_BUILD_BACKENDS)
@pytest.mark.parametrize(
    "meta_str,expected_hints",
    [
        (
            textwrap.dedent("""
                package:
                  name: python

                requirements:
                  run:
                    - python
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                requirements:
                  host:
                    - pip
                  run:
                    - python
                """),
            [msg.r.PythonBuildBackendHost(package_name="python")],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                requirements:
                  build:
                    - blah
                  host:
                    - pip
                  run:
                    - python
                """),
            [msg.r.PythonBuildBackendHost(package_name="python")],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                requirements:
                  host:
                    - pip
                    - @@backend@@
                  run:
                    - python
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                requirements:
                  build:
                    - blah
                  host:
                    - pip
                    - @@backend@@
                  run:
                    - python
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                requirements:
                  build:
                    - pip
                  run:
                    - python
                """),
            [msg.r.PythonBuildBackendHost(package_name="python")],
        ),
    ],
)
def test_hint_pip_no_build_backend(
    meta_str: str,
    expected_hints: list[LinterMessage],
    backend: str,
    outputs_to_add: str,
    outputs_expected_hints: list[LinterMessage],
    remove_top_level: bool,
    tmp_path: Path,
):
    meta = get_yaml().load(meta_str.replace("@@backend@@", backend))
    if remove_top_level:
        meta.pop("requirements", None)
        # we expect no hints in this case
        _expected_hints = []
    else:
        _expected_hints = expected_hints

    if outputs_to_add:
        meta["outputs"] = get_yaml().load(
            outputs_to_add.replace("@@backend@@", backend)
        )

    total_expected_hints = _expected_hints + outputs_expected_hints

    lints = [
        x
        for x in linter._run_conda_forge_specific(
            meta,
            str(tmp_path),
            recipe_version=0,
        )
        if isinstance(x, msg.r.PythonBuildBackendHost)
    ]
    assert lints == total_expected_hints


def _r0(section: str, output: str | None = None) -> tuple[str, str, str, str]:
    """A helper for PythonMinPin recommendations, v0 recipe"""

    ver_prefix = ">=" if section == "run" else ""
    return (
        f"`{section}`",
        "the recipe" if output is None else f"`{output}` output",
        f"`python { ver_prefix }{{{{ python_min }}}}`",
        "`python`",
    )


def _r1(section: str, output: str | None = None) -> tuple[str, str, str, str]:
    """A helper for PythonMinPin recommendations, v1 recipe"""

    ver_prefix = ">=" if section == "run" else ""
    ver_suffix = "" if section == "run" else ".*"
    old_str = "`python`"
    new_str = f"`python { ver_prefix }${{{{ python_min }}}}{ ver_suffix }`"
    if section == "tests":
        section_str = "`tests[].python.python_version` or `tests[].requirements.run`"
        old_str = f"`python_version` or {old_str}"
        new_str = f"`python_version: ${{{{ python_min }}}}.*` or {new_str}"
    else:
        section_str = f"`{section}`"

    return (
        section_str,
        "the recipe" if output is None else f"`{output}` output",
        new_str,
        old_str,
    )


@pytest.mark.parametrize(
    "meta_str,expected_hints",
    [
        (
            textwrap.dedent("""
                package:
                  name: python

                requirements:
                  run:
                    - python
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  run:
                    - python
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("host"),
                        _r0("run"),
                        _r0("test.requires"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("host"),
                        _r0("run"),
                        _r0("test.requires"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                test:
                  requires:
                    - python
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("host"),
                        _r0("run"),
                        _r0("test.requires"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  run:
                    - python >={{ python_min }}
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("host"),
                        _r0("test.requires"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python {{ python_min }}
                  run:
                    - python >={{ python_min }}
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("test.requires"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python {{ python_min }}
                  run:
                    - python >={{ python_min }}
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("test.requires"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python ={{ python_min }}
                  run:
                    - python >={{ python_min }}
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("test.requires"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python =={{ python_min }}
                  run:
                    - python >={{ python_min }}

                test:
                  requires:
                    - python {{ python_min }}
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python {{ python_min }}
                  run:
                    - python

                test:
                  requires:
                    - python {{ python_min }}
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("run"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python ={{ python_min }}
                  run:
                    - python

                test:
                  requires:
                    - python ={{ python_min }}
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("run"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python =={{ python_min }}
                  run:
                    - python

                test:
                  requires:
                    - python =={{ python_min }}
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("run"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                {% set python_min = '3.7' %}

                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python {{ python_min }}
                  run:
                    - python >={{ python_min }}

                test:
                  requires:
                    - python {{ python_min }}
                """),
            [],
        ),
        (
            textwrap.dedent("""
                {% set python_min = '3.7' %}

                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python  {{ python_min }}
                  run:
                    - python  >={{ python_min }}

                test:
                  requires:
                    - python    {{ python_min }}
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                outputs:
                  - name: python-foo
                    build:
                      noarch: python

                    requirements:
                      host:
                        - python {{ python_min }}
                      run:
                        - python >={{ python_min }}

                    test:
                      requires:
                        - python {{ python_min }}
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                outputs:
                  - name: python-foo
                    build:
                      noarch: python

                    requirements:
                      host:
                        - python {{ python_min }}
                      run:
                        - python

                    test:
                      requires:
                        - python {{ python_min }}
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("run", output="python-foo"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                outputs:
                  - name: python-foo
                    build:
                      noarch: python

                    requirements:
                      host:
                        - python {{ python_min }}
                      run:
                        - python >={{ python_min }}

                    test:
                      requires:
                        - python {{ python_min }}
                  - name: python-bar
                    build:
                      noarch: python

                    requirements:
                      - python

                    test:
                      requires:
                        - python
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r0("host", output="python-bar"),
                        _r0("run", output="python-bar"),
                        _r0("test.requires", output="python-bar"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                outputs:
                  - name: python-foo
                    build:
                      noarch: python

                    requirements:
                      host:
                        - python {{ python_min }}
                      run:
                        - python >={{ python_min }}

                    test:
                      requires:
                        - python {{ python_min }}
                  - name: python-bar

                    requirements:
                      host:
                        - python
                      run:
                        - python

                    test:
                      requires:
                        - python
                """),
            [],
        ),
    ],
)
def test_hint_noarch_python_use_python_min(
    meta_str: str,
    expected_hints: list[LinterMessage],
    tmp_path: Path,
):
    meta = get_yaml().load(render_meta_yaml(meta_str))
    lints = [
        x
        for x in linter._run_conda_forge_specific(
            meta,
            str(tmp_path),
            recipe_version=0,
        )
        if isinstance(x, msg.r.PythonMinPin)
    ]
    assert lints == expected_hints


@pytest.mark.parametrize(
    "meta_str,expected_hints",
    [
        (
            textwrap.dedent("""
                package:
                  name: python

                requirements:
                  run:
                    - python
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  run:
                    - python
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r1("host"),
                        _r1("run"),
                        _r1("tests"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - requirements:
                      run:
                        - python ${{ python_min }}.*
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - requirements:
                      run:
                        - python
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r1("tests"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      pip_check: false
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r1("tests"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                requirements:
                  run:
                    - if: blah
                      then: python
                      else: python 3.7
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  run:
                    - if: blah
                      then: python
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r1("host"),
                        _r1("run"),
                        _r1("tests"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - if: blah
                      then: blahblah
                      else: python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - requirements:
                      run:
                        - python ${{ python_min }}.*
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - if: blah
                      then: blahblah
                      else: python =${{ python_min }}
                  run:
                    - python >=${{ python_min }}

                tests:
                  - requirements:
                      run:
                        - python =${{ python_min }}
                """),
            [],
        ),
        (
            textwrap.dedent("""
                package:
                  name: python

                build:
                  noarch: python

                requirements:
                  host:
                    - if: blah
                      then: blahblah
                      else: python ==${{ python_min }}
                  run:
                    - python >=${{ python_min }}

                tests:
                  - requirements:
                      run:
                        - python ==${{ python_min }}
                """),
            [],
        ),
        (
            """\
requirements:
  host:
    - python ${{ python_min }}
    - pip
    - setuptools
  run:
    - python >=${{ python_min }}
    - lxml >=4.2.1
    - numpy >=1.13.3
    - openbabel >=3.0.0
  run_constraints:
    - ImageMagick >=7.0
    - pymol-open-source >=2.3.0

tests:
  - python:
      imports:
        - plip
      python_version: ${{ python_min }}
      pip_check: false # it fails at detecting openbabel. see https://github.com/conda-forge/openbabel-feedstock/issues/49
  - script:
      - plip --help
    requirements:
      run:
        - python ${{ python_min }}.*
""",
            [],
        ),
        (
            textwrap.dedent("""
                recipe:
                  name: python

                outputs:
                  - package:
                      name: python-foo
                    build:
                      noarch: python
                    requirements:
                      host:
                        - if: blah
                          then: blahblah
                          else: python ${{ python_min }}.*
                      run:
                        - python >=${{ python_min }}

                    tests:
                      - requirements:
                          run:
                            - python ${{ python_min }}.*
                """),
            [],
        ),
        (
            textwrap.dedent("""
                recipe:
                  name: python

                outputs:
                  - package:
                      name: python-foo
                    build:
                      noarch: python
                    requirements:
                      host:
                        - if: blah
                          then: blahblah
                          else: python
                      run:
                        - python >=${{ python_min }}

                    tests:
                      - requirements:
                          run:
                            - python ${{ python_min }}.*
                  - package:
                      name: python-bar
                    build:
                      noarch: python
                    requirements:
                      host:
                        - if: blah
                          then: blahblah
                          else: python ${{ python_min }}.*
                      run:
                        - python

                    tests:
                      - requirements:
                          run:
                            - python ${{ python_min }}.*
                """),
            [
                msg.r.PythonMinPin(
                    recommendations=[
                        _r1("host", output="python-foo"),
                        _r1("run", output="python-bar"),
                    ]
                ),
            ],
        ),
        (
            textwrap.dedent("""
                recipe:
                  name: python

                outputs:
                  - package:
                      name: python-foo
                    build:
                      noarch: python
                    requirements:
                      host:
                        - if: blah
                          then: blahblah
                          else: python ${{ python_min }}.*
                      run:
                        - python >=${{ python_min }}

                    tests:
                      - requirements:
                          run:
                            - python ${{ python_min }}.*
                  - package:
                      name: python-bar
                    requirements:
                      host:
                        - if: blah
                          then: blahblah
                          else: python
                      run:
                        - python

                    tests:
                      - requirements:
                          run:
                            - python
                """),
            [],
        ),
    ],
    ids=(f"recipe-{i}" for i in count(1)),
)
def test_hint_noarch_python_use_python_min_v1(
    meta_str: str,
    expected_hints: list[LinterMessage],
):
    meta = get_yaml().load(meta_str)
    lints = [
        x
        for x in linter._run_conda_forge_specific(
            meta,
            None,
            recipe_version=1,
        )
        if isinstance(x, msg.r.PythonMinPin)
    ]
    assert lints == expected_hints


def test_hint_noarch_python_from_main_v1():
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write("""\
context:
  name: plip
  version: 2.3.1

package:
  name: ${{ name|lower }}
  version: ${{ version }}

source:
  url: https://pypi.org/packages/source/${{ name[0] }}/${{ name }}/${{ name }}-${{ version }}.tar.gz
  sha256: 8d62c798b5ef6f3ae6ddd72e87c353bff8263e557dfa5f6ecf699cdf975f04ce

build:
  number: 1
  noarch: python
  script: python -m pip install . --no-build-isolation -vv
  python:
    entry_points:
      - plip = plip.plipcmd:main

requirements:
  host:
    - python ${{ python_min }}.*
    - pip
    - setuptools
  run:
    - python >=${{ python_min }}
    - lxml >=4.2.1
    - numpy >=1.13.3
    - openbabel >=3.0.0
  run_constraints:
    - ImageMagick >=7.0
    - pymol-open-source >=2.3.0

tests:
  - python:
      imports:
        - plip
      python_version: ${{ python_min }}
      pip_check: false # it fails at detecting openbabel. see https://github.com/conda-forge/openbabel-feedstock/issues/49
  - script:
      - plip --help
    requirements:
      run:
        - python ${{ python_min }}.*

about:
  license: GPL-2.0-only
  license_file: LICENSE.txt
  summary: Analyze non-covalent protein-ligand interactions in 3D structures
  description: |
    Protein-Ligand Interaction Profiler - Analyze and visualize non-covalent
    protein-ligand interactions in PDB files according to memo Salentin et al. (2015)
  homepage: https://github.com/pharmai/plip
  repository: https://github.com/pharmai/plip
  documentation: https://github.com/pharmai/plip/blob/master/DOCUMENTATION.md

extra:
  recipe-maintainers:
    - hadim
    - mikemhenry
""")
        lints, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert not any(
            "`noarch: python` recipes should usually follow the syntax in" in hint
            for hint in hints
        )


def test_lint_recipe_parses_ok():
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "meta.yaml"), "w") as f:
            f.write(textwrap.dedent("""
                    package:
                      name: foo

                    build:
                      number: 0

                    test:
                      imports:
                        - foo

                    about:
                      home: something
                      license: MIT
                      license_file: LICENSE
                      summary: a test recipe

                    extra:
                      recipe-maintainers:
                        - a
                        - b
                    """))
        lints, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert not any(
            lint.startswith(
                "The recipe is not parsable by any of the known recipe parsers"
            )
            for lint in lints
        ), lints
        assert not any(
            hint.startswith("The recipe is not parsable by parser") for hint in hints
        ), hints


def test_lint_v1_malformed_structures_do_not_crash_the_linter():
    """A malformed v1 section must still lint, not raise.

    Each of these iterates to something the linter expected to be a mapping or a
    string. Before the guards they raised, and a raise loses every other lint for
    the whole recipe, which reaches the contributor as "I failed to even lint the
    recipe, probably because of a conda-smithy bug".
    """
    base = """
        package:
          name: foo
          version: "1.0"
        build:
          number: 0
        about:
          homepage: https://example.com
          license: MIT
          license_file: LICENSE
          summary: s
        extra:
          recipe-maintainers:
            - a
        """

    malformed = {
        "tests as a mapping": """
            tests:
              python:
                imports:
                  - foo
            """,
        "tests entry as a bare string": """
            tests:
              - pytest
            """,
        "run with a non-conditional mapping": """
            requirements:
              run:
                - pin_subpackage: liba
            """,
        "if without then": """
            requirements:
              run:
                - if: win
            """,
    }

    for name, extra in malformed.items():
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
                f.write(textwrap.dedent(base) + textwrap.dedent(extra))
            with open(os.path.join(tmpdir, "LICENSE"), "w") as f:
                f.write("MIT\n")
            # It must return rather than raise, and it must say what it skipped.
            lints, _ = linter.main(tmpdir, return_hints=True, conda_forge=True)
            assert any("is malformed" in lint for lint in lints), (name, lints)

    # A well formed recipe must not draw the lint.
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write(textwrap.dedent(base) + textwrap.dedent("""
                    tests:
                      - python:
                          imports:
                            - foo
                    """))
        with open(os.path.join(tmpdir, "LICENSE"), "w") as f:
            f.write("MIT\n")
        lints, _ = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert not any("is malformed" in lint for lint in lints), lints


def test_lint_v1_conditional_build_requirement():
    """An `if`/`then` in `requirements.build` is valid v1 and must not raise.

    `hint_noarch_usage` read the section raw and called `startswith` on the
    mapping. Flattening the conditionals first is what the rest of the linter
    already does with requirements.
    """
    recipe = """
        package:
          name: foo
          version: "1.0"
        build:
          number: 0
        requirements:
          build:
            - if: unix
              then: make
            - pip
          host:
            - python
          run:
            - python
        about:
          homepage: https://example.com
          license: MIT
          license_file: LICENSE
          summary: s
        extra:
          recipe-maintainers:
            - a
        """
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write(textwrap.dedent(recipe))
        with open(os.path.join(tmpdir, "LICENSE"), "w") as f:
            f.write("MIT\n")
        lints, _ = linter.main(tmpdir, return_hints=True, conda_forge=True)
    # the conditional is legal, so nothing here is malformed
    assert not any("is malformed" in lint for lint in lints), lints


def test_lint_recipe_parses_forblock():
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "meta.yaml"), "w") as f:
            f.write(textwrap.dedent("""
                    package:
                      name: foo
                    build:
                      number: 0
                    test:
                      imports:
                        {% for blah in blahs %}
                        - {{ blah }}
                        {% endfor %}
                    about:
                      home: something
                      license: MIT
                      license_file: LICENSE
                      summary: a test recipe
                    extra:
                      recipe-maintainers:
                          - a
                          - b
                    """))
        lints, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert not any(
            lint.startswith(
                "The recipe is not parsable by any of the known recipe parsers"
            )
            for lint in lints
        ), lints
        assert not any(
            hint.startswith("The recipe is not parsable by parser `conda-forge-tick")
            for hint in hints
        ), hints
        assert not any(
            hint.startswith("The recipe is not parsable by parser `conda-souschef")
            for hint in hints
        ), hints


def test_lint_recipe_parses_spacing():
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "meta.yaml"), "w") as f:
            f.write(textwrap.dedent("""
                    package:
                      name: foo
                    build:
                      number: 0
                    test:
                      imports:
                          - foo
                    about:
                      home: something
                      license: MIT
                      license_file: LICENSE
                      summary: a test recipe
                    extra:
                      recipe-maintainers:
                          - a
                          - b
                    """))
        lints, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert not any(
            lint.startswith(
                "The recipe is not parsable by any of the known recipe parsers"
            )
            for lint in lints
        ), lints
        assert not any(
            hint.startswith("The recipe is not parsable by parser `conda-forge-tick")
            for hint in hints
        ), hints
        assert not any(
            hint.startswith(
                "The recipe is not parsable by parser `conda-recipe-manager"
            )
            for hint in hints
        ), hints
        assert not any(
            hint.startswith("The recipe is not parsable by parser `conda-souschef")
            for hint in hints
        ), hints


def test_lint_recipe_parses_v1_spacing():
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write(textwrap.dedent("""
                    package:
                      name: blah

                    build:
                        number: ${{ build }}

                    about:
                      home: something
                      license: MIT
                      license_file: LICENSE
                      summary: a test recipe

                    extra:
                      recipe-maintainers:
                        - a
                        - b
                    """))
        lints, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert not any(
            lint.startswith(
                "The recipe is not parsable by any of the known recipe parsers"
            )
            for lint in lints
        ), lints
        assert not any(
            hint.startswith("The recipe is not parsable by parser `ruamel.yaml")
            for hint in hints
        ), hints


def test_lint_recipe_parses_v1_duplicate_keys():
    """
    A v1 recipe with duplicate keys is incorrect. No parser should be able to read it.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write(textwrap.dedent("""
                    package:
                      name: blah

                    build:
                      number: ${{ build }}
                      number: 42

                    about:
                      home: something
                      license: MIT
                      license_file: LICENSE
                      summary: a test recipe

                    extra:
                      recipe-maintainers:
                        - a
                        - b
                    """))
        lints, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert any(
            lint.startswith(
                "The recipe is not parsable by any of the known recipe parsers"
            )
            for lint in lints
        ), lints
        assert any(
            hint.startswith(
                "The recipe is not parsable by parser `conda-recipe-manager"
            )
            for hint in hints
        ), hints
        assert any(
            hint.startswith("The recipe is not parsable by parser `ruamel.yaml")
            for hint in hints
        ), hints


def test_lint_recipe_v1_invalid_schema_version():
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write(textwrap.dedent("""
                    schema_version: 2

                    package:
                      name: blah
                    """))
        lints, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert lints == ["Unsupported recipe.yaml schema version 2"]


@pytest.mark.parametrize(
    "text",
    [
        """
package:
    name: python

build:
    noarch: python

requirements:
    host:
      - python ${{ python_min }}
    run:
      - python >=${{ python_min }}

tests:
  - python:
      imports:
        - mypackage
      python_version: ${{ python_min }}.*
    """,
        """
package:
  name: python

build:
  noarch: python

requirements:
  host:
    - python ${{ python_min }}
  run:
    - python >=${{ python_min }}

tests:
  - python:
      imports:
        - mypackage
      python_version:
        - ${{ python_min }}.*
        - 3.13.*
    """,
    ],
)
def test_lint_recipe_v1_python_min_in_python_version(text):
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write(text)
        _, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert not any(
            "`noarch: python` recipes should usually follow the syntax" in h
            for h in hints
        )


@pytest.mark.parametrize(
    "text,expected_lint",
    [
        # scalar python_version only tests python_min -> lint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version: ${{ python_min }}.*
                """),
            True,
        ),
        # custom latest variable -> no lint
        (
            textwrap.dedent("""
                context:
                  python_check_max: "3.14"

                package:
                  name: mypackage

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version:
                        - ${{ python_min }}.*
                        - ${{ python_check_max }}.*
                """),
            False,
        ),
        # undeclared latest variable from pinning -> no lint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version:
                        - ${{ python_min }}.*
                        - ${{ python_check_max }}.*
                """),
            False,
        ),
        # linter cheating variables -> lint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version:
                        - ${{ python_min }}.*
                        - ${{ python_min }}.1.*
                """),
            True,
        ),
        # python_min AND latest -> no lint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version:
                        - ${{ python_min }}.*
                        - "*"
                """),
            False,
        ),
        # upper-bounded python in run caps the test env -> no lint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }},<3.12

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version: ${{ python_min }}.*
                """),
            False,
        ),
        # abi3-style conditional list including "*" -> no lint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version:
                        - if: is_abi3
                          then: ${{ python_min }}.*
                        - "*"
                """),
            False,
        ),
        # not noarch -> no lint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                requirements:
                  run:
                    - python

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version: ${{ python_min }}.*
                """),
            False,
        ),
        # no python test at all -> no lint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - script:
                      - mypackage --help
                """),
            False,
        ),
        # every python test must cover latest, not just one of them -> lint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  noarch: python

                requirements:
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version:
                        - ${{ python_min }}.*
                        - "*"
                  - python:
                      imports:
                        - mypackage.extras
                      python_version: ${{ python_min }}.*
                """),
            True,
        ),
    ],
    ids=(f"recipe-{i}" for i in count(1)),
)
def test_lint_recipe_v1_noarch_python_test_latest(text, expected_lint):
    with tempfile.TemporaryDirectory() as tmpdir:
        meta = get_yaml(preserve_quotes=True).load(text)
        lints, hints_ = split_lints_hints(
            linter.lint_recipe(meta, tmpdir, conda_forge=True, recipe_version=1)
        )
        assert_no_lint(hints_, msg.r.NoarchPythonTestLatest)
        if expected_lint:
            assert_lint(lints, msg.r.NoarchPythonTestLatest)
        else:
            assert_no_lint(lints, msg.r.NoarchPythonTestLatest)


@pytest.mark.parametrize(
    "text,expected_hint",
    [
        # version-independent, only tests python_min -> hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version: ${{ python_min }}.*
                """),
            True,
        ),
        # custom latest variable -> no hint
        (
            textwrap.dedent("""
                context:
                  python_check_max: "3.14"

                package:
                  name: mypackage

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version:
                        - ${{ python_min }}.*
                        - ${{ python_check_max }}.*
                """),
            False,
        ),
        # version-independent, tests python_min AND latest -> no hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version:
                        - ${{ python_min }}.*
                        - "*"
                """),
            False,
        ),
        # abi3 example recipe shape (conditional python_min + "*") -> no hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  python:
                    version_independent: ${{ is_abi3 }}

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version:
                        - if: is_abi3
                          then: ${{ python_min }}.*
                        - "*"
                """),
            False,
        ),
        # not version-independent -> no hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                requirements:
                  run:
                    - python

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version: ${{ python_min }}.*
                """),
            False,
        ),
        # version-independent but no python test -> no hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - script:
                      - mypackage --help
                """),
            False,
        ),
        # abi3 via `${{ is_abi3 }}`, only tests python_min -> hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage

                build:
                  python:
                    version_independent: ${{ is_abi3 }}

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python

                tests:
                  - python:
                      imports:
                        - mypackage
                      python_version: ${{ python_min }}.*
                """),
            True,
        ),
    ],
    ids=(f"recipe-{i}" for i in count(1)),
)
def test_lint_recipe_v1_python_version_independent_test_latest(text, expected_hint):
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write(text)
        _, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        has_hint = any("version-independent (e.g. `abi3`)" in h for h in hints)
        assert has_hint == expected_hint, hints


@pytest.mark.parametrize(
    "recipe_name,text,global_python_min,expected_hint",
    [
        # v1: redefining python_min to the global default -> hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                context:
                  python_min: "3.10"

                package:
                  name: mypackage
                  version: 1.0.0
                """),
            "3.10",
            True,
        ),
        # v1: overriding to a higher floor -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                context:
                  python_min: "3.12"

                package:
                  name: mypackage
                  version: 1.0.0
                """),
            "3.10",
            False,
        ),
        # v1: redefining to a lower floor than the default -> hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                context:
                  python_min: "3.9"

                package:
                  name: mypackage
                  version: 1.0.0
                """),
            "3.10",
            True,
        ),
        # v1: no python_min in context -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0
                """),
            "3.10",
            False,
        ),
        # v1: pinning not fetchable -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                context:
                  python_min: "3.10"

                package:
                  name: mypackage
                  version: 1.0.0
                """),
            None,
            False,
        ),
        # v1: unquoted python_min parsed as a float (GH #2760) -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                context:
                  python_min: 3.10

                package:
                  name: mypackage
                  version: 1.0.0
                """),
            "3.9",
            False,
        ),
        # v0: jinja set matching the global default -> hint
        (
            "meta.yaml",
            textwrap.dedent("""
                {% set python_min = "3.10" %}

                package:
                  name: mypackage
                  version: 1.0.0
                """),
            "3.10",
            True,
        ),
        # v0: jinja set with a higher floor -> no hint
        (
            "meta.yaml",
            textwrap.dedent("""
                {% set python_min = "3.12" %}

                package:
                  name: mypackage
                  version: 1.0.0
                """),
            "3.10",
            False,
        ),
        # v0: jinja redefinition -> no hint
        (
            "meta.yaml",
            textwrap.dedent("""
                {% set python_min = python_min %}

                package:
                  name: mypackage
                  version: 1.0.0
                """),
            "3.10",
            False,
        ),
        # v1: jinja redefinition -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                context:
                  python_min: ${{ python_min }}

                package:
                  name: mypackage
                  version: 1.0.0
                """),
            None,
            False,
        ),
    ],
    ids=(f"recipe-{i}" for i in count(1)),
)
def test_lint_recipe_hint_redundant_python_min(
    recipe_name, text, global_python_min, expected_hint, monkeypatch
):
    monkeypatch.setattr(
        "conda_smithy.linter.hints.get_global_pinning_python_min",
        lambda: global_python_min,
    )
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, recipe_name), "w") as f:
            f.write(text)
        _, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        has_hint = any("remove the redefinition" in h for h in hints)
        assert has_hint == expected_hint, hints


def test_lint_recipe_unquoted_python_min_float_lets_r040_run(monkeypatch):
    """GH #2760: unquoted python_min must still let R-040 fire."""
    monkeypatch.setattr(
        "conda_smithy.linter.hints.get_global_pinning_python_min",
        lambda: "3.9",
    )
    recipe = textwrap.dedent("""
        context:
          python_min: 3.10

        package:
          name: mypackage
          version: 1.0.0
        """)
    with tmp_directory() as recipe_dir:
        with open(os.path.join(recipe_dir, "recipe.yaml"), "w") as fh:
            fh.write(recipe)
        lints, hints = linter.main(recipe_dir, return_hints=True, conda_forge=True)

    assert any(
        "has a value that is interpreted as a floating-point" in lint for lint in lints
    ), lints
    assert not any("remove the redefinition" in h for h in hints), hints


@pytest.mark.parametrize(
    "recipe_name,text,expected_hint",
    [
        # v1: manual `export SP_DIR=...` workaround -> hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                tests:
                  - script:
                      - export SP_DIR=$(python -c "import site; print(site.getsitepackages()[0])")
                      - abi3audit $SP_DIR/mypackage/mypackage.abi3.so
                """),
            True,
        ),
        # v1: only *uses* $SP_DIR (no definition) -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                tests:
                  - script:
                      - abi3audit $SP_DIR/mypackage/mypackage.abi3.so
                """),
            False,
        ),
        # v1: windows-style %SP_DIR% usage -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                tests:
                  - script:
                      - abi3audit %SP_DIR%/mypackage/mypackage.pyd
                """),
            False,
        ),
        # v1: hardcoded %PREFIX%\Lib\site-packages (backslash) -> hint
        (
            "recipe.yaml",
            textwrap.dedent(r"""
                package:
                  name: mypackage
                  version: 1.0.0

                tests:
                  - script:
                      - abi3audit %PREFIX%\Lib\site-packages\mypackage\mypackage.pyd
                """),
            True,
        ),
        # v1: hardcoded %PREFIX%/Lib/site-packages (forward slash) -> hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                tests:
                  - script:
                      - abi3audit %PREFIX%/Lib/site-packages/mypackage/mypackage.pyd
                """),
            True,
        ),
        # v1: no SP_DIR at all -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                tests:
                  - script:
                      - mypackage --help
                """),
            False,
        ),
        # v0 (meta.yaml): SP_DIR definition -> no hint (rattler-build only)
        (
            "meta.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                test:
                  commands:
                    - export SP_DIR=$(python -c "import site; print(site.getsitepackages()[0])")
                """),
            False,
        ),
    ],
    ids=(f"recipe-{i}" for i in count(1)),
)
def test_lint_recipe_v1_rattler_build_sp_dir(recipe_name, text, expected_hint):
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, recipe_name), "w") as f:
            f.write(text)
        _, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        has_hint = any("rattler-build now defines" in h for h in hints)
        assert has_hint == expected_hint, hints


@pytest.mark.parametrize(
    "text,expected_hint",
    [
        # abi3 recipe still carrying the cross-python workaround -> hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python:
                    version_independent: true

                requirements:
                  build:
                    - if: build_platform != host_platform
                      then:
                        - python
                        - cross-python_${{ target_platform }}
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python
                  ignore_run_exports:
                    from_package:
                      - cross-python_${{ target_platform }}

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            True,
        ),
        # abi3 recipe without the workaround -> no hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            False,
        ),
        # ignores an unrelated package (not cross-python) -> no hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python
                  ignore_run_exports:
                    from_package:
                      - some-other-pkg

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            False,
        ),
        # workaround wrapped in an if/else selector -> hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python
                  ignore_run_exports:
                    from_package:
                      - if: build_platform != host_platform
                        then: cross-python_${{ target_platform }}

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            True,
        ),
        # `noarch: python` recipe carrying the workaround -> hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}
                  ignore_run_exports:
                    from_package:
                      - cross-python_${{ target_platform }}

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            True,
        ),
        # neither `noarch: python` nor version-independent -> no hint
        (
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python
                  ignore_run_exports:
                    from_package:
                      - cross-python_${{ target_platform }}

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            False,
        ),
        # workaround present in a per-output requirements block -> hint
        (
            textwrap.dedent("""
                recipe:
                  name: mypackage
                  version: 1.0.0

                outputs:
                  - package:
                      name: myoutput
                    build:
                      python:
                        version_independent: true
                    requirements:
                      host:
                        - python ${{ python_min }}.*
                      run:
                        - python
                      ignore_run_exports:
                        from_package:
                          - cross-python_${{ target_platform }}
                    tests:
                      - python:
                          imports:
                            - myoutput
                """),
            True,
        ),
    ],
    ids=(f"recipe-{i}" for i in count(1)),
)
def test_lint_recipe_v1_abi3_cross_python_run_exports(text, expected_hint):
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write(text)
        _, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        has_hint = any("run-export from `cross-python`" in h for h in hints)
        assert has_hint == expected_hint, hints


@pytest.mark.parametrize(
    "recipe_name,text,expected_hint",
    [
        # abi3 recipe without any abi3audit usage -> hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python-abi3
                    - python ${{ python_min }}.*
                  run:
                    - python

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            True,
        ),
        # abi3 recipe running abi3audit in a test script -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python-abi3
                    - python ${{ python_min }}.*
                  run:
                    - python

                tests:
                  - requirements:
                      run:
                        - abi3audit
                    script:
                      - if: unix
                        then: abi3audit $SP_DIR/mypackage.abi3.so -s -v
                        else: abi3audit %SP_DIR%/mypackage.pyd -s -v
                """),
            False,
        ),
        # abi3audit only declared as a test requirement -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python-abi3
                    - python ${{ python_min }}.*
                  run:
                    - python

                tests:
                  - requirements:
                      run:
                        - abi3audit
                    script:
                      - mypackage --help
                """),
            False,
        ),
        # example-recipe shape: conditional `is_abi3` build and host -> hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python:
                    version_independent: ${{ is_abi3 }}

                requirements:
                  host:
                    - if: is_abi3
                      then: python-abi3
                    - python ${{ python_min }}.*
                  run:
                    - python

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            True,
        ),
        # version-independent but no `python-abi3` host dep -> not abi3, no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python:
                    version_independent: true

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            False,
        ),
        # not version-independent -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                requirements:
                  host:
                    - python-abi3
                    - python ${{ python_min }}.*
                  run:
                    - python

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            False,
        ),
        # `noarch: python` ships no extension module -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  noarch: python

                requirements:
                  host:
                    - python ${{ python_min }}.*
                  run:
                    - python >=${{ python_min }}

                tests:
                  - python:
                      imports:
                        - mypackage
                """),
            False,
        ),
        # abi3 output without abi3audit -> hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                recipe:
                  name: mypackage
                  version: 1.0.0

                outputs:
                  - package:
                      name: myoutput
                    build:
                      python:
                        version_independent: true
                    requirements:
                      host:
                        - python-abi3
                        - python ${{ python_min }}.*
                      run:
                        - python
                    tests:
                      - python:
                          imports:
                            - myoutput
                """),
            True,
        ),
        # v0 abi3 recipe without abi3audit -> hint
        (
            "meta.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python_version_independent: true

                requirements:
                  host:
                    - python-abi3
                    - python
                  run:
                    - python

                test:
                  imports:
                    - mypackage
                """),
            True,
        ),
        # v0 abi3 recipe running abi3audit -> no hint
        (
            "meta.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                build:
                  python_version_independent: true

                requirements:
                  host:
                    - python-abi3
                    - python
                  run:
                    - python

                test:
                  requires:
                    - abi3audit
                  commands:
                    - abi3audit $SP_DIR/mypackage.abi3.so -s -v
                """),
            False,
        ),
        # v0 recipe that is not version-independent -> no hint
        (
            "meta.yaml",
            textwrap.dedent("""
                package:
                  name: mypackage
                  version: 1.0.0

                requirements:
                  host:
                    - python-abi3
                    - python
                  run:
                    - python

                test:
                  imports:
                    - mypackage
                """),
            False,
        ),
        # abi3audit test guarded by `if: is_abi3` -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                recipe:
                  name: mypackage
                  version: 1.0.0

                outputs:
                  - package:
                      name: myoutput
                    build:
                      python:
                        version_independent: ${{ is_abi3 }}
                    requirements:
                      host:
                        - python ${{ python_min }}.*
                        - if: is_abi3
                          then:
                            - python-abi3
                      run:
                        - python
                    tests:
                      - python:
                          imports:
                            - myoutput
                      - if: is_abi3
                        then:
                          requirements:
                            run:
                              - abi3audit
                          script:
                            - if: unix
                              then: abi3audit $SP_DIR/myoutput.abi3.so -s -v
                              else: abi3audit %SP_DIR%/myoutput.pyd -s -v
                """),
            False,
        ),
        # a `noarch: generic` alias output ships no extension module -> no hint
        (
            "recipe.yaml",
            textwrap.dedent("""
                recipe:
                  name: mypackage
                  version: 1.0.0

                outputs:
                  - package:
                      name: myoutput
                    build:
                      noarch: generic
                      python:
                        version_independent: true
                    requirements:
                      host:
                        - python-abi3
                        - python ${{ python_min }}.*
                      run:
                        - ${{ pin_subpackage('myoutput-impl') }}
                    tests:
                      - python:
                          imports:
                            - myoutput
                """),
            False,
        ),
    ],
    ids=(f"recipe-{i}" for i in count(1)),
)
def test_lint_recipe_abi3_missing_abi3audit(recipe_name, text, expected_hint):
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, recipe_name), "w") as f:
            f.write(text)
        _, hints = linter.main(tmpdir, return_hints=True, conda_forge=True)
        has_hint = any("does not run `abi3audit`" in h for h in hints)
        assert has_hint == expected_hint, hints


def test_lint_recipe_v1_comment_selectors():
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "recipe.yaml"), "w") as f:
            f.write(textwrap.dedent("""
                package:
                  name: test
                  version: 1.2.3

                build:
                  number: 0

                requirements:
                  host:
                    - foo  # [unix]
                    # check for false positives with strings that look like
                    # old-style (non-comment) selectors
                    - bar  =1.2.3 [build=${{ torch_proc_type }}*]
                  run:
                    - bar  =1.2.3 [build=${{ torch_proc_type }}*]  # [py==312]

                # this is some [comment]
                tests:
                  - script:
                      - false  # [linux64]
                      - true   # [osx or win]

                about:
                  summary: test
                  homepage: https://example.com
                  license: MIT
                  license_file: COPYING

                extra:
                  recipe-maintainers:
                    - a
                """))
        lints, _ = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert lints == [
            "Selectors in comment form no longer work in v1 recipes. "
            "Instead, if / then / else maps must be used. "
            "See lines [10, 15, 20, 21]."
        ]


@pytest.mark.parametrize("filename", ["meta.yaml", "recipe.yaml"])
def test_version_zero(filename: str):
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, filename), "w") as f:
            f.write(textwrap.dedent("""
                package:
                  name: test
                  version: 0
                """))
        lints, _ = linter.main(tmpdir, return_hints=True, conda_forge=True)
        assert "Package version is missing." not in lints


@pytest.mark.parametrize(
    "spec, result",
    [
        ("python", True),
        ("python 3.9", True),
        ("python 3.9 *cpython*", True),
        ("python 3.9=*cpython*", False),
        ("python =3.9=*cpython*", False),
        ("python=3.9=*cpython*", False),
        ("python malformed=*cpython*", False),
        ("python >= 3.9", False),
        ('{{ pin_subpackage("pkg-" ~ var, max_pin="x.x.x") }}', True),
        ("conda-verify  >=3.1.0", True),
        ("conda-verify  >=3.1.0   *_0", True),
        ("subpackage_pin blah 4.5", True),
        ("compatible_pin blah 345", True),
    ],
)
def test_bad_specs(spec, result):
    assert hints._ensure_spec_space_separated(spec) is result


@pytest.mark.parametrize(
    "spec, ok",
    [
        ("python", True),
        ("python 3.9", True),
        ("python 3.9 *cpython*", True),
        ("python 3.9=*cpython*", False),
        ("python =3.9=*cpython*", False),
        ("python=3.9=*cpython*", False),
        ("python malformed=*cpython*", False),
    ],
)
def test_bad_specs_report(tmp_path, spec, ok):
    (tmp_path / "meta.yaml").write_text(textwrap.dedent(f"""
            package:
                name: foo
            requirements:
                run:
                - {spec}
            outputs:
              - name: foo-bar
                requirements:
                  host:
                    - {spec}
            """))

    _, hints = linter.main(tmp_path, return_hints=True)
    print(hints)
    assert (
        all("top-level output has some malformed specs" not in hint for hint in hints)
        is ok
    )
    assert (
        all("foo-bar output has some malformed specs" not in hint for hint in hints)
        is ok
    )


@pytest.mark.parametrize(
    "create_recipe_file,directory_param,expected_tool",
    [
        # recipe path passed
        (None, "recipe", CONDA_BUILD_TOOL),
        ("meta.yaml", "recipe", CONDA_BUILD_TOOL),
        ("recipe.yaml", "recipe", RATTLER_BUILD_TOOL),
        # no conda-forge.yml, incorrect path passed
        (None, ".", CONDA_BUILD_TOOL),
        ("meta.yaml", ".", CONDA_BUILD_TOOL),
        ("recipe.yaml", ".", CONDA_BUILD_TOOL),
    ],
)
def test_find_recipe_directory(
    tmp_path, create_recipe_file, directory_param, expected_tool
):
    """
    Test ``find_recipe_directory()`` without ``conda-forge.yml``

    When ``find_recipe_directory()`` is passed a directory with
    no ``conda-forge.yml``, and no ``--feedstock-directory`` is passed,
    it should just return the input directory and guess tool from files
    inside it.
    """

    tmp_path.joinpath("recipe").mkdir()
    if create_recipe_file is not None:
        tmp_path.joinpath("recipe", create_recipe_file).touch()

    assert linter.find_recipe_directory(str(tmp_path / directory_param), None) == (
        str(tmp_path / directory_param),
        expected_tool,
    )


@pytest.mark.parametrize("build_tool", [None, CONDA_BUILD_TOOL, RATTLER_BUILD_TOOL])
@pytest.mark.parametrize("recipe_dir", [None, "foo", "recipe"])
def test_find_recipe_directory_via_conda_forge_yml(tmp_path, build_tool, recipe_dir):
    """
    Test ``find_recipe_directory()`` with ``conda-forge.yml``

    When ``find_recipe_directory()`` is passed a directory with
    ``conda-forge.yml``, and no ``--feedstock-directory``, it should read
    both the recipe directory and the tool type from it.
    """

    # create all files to verify that format is taken from conda-forge.yml
    tmp_path.joinpath("recipe").mkdir()
    tmp_path.joinpath("recipe", "meta.yaml").touch()
    tmp_path.joinpath("recipe", "recipe.yaml").touch()

    with tmp_path.joinpath("conda-forge.yml").open("w") as f:
        if build_tool is not None:
            f.write(f"conda_build_tool: {build_tool}\n")
        if recipe_dir is not None:
            f.write(f"recipe_dir: {recipe_dir}\n")

    assert linter.find_recipe_directory(str(tmp_path), None) == (
        str(tmp_path / (recipe_dir or "recipe")),
        build_tool or CONDA_BUILD_TOOL,
    )


@pytest.mark.parametrize("build_tool", [None, CONDA_BUILD_TOOL, RATTLER_BUILD_TOOL])
@pytest.mark.parametrize("yaml_recipe_dir", [None, "foo", "recipe"])
@pytest.mark.parametrize("directory_param", [".", "recipe"])
def test_find_recipe_directory_with_feedstock_dir(
    tmp_path, build_tool, yaml_recipe_dir, directory_param
):
    """
    Test ``find_recipe_directory()`` with ``--feedstock-directory``

    When ``find_recipe_directory()`` is passed a ``--feedstock-directory``,
    it should read the tool type from it, but use the passed recipe
    directory.
    """

    # create all files to verify that format is taken from conda-forge.yml
    tmp_path.joinpath("recipe").mkdir()
    tmp_path.joinpath("recipe", "meta.yaml").touch()
    tmp_path.joinpath("recipe", "recipe.yaml").touch()

    with tmp_path.joinpath("conda-forge.yml").open("w") as f:
        if build_tool is not None:
            f.write(f"conda_build_tool: {build_tool}\n")
        if yaml_recipe_dir is not None:
            f.write(f"recipe_dir: {yaml_recipe_dir}\n")

    assert linter.find_recipe_directory(
        str(tmp_path / directory_param), str(tmp_path)
    ) == (
        str(tmp_path / directory_param),
        build_tool or CONDA_BUILD_TOOL,
    )


def test_cfyml_obsolete_os_version():
    expected_message = "The feedstock is lowering the image versions for one or more platforms: {'linux_64': 'cos7'}"

    with tmp_directory() as feedstock_dir:
        cfyml = os.path.join(feedstock_dir, "conda-forge.yml")
        recipe_dir = os.path.join(feedstock_dir, "recipe")
        os.makedirs(recipe_dir, exist_ok=True)
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write("""
                package:
                  name: foo
                """)

        with open(cfyml, "w") as fh:
            fh.write(textwrap.dedent("""
                    os_version:
                      linux_64: cos7
                    """))

        _, hints = linter.main(recipe_dir, conda_forge=True, return_hints=True)
        assert any(expected_message in hint for hint in hints)


@pytest.mark.parametrize(
    "lstr,ok",
    [
        ("is_abi3", True),
        ("is_abi3 == 'true'", False),
        ("is_abi3 != 'true'", False),
        ("is_abi3 == 'false'", False),
        ("is_abi3 != 'false'", False),
        ('is_abi3=="true"', False),
        ('is_abi3!="true"', False),
        ('is_abi3  =="false"', False),
        ('is_abi3!=  "false"', False),
    ],
)
def test_is_abi3_bool_lint(lstr, ok):
    expected_message = "`is_abi3` variant variable is now a boolea"

    with tmp_directory() as recipe_dir:
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write(f"""
                package:
                   name: foo
                requirements:
                  run:
                    # {lstr}
                    - python
                """)

        lints, _ = linter.main(recipe_dir, return_hints=True, conda_forge=True)
        if ok:
            assert not any(expected_message in lint for lint in lints)
        else:
            assert any(expected_message in lint for lint in lints)


@pytest.mark.parametrize(
    "recipe_file,has_bld_bat,should_hint",
    [
        ("meta.yaml", True, False),  # v0 (conda-build) uses bld.bat, so no hint
        ("meta.yaml", False, False),  # v0 without bld.bat, no hint
        ("recipe.yaml", False, False),  # v1 (rattler-build) but no bld.bat, no hint
        ("recipe.yaml", True, True),  # v1 (rattler-build) with bld.bat, should hint
    ],
)
def test_rattler_build_bld_bat_hint(recipe_file, has_bld_bat, should_hint):
    expected_message = "Found `bld.bat` in recipe directory, but this is a recipe v1"

    with tmp_directory() as recipe_dir:
        # Create minimal recipe content - the linter determines version from filename
        with open(os.path.join(recipe_dir, recipe_file), "w") as fh:
            fh.write("package:\n  name: foo")

        # Create bld.bat if needed
        if has_bld_bat:
            with open(os.path.join(recipe_dir, "bld.bat"), "w") as fh:
                fh.write("echo 'Windows build script'")

        lints, hints = linter.main(recipe_dir, return_hints=True, conda_forge=True)

        if should_hint:
            assert any(expected_message in hint for hint in hints)
        else:
            assert not any(expected_message in hint for hint in hints)


def test_lint_v1_context_quotes():
    recipe = """\
context:
  name: stackvana-core
  version: "0.2025.40"
  raw_major_version: '${{ (version | split("."))[0] }}'
  raw_minor_version: '${{ (version | split("."))[1] }}'
  raw_patch_version: '${{ (version | split("."))[2] }}'
  patch_version: ${{ "_" + raw_patch_version if (raw_patch_version | length) == 2 else "_0"  + raw_patch_version }}
  weekly_dm_tag: ${{ "w_" + raw_minor_version + patch_version }}
  non_weekly_dm_tag: ${{ "v" + (version | replace(".", "_")) }}
  dm_tag: ${{ weekly_dm_tag if raw_major_version == '0' else non_weekly_dm_tag }}

package:
  name: ${{ name|lower }}
  version: ${{ version }}

source:
  url: https://eups.lsst.cloud/stack/src/tags/${{ dm_tag }}.list
  sha256: 0dc3553cde005ead150677f51170511b2dedb44a44d62ca00ffa5ef728698cf3

build:
  number: 1

requirements:
  run:
    - python

tests:
  - script: run_test_impl.sh
    requirements:
      run:
        - python

about:
  homepage: https://github.com/beckermr/stackvana-core
  license: GPL-3.0-or-later
  license_file:
    - LICENSE
    - COPYRIGHT
  summary: core build tooling for stackvana

extra:
  recipe-maintainers:
    - beckermr
"""

    with tmp_directory() as recipe_dir:
        # Create minimal recipe content - the linter determines version from filename
        with open(os.path.join(recipe_dir, "recipe.yaml"), "w") as fh:
            fh.write(recipe)

        lints, hints = linter.main(recipe_dir, return_hints=True, conda_forge=True)

    assert lints == []
    assert hints == []


def test_no_custom_github_actions_workflows(tmp_path):
    (tmp_path / ".github/workflows").mkdir(parents=True)
    (tmp_path / "recipe").mkdir(parents=True)
    (tmp_path / "recipe/meta.yaml").write_text("package:\n  name: foo")

    # With our own workflow it should be ok
    (tmp_path / ".github/workflows/conda-build.yml").write_text("name: This is ok")
    lints, hints = linter.main(tmp_path / "recipe", return_hints=True, conda_forge=True)
    assert not any("Github Actions workflows" in lint for lint in lints)

    # Adding a custom GHA should result in a lint
    (tmp_path / ".github/workflows/extra.yaml").write_text("name: Custom workflow")
    lints, hints = linter.main(tmp_path / "recipe", return_hints=True, conda_forge=True)
    assert any("Github Actions workflows" in lint for lint in lints)

    # No GHA workflows directory should be ok too
    shutil.rmtree(tmp_path / ".github")
    lints, hints = linter.main(tmp_path / "recipe", return_hints=True, conda_forge=True)
    assert not any("Github Actions workflows" in lint for lint in lints)


@pytest.mark.parametrize(
    "var_value,value,expect_lint",
    [
        ("1.0", "{{ version }}", True),
        ("1.0", '"{{ version }}"', False),
        ('\\"1.0\\"', "{{ version }}", False),  # ugly but valid
        ("1", "{{ version }}", False),
        ("1.0.0", "{{ version }}", False),
        ("", "1.0", True),
        ("", '"1.0"', False),
        ("", "1", False),
        ("", "1.0.0", False),
    ],
)
def test_lint_v0_unquoted_floats(var_value: str, value: str, expect_lint: bool) -> None:
    recipe = f"""\
{{% set version = "{var_value}" %}}

package:
  name: foo
  version: {value}

build:
  number: 1

test:
  commands:
    - true

about:
  home: https://example.com
  license: GPL-3.0-or-later
  license_file:
    - COPYING
  summary: test

extra:
  recipe-maintainers:
    - mgorny
"""

    with tmp_directory() as recipe_dir:
        # Create minimal recipe content - the linter determines version from filename
        with open(os.path.join(recipe_dir, "meta.yaml"), "w") as fh:
            fh.write(recipe)

        lints, hints = linter.main(recipe_dir, return_hints=True, conda_forge=True)

    assert lints == (
        [
            "package.version has a value that is interpreted as a floating-point "
            'number. Please quote it (like `"1.0"` or `"{{ var }}"`) to ensure that it is '
            "interpreted as string and preserved exactly."
        ]
        if expect_lint
        else []
    )
    assert hints == []


@pytest.mark.parametrize(
    "var_value,value,expect_lint",
    [
        ("1.0", "${{ version }}", "context.version"),
        ('"1.0"', "${{ version }}", None),
        ("1", "${{ version }}", None),
        ("1.0.0", "${{ version }}", None),
        ("", "1.0", "package.version"),
        ("", '"1.0"', None),
        ("", "1", None),
        ("", "1.0.0", None),
    ],
)
def test_lint_v1_unquoted_floats(
    var_value: str, value: str, expect_lint: str | None
) -> None:
    recipe = f"""\
context:
  version: {var_value}

package:
  name: foo
  version: {value}

build:
  number: 1

tests:
  - script:
    - true

about:
  homepage: https://example.com
  license: GPL-3.0-or-later
  license_file:
    - COPYING
  summary: test

extra:
  recipe-maintainers:
    - mgorny
"""

    with tmp_directory() as recipe_dir:
        # Create minimal recipe content - the linter determines version from filename
        with open(os.path.join(recipe_dir, "recipe.yaml"), "w") as fh:
            fh.write(recipe)

        lints, hints = linter.main(recipe_dir, return_hints=True, conda_forge=True)

    assert lints == (
        [
            f"{expect_lint} has a value that is interpreted as a floating-point "
            'number. Please quote it (like `"1.0"`) to ensure that it is '
            "interpreted as string and preserved exactly."
        ]
        if expect_lint is not None
        else []
    )
    assert hints == []


@pytest.mark.parametrize("outputs", (False, True))
def test_hint_pinned_dependency_override(outputs: bool) -> None:
    midpart = """\
requirements:
  host:
    - blah ${{ blah }}
    - libhwloc >=2.5
    - not_pinned >=3.7,<4
    - if: win
      then: windows_only >=1.1
    - pin_plus_min
    - pin_plus_min >=5.4.3
  run:
    - another_dep >=5

tests:
  - script:
    - true\
"""
    if outputs:
        midpart = f"""\
outputs:
  - package:
      name: foo
{textwrap.indent(midpart, "    ")}\
"""

    recipe = f"""\
context:
  version: "1.0"

{"recipe" if outputs else "package"}:
  name: foo
  version: ${{{{ version }}}}

build:
  number: 1

{midpart}

about:
  homepage: https://example.com
  license: GPL-3.0-or-later
  license_file:
    - COPYING
  summary: test

extra:
  recipe-maintainers:
    - mgorny
"""

    linux_pinning = """\
libhwloc:
- 2.12
python:
- 3.12.* *_cpython
python_min:
- 3.10
blah:
- 1.2
pin_plus_min:
- 6.0
another_dep:
- 10
"""

    win_pinning = """\
libhwloc:
- 2.12
python:
- 3.12.* *_cpython
python_min:
- 3.10
blah:
- 1.2
pin_plus_min:
- 6.0
another_dep:
- 10
windows_only:
- 2.0
"""

    with tmp_directory() as feedstock_dir:
        recipe_dir = os.path.join(feedstock_dir, "recipe")
        os.mkdir(recipe_dir)
        with open(os.path.join(recipe_dir, "recipe.yaml"), "w") as fh:
            fh.write(recipe)

        ci_support_dir = os.path.join(feedstock_dir, ".ci_support")
        os.mkdir(ci_support_dir)
        with open(os.path.join(ci_support_dir, "linux_64.yaml"), "w") as fh:
            fh.write(linux_pinning)
        with open(os.path.join(ci_support_dir, "win_64.yaml"), "w") as fh:
            fh.write(win_pinning)

        lints, hints = linter.main(recipe_dir, return_hints=True, conda_forge=True)

    assert lints == []
    assert hints == [
        f"{'output 0' if outputs else 'top-level'} output overrides versions "
        "pinned in the feedstock:\n"
        "['- In section host: `libhwloc >=2.5`, `windows_only >=1.1`']\n"
        "Requirement spec should not list version specifiers to respect "
        "conda-forge-pinning. If you need to force another version, please "
        "override the pin via `conda_build_config.yaml`.",
    ]


def test_deprecated_environment_variables(tmp_path):
    cfyml = tmp_path / "conda-forge.yml"
    recipe_dir = tmp_path / "recipe"
    recipe_dir.mkdir()
    (recipe_dir / "meta.yaml").write_text("""
        package:
          name: foo
        """)

    cfyml.write_text(textwrap.dedent(r"""
        azure:
          settings_linux:
            variables:
              CONDA_BLD_PATH: ~/foo
              CONDA_FORGE_DOCKER_RUN_ARGS: --cap-add SYS_ADMIN
          settings_osx:
            variables:
              CONDA_BLD_PATH: ~/bar
              MINIFORGE_HOME: ~/foo
          settings_win:
            variables:
              MINIFORGE_HOME: D:\\Miniforge
              SET_PAGEFILE: True
        """))

    lints, hints = linter.main(tmp_path, return_hints=True, conda_forge=True)

    expected = {
        "`azure.settings_linux.variables.CONDA_FORGE_DOCKER_RUN_ARGS` is deprecated, please use `docker.run_args` instead.",
        "`azure.settings_linux.variables.CONDA_BLD_PATH` is deprecated, please use `workflow_settings.build_workspace_dir` instead.",
        "`azure.settings_osx.variables.CONDA_BLD_PATH` is deprecated, please use `workflow_settings.build_workspace_dir` instead.",
        "`azure.settings_osx.variables.MINIFORGE_HOME` is deprecated, please use `workflow_settings.tools_install_dir` instead.",
        "`azure.settings_win.variables.MINIFORGE_HOME` is deprecated, please use `workflow_settings.tools_install_dir` instead.",
        "`azure.settings_win.variables.SET_PAGEFILE` is deprecated, please use `workflow_settings.pagefile_size` instead.",
    }

    assert expected.issubset(hints)


class _FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


@pytest.fixture
def no_gh_token(monkeypatch):
    monkeypatch.delenv("GH_TOKEN", raising=False)


@pytest.fixture
def _no_sleep(monkeypatch):
    monkeypatch.setattr(linter.time, "sleep", lambda *a, **k: None)


def _patch_head(monkeypatch, responses):
    """Patch requests.head used by _head_with_retries.

    ``responses`` maps a URL substring to either a status code (int) or an
    exception instance to raise.
    """
    calls = []

    def fake_head(url, **kwargs):
        calls.append(url)
        for key, value in responses.items():
            if key in url:
                if isinstance(value, Exception):
                    raise value
                return _FakeResponse(value)
        raise AssertionError(f"unexpected HEAD {url}")

    monkeypatch.setattr(linter.requests, "head", fake_head)
    return calls


def test_maintainer_exists_no_token_user_ok(monkeypatch, no_gh_token, _no_sleep):
    _patch_head(
        monkeypatch,
        {"github.com/chrisburr": 200, "orgs/chrisburr/teams": 404},
    )
    assert linter._maintainer_exists("chrisburr") is True


def test_maintainer_exists_no_token_missing(monkeypatch, no_gh_token, _no_sleep):
    _patch_head(monkeypatch, {"github.com/nope": 404})
    assert linter._maintainer_exists("nope") is False


def test_maintainer_exists_no_token_renamed_redirect(
    monkeypatch, no_gh_token, _no_sleep
):
    # a renamed account returns a 3xx redirect -> stays flagged as missing
    _patch_head(monkeypatch, {"github.com/renamed": 301})
    assert linter._maintainer_exists("renamed") is False


def test_maintainer_exists_no_token_is_org(monkeypatch, no_gh_token, _no_sleep):
    _patch_head(
        monkeypatch,
        {"github.com/conda-forge": 200, "orgs/conda-forge/teams": 200},
    )
    assert linter._maintainer_exists("conda-forge") is False


def test_maintainer_exists_no_token_rate_limited(monkeypatch, no_gh_token, _no_sleep):
    # a persistent 429 is undetermined -> None, and we retry
    calls = _patch_head(monkeypatch, {"github.com/chrisburr": 429})
    assert linter._maintainer_exists("chrisburr") is None
    assert len(calls) > 1  # retried


def test_maintainer_exists_no_token_network_error(monkeypatch, no_gh_token, _no_sleep):
    _patch_head(
        monkeypatch,
        {"github.com/chrisburr": linter.requests.RequestException("boom")},
    )
    assert linter._maintainer_exists("chrisburr") is None


def test_maintainer_exists_no_token_org_check_rate_limited(
    monkeypatch, no_gh_token, _no_sleep
):
    # user resolves but the org disambiguation is rate limited -> undetermined
    _patch_head(
        monkeypatch,
        {"github.com/chrisburr": 200, "orgs/chrisburr/teams": 503},
    )
    assert linter._maintainer_exists("chrisburr") is None


def test_maintainer_exists_token_rate_limited(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "x")

    class _FakeGH:
        def get_user(self, login):
            raise linter.github.GithubException(403, {"message": "rate limit"}, None)

        def get_organization(self, login):
            raise AssertionError("should not be reached")

    monkeypatch.setattr(linter, "_cached_gh", lambda: _FakeGH())
    assert linter._maintainer_exists("chrisburr") is None


def test_run_conda_forge_specific_routes_unverified_to_lints(monkeypatch):
    # None from the existence check fails the lint (asking for a retry),
    # rather than reporting the maintainer as missing
    monkeypatch.setattr(linter, "_maintainer_exists", lambda m: None)
    monkeypatch.setattr(linter, "load_linter_toml_metadata", lambda: {})
    meta = {"extra": {"recipe-maintainers": ["chrisburr"]}}
    lints = list(linter._run_conda_forge_specific(meta, None))
    assert_no_lint(lints, msg.cf.MaintainerMissing)
    assert_lint(lints, msg.cf.InconclusiveMaintainerCheck, maintainer="chrisburr")


def test_run_conda_forge_specific_routes_missing_to_lints(monkeypatch):
    monkeypatch.setattr(linter, "_maintainer_exists", lambda m: False)
    monkeypatch.setattr(linter, "load_linter_toml_metadata", lambda: {})
    meta = {"extra": {"recipe-maintainers": ["nope"]}}
    lints = list(linter._run_conda_forge_specific(meta, None))
    assert_lint(lints, msg.cf.MaintainerMissing, maintainer="nope")
    assert_no_lint(lints, msg.cf.InconclusiveMaintainerCheck)


def test_run_conda_forge_specific_missing_linter_hints_table(monkeypatch):
    monkeypatch.setattr(linter, "load_linter_toml_metadata", lambda: {})
    meta = {
        "package": {"name": "foo"},
        "requirements": {"run": ["python"]},
    }
    assert list(linter._run_conda_forge_specific(meta, None)) == []


def test_invalid_workflow_settings(tmp_path):
    cfyml = tmp_path / "conda-forge.yml"
    recipe_dir = tmp_path / "recipe"
    recipe_dir.mkdir()
    (recipe_dir / "meta.yaml").write_text(textwrap.dedent("""
        package:
          name: foo
        """))

    cfyml.write_text(textwrap.dedent(r"""
        workflow_settings:
          # bad: a single value
          tools_install_dir: C:\test
          free_disk_space:
            # [0] good: platforms are subset of os
            - os: [linux, osx]
              platform: [linux_64, osx_arm64]
              value: max
            # [1] bad: platforms do not include osx
            - os: [linux, osx]
              platform: [linux_64]
              value: skip
            # [2] bad: platform and os are completely different
            - os: win
              platform: osx_arm64
              value: max
          build_workspace_dir:
            # [0] bad: no 'os' qualifier
            - provider: github_actions
              value: /foo
            # [1] bad: os specifies both linux and win
            - os: [linux, win]
              value: D:\foo
            # [2] good: per os
            - os: linux
              value: /bar
            # [3] good: per os
            - os: win
              value: C:\bar
            # [4] good: platform restricts os
            - platform: [linux_64]
              value: /baz
            # [5] bad: platform covers two systems
            - platform: [osx_arm64, win_64]
              value: C:\foo
          resize_partitions:
            # [0] bad: non-windows
            - provider: github_actions
              value: false
            # [1] bad: non-GHA
            - os: win
              value: false
            # [2] good
            - os: win
              provider: github_actions
              value: true
            # [3] bad: also non-windows
            - os: [win, linux]
              provider: github_actions
              value: true
            # [4] bad: also non-GHA
            - os: win
              provider: [azure, github_actions]
              value: true
            # [5] good: windows via platform
            - platform: win_64
              provider: github_actions
              value: false
            # [6] bad: non-windows via platform
            - platform: [win_64, osx_64]
              provider: github_actions
              value: true
        """))

    lints, hints = linter.main(tmp_path, return_hints=True, conda_forge=True)

    expected = {
        "`workflow_settings.build_workspace_dir has potentially overlapping entries:\n[1]={'value': 'D:\\\\foo', 'os': ['linux', 'win']}\n[2]={'value': '/bar', 'os': ['linux']}.",
        "`workflow_settings.build_workspace_dir has potentially overlapping entries:\n[1]={'value': 'D:\\\\foo', 'os': ['linux', 'win']}\n[3]={'value': 'C:\\\\bar', 'os': ['win']}.",
        "`workflow_settings.free_disk_space has potentially overlapping entries:\n[0]={'value': 'max', 'os': ['linux', 'osx'], 'platform': ['linux_64', 'osx_arm64']}\n[1]={'value': 'skip', 'os': ['linux', 'osx'], 'platform': ['linux_64']}.",
        "`workflow_settings.resize_partitions has potentially overlapping entries:\n[0]={'value': False, 'provider': ['github_actions']}\n[1]={'value': False, 'os': ['win']}\n[2]={'value': True, 'os': ['win'], 'provider': ['github_actions']}\n[3]={'value': True, 'os': ['win', 'linux'], 'provider': ['github_actions']}\n[4]={'value': True, 'os': ['win'], 'provider': ['azure', 'github_actions']}.",
        "`workflow_settings.resize_partitions has potentially overlapping entries:\n[0]={'value': False, 'provider': ['github_actions']}\n[3]={'value': True, 'os': ['win', 'linux'], 'provider': ['github_actions']}.",
        "`workflow_settings.resize_partitions has potentially overlapping entries:\n[0]={'value': False, 'provider': ['github_actions']}\n[5]={'value': False, 'platform': ['win_64'], 'provider': ['github_actions']}\n[6]={'value': True, 'platform': ['win_64', 'osx_64'], 'provider': ['github_actions']}.",
        "`workflow_settings.resize_partitions has potentially overlapping entries:\n[0]={'value': False, 'provider': ['github_actions']}\n[6]={'value': True, 'platform': ['win_64', 'osx_64'], 'provider': ['github_actions']}.",
        "`workflow_settings.resize_partitions has potentially overlapping entries:\n[1]={'value': False, 'os': ['win']}\n[4]={'value': True, 'os': ['win'], 'provider': ['azure', 'github_actions']}.",
        "`workflow_settings.free_disk_space[1]` restricts `os` to ['linux', 'osx'] but `platform` to `['linux_64']`.",
        "`workflow_settings.free_disk_space[2]` restricts `os` to ['win'] but `platform` to `['osx_arm64']`.",
        "`workflow_settings.build_workspace_dir[0]` specifies path `/foo` without restricting it to Unix / Windows via the `os` or `platform` keys (applies to ['linux', 'osx', 'win']).",
        "`workflow_settings.build_workspace_dir[1]` specifies path `D:\\foo` without restricting it to Unix / Windows via the `os` or `platform` keys (applies to ['linux', 'win']).",
        "`workflow_settings.build_workspace_dir[5]` specifies path `C:\\foo` without restricting it to Unix / Windows via the `os` or `platform` keys (applies to ['osx', 'win']).",
        "`workflow_settings.tools_install_dir[0]` specifies path `C:\\test` without restricting it to Unix / Windows via the `os` or `platform` keys (applies to ['linux', 'osx', 'win']).",
        "`workflow_settings.resize_partitions[0]` is not restricted by ['os'] to applicable workflows (expected: {'os': {'win'}, 'provider': {'github_actions'}}).",
        "`workflow_settings.resize_partitions[1]` is not restricted by ['provider'] to applicable workflows (expected: {'os': {'win'}, 'provider': {'github_actions'}}).",
        "`workflow_settings.resize_partitions[3]` is not restricted by ['os'] to applicable workflows (expected: {'os': {'win'}, 'provider': {'github_actions'}}).",
        "`workflow_settings.resize_partitions[4]` is not restricted by ['provider'] to applicable workflows (expected: {'os': {'win'}, 'provider': {'github_actions'}}).",
        "`workflow_settings.resize_partitions[6]` is not restricted by ['os'] to applicable workflows (expected: {'os': {'win'}, 'provider': {'github_actions'}}).",
    }

    assert {x for x in lints if "workflow_settings" in x} == expected


@pytest.mark.parametrize(
    "remotes,feedstock_name,expected",
    [
        # GOOD-ish: no remotes to check against
        ({}, None, None),
        ({}, "bar", None),
        # GOOD: recipe name matches repo name
        ({"origin": "https://github.com/conda-forge/foo-feedstock"}, None, None),
        # GOOD: feedstock-name matches repo name
        ({"origin": "https://github.com/conda-forge/bar-feedstock"}, "bar", None),
        # BAD: no feedstock-name
        ({"origin": "https://github.com/conda-forge/bar-feedstock"}, None, "bar"),
        # BAD: feedstock-name doesn't match the repository
        ({"origin": "https://github.com/conda-forge/bar-feedstock"}, "baz", "bar"),
        # BAD: URL variations
        ({"origin": "https://github.com/conda-forge/bar-feedstock/"}, None, "bar"),
        ({"origin": "https://github.com/conda-forge/bar-feedstock.git"}, None, "bar"),
        ({"origin": "https://github.com/conda-forge/bar-feedstock.git/"}, None, "bar"),
        ({"origin": "git+ssh://git@github.com/conda-forge/bar-feedstock"}, None, "bar"),
        ({"origin": "git@github.com:conda-forge/bar-feedstock"}, None, "bar"),
        # BAD: using "upstream" remote
        ({"upstream": "https://github.com/conda-forge/bar-feedstock"}, None, "bar"),
        # GOOD-ish: unknown remote
        ({"foo": "https://github.com/conda-forge/bar-feedstock"}, None, None),
        # GOOD-ish: remote isn't a conda-forge feedstock URL
        ({"origin": "https://github.com/mgorny/bar-feedstock"}, None, None),
        # GOOD: "upstream" takes precedence over "origin"
        (
            {
                "origin": "https://github.com/conda-forge/bar-feedstock",
                "upstream": "https://github.com/conda-forge/foo-feedstock",
            },
            None,
            None,
        ),
    ],
)
@mock.patch("conda_smithy.linter.lints.get_repo")
def test_lint_feedstock_name(
    repo_mock,
    tmp_path: Path,
    remotes: dict[str, str],
    feedstock_name: str | None,
    expected: str | None,
) -> None:
    recipe = """\
package:
  name: foo
  version: "1.2.3"

build:
  number: 1

test:
  commands:
    - true

about:
  home: https://example.com
  license: GPL-3.0-or-later
  license_file:
    - COPYING
  summary: test

extra:
  recipe-maintainers:
    - mgorny
"""
    if feedstock_name is not None:
        recipe += f"""\
  feedstock-name: {feedstock_name}
"""

    remotes_mock = repo_mock.return_value.remotes
    remotes_mock.names.return_value = list(remotes)
    for remote_name, remote_url in remotes.items():
        remotes_mock[remote_name].url = remote_url

    tmp_path.joinpath("meta.yaml").write_text(recipe)
    lints = linter.main(tmp_path, conda_forge=True)

    assert lints == (
        [
            f"Mismatched feedstock name in the recipe: {feedstock_name or 'foo'}. "
            f"Specify `extra.feedstock_name: {expected}`."
        ]
        if expected is not None
        else []
    )


@pytest.mark.parametrize("has_outputs", [False, True])
@mock.patch("conda_smithy.linter.lints.get_repo")
def test_lint_feedstock_name_v1(
    repo_mock,
    tmp_path: Path,
    has_outputs: bool,
) -> None:
    recipe = f"""\
schema_version: 1

{'recipe' if has_outputs else 'package'}:
  name: foo
  version: "1.2.3"

build:
  number: 1
"""

    if not has_outputs:
        recipe += """
tests:
  - script:
      - true
"""
    else:
        recipe += """
outputs:
  - package:
      name: foo
    tests:
      - script:
          - true
"""

    recipe += """
about:
  homepage: https://example.com
  license: GPL-3.0-or-later
  license_file:
    - COPYING
  summary: test

extra:
  recipe-maintainers:
    - mgorny
"""

    remotes_mock = repo_mock.return_value.remotes
    remotes_mock.names.return_value = ["origin"]
    remotes_mock["origin"].url = "https://github.com/conda-forge/bar-feedstock"

    tmp_path.joinpath("recipe.yaml").write_text(recipe)
    lints = linter.main(tmp_path, conda_forge=True)

    assert lints == (
        [
            "Mismatched feedstock name in the recipe: foo. "
            "Specify `extra.feedstock_name: bar`."
        ]
    )


def test_invalid_type_lint_message():
    section_invalid = msg.r.SectionHasInvalidType(
        name="section-name",
        section_type="wrong.type",
        allowed_types=["dictionary", "str", "list"],
    )
    assert (
        str(section_invalid)
        == 'The "section-name" section was expected to be a dictionary, str or a list, but got a wrong.type.'
    )

def test_filter_lints():
    test_lints = [
        msg.cf.NoCustomGhaWorkflows(),
        msg.r.NoMaintainers(),
        msg.r.RecommendedTests(output="foo"),
        msg.r.RecommendedTests(output="bar"),
    ]
    assert list(filter_lints(iter(test_lints), [])) == test_lints
    assert list(filter_lints(iter(test_lints), ["NoCustomGhaWorkflows"])) == test_lints
    assert list(filter_lints(iter(test_lints), ["RecommendedTests"])) == test_lints[:-2]
    assert (
        list(filter_lints(iter(test_lints), ["NoMaintainers", "RecommendedTests"]))
        == test_lints[:-3]
    )


def test_filter_legacy_lints():
    test_lints = [
        msg.r.CompiledWheelsNotAllowed(
            urls=["https://example.com/foo-1.2.3-cp310-cp310-linux_x86_64.whl"]
        ),
        msg.r.PureWheelsNotAllowedNoarch(
            urls=["https://example.com/foo-1.2.3-py3-none-any.whl"]
        ),
    ]
    assert list(filter_lints(iter(test_lints), [])) == test_lints
    assert (
        list(filter_lints(iter(test_lints), ["CompiledWheelsNotAllowed"]))
        == test_lints[1:]
    )
    assert list(filter_lints(iter(test_lints), ["lint_check_usage_of_whls"])) == []


def test_check_legacy_lints_list():
    all_messages = {msg.__name__: msg for msg in _collect_messages()}
    unknown_messages = []
    unskippable_messages = []

    for lints in LEGACY_LINT_MAPPING.values():
        for lint in lints:
            if lint not in all_messages:
                unknown_messages.append(lint)
            elif not all_messages[lint].skippable:
                unskippable_messages.append(lint)

    assert unknown_messages == []
    assert unskippable_messages == []


def test_hint_legacy_linter_skips(tmp_path):
    cfyml = tmp_path / "conda-forge.yml"
    recipe_dir = tmp_path / "recipe"
    recipe_dir.mkdir()
    (recipe_dir / "meta.yaml").write_text("""
        package:
          name: foo
        """)

    cfyml.write_text(textwrap.dedent(r"""
        linter:
          skip:
            - lint_noarch_selectors
            - hint_pip_no_build_backend
            - RattlerSpdir
        """))

    hints = [
        x
        for x in linter.lint_recipe({}, tmp_path)
        if isinstance(x, msg.fc.LegacyLinterSkip)
    ]
    expected = [
        msg.fc.LegacyLinterSkip(
            legacy_value="lint_noarch_selectors",
            replacement=["NoarchSelectorsV0", "NoarchSelectorsV1"],
        ),
        msg.fc.LegacyLinterSkip(
            legacy_value="hint_pip_no_build_backend",
            replacement=["PythonBuildBackendHost"],
        ),
    ]

    assert hints == expected


@pytest.mark.parametrize(
    "recipe_name,text,expected_hint",
    [
        (
            "meta.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz
                  sha256: deadbeef
                """
            ),
            False,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz
                  sha256: deadbeef
                """
            ),
            True,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://pypi.io/packages/source/e/example/example-1.0.0.tar.gz
                  sha256: deadbeef
                """
            ),
            True,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://pypi.org/packages/source/e/example/example-1.0.0.tar.gz
                  sha256: deadbeef
                """
            ),
            True,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://pypi.io/project/example/
                  sha256: deadbeef
                """
            ),
            False,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://pypi.org/project/example/
                  sha256: deadbeef
                """
            ),
            False,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://github.com/owner/repo/releases/download/v1.0.0/example-1.0.0.tar.gz
                  sha256: deadbeef
                """
            ),
            True,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz
                  sha256: deadbeef
                  attestations:
                    publishers:
                      - github:owner/repo
                """
            ),
            False,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz
                  sha256: deadbeef
                  attestations:
                    - publishers:
                        - github:owner/repo
                """
            ),
            False,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://github.com/owner/repo/archive/refs/tags/v1.0.0.tar.gz
                  sha256: deadbeef
                """
            ),
            False,
        ),
        (
            "meta.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  git_url: https://github.com/owner/repo.git
                  git_rev: v1.0.0
                """
            ),
            False,
        ),
        (
            "recipe.yaml",
            textwrap.dedent(
                """
                package:
                  name: example
                  version: 1.0.0
                source:
                  url: https://example.com/example-1.0.0.tar.gz
                  sha256: deadbeef
                """
            ),
            False,
        ),
    ],
    ids=(f"recipe-{i}" for i in count(1)),
)
def test_hint_source_attestations(recipe_name, text, expected_hint, tmp_path):
    (tmp_path / recipe_name).write_text(text)
    lints, hints = linter.main(tmp_path, return_hints=True, conda_forge=True)
    assert not any("has invalid `source.attestations` metadata" in ln for ln in lints)
    attestation_hints = [
        h for h in hints if "with no `source.attestations.publishers` declared" in h
    ]
    assert bool(attestation_hints) == expected_hint, hints
    if attestation_hints:
        hint = attestation_hints[0]
        if "github.com/owner/repo/releases/download/" in text:
            assert "github:owner/repo" in hint
            assert "generate-recipe pypi" not in hint
        else:
            assert "generate-recipe pypi" in hint


@pytest.mark.parametrize(
    "attestations_yaml,expected_lint,expected_hint,expected_detail",
    [
        ("[]", True, False, "`attestations` is an empty list"),
        (
            "publishers: []",
            True,
            False,
            "`publishers` must be a non-empty list",
        ),
        (
            "publishers: github:owner/repo",
            True,
            False,
            "`publishers` must be a non-empty list",
        ),
        (
            "{}",
            True,
            False,
            "attestation entry must define `bundle_url` and/or `publishers`",
        ),
        (
            '"not-a-mapping"',
            True,
            False,
            "`attestations` must be a mapping or a non-empty list",
        ),
        (
            textwrap.dedent(
                """
                - publishers:
                    - github:owner/repo
                - {}
                """
            ).strip(),
            True,
            False,
            "attestation entry must define `bundle_url` and/or `publishers`",
        ),
        (
            textwrap.dedent(
                """
                bundle_url: https://example.com/example-1.0.0.tar.gz.sigstore.json
                """
            ).strip(),
            False,
            True,
            None,
        ),
        (
            textwrap.dedent(
                """
                - publishers:
                    - github:owner/repo
                - bundle_url: https://example.com/example-1.0.0.tar.gz.sigstore.json
                """
            ).strip(),
            False,
            True,
            None,
        ),
        (
            'bundle_url: ""',
            True,
            False,
            "`bundle_url` must be a non-empty string",
        ),
    ],
)
def test_lint_invalid_source_attestations(
    attestations_yaml, expected_lint, expected_hint, expected_detail, tmp_path
):
    (tmp_path / "recipe.yaml").write_text(
        textwrap.dedent(
            f"""
            package:
              name: example
              version: 1.0.0
            source:
              url: https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz
              sha256: deadbeef
              attestations:
                {textwrap.indent(attestations_yaml, '                ').lstrip()}
            """
        )
    )
    lints, hints = linter.main(tmp_path, return_hints=True, conda_forge=True)
    attestation_lints = [
        ln for ln in lints if "has invalid `source.attestations` metadata" in ln
    ]
    attestation_hints = [
        h for h in hints if "with no `source.attestations.publishers` declared" in h
    ]
    assert bool(attestation_lints) == expected_lint, (lints, hints)
    assert bool(attestation_hints) == expected_hint, hints
    if expected_detail is not None and attestation_lints:
        assert expected_detail in attestation_lints[0]


@pytest.mark.parametrize(
    "source_yaml,expected_lint,expected_hint,expected_lint_url,expected_hint_url",
    [
        (
            textwrap.dedent(
                """
                url: https://example.org/foo-1.0.0.tar.gz
                sha256: deadbeef
                attestations: []
                """
            ).strip(),
            True,
            False,
            "https://example.org/foo-1.0.0.tar.gz",
            None,
        ),
        (
            textwrap.dedent(
                """
                url: https://example.org/foo-1.0.0.tar.gz
                sha256: deadbeef
                attestations:
                  publishers:
                    - github:owner/repo
                """
            ).strip(),
            True,
            False,
            "https://example.org/foo-1.0.0.tar.gz",
            None,
        ),
        (
            textwrap.dedent(
                """
                url: https://github.com/owner/repo/archive/refs/tags/v1.0.0.tar.gz
                sha256: deadbeef
                attestations:
                  publishers:
                    - github:owner/repo
                """
            ).strip(),
            True,
            False,
            "https://github.com/owner/repo/archive/refs/tags/v1.0.0.tar.gz",
            None,
        ),
        (
            textwrap.dedent(
                """
                url: https://example.org/foo-1.0.0.tar.gz
                sha256: deadbeef
                attestations:
                  bundle_url: https://example.org/foo-1.0.0.tar.gz.sigstore.json
                  publishers:
                    - github:owner/repo
                """
            ).strip(),
            False,
            False,
            None,
            None,
        ),
        (
            textwrap.dedent(
                """
                url: https://example.org/foo-1.0.0.tar.gz
                sha256: deadbeef
                attestations:
                  bundle_url: https://example.org/foo-1.0.0.tar.gz.sigstore.json
                """
            ).strip(),
            False,
            False,
            None,
            None,
        ),
        (
            textwrap.dedent(
                """
                url: https://example.org/foo-1.0.0.tar.gz
                sha256: deadbeef
                attestations: {}
                """
            ).strip(),
            True,
            False,
            "https://example.org/foo-1.0.0.tar.gz",
            None,
        ),
        (
            textwrap.dedent(
                """
                url:
                  - https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz
                  - https://mirror.example.org/foo-1.0.0.tar.gz
                sha256: deadbeef
                attestations:
                  publishers:
                    - github:owner/repo
                """
            ).strip(),
            True,
            False,
            "https://mirror.example.org/foo-1.0.0.tar.gz",
            None,
        ),
        (
            textwrap.dedent(
                """
                url:
                  - https://mirror.example.org/foo-1.0.0.tar.gz
                  - https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz
                sha256: deadbeef
                attestations:
                  bundle_url: https://example.org/foo-1.0.0.tar.gz.sigstore.json
                """
            ).strip(),
            False,
            True,
            None,
            "https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz",
        ),
        (
            textwrap.dedent(
                """
                url:
                  - https://mirror.example.org/foo-1.0.0.tar.gz
                  - https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz
                sha256: deadbeef
                """
            ).strip(),
            False,
            True,
            None,
            "https://files.pythonhosted.org/packages/source/e/example/example-1.0.0.tar.gz",
        ),
        (
            textwrap.dedent(
                """
                git_url: https://github.com/owner/repo.git
                git_rev: v1.0.0
                attestations:
                  publishers: []
                """
            ).strip(),
            False,
            False,
            None,
            None,
        ),
    ],
    ids=(f"source-scope-{i}" for i in count(1)),
)
def test_lint_source_attestations_url_scope(
    source_yaml,
    expected_lint,
    expected_hint,
    expected_lint_url,
    expected_hint_url,
    tmp_path,
):
    (tmp_path / "recipe.yaml").write_text(
        textwrap.dedent(
            f"""
            package:
              name: example
              version: 1.0.0
            source:
              {textwrap.indent(source_yaml, '              ').lstrip()}
            """
        )
    )
    lints, hints = linter.main(tmp_path, return_hints=True, conda_forge=True)
    attestation_lints = [
        ln for ln in lints if "has invalid `source.attestations` metadata" in ln
    ]
    attestation_hints = [
        h for h in hints if "with no `source.attestations.publishers` declared" in h
    ]
    assert bool(attestation_lints) == expected_lint, (lints, hints)
    assert bool(attestation_hints) == expected_hint, (lints, hints)
    if expected_lint_url is not None and attestation_lints:
        assert expected_lint_url in attestation_lints[0]
    if expected_hint_url is not None and attestation_hints:
        assert expected_hint_url in attestation_hints[0]


@pytest.mark.parametrize(
    ("skip", "expected_hint", "expected_lint"),
    [
        ([], True, True),
        (["MissingSourceAttestations"], False, True),
        (["InvalidSourceAttestations"], True, False),
        (
            ["MissingSourceAttestations", "InvalidSourceAttestations"],
            False,
            False,
        ),
    ],
)
def test_hint_source_attestations_skip(skip, expected_hint, expected_lint, tmp_path):
    (tmp_path / "recipe.yaml").write_text(
        textwrap.dedent(
            """
            package:
              name: example
              version: 1.0.0
            source:
              - url: https://files.pythonhosted.org/packages/source/a/alpha/alpha-1.0.0.tar.gz
                sha256: deadbeef
              - url: https://files.pythonhosted.org/packages/source/b/beta/beta-1.0.0.tar.gz
                sha256: deadbeef
                attestations: []
            """
        )
    )
    with open(tmp_path / "conda-forge.yml", "w", encoding="utf-8") as fh:
        get_yaml().dump({"linter": {"skip": skip}}, fh)
    lints, hints = linter.main(tmp_path, return_hints=True, conda_forge=True)
    assert (
        any(
            "with no `source.attestations.publishers` declared" in h
            for h in hints
        )
        == expected_hint
    )
    assert (
        any("has invalid `source.attestations` metadata" in ln for ln in lints)
        == expected_lint
    )


if __name__ == "__main__":
    unittest.main()
