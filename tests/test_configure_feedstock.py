import copy
import io
import itertools
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import tomllib
from pathlib import Path

import pygit2
import pytest
import yaml
from conftest import ConfigYAML
from rattler_build_conda_compat.loader import parse_recipe_config_file

import conda_smithy
from conda_smithy import configure_feedstock
from conda_smithy.configure_feedstock import (
    ALL_EXECUTABLE_FILES,
    ALL_SUPPORT_FILES,
    DEFAULT_PROVIDER,
    DEFAULT_PROVIDERS,
    _read_forge_config,
)
from conda_smithy.feedstock_io import get_repo
from conda_smithy.utils import ensure_standard_strings


def test_platforms_populated():
    all_platforms = configure_feedstock.ALL_PLATFORMS
    assert sorted(all_platforms) == sorted(configure_feedstock.FANCY_PLATFORM_NAMES)
    assert sorted(all_platforms) == sorted(configure_feedstock.DEFAULT_PROVIDERS)
    assert set(configure_feedstock.NATIVE_CI_PROVIDER).issubset(all_platforms)
    assert set(configure_feedstock.DEFAULT_PLATFORMS).issubset(all_platforms)


@pytest.mark.parametrize("recipe_dirname", ["recipe", "custom_recipe_dir"])
def test_noarch_runs_on_default(noarch_recipe, jinja_env):
    """By default, noarch runs on the default provider for Linux x64"""
    render_func = getattr(
        configure_feedstock, f"render_{DEFAULT_PROVIDERS['linux_64']}"
    )
    render_func(
        jinja_env=jinja_env,
        forge_config=noarch_recipe.config,
        forge_dir=noarch_recipe.recipe,
    )

    # this configuration should be run
    assert noarch_recipe.config[DEFAULT_PROVIDERS["linux_64"]]["enabled"]
    matrix_dir = os.path.join(noarch_recipe.recipe, ".ci_support")
    assert os.path.isdir(matrix_dir)
    # single matrix entry - readme is generated later in main function
    assert len(os.listdir(matrix_dir)) == 1


def test_r_matrix_default(r_recipe, jinja_env):
    default_providers = sorted({prov for _, prov in DEFAULT_PROVIDERS.items()})
    for provider in default_providers:
        render_func = getattr(configure_feedstock, f"render_{provider}")
        render_func(
            jinja_env=jinja_env,
            forge_config=r_recipe.config,
            forge_dir=r_recipe.recipe,
        )
        # this configuration should be run
        assert r_recipe.config[provider]["enabled"]
    matrix_dir = os.path.join(r_recipe.recipe, ".ci_support")
    assert os.path.isdir(matrix_dir)
    # single matrix entry - readme is generated later in main function
    assert len(os.listdir(matrix_dir)) == 4


def test_py_matrix_on_github(py_recipe, jinja_env):
    py_recipe.config["provider"]["linux"] = "github_actions"

    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=py_recipe.config,
        forge_dir=py_recipe.recipe,
    )
    # this configuration should be run
    assert py_recipe.config["github_actions"]["enabled"]
    matrix_dir = os.path.join(py_recipe.recipe, ".ci_support")
    assert os.path.isdir(matrix_dir)
    # single matrix entry - readme is generated later in main function
    assert len([fn for fn in os.listdir(matrix_dir) if fn.startswith("linux_64_")]) == 2
    assert os.path.exists(
        os.path.join(py_recipe.recipe, ".github", "workflows", "conda-build.yml")
    )


def test_channel_sources_not_used_in_ci_support_filename(
    recipe_migration_with_channel_sources, jinja_env
):
    recipe_migration_with_channel_sources.config["provider"]["linux"] = "github_actions"
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=recipe_migration_with_channel_sources.config,
        forge_dir=recipe_migration_with_channel_sources.recipe,
    )

    matrix_dir = Path(recipe_migration_with_channel_sources.recipe, ".ci_support")
    config_files = sorted(matrix_dir.glob("linux_64_*.yaml"))
    assert config_files
    assert all("channel_sources" not in path.name for path in config_files)
    assert all(
        yaml.safe_load(path.read_text())["channel_sources"]
        == ["conda-forge", "conda-forge/label/python_rc"]
        for path in config_files
    )


def test_py_matrix_on_azure(py_recipe, jinja_env):
    py_recipe.config["provider"]["linux"] = "azure"

    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=py_recipe.config,
        forge_dir=py_recipe.recipe,
    )
    # this configuration should be run
    assert py_recipe.config["azure"]["enabled"]
    matrix_dir = os.path.join(py_recipe.recipe, ".ci_support")
    assert os.path.isdir(matrix_dir)
    # single matrix entry - readme is generated later in main function
    assert len([fn for fn in os.listdir(matrix_dir) if fn.startswith("linux_64_")]) == 2


def test_stdlib_on_default(stdlib_recipe, jinja_env, request):
    conda_build_param = request.node.callspec.params["config_yaml"]
    if conda_build_param == "rattler-build":
        # stdlib is not yet implemented in rattler-build
        # https://github.com/prefix-dev/rattler-build/issues/239
        pytest.skip(
            "skipping test for rattler-build usecase as we currently we don't have stdlib"
        )

    default_providers = sorted({prov for _, prov in DEFAULT_PROVIDERS.items()})
    for provider in default_providers:
        render_func = getattr(configure_feedstock, f"render_{provider}")
        render_func(
            jinja_env=jinja_env,
            forge_config=stdlib_recipe.config,
            forge_dir=stdlib_recipe.recipe,
        )
        # this configuration should be run
        assert stdlib_recipe.config[provider]["enabled"]
    matrix_dir = os.path.join(stdlib_recipe.recipe, ".ci_support")
    assert os.path.isdir(matrix_dir)
    # find stdlib-config in generated yaml files (plus version, on unix)
    with open(os.path.join(matrix_dir, "linux_64_.yaml")) as f:
        linux_lines = f.readlines()
        linux_content = "".join(linux_lines)
    # multiline pattern to ensure we don't match other stuff accidentally
    assert re.match(r"(?s).*c_stdlib:\s*- sysroot", linux_content)
    assert re.match(r"(?s).*c_stdlib_version:\s*- ['\"]?2\.\d+", linux_content)
    with open(os.path.join(matrix_dir, "osx_64_.yaml")) as f:
        osx_lines = f.readlines()
        osx_content = "".join(osx_lines)
    assert re.match(r"(?s).*c_stdlib:\s*- macosx_deployment_target", osx_content)
    assert re.match(r"(?s).*c_stdlib_version:\s*- ['\"]?10\.9", osx_content)
    with open(os.path.join(matrix_dir, "win_64_.yaml")) as f:
        win_lines = f.readlines()
        win_content = "".join(win_lines)
    assert re.match(r"(?s).*c_stdlib:\s*- vs", win_content)
    # no stdlib-version expected on windows


def test_stdlib_deployment_target(
    stdlib_deployment_target_recipe, jinja_env, caplog, request
):
    conda_build_param = request.node.callspec.params["config_yaml"]
    if conda_build_param == "rattler-build":
        # stdlib_deployment_target_recipe fixture doesn't have a recipe.yaml variant
        pytest.skip("skipping test for rattler-build usecase")

    default_providers = sorted({prov for _, prov in DEFAULT_PROVIDERS.items()})
    for provider in default_providers:
        with caplog.at_level(logging.WARNING):
            render_func = getattr(configure_feedstock, f"render_{provider}")
            render_func(
                jinja_env=jinja_env,
                forge_config=stdlib_deployment_target_recipe.config,
                forge_dir=stdlib_deployment_target_recipe.recipe,
            )
        # this configuration should be run
        assert stdlib_deployment_target_recipe.config[provider]["enabled"]
    matrix_dir = os.path.join(stdlib_deployment_target_recipe.recipe, ".ci_support")
    assert os.path.isdir(matrix_dir)
    with open(os.path.join(matrix_dir, "osx_64_.yaml")) as f:
        lines = f.readlines()
        content = "".join(lines)
    # ensure c_stdlib_version matches config from stdlib_deployment_target_recipe fixture
    assert re.match(r"(?s).*c_stdlib_version:\s*- ['\"]?10\.14", content)
    # MACOSX_SDK_VERSION gets updated as well if it's below the other two
    assert re.match(r"(?s).*MACOSX_SDK_VERSION:\s*- ['\"]?10\.14", content)


def test_mixed_python_min(mixed_python_min_recipe, jinja_env, caplog, request):
    conda_build_param = request.node.callspec.params["config_yaml"]
    if conda_build_param == "rattler-build":
        # mixed_python_min_recipe fixture doesn't have a recipe.yaml variant
        pytest.skip("skipping test for rattler-build usecase")
    with caplog.at_level(logging.WARNING):
        render_func = getattr(configure_feedstock, f"render_{DEFAULT_PROVIDER}")
        render_func(
            jinja_env=jinja_env,
            forge_config=mixed_python_min_recipe.config,
            forge_dir=mixed_python_min_recipe.recipe,
        )
    matrix_dir = os.path.join(mixed_python_min_recipe.recipe, ".ci_support")
    assert os.path.isdir(matrix_dir)
    for file in os.listdir(matrix_dir):
        with open(os.path.join(matrix_dir, file)) as f:
            lines = f.readlines()
        # ensure python_min is set for all platforms
        assert any(re.match(r"^python_min:.*", x) for x in lines)


def test_no_python_min_if_not_present(py_recipe, jinja_env, caplog, request):
    with caplog.at_level(logging.WARNING):
        render_func = getattr(configure_feedstock, f"render_{DEFAULT_PROVIDER}")
        render_func(
            jinja_env=jinja_env,
            forge_config=py_recipe.config,
            forge_dir=py_recipe.recipe,
        )
    matrix_dir = os.path.join(py_recipe.recipe, ".ci_support")
    assert os.path.isdir(matrix_dir)
    for file in os.listdir(matrix_dir):
        with open(os.path.join(matrix_dir, file)) as f:
            lines = f.readlines()
        # ensure python_min does NOT appear for all platforms
        assert all(not re.match(r"^python_min:.*", x) for x in lines)


def test_abi3_bools(py_abi3_recipe, jinja_env, caplog, request):
    with caplog.at_level(logging.WARNING):
        render_func = getattr(configure_feedstock, f"render_{DEFAULT_PROVIDER}")
        render_func(
            jinja_env=jinja_env,
            forge_config=py_abi3_recipe.config,
            forge_dir=py_abi3_recipe.recipe,
        )
    matrix_dir = os.path.join(py_abi3_recipe.recipe, ".ci_support")
    assert os.path.isdir(matrix_dir)
    for file in os.listdir(matrix_dir):
        with open(os.path.join(matrix_dir, file)) as f:
            lines = f.read()
            assert "is_abi3:\n- true" in lines
            assert "is_python_min:\n- false" in lines


def test_upload_on_branch_azure(upload_on_branch_recipe, jinja_env):
    upload_on_branch_recipe.config["provider"]["linux"] = "azure"
    upload_on_branch_recipe.config["provider"]["osx"] = "azure"
    upload_on_branch_recipe.config["provider"]["win"] = "azure"

    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=upload_on_branch_recipe.config,
        forge_dir=upload_on_branch_recipe.recipe,
    )
    # Check that the parameter is in the configuration.
    assert "upload_on_branch" in upload_on_branch_recipe.config
    assert upload_on_branch_recipe.config["upload_on_branch"] == "foo-branch"
    # Check that the parameter is in the generated file.
    with open(
        os.path.join(
            upload_on_branch_recipe.recipe,
            ".azure-pipelines",
            "azure-pipelines-osx.yml",
        )
    ) as fp:
        content_osx = yaml.safe_load(fp)
    assert (
        'UPLOAD_ON_BRANCH="foo-branch"' in content_osx["jobs"][0]["steps"][0]["script"]
    )
    assert "BUILD_SOURCEBRANCHNAME" in content_osx["jobs"][0]["steps"][0]["script"]

    with open(
        os.path.join(
            upload_on_branch_recipe.recipe,
            ".azure-pipelines",
            "azure-pipelines-win.yml",
        )
    ) as fp:
        content_win = yaml.safe_load(fp)
    win_build_step = next(
        step
        for step in content_win["jobs"][0]["steps"]
        if step["displayName"] == "Run Windows build"
    )
    assert win_build_step["env"]["UPLOAD_ON_BRANCH"] == "foo-branch"
    with open(
        os.path.join(
            upload_on_branch_recipe.recipe,
            ".scripts",
            "run_win_build.bat",
        )
    ) as fp:
        build_script_win = fp.read()
    assert "BUILD_SOURCEBRANCHNAME" in build_script_win
    assert "echo Running build setup" in build_script_win.splitlines()

    with open(
        os.path.join(
            upload_on_branch_recipe.recipe,
            ".azure-pipelines",
            "azure-pipelines-linux.yml",
        )
    ) as fp:
        content_lin = yaml.safe_load(fp)
    assert (
        'UPLOAD_ON_BRANCH="foo-branch"' in content_lin["jobs"][0]["steps"][1]["script"]
    )
    assert "BUILD_SOURCEBRANCHNAME" in content_lin["jobs"][0]["steps"][1]["script"]


@pytest.mark.parametrize("provider", ["azure", "github_actions"])
def test_windows_build_platform(py_recipe, jinja_env, provider):
    """
    Test to ensure `target_platform` isn't used as a variable in the build scripts.

    Using `target_platform` as a variable can lead to issues, due to the way that
    environment variables on unix are case-sensitive (so $FOO and $foo are different),
    whereas on windows (and through Python's os.environ that's used by conda-build),
    they may coincide. This can lead to spuriously undefined values, see #2679.
    """
    config = py_recipe.config
    config["provider"]["win"] = provider
    config["build_platform"]["win_arm64"] = "win_64"
    root = Path(py_recipe.recipe)
    render = getattr(configure_feedstock, f"render_{provider}")
    render(jinja_env=jinja_env, forge_config=config, forge_dir=py_recipe.recipe)

    if provider == "azure":
        workflow = yaml.safe_load(
            (root / ".azure-pipelines/azure-pipelines-win.yml").read_text()
        )
        job = workflow["jobs"][0]
        rows = job["strategy"]["matrix"].values()
        step = next(s for s in job["steps"] if s["displayName"] == "Run Windows build")
        platform_ref = "$(CF_BUILD_PLATFORM)"
    else:
        workflow = yaml.safe_load(
            (root / ".github/workflows/conda-build.yml").read_text()
        )
        job = workflow["jobs"]["build"]
        rows = job["strategy"]["matrix"]["include"]
        step = next(s for s in job["steps"] if s["name"] == "Build on windows")
        platform_ref = "${{ matrix.CF_BUILD_PLATFORM }}"

    cross_builds = [row for row in rows if row["CONFIG"].startswith("win_arm64")]
    assert {row["CF_BUILD_PLATFORM"] for row in cross_builds} == {"win-64"}
    assert step["env"]["CF_BUILD_PLATFORM"] == platform_ref
    assert "BUILD_PLATFORM" not in {name.upper() for name in step["env"]}
    assert all("build_platform" not in row for row in cross_builds)
    if config["conda_build_tool"] == "rattler-build":
        script = (root / ".scripts/run_win_build.bat").read_text()
        assert "--target-platform %CF_HOST_PLATFORM%" in script


@pytest.mark.parametrize("test_mode", ["native", "native_and_emulated"])
def test_windows_cross_build_platform_check(py_recipe, jinja_env, test_mode):
    py_recipe.config["provider"]["win"] = "azure"
    py_recipe.config["test"] = test_mode
    configure_feedstock.render_azure(
        jinja_env=jinja_env, forge_config=py_recipe.config, forge_dir=py_recipe.recipe
    )
    script = (Path(py_recipe.recipe) / ".scripts" / "run_win_build.bat").read_text()
    assert 'if not "%CF_HOST_PLATFORM%" == "%CF_BUILD_PLATFORM%" (' in script


def test_upload_on_branch_github_actions(upload_on_branch_recipe, jinja_env):
    upload_on_branch_recipe.config["provider"]["linux"] = "github_actions"
    upload_on_branch_recipe.config["provider"]["osx"] = "github_actions"
    upload_on_branch_recipe.config["provider"]["win"] = "github_actions"

    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=upload_on_branch_recipe.config,
        forge_dir=upload_on_branch_recipe.recipe,
    )
    # Check that the parameter is in the configuration.
    assert "upload_on_branch" in upload_on_branch_recipe.config
    assert upload_on_branch_recipe.config["upload_on_branch"] == "foo-branch"
    # Check that the parameter is in the generated file.
    with open(
        os.path.join(
            upload_on_branch_recipe.recipe,
            ".github",
            "workflows",
            "conda-build.yml",
        )
    ) as fp:
        content = yaml.safe_load(fp)

    linux_step = next(
        step
        for step in content["jobs"]["build"]["steps"]
        if step["name"] == "Build on Linux"
    )
    assert linux_step["env"]["UPLOAD_ON_BRANCH"] == "foo-branch"
    assert "${GITHUB_REF_NAME}" in linux_step["run"]

    macos_step = next(
        step
        for step in content["jobs"]["build"]["steps"]
        if step["name"] == "Build on macOS"
    )
    assert macos_step["env"]["UPLOAD_ON_BRANCH"] == "foo-branch"
    assert "${GITHUB_REF_NAME}" in macos_step["run"]

    win_build_step = next(
        step
        for step in content["jobs"]["build"]["steps"]
        if step["name"] == "Build on windows"
    )
    assert win_build_step["env"]["UPLOAD_ON_BRANCH"] == "foo-branch"
    with open(
        os.path.join(
            upload_on_branch_recipe.recipe,
            ".scripts",
            "run_win_build.bat",
        )
    ) as fp:
        build_script_win = fp.read()
    assert r"%GITHUB_REF_NAME%" in build_script_win


def test_azure_with_empty_yum_reqs_raises(py_recipe, jinja_env):
    py_recipe.config["provider"]["linux"] = "azure"
    with open(
        os.path.join(py_recipe.recipe, "recipe", "yum_requirements.txt"), "w"
    ) as f:
        f.write("# effectively empty")
    with pytest.raises(ValueError):
        configure_feedstock.render_azure(
            jinja_env=jinja_env,
            forge_config=py_recipe.config,
            forge_dir=py_recipe.recipe,
        )


def test_github_actions_with_empty_yum_reqs_raises(py_recipe, jinja_env):
    py_recipe.config["provider"]["linux"] = "github_actions"
    with open(
        os.path.join(py_recipe.recipe, "recipe", "yum_requirements.txt"), "w"
    ) as f:
        f.write("# effectively empty")
    with pytest.raises(ValueError):
        configure_feedstock.render_github_actions(
            jinja_env=jinja_env,
            forge_config=py_recipe.config,
            forge_dir=py_recipe.recipe,
        )


def test_render_with_all_skipped_generates_readme(skipped_recipe, jinja_env):
    configure_feedstock.render_readme(
        jinja_env=jinja_env,
        forge_config=skipped_recipe.config,
        forge_dir=skipped_recipe.recipe,
    )
    readme_path = os.path.join(skipped_recipe.recipe, "README.md")
    assert os.path.exists(readme_path)
    with open(readme_path, "rb") as readme_file:
        content = readme_file.read()
    assert b"skip-test-meta" in content


def test_readme_has_terminating_newline(noarch_recipe, jinja_env):
    configure_feedstock.render_readme(
        jinja_env=jinja_env,
        forge_config=noarch_recipe.config,
        forge_dir=noarch_recipe.recipe,
    )
    readme_path = os.path.join(noarch_recipe.recipe, "README.md")
    assert os.path.exists(readme_path)
    with open(readme_path, "rb") as readme_file:
        readme_file.seek(-1, os.SEEK_END)
        assert readme_file.read() == b"\n"


@pytest.mark.parametrize(
    ("variant_targets", "channel"),
    [
        pytest.param(
            [["conda-forge debug"], ["conda-forge main"]],
            "conda-forge",
            id="main-in-later-variant",
        ),
        pytest.param(
            [["conda-forge debug", "conda-forge main"]],
            "conda-forge",
            id="main-in-same-variant",
        ),
        # for non-main channel_targets, the alphabetically first label is used
        pytest.param(
            [["conda-forge debug"], ["conda-forge testing"]],
            "conda-forge/label/debug",
            id="non-main-only",
        ),
    ],
)
def test_readme_channel(
    noarch_recipe, jinja_env, monkeypatch, variant_targets, channel
):
    feedstock = Path(noarch_recipe.recipe)
    ci_support = feedstock / ".ci_support"
    ci_support.mkdir()
    filenames = [f"linux_64_{i}.yaml" for i in range(len(variant_targets))]
    for filename, targets in zip(filenames, variant_targets):
        (ci_support / filename).write_text(
            yaml.safe_dump({"channel_targets": targets}), encoding="utf-8"
        )

    configure_feedstock.render_readme(
        jinja_env=jinja_env,
        forge_config=noarch_recipe.config,
        forge_dir=noarch_recipe.recipe,
    )
    readme = (feedstock / "README.md").read_text(encoding="utf-8")
    assert f"conda config --add channels {channel}\n" in readme
    assert f"conda search python-noarch-test --channel {channel}\n" in readme


def test_secrets(py_recipe, jinja_env):
    py_recipe.config["provider"]["linux"] = "azure"
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=py_recipe.config,
        forge_dir=py_recipe.recipe,
    )

    run_docker_build = os.path.join(py_recipe.recipe, ".scripts", "run_docker_build.sh")
    with open(run_docker_build, "rb") as run_docker_build_file:
        content = run_docker_build_file.read()
    assert b"-e BINSTAR_TOKEN" in content

    for config_yaml in os.listdir(os.path.join(py_recipe.recipe, ".azure-pipelines")):
        if config_yaml.endswith(".yaml"):
            with open(config_yaml) as fo:
                config = yaml.safe_load(fo)
                if "jobs" in config:
                    assert any(
                        any(
                            step.get("env", {}).get("BINSTAR_TOKEN", None)
                            == "$(BINSTAR_TOKEN)"
                            for step in job["steps"]
                        )
                        for job in config["jobs"]
                    )

    py_recipe.config["provider"]["osx"] = "github_actions"
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=py_recipe.config,
        forge_dir=py_recipe.recipe,
    )

    run_docker_build = os.path.join(py_recipe.recipe, ".scripts", "run_docker_build.sh")
    with open(run_docker_build, "rb") as run_docker_build_file:
        content = run_docker_build_file.read()
    assert b"-e BINSTAR_TOKEN" in content

    config_yaml = os.path.join(
        py_recipe.recipe, ".github", "workflows", "conda-build.yml"
    )
    with open(config_yaml) as fo:
        config = yaml.safe_load(fo)
        if "steps" in config:
            any(
                step.get("env", {}).get("BINSTAR_TOKEN", None) == "$(BINSTAR_TOKEN)"
                for step in config["steps"]
            )


@pytest.mark.parametrize(
    "conda_install_tool,download_line",
    [
        (
            "micromamba",
            "curl --fail --retry 5 --retry-delay 5 --retry-all-errors -L -o "
            '"${MICROMAMBA_EXE}" "${MICROMAMBA_URL}"',
        ),
        (
            "pixi",
            "curl --fail --retry 5 --retry-delay 5 --retry-all-errors -L -o "
            '"${PIXI_EXE}" "${PIXI_URL}"',
        ),
        (
            "conda",
            "curl --fail --retry 5 --retry-delay 5 --retry-all-errors -L -O "
            '"${MINIFORGE_URL}/${MINIFORGE_FILE}"',
        ),
    ],
    ids=["micromamba", "pixi", "miniforge"],
)
def test_osx_build_downloads_retry_all_errors(
    py_recipe, jinja_env, conda_install_tool, download_line
):
    py_recipe.config["conda_install_tool"] = conda_install_tool
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=py_recipe.config,
        forge_dir=py_recipe.recipe,
    )

    script = (Path(py_recipe.recipe) / ".scripts" / "run_osx_build.sh").read_text()
    curl_lines = [line for line in script.splitlines() if line.startswith("curl ")]
    assert curl_lines == [download_line]


@pytest.mark.parametrize("store_artifacts", ["false", "true"])
@pytest.mark.parametrize("provider", ["azure", "github_actions"])
def test_exec_bits_and_content(py_recipe, jinja_env, provider, store_artifacts):
    recipe_dir = py_recipe.recipe
    forge_yml = Path(recipe_dir, "conda-forge.yml")
    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent(f"""\
            provider:
              linux_aarch64: {provider}
              osx_64: {provider}
              win_64: {provider}
            workflow_settings:
              store_build_artifacts: {store_artifacts}
        """))

    # initialize a git repo (we want to check exec bits as commited by rerender)
    subprocess.call(
        'git init && git add . && git commit -m "initial commit"',
        cwd=recipe_dir,
        shell=True,
        stdout=sys.stderr,
    )

    configure_feedstock.main(
        forge_file_directory=recipe_dir,
        forge_yml=forge_yml,
        no_check_uptodate=True,
        commit=True,
    )

    # sanity check for pytest failure logs: check content of recipe folder
    show_content = ["dir"] if os.name == "nt" else ["ls", "-lla"]
    subprocess.call(show_content, cwd=recipe_dir, stdout=sys.stderr)
    repo = get_repo(recipe_dir)

    def is_executable(fname):
        if fname not in repo.index:
            # platform-specific files may be missing in render; fall back to canonical info
            return fname in ALL_EXECUTABLE_FILES
        entry = repo.index[fname]
        return entry.mode == pygit2.GIT_FILEMODE_BLOB_EXECUTABLE

    def iter_files(root_dir):
        # traverse through all subfolders, only return actual files, nothing from .git/
        for p in Path(root_dir).rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(root_dir)
            if ".git" in rel.parts:
                continue
            yield rel

    for file in iter_files(recipe_dir):
        fname = str(file).replace("\\", "/")
        # we expect all executable files to have the exec bit,
        # and all non-executable files to not have it
        assert is_executable(fname) == (fname in ALL_EXECUTABLE_FILES)

        # check that we know the provenance of all files that got generated
        allowlist = [
            # variant configs
            ".ci_support/",
            # actual recipe
            "conda-forge.yml",
            "recipe/",
            # test support files (see config_yaml & testing_workdir fixtures)
            "config.yaml",
            "prof/",
        ]
        if any(fname.startswith(x) for x in allowlist):
            continue
        assert fname in ALL_SUPPORT_FILES


def test_migrator_recipe(recipe_migration_cfep9, jinja_env):
    render_func = getattr(configure_feedstock, f"render_{DEFAULT_PROVIDER}")

    render_func(
        jinja_env=jinja_env,
        forge_config=recipe_migration_cfep9.config,
        forge_dir=recipe_migration_cfep9.recipe,
    )

    with open(
        os.path.join(
            recipe_migration_cfep9.recipe,
            ".ci_support",
            "linux_64_python2.7.yaml",
        )
    ) as fo:
        variant = yaml.safe_load(fo)
        assert variant["zlib"] == ["1000"]


def test_migrator_cfp_override(recipe_migration_cfep9, jinja_env):
    render_func = getattr(configure_feedstock, f"render_{DEFAULT_PROVIDER}")

    cfp_file = recipe_migration_cfep9.config["exclusive_config_file"]
    cfp_migration_dir = os.path.join(
        os.path.dirname(cfp_file), "share", "conda-forge", "migrations"
    )
    os.makedirs(cfp_migration_dir, exist_ok=True)

    with open(os.path.join(cfp_migration_dir, "zlib.yaml"), "w") as f:
        f.write(textwrap.dedent("""
                migrator_ts: 1
                zlib:
                   - 1001
                """))
    render_func(
        jinja_env=jinja_env,
        forge_config=recipe_migration_cfep9.config,
        forge_dir=recipe_migration_cfep9.recipe,
    )

    with open(
        os.path.join(
            recipe_migration_cfep9.recipe,
            ".ci_support",
            "linux_64_python2.7.yaml",
        )
    ) as fo:
        variant = yaml.safe_load(fo)
        assert variant["zlib"] == ["1001"]


def test_migrator_delete_old(recipe_migration_cfep9, jinja_env):
    render_func = getattr(configure_feedstock, f"render_{DEFAULT_PROVIDER}")

    cfp_file = recipe_migration_cfep9.config["exclusive_config_file"]
    cfp_migration_dir = os.path.join(
        os.path.dirname(cfp_file), "share", "conda-forge", "migrations"
    )
    assert os.path.exists(
        os.path.join(
            recipe_migration_cfep9.recipe,
            ".ci_support",
            "migrations",
            "zlib.yaml",
        )
    )
    os.makedirs(cfp_migration_dir, exist_ok=True)
    render_func(
        jinja_env=jinja_env,
        forge_config=recipe_migration_cfep9.config,
        forge_dir=recipe_migration_cfep9.recipe,
    )
    assert not os.path.exists(
        os.path.join(
            recipe_migration_cfep9.recipe,
            ".ci_support",
            "migrations",
            "zlib.yaml",
        )
    )


def test_migrator_downgrade_recipe(recipe_migration_cfep9_downgrade, jinja_env):
    """
    Assert that even when we have two migrations targeting the same file the correct one wins.
    """
    render_func = getattr(configure_feedstock, f"render_{DEFAULT_PROVIDER}")
    render_func(
        jinja_env=jinja_env,
        forge_config=recipe_migration_cfep9_downgrade.config,
        forge_dir=recipe_migration_cfep9_downgrade.recipe,
    )
    assert (
        len(
            os.listdir(
                os.path.join(
                    recipe_migration_cfep9_downgrade.recipe,
                    ".ci_support",
                    "migrations",
                )
            )
        )
        == 2
    )

    with open(
        os.path.join(
            recipe_migration_cfep9_downgrade.recipe,
            ".ci_support",
            "linux_64_python2.7.yaml",
        )
    ) as fo:
        variant = yaml.safe_load(fo)
        assert variant["zlib"] == ["1000"]


def test_migrator_compiler_version_recipe(recipe_migration_win_compiled, jinja_env):
    """
    Assert that even when we have two migrations targeting the same file the correct one wins.
    """
    render_func = getattr(configure_feedstock, f"render_{DEFAULT_PROVIDERS['win_64']}")
    render_func(
        jinja_env=jinja_env,
        forge_config=recipe_migration_win_compiled.config,
        forge_dir=recipe_migration_win_compiled.recipe,
    )
    assert (
        len(
            os.listdir(
                os.path.join(
                    recipe_migration_win_compiled.recipe,
                    ".ci_support",
                    "migrations",
                )
            )
        )
        == 1
    )

    rendered_variants = os.listdir(
        os.path.join(recipe_migration_win_compiled.recipe, ".ci_support")
    )

    assert "win_64_c_compilervs2008python2.7.yaml" in rendered_variants
    assert "win_64_c_compilervs2017python3.5.yaml" in rendered_variants


def test_files_skip_render(render_skipped_recipe, jinja_env):
    configure_feedstock.render_readme(
        jinja_env=jinja_env,
        forge_config=render_skipped_recipe.config,
        forge_dir=render_skipped_recipe.recipe,
    )
    configure_feedstock.copy_feedstock_content(
        render_skipped_recipe.config, render_skipped_recipe.recipe
    )
    skipped_files = [
        ".gitignore",
        ".gitattributes",
        "README.md",
        "LICENSE.txt",
    ]
    for f in skipped_files:
        fpath = os.path.join(render_skipped_recipe.recipe, f)
        assert not os.path.exists(fpath)


def test_choco_install_azure(choco_recipe, jinja_env):
    choco_recipe.config["provider"]["win"] = "azure"
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=choco_recipe.config,
        forge_dir=choco_recipe.recipe,
    )
    azure_file = os.path.join(
        os.path.join(choco_recipe.recipe, ".azure-pipelines", "azure-pipelines-win.yml")
    )
    assert os.path.isfile(azure_file)
    with open(azure_file) as f:
        contents = f.read()
    exp = """
    - script: |
        choco install pkg0 -fdv -y --debug
      displayName: "Install Chocolatey Package: pkg0"

    - script: |
        choco install pkg1 --version=X.Y.Z -fdv -y --debug
      displayName: "Install Chocolatey Package: pkg1 --version=X.Y.Z"
""".strip()
    assert exp in contents


def test_choco_install_github_actions(choco_recipe, jinja_env):
    choco_recipe.config["provider"]["win"] = "github_actions"
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=choco_recipe.config,
        forge_dir=choco_recipe.recipe,
    )
    gha_file = os.path.join(
        os.path.join(choco_recipe.recipe, ".github", "workflows", "conda-build.yml")
    )
    assert os.path.isfile(gha_file)
    with open(gha_file) as f:
        contents = f.read()
    exp = """
    - name: "Install Chocolatey Package: pkg0"
      if matrix.os == 'windows'
      run: |
        choco install pkg0 -fdv -y --debug

    - name: "Install Chocolatey Package: pkg1 --version=X.Y.Z"
      if matrix.os == 'windows'
      run: |
        choco install pkg1 --version=X.Y.Z -fdv -y --debug
""".strip()
    assert exp in contents


def test_conda_forge_yaml_empty(config_yaml: ConfigYAML):
    load_forge_config = lambda: configure_feedstock._load_forge_config(  # noqa
        config_yaml.workdir,
        exclusive_config_file=os.path.join(
            config_yaml.workdir, "recipe", "default_config.yaml"
        ),
    )

    assert load_forge_config()["recipe_dir"] == "recipe"

    os.unlink(os.path.join(config_yaml.workdir, "conda-forge.yml"))
    with pytest.raises(RuntimeError):
        load_forge_config()

    with open(os.path.join(config_yaml.workdir, "conda-forge.yml"), "w"):
        pass
    assert load_forge_config()["recipe_dir"] == "recipe"


def test_noarch_platforms_bad_yaml(config_yaml: ConfigYAML, caplog):
    load_forge_config = lambda: configure_feedstock._load_forge_config(  # noqa
        config_yaml.workdir,
        exclusive_config_file=os.path.join(
            config_yaml.workdir, "recipe", "default_config.yaml"
        ),
    )

    with open(os.path.join(config_yaml.workdir, "conda-forge.yml"), "a+") as fp:
        fp.write("noarch_platforms: [eniac, zx80]")

    with caplog.at_level(logging.WARNING):
        load_forge_config()

    assert "eniac" in caplog.text


def test_forge_yml_alt_path(config_yaml: ConfigYAML):
    def load_forge_config(forge_yml):
        return configure_feedstock._load_forge_config(
            config_yaml.workdir,
            exclusive_config_file=os.path.join(
                config_yaml.workdir, "recipe", "default_config.yaml"
            ),
            forge_yml=forge_yml,
        )

    forge_yml = os.path.join(config_yaml.workdir, "conda-forge.yml")
    forge_yml_alt = os.path.join(config_yaml.workdir, ".config", "feedstock-config.yml")

    os.mkdir(os.path.dirname(forge_yml_alt))
    os.rename(forge_yml, forge_yml_alt)

    with pytest.raises(RuntimeError):
        load_forge_config(None)

    assert load_forge_config(forge_yml_alt)["recipe_dir"] == "recipe"


def test_cos7_env_render(py_recipe, jinja_env):
    forge_config = copy.deepcopy(py_recipe.config)
    forge_config["os_version"] = {"linux_64": "cos7"}
    old_val = os.environ.get("DEFAULT_LINUX_VERSION")
    if old_val is not None:
        del os.environ["DEFAULT_LINUX_VERSION"]

    try:
        assert "DEFAULT_LINUX_VERSION" not in os.environ
        default_providers = sorted({prov for _, prov in DEFAULT_PROVIDERS.items()})
        for provider in default_providers:
            render_func = getattr(configure_feedstock, f"render_{provider}")
            render_func(
                jinja_env=jinja_env,
                forge_config=forge_config,
                forge_dir=py_recipe.recipe,
            )
            # this configuration should be run
            assert forge_config[provider]["enabled"]
        assert os.environ["DEFAULT_LINUX_VERSION"] == "cos7"
        matrix_dir = os.path.join(py_recipe.recipe, ".ci_support")
        assert os.path.isdir(matrix_dir)
        # single matrix entry - readme is generated later in main function
        assert len(os.listdir(matrix_dir)) == 6

    finally:
        if old_val is not None:
            os.environ["DEFAULT_LINUX_VERSION"] = old_val
        else:
            if "DEFAULT_LINUX_VERSION" in os.environ:
                del os.environ["DEFAULT_LINUX_VERSION"]


def test_cuda_enabled_render(cuda_enabled_recipe, jinja_env):
    forge_config = copy.deepcopy(cuda_enabled_recipe.config)
    old_val = os.environ.get("CF_CUDA_ENABLED")
    if old_val is not None:
        del os.environ["CF_CUDA_ENABLED"]

    try:
        assert "CF_CUDA_ENABLED" not in os.environ
        default_providers = sorted({prov for _, prov in DEFAULT_PROVIDERS.items()})
        for provider in default_providers:
            render_func = getattr(configure_feedstock, f"render_{provider}")
            render_func(
                jinja_env=jinja_env,
                forge_config=forge_config,
                forge_dir=cuda_enabled_recipe.recipe,
            )
            assert os.environ["CF_CUDA_ENABLED"] == "True"

            # this configuration should be run
            assert forge_config[provider]["enabled"]
        matrix_dir = os.path.join(cuda_enabled_recipe.recipe, ".ci_support")
        assert os.path.isdir(matrix_dir)
        # single matrix entry - readme is generated later in main function
        assert len(os.listdir(matrix_dir)) == 6

    finally:
        if old_val is not None:
            os.environ["CF_CUDA_ENABLED"] = old_val
        else:
            if "CF_CUDA_ENABLED" in os.environ:
                del os.environ["CF_CUDA_ENABLED"]


def test_conda_build_tools(config_yaml: ConfigYAML, caplog):
    load_forge_config = lambda: configure_feedstock._load_forge_config(  # noqa
        config_yaml.workdir,
        exclusive_config_file=os.path.join(
            config_yaml.workdir, "recipe", "default_config.yaml"
        ),
    )

    cfg = load_forge_config()
    assert (
        "build_with_mambabuild" not in cfg
    )  # superseded by conda_build_tool=mambabuild

    assert cfg["conda_build_tool"] == config_yaml.type
    # without a pin, pixi may solve the build environment for an old Python
    # that the newest conda-forge-ci-setup has no build for
    assert "python=3.14" in cfg["conda_build_tool_deps"].split()
    build_tool_deps = configure_feedstock._sanitize_build_tool_deps_as_dict(
        config_yaml.workdir, cfg
    )
    assert build_tool_deps["python"] == "3.14.*"

    # legacy compatibility config
    with open(os.path.join(config_yaml.workdir, "conda-forge.yml")) as fp:
        unmodified = fp.read()
    if config_yaml.type == "conda-build":
        with open(os.path.join(config_yaml.workdir, "conda-forge.yml"), "a+") as fp:
            fp.write("build_with_mambabuild: true")
        with caplog.at_level(logging.WARNING):
            assert load_forge_config()["conda_build_tool"] == "mambabuild"
            assert any(
                "build_with_mambabuild is deprecated" in record.message
                for record in caplog.records
            )

        with open(os.path.join(config_yaml.workdir, "conda-forge.yml"), "w") as fp:
            fp.write(unmodified)
            fp.write("build_with_mambabuild: false")

        caplog.clear()
        with caplog.at_level(logging.WARNING):
            assert load_forge_config()["conda_build_tool"] == "conda-build"
            assert any(
                "build_with_mambabuild is deprecated" in record.message
                for record in caplog.records
            )

    with open(os.path.join(config_yaml.workdir, "conda-forge.yml"), "w") as fp:
        fp.write(unmodified)
        fp.write("conda_build_tool: does-not-exist")

    with caplog.at_level(logging.WARNING):
        assert load_forge_config()
    assert "does-not-exist" in caplog.text


def test_remote_ci_setup(config_yaml: ConfigYAML):
    load_forge_config = lambda: configure_feedstock._load_forge_config(  # noqa
        config_yaml.workdir,
        exclusive_config_file=os.path.join(
            config_yaml.workdir, "recipe", "default_config.yaml"
        ),
    )
    cfg = load_forge_config()
    with open(os.path.join(config_yaml.workdir, "conda-forge.yml")) as fp:
        unmodified = fp.read()

    with open(os.path.join(config_yaml.workdir, "conda-forge.yml"), "a+") as fp:
        fp.write("remote_ci_setup: ['conda-forge-ci-setup=3', 'py-lief<0.12']\n")
        fp.write("conda_install_tool: conda\n")
    cfg = load_forge_config()
    # pylief was quoted due to <
    assert cfg["remote_ci_setup"] == [
        "conda-forge-ci-setup=3",
        '"py-lief<0.12"',
    ]

    assert cfg["remote_ci_setup_update"] == [
        "conda-forge-ci-setup",
        "py-lief",
    ]

    with open(os.path.join(config_yaml.workdir, "conda-forge.yml"), "w") as fp:
        fp.write(unmodified + "\n")
        fp.write("remote_ci_setup: ['conda-forge-ci-setup=3', 'py-lief<0.12']\n")
        fp.write("conda_install_tool: mamba\n")
    cfg = load_forge_config()
    # with conda_install_tool = mamba, we don't strip constraints
    assert (
        cfg["remote_ci_setup"]
        == cfg["remote_ci_setup_update"]
        == [
            "conda-forge-ci-setup=3",
            '"py-lief<0.12"',
        ]
    )


@pytest.mark.parametrize(
    "squished_input_variants,squished_used_variants,all_used_vars,expected_used_key_values",
    [
        (
            dict(
                [
                    (
                        "extend_keys",
                        {
                            "extend_keys",
                            "ignore_build_only_deps",
                            "ignore_version",
                            "pin_run_as_build",
                        },
                    ),
                    ("ignore_build_only_deps", {"python", "numpy"}),
                    (
                        "pin_run_as_build",
                        dict(
                            [
                                (
                                    "python",
                                    {"max_pin": "x.x", "min_pin": "x.x"},
                                ),
                                (
                                    "r-base",
                                    {"max_pin": "x.x", "min_pin": "x.x"},
                                ),
                                ("flann", {"max_pin": "x.x.x"}),
                                ("graphviz", {"max_pin": "x"}),
                                ("libsvm", {"max_pin": "x"}),
                                ("netcdf-cxx4", {"max_pin": "x.x"}),
                                ("occt", {"max_pin": "x.x"}),
                                ("poppler", {"max_pin": "x.x"}),
                                ("vlfeat", {"max_pin": "x.x.x"}),
                            ]
                        ),
                    ),
                    ("glew", ["2.1"]),
                    ("pango", ["1.50"]),
                    ("libgoogle_cloud_compute_devel", ["2.21"]),
                    ("dav1d", ["1.2.1"]),
                    ("lzo", ["2"]),
                    ("pybind11_abi", ["4"]),
                    ("sqlite", ["3"]),
                    ("nlopt", ["2.7"]),
                    ("aws_checksums", ["0.1.18"]),
                    ("aws_c_mqtt", ["0.10.2"]),
                    ("aws_c_s3", ["0.5.1"]),
                    ("libaec", ["1"]),
                    ("pari", ["2.15.* *_pthread"]),
                    ("libgoogle_cloud_devel", ["2.21"]),
                    ("libjpeg_turbo", ["3"]),
                    ("libblitz", ["1.0.2"]),
                    ("ptscotch", ["7.0.4"]),
                    ("openslide", ["4"]),
                    ("libdeflate", ["1.19"]),
                    ("gf2x", ["1.3"]),
                    ("cuda_compiler_version_min", ["11.2"]),
                    ("aws_c_event_stream", ["0.4.2"]),
                    ("arb", ["2.23"]),
                    ("expat", ["2"]),
                    ("bzip2", ["1"]),
                    ("target_goexe", [""]),
                    ("VERBOSE_AT", ["V=1"]),
                    ("cran_mirror", ["https://cran.r-project.org"]),
                    ("aws_c_compression", ["0.2.18"]),
                    ("libsvm", ["332"]),
                    ("uhd", ["4.6.0"]),
                    ("libcrc32c", ["1.1"]),
                    ("libtensorflow_cc", ["2.15"]),
                    ("msgpack_cxx", ["6"]),
                    ("libunwind", ["1.6"]),
                    ("libv8", ["8.9.83"]),
                    ("libpq", ["16"]),
                    ("lmdb", ["0.9.29"]),
                    ("root_base", ["6.28.10", "6.30.2"]),
                    ("geotiff", ["1.7.1"]),
                    ("google_cloud_cpp", ["2.21"]),
                    ("mpfr", ["4"]),
                    ("gmp", ["6"]),
                    ("harfbuzz", ["8"]),
                    ("_libgcc_mutex", ["0.1 conda_forge"]),
                    ("wxwidgets", ["3.2"]),
                    ("svt_av1", ["1.8.0"]),
                    ("libcurl", ["8"]),
                    ("liblapack", ["3.9 *netlib"]),
                    ("libmatio_cpp", ["0.2.3"]),
                    ("libvips", ["8"]),
                    ("aws_sdk_cpp", ["1.11.267"]),
                    ("proj", ["9.3.1"]),
                    ("libgoogle_cloud_all_devel", ["2.21"]),
                    ("libgoogle_cloud_aiplatform_devel", ["2.21"]),
                    ("libpcap", ["1.10"]),
                    ("pulseaudio_client", ["16.1"]),
                    ("ffmpeg", ["6"]),
                    ("graphviz", ["9"]),
                    ("cudnn", ["8"]),
                    ("x264", ["1!164.*"]),
                    ("libcint", ["5.5"]),
                    ("s2n", ["1.4.4"]),
                    ("sdl2_ttf", ["2"]),
                    ("pugixml", ["1.14"]),
                    ("flatbuffers", ["23.5.26"]),
                    ("krb5", ["1.20"]),
                    ("ntl", ["11.4.3"]),
                    ("libev", ["4.33"]),
                    ("aws_c_io", ["0.14.4"]),
                    ("target_gobin", ["${PREFIX}/bin/"]),
                    ("cxx_compiler", ["gxx"]),
                    ("ccr", ["1.3"]),
                    ("postgresql", ["16"]),
                    ("antic", ["0.2"]),
                    ("gst_plugins_base", ["1.22"]),
                    ("rdma_core", ["49"]),
                    ("libssh2", ["1"]),
                    ("libtiff", ["4.6"]),
                    ("kealib", ["1.5"]),
                    ("mpich", ["4"]),
                    ("spdlog", ["1.12"]),
                    ("netcdf_fortran", ["4.6"]),
                    ("elfutils", ["0.190"]),
                    ("gsl", ["2.7"]),
                    ("eclib", ["20231211"]),
                    ("tiledb", ["2.20"]),
                    ("libhugetlbfs", ["2"]),
                    ("nss", ["3"]),
                    ("netcdf_cxx4", ["4.3"]),
                    ("pcl", ["1.13.1"]),
                    ("sox", ["14.4.2"]),
                    ("superlu_dist", ["8"]),
                    ("libgoogle_cloud_dialogflow_es_devel", ["2.21"]),
                    ("attr", ["2.5"]),
                    ("log4cxx", ["1.2.0"]),
                    ("aws_c_sdkutils", ["0.1.15"]),
                    ("libxml2", ["2"]),
                    ("libsentencepiece", ["0.1.99"]),
                    ("tbb_devel", ["2021"]),
                    ("jsoncpp", ["1.9.5"]),
                    ("msgpack_c", ["6"]),
                    ("libzip", ["1"]),
                    ("mkl", ["2023"]),
                    ("giflib", ["5.2"]),
                    ("fortran_compiler", ["gfortran"]),
                    ("libboost_python_devel", ["1.82"]),
                    ("dbus", ["1"]),
                    ("libwebp_base", ["1"]),
                    ("libflint", ["2.9"]),
                    ("libsoup", ["3"]),
                    ("libgoogle_cloud_bigtable_devel", ["2.21"]),
                    ("abseil_cpp", ["20220623.0"]),
                    ("librdkafka", ["2.2"]),
                    ("starlink_ast", ["9.2.7"]),
                    ("lerc", ["4"]),
                    ("davix", ["0.8"]),
                    ("libxsmm", ["1"]),
                    ("poppler", ["23.07"]),
                    ("dcap", ["2.47"]),
                    ("gnuradio_core", ["3.10.9"]),
                    ("gsoap", ["2.8.123"]),
                    ("fmt", ["10"]),
                    ("libopencv", ["4.9.0"]),
                    ("aws_c_http", ["0.8.1"]),
                    ("lua", ["5"]),
                    ("qt", ["5.15"]),
                    ("pcre", ["8"]),
                    ("ldas_tools_framecpp", ["2.9"]),
                    ("ruby", ["2.5", "2.6"]),
                    ("libgoogle_cloud_policytroubleshooter_devel", ["2.21"]),
                    ("libdap4", ["3.20.6"]),
                    ("mimalloc", ["2.1.2"]),
                    ("coin_or_osi", ["0.108"]),
                    ("gdk_pixbuf", ["2"]),
                    ("target_goarch", ["amd64"]),
                    ("assimp", ["5.3.1"]),
                    ("flann", ["1.9.2"]),
                    ("gct", ["6.2.1629922860"]),
                    ("aws_c_auth", ["0.7.16"]),
                    ("pyqtchart", ["5.15"]),
                    ("coin_or_clp", ["1.17"]),
                    ("grpc_cpp", ["1.52"]),
                    ("libgdal", ["3.8"]),
                    ("volk", ["3.1"]),
                    ("curl", ["8"]),
                    ("geos", ["3.12.1"]),
                    ("zstd", ["1.5"]),
                    ("libabseil", ["20240116"]),
                    ("blas_impl", ["openblas", "mkl", "blis"]),
                    ("openblas", ["0.3.*"]),
                    ("zlib_ng", ["2.0"]),
                    ("liblapacke", ["3.9 *netlib"]),
                    ("libframel", ["8.41"]),
                    ("postgresql_plpython", ["16"]),
                    ("libgoogle_cloud", ["2.21"]),
                    ("gstreamer", ["1.22"]),
                    ("lcms", ["2"]),
                    ("libuuid", ["2"]),
                    ("coin_or_cgl", ["0.60"]),
                    ("rust_compiler", ["rust"]),
                    ("bullet_cpp", ["3.25"]),
                    ("fftw", ["3"]),
                    ("tbb", ["2021"]),
                    ("libsecret", ["0.18"]),
                    ("libgoogle_cloud_spanner_devel", ["2.21"]),
                    ("channel_sources", ["conda-forge"]),
                    ("pcre2", ["10.42"]),
                    ("glib", ["2"]),
                    ("google_cloud_cpp_common", ["0.25.0"]),
                    ("openmpi", ["4"]),
                    ("ncurses", ["6"]),
                    ("openh264", ["2.4.1"]),
                    ("wcslib", ["8"]),
                    ("soapysdr", ["0.8"]),
                    ("tinyxml2", ["10"]),
                    ("libavif", ["1.0.1"]),
                    ("cairo", ["1"]),
                    ("icu", ["73"]),
                    ("libsndfile", ["1.2"]),
                    ("aom", ["3.7"]),
                    ("x265", ["3.5"]),
                    ("jasper", ["4"]),
                    ("pyqt", ["5.15"]),
                    ("xrootd", ["5"]),
                    ("gnutls", ["3.7"]),
                    ("rocksdb", ["8.0"]),
                    ("libgit2", ["1.7"]),
                    ("libgoogle_cloud_oauth2_devel", ["2.21"]),
                    ("zfp", ["1.0"]),
                    ("libtorch", ["2.1"]),
                    ("libarchive", ["3.7"]),
                    ("freetype", ["2"]),
                    ("poco", ["1.13.2"]),
                    ("libthrift", ["0.19.0"]),
                    ("qt_main", ["5.15"]),
                    ("libosqp", ["0.6.3"]),
                    ("ucx", ["1.15.0"]),
                    ("libgoogle_cloud_automl_devel", ["2.21"]),
                    ("slepc", ["3.20"]),
                    ("aws_c_cal", ["0.6.10"]),
                    ("p11_kit", ["0.24"]),
                    ("target_platform", ["linux-64"]),
                    ("libblas", ["3.9 *netlib"]),
                    ("libgoogle_cloud_bigquery_devel", ["2.21"]),
                    ("libmicrohttpd", ["1.0"]),
                    ("mpg123", ["1.32"]),
                    ("srm_ifce", ["1.24.6"]),
                    ("petsc", ["3.20"]),
                    ("libiconv", ["1"]),
                    ("aws_crt_cpp", ["0.26.2"]),
                    ("console_bridge", ["1.0"]),
                    ("libgoogle_cloud_storage_devel", ["2.21"]),
                    ("lz4_c", ["1.9.3"]),
                    ("mumps_mpi", ["5.6.2"]),
                    ("coincbc", ["2.10"]),
                    ("orc", ["1.9.2"]),
                    ("libcblas", ["3.9 *netlib"]),
                    ("readline", ["8"]),
                    ("nodejs", ["18", "20"]),
                    ("glpk", ["5.0"]),
                    ("imath", ["3.1.9"]),
                    ("gdal", ["3.8"]),
                    ("nettle", ["3.9"]),
                    ("qtkeychain", ["0.14"]),
                    ("c_ares", ["1"]),
                    ("libduckdb_devel", ["0.9.2"]),
                    ("occt", ["7.7.2"]),
                    ("qt6_main", ["6.6"]),
                    ("perl", ["5.32.1"]),
                    ("libidn2", ["2"]),
                    ("pyqtwebengine", ["5.15"]),
                    ("coin_or_utils", ["2.11"]),
                    ("libopenvino_dev", ["2023.3.0"]),
                    ("googleapis_cpp", ["0.10"]),
                    ("libwebp", ["1"]),
                    ("coin_or_cbc", ["2.10"]),
                    ("channel_targets", ["conda-forge main"]),
                    ("sdl2_image", ["2"]),
                    ("sdl2_mixer", ["2"]),
                    ("vtk", ["9.2.6"]),
                    ("librsvg", ["2"]),
                    ("jpeg", ["9"]),
                    ("hdf4", ["4.2.15"]),
                    ("pytorch", ["2.1"]),
                    ("libintervalxt", ["3"]),
                    ("thrift_cpp", ["0.19.0"]),
                    ("libgoogle_cloud_discoveryengine_devel", ["2.21"]),
                    ("arpack", ["3.8"]),
                    ("libtensorflow", ["2.15"]),
                    ("vlfeat", ["0.9.21"]),
                    ("snappy", ["1"]),
                    ("capnproto", ["0.10.2"]),
                    ("libmatio", ["1.5.26"]),
                    ("c_compiler", ["gcc"]),
                    ("cgo_compiler", ["go-cgo"]),
                    ("ipopt", ["3.14.14"]),
                    ("libiio", ["0"]),
                    ("singular", ["4.3.2.p8"]),
                    ("libhwy", ["1.0"]),
                    ("zeromq", ["4.3.5"]),
                    ("pixman", ["0"]),
                    ("libspatialindex", ["1.9.3"]),
                    ("libffi", ["3.4"]),
                    ("nspr", ["4"]),
                    ("petsc4py", ["3.20"]),
                    ("libsqlite", ["3"]),
                    ("pulseaudio", ["16.1"]),
                    ("libopentelemetry_cpp", ["1.14"]),
                    ("libptscotch", ["7.0.4"]),
                    ("libraw", ["0.21"]),
                    ("libgoogle_cloud_dlp_devel", ["2.21"]),
                    ("libgoogle_cloud_iam_devel", ["2.21"]),
                    ("openjpeg", ["2"]),
                    ("libhwloc", ["2.9.1"]),
                    ("r_base", ["4.2", "4.3"]),
                    ("gfal2", ["2.21"]),
                    ("libexactreal", ["4"]),
                    ("mkl_devel", ["2023"]),
                    ("zlib", ["1.2"]),
                    ("libmed", ["4.1"]),
                    ("fontconfig", ["2"]),
                    ("xz", ["5"]),
                    ("suitesparse", ["5"]),
                    ("libgoogle_cloud_speech_devel", ["2.21"]),
                    ("sdl2_net", ["2"]),
                    ("slepc4py", ["3.20"]),
                    ("tk", ["8.6"]),
                    ("libpng", ["1.6"]),
                    ("libssh", ["0.10"]),
                    ("urdfdom", ["3.1"]),
                    ("metis", ["5.1.0"]),
                    ("libnetcdf", ["4.9.2"]),
                    ("sdl2", ["2"]),
                    ("target_goos", ["linux"]),
                    ("cfitsio", ["4.3.0"]),
                    ("pulseaudio_daemon", ["16.1"]),
                    ("mumps_seq", ["5.6.2"]),
                    ("hdf5", ["1.14.3"]),
                    ("nccl", ["2"]),
                    ("libevent", ["2.1.12"]),
                    ("exiv2", ["0.27"]),
                    ("libeantic", ["2"]),
                    ("alsa_lib", ["1.2.10"]),
                    ("glog", ["0.7"]),
                    ("libscotch", ["7.0.4"]),
                    ("cutensor", ["2"]),
                    ("json_c", ["0.17"]),
                    ("aws_c_common", ["0.9.13"]),
                    ("isl", ["0.26"]),
                    ("openssl", ["3"]),
                    ("xerces_c", ["3.2"]),
                    ("cpu_optimization_target", ["nocona"]),
                    ("libflatsurf", ["3"]),
                    ("libkml", ["1.3"]),
                    ("gflags", ["2.2"]),
                    ("libboost_devel", ["1.82"]),
                    ("libgoogle_cloud_dialogflow_cx_devel", ["2.21"]),
                    ("VERBOSE_CM", ["VERBOSE=1"]),
                    ("openexr", ["3.2"]),
                    ("scotch", ["7.0.4"]),
                    ("libgoogle_cloud_pubsub_devel", ["2.21"]),
                    ("libabseil_static", ["20220623.0"]),
                    ("go_compiler", ["go-nocgo"]),
                    ("re2", ["2023.06.02"]),
                    ("tensorflow", ["2.15"]),
                    ("libarrow_all", ("12", "14", "13", "15")),
                    ("arrow_cpp", ("12", "14", "13", "15")),
                    ("libarrow", ("12", "14", "13", "15")),
                    ("c_compiler_version", ("12", "11", "10", "12")),
                    ("fortran_compiler_version", ("12", "11", "10", "12")),
                    ("cdt_name", ("cos7", "cos7", "cos7", "cos6")),
                    (
                        "docker_image",
                        (
                            "quay.io/condaforge/linux-anvil-cos7-x86_64",
                            "quay.io/condaforge/linux-anvil-cuda:11.8",
                            "quay.io/condaforge/linux-anvil-cuda:11.2",
                            "quay.io/condaforge/linux-anvil-cos7-x86_64",
                        ),
                    ),
                    ("cuda_compiler", ("cuda-nvcc", "nvcc", "nvcc", "None")),
                    ("cxx_compiler_version", ("12", "11", "10", "12")),
                    (
                        "cuda_compiler_version",
                        ("12.0", "11.8", "11.2", "None"),
                    ),
                    ("libgrpc", ("1.61",)),
                    ("libprotobuf", ("4.25.2",)),
                    ("c_stdlib_version", ("2.12",)),
                    ("c_stdlib", ("sysroot",)),
                    (
                        "python",
                        (
                            "3.9.* *_cpython",
                            "3.10.* *_cpython",
                            "3.11.* *_cpython",
                            "3.8.* *_cpython",
                            "3.12.* *_cpython",
                        ),
                    ),
                    ("numpy", ("1.22", "1.22", "1.23", "1.22", "1.26")),
                    (
                        "python_impl",
                        (
                            "cpython",
                            "cpython",
                            "cpython",
                            "cpython",
                            "cpython",
                        ),
                    ),
                    (
                        "zip_keys",
                        [
                            ["python", "numpy", "python_impl"],
                            ["arrow_cpp", "libarrow", "libarrow_all"],
                            ["c_stdlib", "c_stdlib_version"],
                            [
                                "c_compiler_version",
                                "cxx_compiler_version",
                                "fortran_compiler_version",
                                "cuda_compiler",
                                "cuda_compiler_version",
                                "cdt_name",
                                "docker_image",
                            ],
                            ["libgrpc", "libprotobuf"],
                        ],
                    ),
                ]
            ),
            dict(
                [
                    (
                        "extend_keys",
                        {
                            "extend_keys",
                            "ignore_build_only_deps",
                            "ignore_version",
                            "pin_run_as_build",
                        },
                    ),
                    ("ignore_build_only_deps", {"python", "numpy"}),
                    (
                        "pin_run_as_build",
                        dict(
                            [
                                (
                                    "python",
                                    {"max_pin": "x.x", "min_pin": "x.x"},
                                ),
                                (
                                    "r-base",
                                    {"max_pin": "x.x", "min_pin": "x.x"},
                                ),
                                ("flann", {"max_pin": "x.x.x"}),
                                ("graphviz", {"max_pin": "x"}),
                                ("libsvm", {"max_pin": "x"}),
                                ("netcdf-cxx4", {"max_pin": "x.x"}),
                                ("occt", {"max_pin": "x.x"}),
                                ("poppler", {"max_pin": "x.x"}),
                                ("vlfeat", {"max_pin": "x.x.x"}),
                            ]
                        ),
                    ),
                    ("glew", ["2.1"]),
                    ("pango", ["1.50"]),
                    ("libgoogle_cloud_compute_devel", ["2.21"]),
                    ("dav1d", ["1.2.1"]),
                    ("lzo", ["2"]),
                    ("pybind11_abi", ["4"]),
                    ("sqlite", ["3"]),
                    ("nlopt", ["2.7"]),
                    ("aws_checksums", ["0.1.18"]),
                    ("aws_c_mqtt", ["0.10.2"]),
                    ("aws_c_s3", ["0.5.1"]),
                    ("libaec", ["1"]),
                    ("pari", ["2.15.* *_pthread"]),
                    ("libgoogle_cloud_devel", ["2.21"]),
                    ("libjpeg_turbo", ["3"]),
                    ("libblitz", ["1.0.2"]),
                    ("ptscotch", ["7.0.4"]),
                    ("openslide", ["4"]),
                    ("libdeflate", ["1.19"]),
                    ("gf2x", ["1.3"]),
                    ("cuda_compiler_version_min", ["11.2"]),
                    ("aws_c_event_stream", ["0.4.2"]),
                    ("arb", ["2.23"]),
                    ("expat", ["2"]),
                    ("bzip2", ["1"]),
                    ("target_goexe", [""]),
                    ("VERBOSE_AT", ["V=1"]),
                    ("cran_mirror", ["https://cran.r-project.org"]),
                    ("aws_c_compression", ["0.2.18"]),
                    ("libsvm", ["332"]),
                    ("uhd", ["4.6.0"]),
                    ("libcrc32c", ["1.1"]),
                    ("libtensorflow_cc", ["2.15"]),
                    ("msgpack_cxx", ["6"]),
                    ("libunwind", ["1.6"]),
                    ("libv8", ["8.9.83"]),
                    ("libpq", ["16"]),
                    ("lmdb", ["0.9.29"]),
                    ("root_base", ["6.28.10", "6.30.2"]),
                    ("geotiff", ["1.7.1"]),
                    ("google_cloud_cpp", ["2.21"]),
                    ("mpfr", ["4"]),
                    ("gmp", ["6"]),
                    ("harfbuzz", ["8"]),
                    ("_libgcc_mutex", ["0.1 conda_forge"]),
                    ("wxwidgets", ["3.2"]),
                    ("svt_av1", ["1.8.0"]),
                    ("libcurl", ["8"]),
                    ("liblapack", ["3.9 *netlib"]),
                    ("libmatio_cpp", ["0.2.3"]),
                    ("libvips", ["8"]),
                    ("aws_sdk_cpp", ["1.11.267"]),
                    ("proj", ["9.3.1"]),
                    ("libgoogle_cloud_all_devel", ["2.21"]),
                    ("libgoogle_cloud_aiplatform_devel", ["2.21"]),
                    ("libpcap", ["1.10"]),
                    ("pulseaudio_client", ["16.1"]),
                    ("ffmpeg", ["6"]),
                    ("graphviz", ["9"]),
                    ("cudnn", ["8"]),
                    ("x264", ["1!164.*"]),
                    ("libcint", ["5.5"]),
                    ("s2n", ["1.4.4"]),
                    ("sdl2_ttf", ["2"]),
                    ("pugixml", ["1.14"]),
                    ("flatbuffers", ["23.5.26"]),
                    ("krb5", ["1.20"]),
                    ("ntl", ["11.4.3"]),
                    ("libev", ["4.33"]),
                    ("aws_c_io", ["0.14.4"]),
                    ("target_gobin", ["${PREFIX}/bin/"]),
                    ("cxx_compiler", ["gxx"]),
                    ("ccr", ["1.3"]),
                    ("postgresql", ["16"]),
                    ("antic", ["0.2"]),
                    ("gst_plugins_base", ["1.22"]),
                    ("rdma_core", ["49"]),
                    ("libssh2", ["1"]),
                    ("libtiff", ["4.6"]),
                    ("kealib", ["1.5"]),
                    ("mpich", ["4"]),
                    ("spdlog", ["1.12"]),
                    ("netcdf_fortran", ["4.6"]),
                    ("elfutils", ["0.190"]),
                    ("gsl", ["2.7"]),
                    ("eclib", ["20231211"]),
                    ("tiledb", ["2.20"]),
                    ("libhugetlbfs", ["2"]),
                    ("nss", ["3"]),
                    ("netcdf_cxx4", ["4.3"]),
                    ("pcl", ["1.13.1"]),
                    ("sox", ["14.4.2"]),
                    ("superlu_dist", ["8"]),
                    ("libgoogle_cloud_dialogflow_es_devel", ["2.21"]),
                    ("attr", ["2.5"]),
                    ("log4cxx", ["1.2.0"]),
                    ("aws_c_sdkutils", ["0.1.15"]),
                    ("libxml2", ["2"]),
                    ("libsentencepiece", ["0.1.99"]),
                    ("tbb_devel", ["2021"]),
                    ("jsoncpp", ["1.9.5"]),
                    ("msgpack_c", ["6"]),
                    ("libzip", ["1"]),
                    ("mkl", ["2023"]),
                    ("giflib", ["5.2"]),
                    ("fortran_compiler", ["gfortran"]),
                    ("libboost_python_devel", ["1.82"]),
                    ("dbus", ["1"]),
                    ("libwebp_base", ["1"]),
                    ("libflint", ["2.9"]),
                    ("libsoup", ["3"]),
                    ("libgoogle_cloud_bigtable_devel", ["2.21"]),
                    ("abseil_cpp", ["20220623.0"]),
                    ("librdkafka", ["2.2"]),
                    ("starlink_ast", ["9.2.7"]),
                    ("lerc", ["4"]),
                    ("davix", ["0.8"]),
                    ("libxsmm", ["1"]),
                    ("poppler", ["23.07"]),
                    ("dcap", ["2.47"]),
                    ("gnuradio_core", ["3.10.9"]),
                    ("gsoap", ["2.8.123"]),
                    ("fmt", ["10"]),
                    ("libopencv", ["4.9.0"]),
                    ("aws_c_http", ["0.8.1"]),
                    ("lua", ["5"]),
                    ("qt", ["5.15"]),
                    ("pcre", ["8"]),
                    ("ldas_tools_framecpp", ["2.9"]),
                    ("ruby", ["2.6", "2.5"]),
                    ("libgoogle_cloud_policytroubleshooter_devel", ["2.21"]),
                    ("libdap4", ["3.20.6"]),
                    ("mimalloc", ["2.1.2"]),
                    ("coin_or_osi", ["0.108"]),
                    ("gdk_pixbuf", ["2"]),
                    ("target_goarch", ["amd64"]),
                    ("assimp", ["5.3.1"]),
                    ("flann", ["1.9.2"]),
                    ("gct", ["6.2.1629922860"]),
                    ("aws_c_auth", ["0.7.16"]),
                    ("pyqtchart", ["5.15"]),
                    ("coin_or_clp", ["1.17"]),
                    ("grpc_cpp", ["1.52"]),
                    ("libgdal", ["3.8"]),
                    ("volk", ["3.1"]),
                    ("curl", ["8"]),
                    ("geos", ["3.12.1"]),
                    ("zstd", ["1.5"]),
                    ("libabseil", ["20240116"]),
                    ("blas_impl", ["openblas", "mkl", "blis"]),
                    ("openblas", ["0.3.*"]),
                    ("zlib_ng", ["2.0"]),
                    ("liblapacke", ["3.9 *netlib"]),
                    ("libframel", ["8.41"]),
                    ("postgresql_plpython", ["16"]),
                    ("libgoogle_cloud", ["2.21"]),
                    ("gstreamer", ["1.22"]),
                    ("lcms", ["2"]),
                    ("libuuid", ["2"]),
                    ("coin_or_cgl", ["0.60"]),
                    ("rust_compiler", ["rust"]),
                    ("bullet_cpp", ["3.25"]),
                    ("fftw", ["3"]),
                    ("tbb", ["2021"]),
                    ("libsecret", ["0.18"]),
                    ("libgoogle_cloud_spanner_devel", ["2.21"]),
                    ("channel_sources", ["conda-forge"]),
                    ("pcre2", ["10.42"]),
                    ("glib", ["2"]),
                    ("google_cloud_cpp_common", ["0.25.0"]),
                    ("openmpi", ["4"]),
                    ("ncurses", ["6"]),
                    ("openh264", ["2.4.1"]),
                    ("wcslib", ["8"]),
                    ("soapysdr", ["0.8"]),
                    ("tinyxml2", ["10"]),
                    ("libavif", ["1.0.1"]),
                    ("cairo", ["1"]),
                    ("icu", ["73"]),
                    ("libsndfile", ["1.2"]),
                    ("aom", ["3.7"]),
                    ("x265", ["3.5"]),
                    ("jasper", ["4"]),
                    ("pyqt", ["5.15"]),
                    ("xrootd", ["5"]),
                    ("gnutls", ["3.7"]),
                    ("rocksdb", ["8.0"]),
                    ("libgit2", ["1.7"]),
                    ("libgoogle_cloud_oauth2_devel", ["2.21"]),
                    ("zfp", ["1.0"]),
                    ("libtorch", ["2.1"]),
                    ("libarchive", ["3.7"]),
                    ("freetype", ["2"]),
                    ("poco", ["1.13.2"]),
                    ("libthrift", ["0.19.0"]),
                    ("qt_main", ["5.15"]),
                    ("libosqp", ["0.6.3"]),
                    ("ucx", ["1.15.0"]),
                    ("libgoogle_cloud_automl_devel", ["2.21"]),
                    ("slepc", ["3.20"]),
                    ("aws_c_cal", ["0.6.10"]),
                    ("p11_kit", ["0.24"]),
                    ("target_platform", ["linux-64"]),
                    ("libblas", ["3.9 *netlib"]),
                    ("libgoogle_cloud_bigquery_devel", ["2.21"]),
                    ("libmicrohttpd", ["1.0"]),
                    ("mpg123", ["1.32"]),
                    ("srm_ifce", ["1.24.6"]),
                    ("petsc", ["3.20"]),
                    ("libiconv", ["1"]),
                    ("aws_crt_cpp", ["0.26.2"]),
                    ("console_bridge", ["1.0"]),
                    ("libgoogle_cloud_storage_devel", ["2.21"]),
                    ("lz4_c", ["1.9.3"]),
                    ("mumps_mpi", ["5.6.2"]),
                    ("coincbc", ["2.10"]),
                    ("orc", ["1.9.2"]),
                    ("libcblas", ["3.9 *netlib"]),
                    ("readline", ["8"]),
                    ("nodejs", ["18", "20"]),
                    ("glpk", ["5.0"]),
                    ("imath", ["3.1.9"]),
                    ("gdal", ["3.8"]),
                    ("nettle", ["3.9"]),
                    ("qtkeychain", ["0.14"]),
                    ("c_ares", ["1"]),
                    ("libduckdb_devel", ["0.9.2"]),
                    ("occt", ["7.7.2"]),
                    ("qt6_main", ["6.6"]),
                    ("perl", ["5.32.1"]),
                    ("libidn2", ["2"]),
                    ("pyqtwebengine", ["5.15"]),
                    ("coin_or_utils", ["2.11"]),
                    ("libopenvino_dev", ["2023.3.0"]),
                    ("googleapis_cpp", ["0.10"]),
                    ("libwebp", ["1"]),
                    ("coin_or_cbc", ["2.10"]),
                    ("channel_targets", ["conda-forge main"]),
                    ("sdl2_image", ["2"]),
                    ("sdl2_mixer", ["2"]),
                    ("vtk", ["9.2.6"]),
                    ("librsvg", ["2"]),
                    ("jpeg", ["9"]),
                    ("hdf4", ["4.2.15"]),
                    ("pytorch", ["2.1"]),
                    ("libintervalxt", ["3"]),
                    ("thrift_cpp", ["0.19.0"]),
                    ("libgoogle_cloud_discoveryengine_devel", ["2.21"]),
                    ("arpack", ["3.8"]),
                    ("libtensorflow", ["2.15"]),
                    ("vlfeat", ["0.9.21"]),
                    ("snappy", ["1"]),
                    ("capnproto", ["0.10.2"]),
                    ("libmatio", ["1.5.26"]),
                    ("c_compiler", ["gcc"]),
                    ("cgo_compiler", ["go-cgo"]),
                    ("ipopt", ["3.14.14"]),
                    ("libiio", ["0"]),
                    ("singular", ["4.3.2.p8"]),
                    ("libhwy", ["1.0"]),
                    ("zeromq", ["4.3.5"]),
                    ("pixman", ["0"]),
                    ("libspatialindex", ["1.9.3"]),
                    ("libffi", ["3.4"]),
                    ("nspr", ["4"]),
                    ("petsc4py", ["3.20"]),
                    ("libsqlite", ["3"]),
                    ("pulseaudio", ["16.1"]),
                    ("libopentelemetry_cpp", ["1.14"]),
                    ("libptscotch", ["7.0.4"]),
                    ("libraw", ["0.21"]),
                    ("libgoogle_cloud_dlp_devel", ["2.21"]),
                    ("libgoogle_cloud_iam_devel", ["2.21"]),
                    ("openjpeg", ["2"]),
                    ("libhwloc", ["2.9.1"]),
                    ("r_base", ["4.2", "4.3"]),
                    ("gfal2", ["2.21"]),
                    ("libexactreal", ["4"]),
                    ("mkl_devel", ["2023"]),
                    ("zlib", ["1.2"]),
                    ("libmed", ["4.1"]),
                    ("fontconfig", ["2"]),
                    ("xz", ["5"]),
                    ("suitesparse", ["5"]),
                    ("libgoogle_cloud_speech_devel", ["2.21"]),
                    ("sdl2_net", ["2"]),
                    ("slepc4py", ["3.20"]),
                    ("tk", ["8.6"]),
                    ("libpng", ["1.6"]),
                    ("libssh", ["0.10"]),
                    ("urdfdom", ["3.1"]),
                    ("metis", ["5.1.0"]),
                    ("libnetcdf", ["4.9.2"]),
                    ("sdl2", ["2"]),
                    ("target_goos", ["linux"]),
                    ("cfitsio", ["4.3.0"]),
                    ("pulseaudio_daemon", ["16.1"]),
                    ("mumps_seq", ["5.6.2"]),
                    ("hdf5", ["1.14.3"]),
                    ("nccl", ["2"]),
                    ("libevent", ["2.1.12"]),
                    ("exiv2", ["0.27"]),
                    ("libeantic", ["2"]),
                    ("alsa_lib", ["1.2.10"]),
                    ("glog", ["0.7"]),
                    ("libscotch", ["7.0.4"]),
                    ("cutensor", ["2"]),
                    ("json_c", ["0.17"]),
                    ("aws_c_common", ["0.9.13"]),
                    ("isl", ["0.26"]),
                    ("openssl", ["3"]),
                    ("xerces_c", ["3.2"]),
                    ("cpu_optimization_target", ["nocona"]),
                    ("libflatsurf", ["3"]),
                    ("libkml", ["1.3"]),
                    ("gflags", ["2.2"]),
                    ("libboost_devel", ["1.82"]),
                    ("libgoogle_cloud_dialogflow_cx_devel", ["2.21"]),
                    ("VERBOSE_CM", ["VERBOSE=1"]),
                    ("openexr", ["3.2"]),
                    ("scotch", ["7.0.4"]),
                    ("libgoogle_cloud_pubsub_devel", ["2.21"]),
                    ("libabseil_static", ["20220623.0"]),
                    ("go_compiler", ["go-nocgo"]),
                    ("re2", ["2023.06.02"]),
                    ("tensorflow", ["2.15"]),
                    ("libarrow_all", ("12", "14", "13", "15")),
                    ("arrow_cpp", ("12", "14", "13", "15")),
                    ("libarrow", ("12", "14", "13", "15")),
                    ("c_compiler_version", ("10", "12")),
                    ("fortran_compiler_version", ("10", "12")),
                    ("cdt_name", ("cos7", "cos6")),
                    (
                        "docker_image",
                        (
                            "quay.io/condaforge/linux-anvil-cuda:11.2",
                            "quay.io/condaforge/linux-anvil-cos7-x86_64",
                        ),
                    ),
                    ("cuda_compiler", ("nvcc", "None")),
                    ("cxx_compiler_version", ("10", "12")),
                    ("cuda_compiler_version", ("11.2", "None")),
                    ("libgrpc", ("1.61",)),
                    ("libprotobuf", ("4.25.2",)),
                    ("c_stdlib_version", ("2.12",)),
                    ("c_stdlib", ("sysroot",)),
                    (
                        "python",
                        (
                            "3.9.* *_cpython",
                            "3.10.* *_cpython",
                            "3.11.* *_cpython",
                            "3.8.* *_cpython",
                            "3.12.* *_cpython",
                        ),
                    ),
                    ("numpy", ("1.22", "1.22", "1.23", "1.22", "1.26")),
                    (
                        "python_impl",
                        (
                            "cpython",
                            "cpython",
                            "cpython",
                            "cpython",
                            "cpython",
                        ),
                    ),
                    (
                        "zip_keys",
                        [
                            ("arrow_cpp", "libarrow", "libarrow_all"),
                            (
                                "c_compiler_version",
                                "cxx_compiler_version",
                                "fortran_compiler_version",
                                "cuda_compiler",
                                "cuda_compiler_version",
                                "cdt_name",
                                "docker_image",
                            ),
                            ("c_stdlib", "c_stdlib_version"),
                            ("libgrpc", "libprotobuf"),
                            ("python", "numpy", "python_impl"),
                        ],
                    ),
                ]
            ),
            {
                "BUILD",
                "MACOSX_DEPLOYMENT_TARGET",
                "MACOSX_SDK_VERSION",
                "build_number_decrement",
                "c_compiler",
                "c_compiler_version",
                "cdt_arch",
                "cdt_name",
                "channel_sources",
                "channel_targets",
                "cuda_compiler",
                "cuda_compiler_version",
                "docker_image",
                "macos_machine",
                "macos_min_version",
                "pin_run_as_build",
                "target_platform",
                "zip_keys",
            },
            {
                "c_compiler": ["gcc"],
                "c_compiler_version": ["10", "12"],
                "cdt_name": ["cos7", "cos6"],
                "channel_sources": ["conda-forge"],
                "channel_targets": ["conda-forge main"],
                "cuda_compiler": ["nvcc", "None"],
                "cuda_compiler_version": ["11.2", "None"],
                "docker_image": [
                    "quay.io/condaforge/linux-anvil-cuda:11.2",
                    "quay.io/condaforge/linux-anvil-cos7-x86_64",
                ],
                "pin_run_as_build": dict(
                    [
                        ("python", {"max_pin": "x.x", "min_pin": "x.x"}),
                        ("r-base", {"max_pin": "x.x", "min_pin": "x.x"}),
                        ("flann", {"max_pin": "x.x.x"}),
                        ("graphviz", {"max_pin": "x"}),
                        ("libsvm", {"max_pin": "x"}),
                        ("netcdf-cxx4", {"max_pin": "x.x"}),
                        ("occt", {"max_pin": "x.x"}),
                        ("poppler", {"max_pin": "x.x"}),
                        ("vlfeat", {"max_pin": "x.x.x"}),
                    ]
                ),
                "target_platform": ["linux-64"],
                "zip_keys": [
                    ("arrow_cpp", "libarrow", "libarrow_all"),
                    (
                        "c_compiler_version",
                        "cxx_compiler_version",
                        "fortran_compiler_version",
                        "cuda_compiler",
                        "cuda_compiler_version",
                        "cdt_name",
                        "docker_image",
                    ),
                    ("c_stdlib", "c_stdlib_version"),
                    ("libgrpc", "libprotobuf"),
                    ("python", "numpy", "python_impl"),
                ],
            },
        )
    ],
)
def test_get_used_key_values_by_input_order(
    squished_input_variants,
    squished_used_variants,
    all_used_vars,
    expected_used_key_values,
):
    used_key_values, _ = configure_feedstock._get_used_key_values_by_input_order(
        squished_input_variants,
        squished_used_variants,
        all_used_vars,
    )
    assert used_key_values == expected_used_key_values


def test_conda_build_api_render_for_smithy(testing_workdir):
    import conda_build.api

    _thisdir = os.path.abspath(os.path.dirname(__file__))
    recipe = os.path.join(_thisdir, "recipes", "multiple_outputs")
    dest_recipe = os.path.join(testing_workdir, "recipe")
    shutil.copytree(recipe, dest_recipe)
    all_top_level_builds = {
        ("1.5", "9.5"),
        ("1.5", "9.6"),
        ("1.6", "9.5"),
        ("1.6", "9.6"),
    }

    cs_metas = configure_feedstock._conda_build_api_render_for_smithy(
        dest_recipe,
        config=None,
        variants=None,
        permit_unsatisfiable_variants=True,
        finalize=False,
        bypass_env_check=True,
        platform="linux",
        arch="64",
    )
    # we have a build matrix with 4 combinations and we get two outputs
    # plus a top-level build to give us 4 * (2 + 1) = 12 total
    assert len(cs_metas) == 12

    # we check that we get all combinations
    top_level_builds = set()
    for meta, _, _ in cs_metas:
        for variant in meta.config.variants:
            top_level_builds.add(
                (
                    variant.get("libpng"),
                    variant.get("libpq"),
                )
            )
        variant = meta.config.variant
        top_level_builds.add(
            (
                variant.get("libpng"),
                variant.get("libpq"),
            )
        )
    assert len(top_level_builds) == len(all_top_level_builds)
    assert top_level_builds == all_top_level_builds
    cb_metas = conda_build.api.render(
        dest_recipe,
        config=None,
        variants=None,
        permit_unsatisfiable_variants=True,
        finalize=False,
        bypass_env_check=True,
        platform="linux",
        arch="64",
    )
    # conda build will only give us the builds for the unique file names
    # and collapses the top-level build matrix expansion
    # thus we only get 3 outputs
    assert len(cb_metas) == 3

    # we check that we get a subset of all combinations
    top_level_builds = set()
    for meta, _, _ in cb_metas:
        for variant in meta.config.variants:
            top_level_builds.add(
                (
                    variant.get("libpng"),
                    variant.get("libpq"),
                )
            )
        variant = meta.config.variant
        top_level_builds.add(
            (
                variant.get("libpng"),
                variant.get("libpq"),
            )
        )
    assert len(top_level_builds) < len(all_top_level_builds)
    assert top_level_builds.issubset(all_top_level_builds)


def test_github_actions_pins():
    """
    Ensure our Github Actions template respects the latest pins provided by Dependabot.
    Since Dependabot cannot parse the template due to the Jinja expressions, we provide
    a proxy file with the inventory of used actions.

    This test will check that the `uses: owner/repo@version` lines are the same in both files.
    If Dependabot opens a PR against the proxy, just copy the new pins to the template to
    make this pass.
    """
    pkg_root = Path(conda_smithy.__file__).parent
    github_actions_template = pkg_root / "templates" / "github-actions.yml.tmpl"
    dependabot_inventory = (
        Path(__file__).parent
        / ".."
        / ".github"
        / "workflows"
        / "_proxy-file-for-dependabot-tests.yml"
    )

    def get_uses(path):
        content = path.read_text()
        for line in content.splitlines():
            if " uses: " in line:
                yield line.strip().lstrip("-").strip()

    assert sorted(set(get_uses(github_actions_template))) == sorted(
        set(get_uses(dependabot_inventory))
    )


def test_read_forge_config_default_values_aliases():
    with tempfile.TemporaryDirectory() as str_tmpdir:
        tmpdir = Path(str_tmpdir)

        # create empty conda-forge.yml file
        forge_yml_file = tmpdir / "conda-forge.yml"
        forge_yml_file.touch()

        config = _read_forge_config(tmpdir)

        # if this raises KeyError, it means that the default values stored in data/conda-forge.yml do not respect the
        # aliases defined in the schema, which will lead to defaults being parsed incorrectly.
        assert isinstance(config["azure"]["settings_linux"]["timeoutInMinutes"], int)
        assert isinstance(config["azure"]["settings_osx"]["timeoutInMinutes"], int)
        assert isinstance(config["azure"]["settings_win"]["timeoutInMinutes"], int)


@pytest.mark.parametrize("shellcheck", [True, False])
@pytest.mark.parametrize("conda_install_tool", ["pixi", None])
def test_render_pixi(
    stdlib_recipe,
    jinja_env,
    shellcheck,
    conda_install_tool,
    platform_without_shellcheck,
):
    config, recipe = stdlib_recipe.config, Path(stdlib_recipe.recipe)
    config["feedstock_name"] = "a-feedstock-with-pixi"
    pixi_toml = recipe / "pixi.toml"
    pixi_toml.touch()
    config["shellcheck"]["enabled"] = shellcheck
    config["provider"].update(
        {
            platform_without_shellcheck.replace("-", "_"): "default",
            "win": "default",
        }
    )
    if conda_install_tool:
        config["conda_install_tool"] = conda_install_tool

    configure_feedstock.render_pixi(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=recipe,
    )

    if not conda_install_tool:
        assert not pixi_toml.exists(), "pixi.toml should have been deleted"
        return

    pixi_text = pixi_toml.read_text(encoding="utf-8")

    pixi = tomllib.loads(pixi_text)

    if not shellcheck:
        assert (
            "shellcheck" not in pixi_text
        ), "pixi.toml should not mention `shellcheck`"
    else:
        platforms = pixi["workspace"]["platforms"]
        assert (
            platform_without_shellcheck in platforms
        ), f"expected {platform_without_shellcheck} in pixi workspace platforms"
        assert (
            "win-64" in platforms
        ), "expected an aliased platform in pixi workspace platforms"
        cmd = pixi["tasks"]["lint"]["cmd"]
        assert "--with shellcheck" in cmd, "`smithy` commands should have `shellcheck`"


def test_configure_feedstock_rattler_build_conda_compat_round_trip():
    def _dumps(cfg):
        val = io.StringIO()
        yaml.dump(cfg, val, default_flow_style=False)
        return val.getvalue()

    with tempfile.TemporaryDirectory() as tmpdir:
        fname = os.path.join(tmpdir, "variants.yaml")
        with open(fname, "w") as fp:
            fp.write(textwrap.dedent("""
                varkey:
                - "val1"
                - 'val2'
                - val
                """))

        cfg = parse_recipe_config_file(fname, {})
        assert "ruamel.yaml" in _dumps(cfg)

        cfg = ensure_standard_strings(cfg)
        assert "ruamel.yaml" not in _dumps(cfg)


def test_github_actions_populated(linux_skipped_recipe, jinja_env):
    forge_dir = linux_skipped_recipe.recipe
    config = copy.deepcopy(linux_skipped_recipe.config)
    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")

    config["provider"]["linux"] = "azure"
    config["provider"]["osx"] = "azure"
    config["provider"]["win"] = "azure"

    configure_feedstock.copy_feedstock_content(config, forge_dir)
    assert conda_build_yml.is_file()
    assert "name: Disabled build" in conda_build_yml.read_text()

    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    assert conda_build_yml.is_file()
    assert "name: Disabled build" in conda_build_yml.read_text()

    config["provider"]["osx"] = "github_actions"

    configure_feedstock.copy_feedstock_content(config, forge_dir)
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )
    assert conda_build_yml.is_file()
    assert "name: Disabled build" not in conda_build_yml.read_text()
    assert "name: Checkout code" in conda_build_yml.read_text()


@pytest.mark.parametrize(
    "label",
    [None, "default", "hosted", "cirun-linux", "self-hosted@another-linux-runner"],
)
def test_github_actions_labels(py_recipe, jinja_env, label):
    forge_dir = py_recipe.recipe
    config = copy.deepcopy(py_recipe.config)
    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")

    config["provider"]["linux_64"] = "github_actions"
    config["provider"]["osx"] = "azure"
    config["provider"]["win"] = "azure"
    if label:
        with open(config["exclusive_config_file"], "a") as f:
            f.write(f"\ngithub_actions_labels:\n  - {label}  # [linux64]\n")

    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)
    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]

    assert all(entry["os"] == "ubuntu" for entry in matrix)
    if label in (None, "default", "hosted"):
        assert all(
            entry["runs_on"]
            == list(
                configure_feedstock.GITHUB_ACTIONS_RUNS_ON["linux-64"]["hosted_labels"]
            )
            for entry in matrix
        )
    elif label == "cirun-linux":
        # cirun gets expanded with --{ stuff } for debugging purposes
        assert all(entry["runs_on"][0].startswith("cirun-linux--") for entry in matrix)
    elif label == "self-hosted@another-linux-runner":
        # self-hosted@ gets "expanded" with generic self-hosted labels (e.g. Linux, x64)
        assert all(
            sorted(entry["runs_on"])
            == sorted(
                [
                    "another-linux-runner",
                    *configure_feedstock.GITHUB_ACTIONS_RUNS_ON["linux-64"][
                        "self_hosted_labels"
                    ],
                    "self-hosted",
                ]
            )
            for entry in matrix
        )
    else:
        raise AssertionError("Bad label? Check test parameters.")


def test_native_provider_unavailable_raises(py_recipe, monkeypatch):
    forge_dir = py_recipe.recipe
    with open(Path(forge_dir, "conda-forge.yml"), "a") as f:
        f.write("provider:\n  linux_riscv64: native\n")

    # resolves normally while a native provider exists ...
    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    assert config["provider"]["linux_riscv64"] == ["github_actions"]

    # ... and errors out clearly when there is none
    monkeypatch.setitem(configure_feedstock.NATIVE_CI_PROVIDER, "linux_riscv64", None)
    with pytest.raises(RuntimeError, match="No native CI provider"):
        configure_feedstock._load_forge_config(forge_dir, "recipe/default_config.yaml")


@pytest.mark.parametrize("path", ["github_actions", "workflow_settings"])
@pytest.mark.parametrize("value", [False, True])
@pytest.mark.parametrize("add_old", [False, True])
def test_store_build_artifacts_gha(
    py_recipe, jinja_env, caplog, path: str, value: bool, add_old: bool
):
    if add_old and path == "github_actions":
        pytest.skip("not a meaningful combination")
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent(f"""\
            provider:
              linux_64: github_actions
              osx_64: github_actions
              win_64: github_actions
            {path}:
              store_build_artifacts: {value}
        """))
        if add_old:
            f.write(textwrap.dedent(f"""\
                github_actions:
                  store_build_artifacts: {not value}
            """))

    with caplog.at_level(logging.WARNING):
        config = configure_feedstock._load_forge_config(
            forge_dir, "recipe/default_config.yaml"
        )
        if add_old:
            assert any(
                "`github_actions.store_build_artifacts` is ignored" in record.message
                for record in caplog.records
            )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert all(entry["STORE_BUILD_ARTIFACTS"] is value for entry in matrix)
    if value:
        assert all(entry.get("CONFIG_SHORT") for entry in matrix)

    # check that artifacts steps are output / not output
    steps = workflow["jobs"]["build"]["steps"]
    step_names = set(step["name"] for step in steps)
    wf_step_names = {
        "Store conda build environment artifacts",
        "Store conda build artifacts",
        "Prepare conda build artifacts",
        "Determine build outcome",
    }
    if value:
        assert step_names.issuperset(wf_step_names)
    else:
        assert not step_names.intersection(wf_step_names)

    assert (
        Path(forge_dir, ".scripts/create_conda_build_artifacts.bat").exists() is value
    )
    assert Path(forge_dir, ".scripts/create_conda_build_artifacts.sh").exists() is value


@pytest.mark.parametrize("path", ["azure", "workflow_settings"])
@pytest.mark.parametrize("value", [False, True])
@pytest.mark.parametrize("add_old", [False, True])
def test_store_build_artifacts_azure(
    py_recipe, jinja_env, caplog, path: str, value: bool, add_old: bool
):
    if add_old and path == "azure":
        pytest.skip("not a meaningful combination")
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent(f"""\
            provider:
              linux_64: azure
              osx_64: azure
              win_64: azure
            {path}:
              store_build_artifacts: {value}
        """))
        if add_old:
            f.write(textwrap.dedent(f"""\
                azure:
                  store_build_artifacts: {not value}
            """))

    with caplog.at_level(logging.WARNING):
        config = configure_feedstock._load_forge_config(
            forge_dir, "recipe/default_config.yaml"
        )
        if add_old:
            assert any(
                "`azure.store_build_artifacts` is ignored" in record.message
                for record in caplog.records
            )

    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    for os_name in ("linux", "osx", "win"):
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert all(entry["store_build_artifacts"] is value for entry in matrix.values())
        if value:
            assert all(entry.get("CONFIG_SHORT") for entry in matrix.values())

        # check that artifacts steps are output / not output
        steps = workflow["jobs"][0]["steps"]
        step_names = set(step["displayName"] for step in steps)
        wf_step_names = {
            "Store conda build environment artifacts",
            "Store conda build artifacts",
            "Prepare conda build artifacts",
        }
        if value:
            assert step_names.issuperset(wf_step_names)
        else:
            assert not step_names.intersection(wf_step_names)

    assert (
        Path(forge_dir, ".scripts/create_conda_build_artifacts.bat").exists() is value
    )
    assert Path(forge_dir, ".scripts/create_conda_build_artifacts.sh").exists() is value


def test_store_build_artifacts_gha_conditions(py_recipe, jinja_env):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: github_actions
              linux_aarch64: github_actions
              osx_64: github_actions
              osx_arm64: github_actions
              win_64: github_actions
            workflow_settings:
              store_build_artifacts:
                - platform: linux_64
                  value: true
                - os: osx
                  value: true
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert all(
        entry["STORE_BUILD_ARTIFACTS"]
        == entry["CONFIG"].startswith(("linux_64", "osx"))
        for entry in matrix
    )

    # check that artifacts steps are output / not output
    steps = workflow["jobs"]["build"]["steps"]
    step_names = set(step["name"] for step in steps)
    wf_step_names = {
        "Store conda build environment artifacts",
        "Store conda build artifacts",
        "Prepare conda build artifacts",
        "Determine build outcome",
    }
    assert step_names.issuperset(wf_step_names)

    assert not Path(forge_dir, ".scripts/create_conda_build_artifacts.bat").exists()
    assert Path(forge_dir, ".scripts/create_conda_build_artifacts.sh").exists()


def test_store_build_artifacts_azure_conditions(py_recipe, jinja_env):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: azure
              linux_aarch64: azure
              osx_64: azure
              osx_arm64: azure
              win_64: azure
            workflow_settings:
              store_build_artifacts:
                - platform: linux_64
                  value: true
                - os: osx
                  value: true
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    for os_name in ("linux", "osx", "win"):
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert all(
            entry["store_build_artifacts"]
            is (True if entry["CONFIG"].startswith(("linux_64", "osx")) else None)
            for entry in matrix.values()
        )

        # check that artifacts steps are output / not output
        steps = workflow["jobs"][0]["steps"]
        step_names = set(step["displayName"] for step in steps)
        wf_step_names = {
            "Store conda build environment artifacts",
            "Store conda build artifacts",
            "Prepare conda build artifacts",
        }
        if os_name != "win":
            assert step_names.issuperset(wf_step_names)
        else:
            assert not step_names.intersection(wf_step_names)

    assert not Path(forge_dir, ".scripts/create_conda_build_artifacts.bat").exists()
    assert Path(forge_dir, ".scripts/create_conda_build_artifacts.sh").exists()


def test_store_build_artifacts_gha_and_azure_conditions(py_recipe, jinja_env):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: github_actions
              linux_aarch64: azure
              osx_64: azure
              osx_arm64: github_actions
              win_64: azure
            workflow_settings:
              store_build_artifacts:
                - os: osx
                  provider: azure
                  value: true
                - os: linux
                  provider: github_actions
                  value: true
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    # check github_actions workflows
    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert all(
        entry["STORE_BUILD_ARTIFACTS"] == entry["CONFIG"].startswith("linux_64")
        for entry in matrix
    )

    # check that artifacts steps are output / not output
    steps = workflow["jobs"]["build"]["steps"]
    step_names = set(step["name"] for step in steps)
    wf_step_names = {
        "Store conda build environment artifacts",
        "Store conda build artifacts",
        "Prepare conda build artifacts",
        "Determine build outcome",
    }
    assert step_names.issuperset(wf_step_names)

    # check azure workflows
    for os_name in ("linux", "osx", "win"):
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert all(
            entry["store_build_artifacts"]
            is (True if entry["CONFIG"].startswith("osx") else None)
            for entry in matrix.values()
        )

        # check that artifacts steps are output / not output
        steps = workflow["jobs"][0]["steps"]
        step_names = set(step["displayName"] for step in steps)
        wf_step_names = {
            "Store conda build environment artifacts",
            "Store conda build artifacts",
            "Prepare conda build artifacts",
        }
        if os_name == "osx":
            assert step_names.issuperset(wf_step_names)
        else:
            assert not step_names.intersection(wf_step_names)

    assert not Path(forge_dir, ".scripts/create_conda_build_artifacts.bat").exists()
    assert Path(forge_dir, ".scripts/create_conda_build_artifacts.sh").exists()


@pytest.mark.parametrize(
    "win64_label",
    [
        None,
        "default",
        "hosted",
        "blacksmith-8vcpu-windows-2025",
        "windows-2022",
        "windows-2025",
        "windows-2025-vs2026",
        "namespace-profile-16cpu-on-win-64",
    ],
)
@pytest.mark.parametrize("cross", [False, True])
def test_tools_build_paths_gha(py_recipe, jinja_env, win64_label: str, cross: bool):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        if cross:
            f.write(textwrap.dedent("""\
                build_platform:
                  linux_64: win_64
                  osx_arm64: win_arm64
                  win_arm64: osx_arm64
                  win_64: linux_64
            """))
        f.write(textwrap.dedent("""\
            provider:
              linux_64: github_actions
              osx_64: null
              osx_arm64: github_actions
              win_arm64: github_actions
              win_64: github_actions
        """))
    if win64_label:
        win64_builder = "linux64" if cross else "win64"
        with open(py_recipe.config["exclusive_config_file"], "a") as f:
            f.write(
                f"\ngithub_actions_labels:\n  - {win64_label}  # [{win64_builder}]\n"
            )

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    target_built_on_linux_64 = "win_64" if cross else "linux_64"
    target_built_on_osx_arm64 = "win_arm64" if cross else "osx_arm64"
    target_built_on_win_64 = "linux_64" if cross else "win_64"
    target_built_on_win_arm64 = "osx_arm64" if cross else "win_arm64"

    expected = {
        target_built_on_linux_64: ("~/miniforge3", "build_artifacts"),
        target_built_on_osx_arm64: ("~/miniforge3", "~/miniforge3/conda-bld"),
        target_built_on_win_arm64: (r"D:\Miniforge", r"D:\\bld\\"),
        target_built_on_win_64: (
            (r"C:\Miniforge", r"C:\\bld\\")
            if (win64_label or "").startswith("blacksmith")
            else (r"D:\Miniforge", r"D:\\bld\\")
        ),
    }

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert {
        "_".join(entry["CONFIG"].split("_")[:2]): (
            entry["tools_install_dir"],
            entry["build_workspace_dir"],
        )
        for entry in matrix
    } == expected


@pytest.mark.parametrize("cross", [False, True])
def test_tools_build_paths_azure(py_recipe, jinja_env, cross: bool):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        if cross:
            f.write(textwrap.dedent("""\
                build_platform:
                  linux_64: win_64
                  osx_arm64: win_arm64
                  win_arm64: osx_arm64
                  win_64: linux_64
            """))
        f.write(textwrap.dedent("""\
            provider:
              linux_64: azure
              osx_64: null
              osx_arm64: azure
              win_arm64: azure
              win_64: azure
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    target_built_on_linux_64 = "win_64" if cross else "linux_64"
    target_built_on_osx_arm64 = "win_arm64" if cross else "osx_arm64"
    target_built_on_win_64 = "linux_64" if cross else "win_64"
    target_built_on_win_arm64 = "osx_arm64" if cross else "win_arm64"

    expected = {
        "linux": {
            target_built_on_linux_64: ("~/miniforge3", "build_artifacts"),
        },
        "osx": {
            target_built_on_osx_arm64: ("~/miniforge3", "~/miniforge3/conda-bld"),
        },
        "win": {
            target_built_on_win_64: (r"D:\Miniforge", r"D:\\bld\\"),
            target_built_on_win_arm64: (r"C:\Miniforge", r"C:\\bld\\"),
        },
    }

    for os_name, expected_values in expected.items():
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert {
            "_".join(entry["CONFIG"].split("_", 2)[:2]): (
                entry["tools_install_dir"],
                entry["build_workspace_dir"],
            )
            for entry in matrix.values()
        } == expected_values


def test_tools_build_paths_azure_old_vars(py_recipe, jinja_env):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            azure:
              settings_win:
                variables:
                  MINIFORGE_HOME: C:\\foo
                  CONDA_BLD_PATH: D:\\foo
            provider:
              win_arm64: azure
              win_64: azure
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    expected = {
        "win": {
            "win_64": (r"C:\foo", r"D:\foo"),
            "win_arm64": (r"C:\foo", r"D:\foo"),
        },
    }

    for os_name, expected_values in expected.items():
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert {
            "_".join(entry["CONFIG"].split("_", 2)[:2]): (
                entry["tools_install_dir"],
                entry["build_workspace_dir"],
            )
            for entry in matrix.values()
        } == expected_values

        assert not any(
            "MINIFORGE_HOME" == vd["name"]
            for vd in workflow["jobs"][0]["variables"]
            if "name" in vd
        )
        assert not any(
            "CONDA_BLD_PATH" == vd["name"]
            for vd in workflow["jobs"][0]["variables"]
            if "name" in vd
        )


def test_tools_build_paths_azure_old_and_new_vars(py_recipe, jinja_env, caplog):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            azure:
              settings_win:
                variables:
                  MINIFORGE_HOME: C:\\foo
                  CONDA_BLD_PATH: D:\\foo
            provider:
              win_arm64: azure
              win_64: azure
            workflow_settings:
              tools_install_dir:
                - os: win
                  value: C:\\bar
              build_workspace_dir:
                - os: win
                  value: D:\\bar
        """))

    with caplog.at_level(logging.WARNING):
        config = configure_feedstock._load_forge_config(
            forge_dir, "recipe/default_config.yaml"
        )
        configure_feedstock.render_azure(
            jinja_env=jinja_env,
            forge_config=config,
            forge_dir=forge_dir,
        )

        assert any(
            "`azure.settings_win.variables.MINIFORGE_HOME`" in record.message
            for record in caplog.records
        )
        assert any(
            "`azure.settings_win.variables.CONDA_BLD_PATH`" in record.message
            for record in caplog.records
        )

    expected = {
        "win": {
            "win_64": (r"C:\bar", r"D:\bar"),
            "win_arm64": (r"C:\bar", r"D:\bar"),
        },
    }

    for os_name, expected_values in expected.items():
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert {
            "_".join(entry["CONFIG"].split("_", 2)[:2]): (
                entry["tools_install_dir"],
                entry["build_workspace_dir"],
            )
            for entry in matrix.values()
        } == expected_values

        assert not any(
            "MINIFORGE_HOME" == vd["name"]
            for vd in workflow["jobs"][0]["variables"]
            if "name" in vd
        )
        assert not any(
            "CONDA_BLD_PATH" == vd["name"]
            for vd in workflow["jobs"][0]["variables"]
            if "name" in vd
        )


def test_tools_build_paths_gha_override_tools_dir(py_recipe, jinja_env):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: github_actions
              osx_64: github_actions
              win_arm64: github_actions
              win_64: github_actions
            workflow_settings:
              tools_install_dir:
                - os: [linux, osx]
                  value: ~/foo
                - os: [win]
                  value: C:\\foo
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    expected = {
        "macos-15-intel": ("~/foo", "~/foo/conda-bld"),
        "ubuntu-latest": ("~/foo", "build_artifacts"),
        "windows-11-arm": (r"C:\foo", r"C:\\bld\\"),
        "windows-2022": (r"C:\foo", r"C:\\bld\\"),
    }

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert {
        " ".join(entry["runs_on"]): (
            entry["tools_install_dir"],
            entry["build_workspace_dir"],
        )
        for entry in matrix
    } == expected


def test_tools_build_paths_gha_override_both(py_recipe, jinja_env):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: github_actions
              osx_64: github_actions
              win_arm64: github_actions
              win_64: github_actions
            workflow_settings:
              tools_install_dir:
                - os: [linux, osx]
                  value: ~/foo
                - os: [win]
                  value: C:\\foo
              build_workspace_dir:
                - os: [linux, osx]
                  value: ~/bar
                - os: [win]
                  value: D:\\bar
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    expected = {
        "macos-15-intel": ("~/foo", "~/bar"),
        "ubuntu-latest": ("~/foo", "~/bar"),
        "windows-11-arm": (r"C:\foo", r"D:\bar"),
        "windows-2022": (r"C:\foo", r"D:\bar"),
    }

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert {
        " ".join(entry["runs_on"]): (
            entry["tools_install_dir"],
            entry["build_workspace_dir"],
        )
        for entry in matrix
    } == expected


@pytest.mark.parametrize("gpu", (False, True))
@pytest.mark.parametrize("run_args", (None, "--cap-add SYS_ADMIN"))
def test_docker_run_args_gha(py_recipe, jinja_env, gpu: bool, run_args: str | None):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: github_actions
              osx_64: github_actions
              win_64: github_actions
        """))
        if run_args is not None:
            f.write(textwrap.dedent(f"""\
                docker:
                  run_args: {run_args}
            """))
    if gpu:
        with open(py_recipe.config["exclusive_config_file"], "a") as f:
            f.write("\ngithub_actions_labels:\n  - gpu\n")

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert {entry["os"]: entry["docker_run_args"] for entry in matrix} == {
        "macos": None,
        "windows": None,
        "ubuntu": (
            f"{run_args} --gpus all"
            if run_args and gpu
            else "--gpus all" if gpu else run_args
        ),
    }


@pytest.mark.parametrize("old", (False, True))
@pytest.mark.parametrize("new", (False, True))
def test_docker_run_args_azure(
    py_recipe,
    jinja_env,
    caplog,
    old: bool,
    new: bool,
):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: azure
              osx_64: azure
              win_64: azure
        """))
        if old:
            f.write(textwrap.dedent(f"""\
                azure:
                  settings_linux:
                    variables:
                      CONDA_FORGE_DOCKER_RUN_ARGS: {'--ignored' if new else '--cap-add SYS_ADMIN'}
            """))
        if new:
            f.write(textwrap.dedent("""\
                docker:
                  run_args: --cap-add SYS_ADMIN
            """))

    with caplog.at_level(logging.WARNING):
        config = configure_feedstock._load_forge_config(
            forge_dir, "recipe/default_config.yaml"
        )
        if old and new:
            assert any(
                "`azure.settings_linux.variables.CONDA_FORGE_DOCKER_RUN_ARGS` is ignored"
                in record.message
                for record in caplog.records
            )

    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    for os_name in ("linux", "osx", "win"):
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert {entry.get("docker_run_args") for entry in matrix.values()} == {
            None if os_name != "linux" else "--cap-add SYS_ADMIN" if old or new else ""
        }


@pytest.mark.parametrize("path", ["skip", "azure", "workflow_settings", "both"])
@pytest.mark.parametrize("value", [0, 16])
def test_pagefile_size_azure(py_recipe, jinja_env, caplog, path: str, value: int):
    if path == "skip" and value != 0:
        pytest.skip("meaningless combination")
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: azure
              osx_64: azure
              win_64: azure
        """))
        if path in ("azure", "both"):
            f.write(textwrap.dedent(f"""\
                azure:
                  settings_linux:
                    swapfile_size: {value}GiB
                  settings_win:
                    variables:
                      SET_PAGEFILE: {'True' if value else ''}
            """))
        if path in ("workflow_settings", "both"):
            f.write(textwrap.dedent(f"""\
                workflow_settings:
                  pagefile_size: {value}
            """))

    with caplog.at_level(logging.WARNING):
        config = configure_feedstock._load_forge_config(
            forge_dir, "recipe/default_config.yaml"
        )
        if path == "both":
            assert any(
                "`azure.settings_linux.swapfile_size` is ignored" in record.message
                for record in caplog.records
            )
            assert any(
                "`azure.settings_win.variables.SET_PAGEFILE` is ignored"
                in record.message
                for record in caplog.records
            )

    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    expected = value != 0
    for os_name in ("linux", "win"):
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert all(entry["pagefile_size"] == value for entry in matrix.values())

        # check that artifacts steps are output / not output
        steps = workflow["jobs"][0]["steps"]
        step_names = set(step["displayName"] for step in steps)
        assert ("Create page file" in step_names) is expected

    assert Path(forge_dir, ".scripts/create_pagefile.bat").exists() is expected
    assert Path(forge_dir, ".scripts/SetPageFileSize.ps1").exists() is expected
    assert Path(forge_dir, ".scripts/create_pagefile.sh").exists() is expected


@pytest.mark.parametrize("value", [None, 0, 16])
def test_pagefile_size_gha(py_recipe, jinja_env, caplog, value: int | None):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: github_actions
              osx_64: github_actions
              win_64: github_actions
        """))
        if value is not None:
            f.write(textwrap.dedent(f"""\
                workflow_settings:
                  pagefile_size: {value}
            """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert all(entry["pagefile_size"] == (value or 0) for entry in matrix)

    # check that artifacts steps are output / not output
    expected = (value or 0) != 0
    assert Path(forge_dir, ".scripts/create_pagefile.bat").exists() is expected
    assert Path(forge_dir, ".scripts/SetPageFileSize.ps1").exists() is expected
    assert Path(forge_dir, ".scripts/create_pagefile.sh").exists() is expected


@pytest.mark.parametrize(
    "value,expected",
    [
        (False, "skip"),
        (True, "quick"),
        ([], "skip"),
        (["apt", "cache"], "quick"),
        (["apt", "cache", "docker"], "max"),
    ],
)
def test_free_disk_space_gha_old(
    py_recipe, jinja_env, caplog, value: bool | list[str], expected: str
):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent(f"""\
            provider:
              linux_64: github_actions
              osx_64: github_actions
              win_64: github_actions
            github_actions:
              free_disk_space: {value}
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert {entry["free_disk_space"] for entry in matrix} == {expected}

    # check that artifacts steps are output / not output
    steps = workflow["jobs"]["build"]["steps"]
    step_names = set(step["name"] for step in steps)
    assert ("Manage disk space" in step_names) == (expected != "skip")

    assert Path(forge_dir, ".scripts/free_disk_space.sh").exists() == (
        expected != "skip"
    )


@pytest.mark.parametrize("value", ["skip", "quick", "max"])
@pytest.mark.parametrize("add_old", [False, True])
def test_free_disk_space_gha(py_recipe, jinja_env, caplog, value: bool, add_old: bool):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent(f"""\
            provider:
              linux_64: github_actions
              osx_64: github_actions
              win_64: github_actions
            workflow_settings:
              free_disk_space: {value}
        """))
        if add_old:
            f.write(textwrap.dedent(f"""\
                github_actions:
                  free_disk_space: {value == "skip"}
            """))

    with caplog.at_level(logging.WARNING):
        config = configure_feedstock._load_forge_config(
            forge_dir, "recipe/default_config.yaml"
        )
        if add_old:
            assert any(
                "`github_actions.free_disk_space` is ignored" in record.message
                for record in caplog.records
            )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert {entry["free_disk_space"] for entry in matrix} == {value}

    # check that artifacts steps are output / not output
    steps = workflow["jobs"]["build"]["steps"]
    step_names = set(step["name"] for step in steps)
    assert ("Manage disk space" in step_names) == (value != "skip")

    assert Path(forge_dir, ".scripts/free_disk_space.sh").exists() == (value != "skip")


@pytest.mark.parametrize(
    "value,expected",
    [
        (False, "skip"),
        (True, "quick"),
        ([], "skip"),
        (["apt", "cache"], "quick"),
        (["apt", "cache", "docker"], "max"),
    ],
)
def test_free_disk_space_azure_old(
    py_recipe, jinja_env, caplog, value: bool | list[str], expected: str
):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent(f"""\
            provider:
              linux_64: azure
              osx_64: azure
              win_64: azure
            azure:
              free_disk_space: {value}
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )

    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    for os_name in ("linux", "osx", "win"):
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert {entry["free_disk_space"] for entry in matrix.values()} == {expected}

        # check that artifacts steps are output / not output
        steps = workflow["jobs"][0]["steps"]
        step_names = set(step["displayName"] for step in steps)
        assert ("Manage disk space" in step_names) == (expected != "skip")

    assert Path(forge_dir, ".scripts/free_disk_space.sh").exists() == (
        expected != "skip"
    )


@pytest.mark.parametrize("value", ["skip", "quick", "max"])
@pytest.mark.parametrize("add_old", [False, True])
def test_free_disk_space_azure(py_recipe, jinja_env, caplog, value: str, add_old: bool):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent(f"""\
            provider:
              linux_64: azure
              osx_64: azure
              win_64: azure
            workflow_settings:
              free_disk_space: {value}
        """))
        if add_old:
            f.write(textwrap.dedent(f"""\
                azure:
                  free_disk_space: {value == "skip"}
            """))

    with caplog.at_level(logging.WARNING):
        config = configure_feedstock._load_forge_config(
            forge_dir, "recipe/default_config.yaml"
        )
        if add_old:
            assert any(
                "`azure.free_disk_space` is ignored" in record.message
                for record in caplog.records
            )

    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    for os_name in ("linux", "osx", "win"):
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        assert {entry["free_disk_space"] for entry in matrix.values()} == {value}

        # check that artifacts steps are output / not output
        steps = workflow["jobs"][0]["steps"]
        step_names = set(step["displayName"] for step in steps)
        assert ("Manage disk space" in step_names) == (value != "skip")

    assert Path(forge_dir, ".scripts/free_disk_space.sh").exists() == (value != "skip")


def test_namespace_pagefile_label(py_recipe, jinja_env):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")
    config_yml = Path(forge_dir, "recipe/default_config.yaml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: github_actions
            workflow_settings:
              pagefile_size: 8
        """))

    with open(config_yml, "a") as f:
        f.write(textwrap.dedent("""\
            github_actions_labels:
              - namespace-profile-8cpu-on-linux-64
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)
    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    labels = set(itertools.chain.from_iterable(x["runs_on"] for x in matrix))
    assert (
        "namespace-profile-8cpu-on-linux-64;container.privileged=true;container.mount-scratch=true"
        in labels
    )


def test_channel_priority_passed_to_rattler_build_only(py_recipe, jinja_env):
    """channel_priority reaches ``rattler-build build`` verbatim, and only there.

    rattler-build uses its own resolver and does not read conda's condarc, so the
    ``conda config --env --set channel_priority`` translation conda-build relies on
    (in conda-forge-ci-setup) has no effect on a v1 recipe. conda-smithy must pass the
    value explicitly as ``--channel-priority`` on the ``rattler-build build`` command.

    Two invariants are locked in here:

    * The value is passed **as-is**, not remapped. ``flexible`` is used precisely
      because rattler-build does not (yet) accept it: conda-smithy should forward it
      faithfully and let rattler-build decide, rather than silently rewriting it to
      ``disabled`` (which would become a latent bug the day rattler-build gains a
      flexible mode).
    * The flag is emitted **only** for rattler-build. conda-build already consumes
      ``channel_priority`` from conda-forge.yml via conda-forge-ci-setup, so a
      ``--channel-priority`` argument there would be redundant (and conda-build does
      not accept it).
    """
    config = copy.deepcopy(py_recipe.config)
    config["channel_priority"] = "flexible"
    config["provider"]["linux_64"] = "github_actions"

    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=py_recipe.recipe,
    )

    build_steps = Path(py_recipe.recipe, ".scripts", "build_steps.sh").read_text()

    if config.get("conda_build_tool") == "rattler-build":
        assert "rattler-build build" in build_steps
        assert "--channel-priority flexible" in build_steps, (
            "the rattler-build invocation must carry channel_priority from "
            "conda-forge.yml, passed through verbatim"
        )


EXTRA_BUILD_OPTIONS_PROVIDERS = {
    "github_actions": configure_feedstock.render_github_actions,
    "azure": configure_feedstock.render_azure,
}


def _render_extra_build_options(py_recipe, jinja_env, provider, setting):
    """Render with the given setting, return rendered options and env by OS."""
    forge_dir = py_recipe.recipe
    with open(Path(forge_dir, "conda-forge.yml"), "a") as f:
        f.write(textwrap.dedent(f"""\
            provider:
              linux_64: {provider}
              osx_64: {provider}
              win_64: {provider}
        """))
        f.write(textwrap.dedent(setting))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    EXTRA_BUILD_OPTIONS_PROVIDERS[provider](
        jinja_env=jinja_env, forge_config=config, forge_dir=forge_dir
    )

    options = {}
    env = {}
    if provider == "github_actions":
        workflow = yaml.safe_load(
            Path(forge_dir, ".github/workflows/conda-build.yml").read_text()
        )
        job = workflow["jobs"]["build"]
        for entry in job["strategy"]["matrix"]["include"]:
            os_name = entry["CONFIG"].split("_")[0]
            options.setdefault(os_name, set()).add(entry.get("extra_build_options"))
        for os_name, step_id in (
            ("linux", "build-linux"),
            ("osx", "build-macos"),
            ("win", "build-windows"),
        ):
            (step,) = (s for s in job["steps"] if s.get("id") == step_id)
            env[os_name] = step["env"].get("EXTRA_CB_OPTIONS")
    else:
        for os_name in ("linux", "osx", "win"):
            workflow = yaml.safe_load(
                Path(
                    forge_dir, f".azure-pipelines/azure-pipelines-{os_name}.yml"
                ).read_text()
            )
            job = workflow["jobs"][0]
            options[os_name] = {
                entry.get("extra_build_options")
                for entry in job["strategy"]["matrix"].values()
            }
            (step,) = (
                s for s in job["steps"] if s.get("displayName", "").startswith("Run ")
            )
            env[os_name] = (step["env"] or {}).get("EXTRA_CB_OPTIONS")

    return options, env


@pytest.mark.parametrize("provider", EXTRA_BUILD_OPTIONS_PROVIDERS)
@pytest.mark.parametrize(
    "setting,expected",
    [
        pytest.param(
            """\
            workflow_settings:
              extra_build_options: --foo --bar=baz
            """,
            {
                "linux": {"--foo --bar=baz"},
                "osx": {"--foo --bar=baz"},
                "win": {"--foo --bar=baz"},
            },
            id="plain",
        ),
        pytest.param(
            """\
            workflow_settings:
              extra_build_options: |
                --foo
                --bar="a: b" # c
            """,
            {
                "linux": {'--foo --bar="a: b" # c'},
                "osx": {'--foo --bar="a: b" # c'},
                "win": {'--foo --bar="a: b" # c'},
            },
            id="multiline-special-characters",
        ),
        pytest.param(
            """\
            workflow_settings:
              extra_build_options:
                - os: win
                  value: --foo
                - platform: osx_64
                  value: --bar
            """,
            {"linux": {""}, "osx": {"--bar"}, "win": {"--foo"}},
            id="conditional",
        ),
    ],
)
def test_extra_build_options(py_recipe, jinja_env, provider, setting, expected):
    options, env = _render_extra_build_options(py_recipe, jinja_env, provider, setting)
    assert options == expected

    reference = {
        "github_actions": "${{ matrix.extra_build_options }}",
        "azure": "$(extra_build_options)",
    }[provider]
    assert env == dict.fromkeys(("linux", "osx", "win"), reference)

    # the variable needs to be forwarded into the container, and the scripts
    # need to pass it to the build tool
    scripts = Path(py_recipe.recipe, ".scripts")
    docker_script = (scripts / "run_docker_build.sh").read_text()
    assert "           -e EXTRA_CB_OPTIONS \\\n" in docker_script
    for script, usage in (
        ("build_steps.sh", "    ${EXTRA_CB_OPTIONS:-} \\\n"),
        ("run_osx_build.sh", "    ${EXTRA_CB_OPTIONS:-} \\\n"),
        ("run_win_build.bat", "    %EXTRA_CB_OPTIONS% ^\n"),
    ):
        assert usage in (scripts / script).read_text()


@pytest.mark.parametrize("provider", EXTRA_BUILD_OPTIONS_PROVIDERS)
def test_extra_build_options_unset(py_recipe, jinja_env, provider):
    """Nothing changes in the rendered files when the option is not used."""
    options, env = _render_extra_build_options(py_recipe, jinja_env, provider, "")
    assert options == {"linux": {None}, "osx": {None}, "win": {None}}
    assert env == {"linux": None, "osx": None, "win": None}
    docker_script = Path(py_recipe.recipe, ".scripts", "run_docker_build.sh")
    assert "EXTRA_CB_OPTIONS" not in docker_script.read_text()


NO_INCLUDE_RECIPE_SETTINGS = [
    pytest.param("--no-include-recipe", id="plain"),
    pytest.param("--foo\n--no-include-recipe --bar\n", id="multiline"),
    pytest.param("--no-include-rec", id="abbreviated"),
    pytest.param(
        [
            {"os": "win", "value": "--no-include-recipe"},
            {"value": "--foo"},
        ],
        id="overridden-conditional",
    ),
]


def _write_extra_build_options(tmp_path, options, **config):
    config["workflow_settings"] = {"extra_build_options": options}
    (tmp_path / "conda-forge.yml").write_text(yaml.safe_dump(config))


@pytest.mark.parametrize("options", NO_INCLUDE_RECIPE_SETTINGS)
@pytest.mark.parametrize(
    "config",
    [
        pytest.param({}, id="default-org"),
        pytest.param({"github": {"user_or_org": "conda-forge"}}, id="explicit-org"),
        pytest.param({"github": {"user_or_org": "Conda-Forge"}}, id="org-case"),
        pytest.param(
            {
                "github": {"user_or_org": "other-org"},
                "conda_forge_output_validation": True,
            },
            id="output-validation",
        ),
    ],
)
def test_no_include_recipe_rejected_for_conda_forge(tmp_path, options, config):
    _write_extra_build_options(tmp_path, options, **config)
    with pytest.raises(ValueError, match="--no-include-rec.* is not allowed"):
        configure_feedstock._load_forge_config(tmp_path, None)


def test_no_include_recipe_fails_rerender_without_changes(tmp_path):
    """The rerender stops before it touches any file in the feedstock."""
    _write_extra_build_options(tmp_path, "--no-include-recipe")
    variants = tmp_path / "variants.yaml"
    variants.write_text("{}")
    before = {path: path.read_text() for path in tmp_path.rglob("*")}

    with pytest.raises(ValueError, match="--no-include-recipe.* is not allowed"):
        configure_feedstock.main(
            str(tmp_path),
            no_check_uptodate=True,
            exclusive_config_file="variants.yaml",
        )

    assert {path: path.read_text() for path in tmp_path.rglob("*")} == before


@pytest.mark.parametrize("options", NO_INCLUDE_RECIPE_SETTINGS)
def test_no_include_recipe_allowed_elsewhere(tmp_path, options):
    _write_extra_build_options(tmp_path, options, github={"user_or_org": "other-org"})
    config = configure_feedstock._load_forge_config(tmp_path, None)
    assert config["workflow_settings"]["extra_build_options"] == options


@pytest.mark.parametrize(
    "options", ["--allow-symlinks-on-windows", "--no-build-id --foo", "", None, []]
)
def test_other_extra_build_options_allowed_for_conda_forge(tmp_path, options):
    _write_extra_build_options(tmp_path, options)
    configure_feedstock._load_forge_config(tmp_path, None)


def test_get_migrations_in_dir_timestamp_formats(tmp_path):
    """The same instant is the same migration, however it is written."""
    for name, ts in [
        ("epoch", "1790912420"),
        ("zulu", "2026-10-02T03:40:20Z"),
        ("offset", "2026-10-01T23:40:20-04:00"),
    ]:
        d = tmp_path / name
        d.mkdir()
        (d / "zlib.yaml").write_text(f"migrator_ts: {ts}\nzlib:\n  - 1001\n")

    keys = [
        set(configure_feedstock.get_migrations_in_dir(str(tmp_path / name)))
        for name in ("epoch", "zulu", "offset")
    ]
    assert keys[0] == keys[1] == keys[2] == {("zlib.yaml", 1790912420.0)}


@pytest.mark.parametrize("override", [False, True])
@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("legacy_pool", [False, True])
def test_vm_image_azure(
    py_recipe, jinja_env, override: bool, legacy: bool, legacy_pool: bool
):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: azure
              linux_aarch64: azure
              osx_64: azure
              osx_arm64: azure
              win_64: azure
        """))
        if legacy or legacy_pool:
            f.write(textwrap.dedent(f"""\
                azure:
                  settings_linux:
                    pool:
                      {'name: linux_pool' if legacy_pool else ''}
                      {'vmImage: ubuntu-24.04' if legacy else ''}
                  settings_win:
                    pool:
                      {'name: win_pool' if legacy_pool else ''}
                      {'vmImage: windows-2025' if legacy else ''}
                  settings_osx:
                    pool:
                      {'name: osx_pool' if legacy_pool else ''}
                      {'vmImage: macOS-26' if legacy else ''}
            """))
        if override:
            f.write(textwrap.dedent("""\
                workflow_settings:
                  vm_image:
                    - os: linux
                      value: ubuntu-22.04
                    - os: win
                      value: windows-latest
                    - platform: osx_64
                      value: macOS-14
                    - platform: osx_arm64
                      value: macOS-26-arm64
            """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    # defaults
    linux_image = "ubuntu-latest"
    osx_64_image = "macOS-15"
    osx_arm64_image = "macOS-15-arm64"
    win_image = "windows-2022"

    # legacy settings override the defaults
    if legacy:
        linux_image = "ubuntu-24.04"
        osx_64_image = "macOS-26"
        # TODO: this is the original behavior; do we want to change it?
        osx_arm64_image = "macOS-26"
        win_image = "windows-2025"

    # workflow_settings override legacy
    if override:
        linux_image = "ubuntu-22.04"
        osx_64_image = "macOS-14"
        osx_arm64_image = "macOS-26-arm64"
        win_image = "windows-latest"

    expected_values = {
        "linux": {
            "linux_64": linux_image,
            "linux_aarch64": linux_image,
        },
        "osx": {
            "osx_64": osx_64_image,
            "osx_arm64": osx_arm64_image,
        },
        "win": {
            "win_64": win_image,
        },
    }

    for os_name, expected in expected_values.items():
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        if legacy_pool:
            if legacy:
                # if pool.name is passed explictly, we copy pool as-is
                assert workflow["jobs"][0]["pool"]["vmImage"] is not None
            else:
                assert "vmImage" not in workflow["jobs"][0]["pool"]
        else:
            assert workflow["jobs"][0]["pool"]["vmImage"] == "$(vm_image)"
        matrix = workflow["jobs"][0]["strategy"]["matrix"]
        images = {
            "_".join(k.split("_", 2)[:2]): v["vm_image"] for k, v in matrix.items()
        }
        assert images == expected


@pytest.mark.parametrize("override", [False, True])
@pytest.mark.parametrize("label", [None, "default", "hosted", "something-else"])
def test_vm_image_gha(py_recipe, jinja_env, override: bool, label: str | None):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")
    config_yml = Path(forge_dir, "recipe/default_config.yaml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            provider:
              linux_64: github_actions
              osx_arm64: github_actions
              win_64: github_actions
        """))
        if override:
            f.write(textwrap.dedent("""\
                workflow_settings:
                  vm_image:
                    - os: linux
                      value: ubuntu-22.04
                    - os: win
                      value: windows-latest
                    - os: osx
                      value: macos-14
            """))

    if label:
        with open(config_yml, "w") as f:
            f.write(textwrap.dedent(f"""\
                github_actions_labels:
                  - {label}
            """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_github_actions(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    conda_build_yml = Path(forge_dir, ".github/workflows/conda-build.yml")
    with conda_build_yml.open() as f:
        workflow = yaml.safe_load(f)

    expected = {
        "linux_64": ["ubuntu-latest"],
        "osx_arm64": ["macos-15"],
        "win_64": ["windows-2022"],
    }
    if override:
        expected = {
            "linux_64": ["ubuntu-22.04"],
            "osx_arm64": ["macos-14"],
            "win_64": ["windows-latest"],
        }
    # custom label overrides vm_image
    if label not in (None, "default", "hosted"):
        expected = {k: ["something-else"] for k in expected}

    matrix = workflow["jobs"]["build"]["strategy"]["matrix"]["include"]
    assert {
        "_".join(v["CONFIG"].split("_", 2)[:2]): v["runs_on"] for v in matrix
    } == expected


@pytest.mark.parametrize(
    ("main", "wt_name"),
    [
        ("foo-feedstock", "some-branch"),
        ("foo-feedstock", "fix-feedstock"),
        ("foo-feedstock.git", "some-branch"),
        ("foo-feedstock/.bare", "some-branch"),
        ("cache.git", "foo-feedstock"),
    ],
)
def test_repo_name_from_linked_worktree(tmp_path, main, wt_name):
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    src = tmp_path / "src"
    subprocess.run([*git, "init", "-q", src], check=True)
    subprocess.run(
        [*git, "-C", src, "commit", "-q", "--allow-empty", "-m", "x"], check=True
    )
    main_path = tmp_path / main
    bare = main.endswith((".git", "/.bare"))
    main_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [*git, "clone", "-q", *(["--bare"] if bare else []), src, main_path],
        check=True,
    )
    git_dir = main_path if bare else main_path / ".git"
    worktree = tmp_path / wt_name
    subprocess.run(
        [*git, f"--git-dir={git_dir}", "worktree", "add", "-q", "-b", "wt", worktree],
        check=True,
    )
    (worktree / "conda-forge.yml").touch()

    config = configure_feedstock._load_forge_config(str(worktree), None)
    assert config["github"]["repo_name"] == "foo-feedstock"

    # A plain feedstock copy (without .git) inside a linked worktree must not
    # inherit the parent worktree's repository name.
    nested_copy = worktree / "tmp" / "bar-feedstock"
    nested_copy.mkdir(parents=True)
    (nested_copy / "conda-forge.yml").touch()
    nested_config = configure_feedstock._load_forge_config(str(nested_copy), None)
    assert nested_config["github"]["repo_name"] == "bar-feedstock"


def test_readme_repo_name_webservices_and_worktree(
    tmp_path_factory, noarch_recipe, jinja_env
):
    """Ensure README repo links stay accurate both in webservices-style fresh git
    copies (no remotes, standalone git init) and in linked git worktrees."""
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    src_dir = Path(noarch_recipe.recipe)
    work_root = tmp_path_factory.mktemp("ws")

    # Simulate conda-forge-feedstock-ops container rerender: copy feedstock files
    # without .git into <tmpdir>/<repo>-feedstock and run `git init -b main .`
    ws_dir = work_root / "custom-name-feedstock"
    shutil.copytree(src_dir, ws_dir, ignore=shutil.ignore_patterns(".git", "prof"))
    subprocess.run([*git, "-C", ws_dir, "init", "-q", "-b", "main", "."], check=True)
    subprocess.run([*git, "-C", ws_dir, "add", "."], check=True)
    subprocess.run([*git, "-C", ws_dir, "commit", "-q", "-m", "initial"], check=True)

    ws_cfg = configure_feedstock._load_forge_config(
        str(ws_dir), str(ws_dir / "recipe" / "default_config.yaml")
    )
    assert ws_cfg["github"]["repo_name"] == "custom-name-feedstock"
    ws_cfg["azure"]["build_id"] = 1
    configure_feedstock.render_readme(
        jinja_env=jinja_env, forge_config=ws_cfg, forge_dir=str(ws_dir)
    )
    ws_readme = (ws_dir / "README.md").read_text(encoding="utf-8")
    assert "https://github.com/conda-forge/custom-name-feedstock/" in ws_readme

    # Linked worktree created from that feedstock must render the same repo_name
    wt_dir = work_root / "wt-branch"
    subprocess.run(
        [*git, "-C", ws_dir, "worktree", "add", "-q", "-b", "wt", wt_dir],
        check=True,
    )
    wt_cfg = configure_feedstock._load_forge_config(
        str(wt_dir), str(wt_dir / "recipe" / "default_config.yaml")
    )
    assert wt_cfg["github"]["repo_name"] == "custom-name-feedstock"
    wt_cfg["azure"]["build_id"] = 1
    configure_feedstock.render_readme(
        jinja_env=jinja_env, forge_config=wt_cfg, forge_dir=str(wt_dir)
    )
    wt_readme = (wt_dir / "README.md").read_text(encoding="utf-8")
    assert "https://github.com/conda-forge/custom-name-feedstock/" in wt_readme
    assert "wt-branch" not in wt_readme


def test_azure_variable_groups(py_recipe, jinja_env):
    forge_dir = py_recipe.recipe
    forge_yml = Path(forge_dir, "conda-forge.yml")

    with open(forge_yml, "a") as f:
        f.write(textwrap.dedent("""\
            azure:
              settings_win:
                variable_groups:
                  - blah-foo-bar
                  - yak
              settings_osx:
                variables:
                  BLAH: FOO
                variable_groups:
                  - dog
            provider:
              win_arm64: azure
              win_64: azure
              osx_64: azure
              linux_64: azure
        """))

    config = configure_feedstock._load_forge_config(
        forge_dir, "recipe/default_config.yaml"
    )
    configure_feedstock.render_azure(
        jinja_env=jinja_env,
        forge_config=config,
        forge_dir=forge_dir,
    )

    expected = {
        "win": [
            {"name": "UPLOAD_TEMP", "value": "D:\\\\tmp"},
            {"group": "blah-foo-bar"},
            {"group": "yak"},
        ],
        "osx": [{"group": "dog"}, {"name": "BLAH", "value": "FOO"}],
        "linux": [{"group": "anaconda-org"}],
    }

    for os_name, expected_values in expected.items():
        workflow_yml = Path(
            forge_dir, ".azure-pipelines", f"azure-pipelines-{os_name}.yml"
        )
        with workflow_yml.open() as f:
            workflow = yaml.safe_load(f)

        variables = workflow["jobs"][0]["variables"]
        assert len(variables) == len(expected[os_name])
        for v in expected[os_name]:
            assert v in variables
