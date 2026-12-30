# This model is also used for generating and automatic documentation for the conda-forge.yml file.
# For an upstream preview of the documentation, see https://conda-forge.org/docs/maintainer/conda_forge_yml.

# To regenerate conda_smithy/data/conda-forge.{json,yml}, run `python -m conda_smithy.schema` in the repo root.

from __future__ import annotations

import json
from enum import Enum, StrEnum
from functools import lru_cache
from inspect import cleandoc
from typing import Annotated, Any, Literal, Optional, Union

import yaml
from conda.base.constants import PLATFORMS
from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, create_model

# use relative imports to ensure that we don't pick up the data paths from
# a non-development conda-smithy installed in site-packages
from .configure_feedstock import (  # noqa: TID252
    DEFAULT_PLATFORMS,
    DEFAULT_PROVIDERS,
)
from .linter.messages import _collect_messages  # noqa: TID252
from .linter.utils import LegacyLints  # noqa: TID252
from .validate_schema import (  # noqa: TID252
    CONDA_FORGE_YAML_DEFAULTS_FILE,
    CONDA_FORGE_YAML_SCHEMA_FILE,
)


class Nullable(Enum):
    """Created to avoid issue with schema validation of null values in lists or dicts."""

    null = None


#############################################
######## Choices (Enum/Literals) definitions #########
#############################################

conda_build_tools = Literal[
    # will run vanilla conda-build, with system configured / default solver
    "conda-build",
    # will run vanilla conda-build, with the classic solver
    "conda-build+classic",
    # will run vanilla conda-build, with libmamba solver
    "conda-build+conda-libmamba-solver",
    # will run 'conda mambabuild', as provided by boa
    "mambabuild",
    # will run 'rattler-build build'
    "rattler-build",
]


image_tags = Literal["alma10", "rocky10", "alma9", "alma8", "ubi8", "cos7"]


class CIservices(StrEnum):
    azure = "azure"
    github_actions = "github_actions"
    default = "default"
    emulated = "emulated"
    native = "native"
    disable = "None"


Lints = StrEnum(
    "Lints",
    [
        (msg.__name__.upper(), msg.__name__)
        for msg in sorted(_collect_messages(), key=lambda msg: msg.__name__)
        if msg.skippable
    ],
)


##############################################
########## Model definitions #################
##############################################


class AzureRunnerSettings(BaseModel):
    """This is the settings for runners."""

    model_config: ConfigDict = ConfigDict(extra="allow")

    pool: Optional[dict[str, str]] = Field(
        default_factory=lambda: {},
        deprecated=True,
        description=cleandoc("""
            Deprecated. Use `workflow_settings.vm_image` instead.
            The pool of self-hosted runners, e.g. 'vmImage': 'ubuntu-latest'",
        """),
    )

    swapfile_size: Optional[Union[str, Nullable]] = Field(
        default=None,
        description=cleandoc("""
            Deprecated. Swapfile size in GiB.
            Use `workflow_settings.pagefile_size` instead.
        """),
    )

    timeout_in_minutes: Optional[int] = Field(
        default=360,
        description="Timeout in minutes for the job",
        alias="timeoutInMinutes",
    )

    variables: Optional[dict[str, str]] = Field(
        default_factory=dict, description="Variables"
    )

    variable_groups: Optional[list[str]] = Field(
        default_factory=list,
        description=cleandoc("""
            List of variable groups to use in Azure CI jobs.
            If empty and the conda-forge azure project ID is being used,
            then the value `anaconda-org` is automatically used.
        """),
    )

    # windows only
    install_atl: Optional[bool] = Field(
        default=False, description="Whether to install ATL components for MSVC"
    )


class AzureFreeDiskSpaceConfig(StrEnum):
    CACHE = "cache"
    APT = "apt"
    DOCKER = "docker"


class AzureConfig(BaseModel):
    """
    This dictates the behavior of the Azure Pipelines CI service. It is a sub-mapping for
    Azure-specific configuration options. For more information and some variables
    specifications, see the [Azure Pipelines schema reference documentation](
    https://learn.microsoft.com/en-us/azure/devops/pipelines/yaml-schema/?view=azure-pipelines).
    """

    model_config: ConfigDict = ConfigDict(extra="forbid")

    force: Optional[bool] = Field(
        default=False,
        description="Force building all supported providers",
    )

    free_disk_space: Optional[
        Union[bool, Nullable, list[Literal["apt", "cache", "docker"]]]
    ] = Field(
        default=False,
        deprecated=True,
        description=cleandoc("""
            Deprecated. Use `workflow_settings.free_disk_space` instead.
            This setting accepts a boolean or a list containing `apt`, `cache`,
            and `docker`. When set to `true`, only `apt` and `cache` are cleaned
            up. Set it to the full list to clean up all components.

            The replacement setting uses the values `skip`, `quick`, and `max`
            instead; the values accepted by this deprecated setting are not valid
            for the replacement setting.
            """),
    )

    max_parallel: Optional[int] = Field(
        default=50,
        description="Limit the amount of CI jobs running concurrently at a given time",
    )

    project_id: Optional[str] = Field(
        default="84710dde-1620-425b-80d0-4cf5baca359d",
        description="The ID of the Azure Pipelines project",
    )

    project_name: Optional[str] = Field(
        default="feedstock-builds",
        description="The name of the Azure Pipelines project",
    )

    build_id: Optional[int] = Field(
        default=None,
        description=cleandoc("""
            The build ID for the specific feedstock used for rendering the badges in the
            README file generated. When the value is None, conda-smithy will compute the
            build ID by calling the Azure API which requires a token for private azure
            projects.
            """),
    )

    upload_packages: Optional[bool] = Field(
        default=True,
        description="Whether to upload the packages to Anaconda.org. Useful for testing.",
    )

    #########################################
    ##### Self-hosted runners settings ######
    #########################################
    settings_linux: AzureRunnerSettings = Field(
        default_factory=lambda: AzureRunnerSettings(swapfile_size="0GiB"),
        description="Linux-specific settings for runners",
    )

    settings_osx: AzureRunnerSettings = Field(
        # $(VMIMAGE) will be defined in the matrix entries
        default_factory=lambda: AzureRunnerSettings(),
        description="OSX-specific settings for runners",
    )

    settings_win: AzureRunnerSettings = Field(
        default_factory=lambda: AzureRunnerSettings(
            install_atl=False,
            pool={},
            variables={
                "UPLOAD_TEMP": "D:\\\\tmp",
            },
        ),
        description=cleandoc("""
            Windows-specific settings for runners. Aside from overriding the `vmImage`,
            you can also specify `install_atl: true` in case you need the ATL components
            for MSVC; these don't get installed by default anymore, see
            https://github.com/actions/runner-images/issues/9873

            Finally, under `variables`, some important things you can set are:

            - ~~`CONDA_BLD_PATH`~~: Location of the conda-build workspace. Deprecated, use
              `workflow_settings.build_workspace_dir` instead.
            - ~~`MINIFORGE_HOME`~~: Location of the base environment installation. Deprecated,
              use `workflow_settings.tools_install_dir` instead.
            - ~~`SET_PAGEFILE`~~: `"True"` to increase the pagefile size via conda-forge-ci-setup.
              Deprecated, use `workflow_settings.pagefile_size` instead.

            If you are running out of space in `D:`, consider changing to `C:`.
            It's a slower drive but has more space available. We recommend you keep
            both `CONDA_BLD_PATH` and `MINIFORGE_HOME` in the same drive for performance.
            """),
    )

    user_or_org: Optional[Union[str, Nullable]] = Field(
        default=None,
        description="The name of the Azure user or organization. Defaults to the "
        "value of github: user_or_org.",
        exclude=True,  # Will not be rendered in the model dump since we check if it was
        # set or not
    )

    store_build_artifacts: Optional[bool] = Field(
        default=False,
        deprecated=True,
        description="Deprecated. Store the conda build_artifacts directory as an "
        "Azure pipeline artifact. Use `workflow_settings.store_build_artifacts` instead.",
    )

    timeout_minutes: Optional[Union[int, Nullable]] = Field(
        default=None,
        description="The maximum amount of time (in minutes) that a \
            job can run before it is automatically canceled",
    )


class GithubConfig(BaseModel):
    model_config: ConfigDict = ConfigDict(extra="forbid")

    user_or_org: Optional[str] = Field(
        description="The name of the GitHub user or organization",
        default="conda-forge",
    )
    repo_name: Optional[str] = Field(
        description="The name of the repository",
        default="",
    )
    branch_name: Optional[str] = Field(
        description="The name of the branch to execute on",
        default="main",
    )
    tooling_branch_name: Optional[str] = Field(
        description="The name of the branch to use for rerender+webservices \
            github actions and conda-forge-ci-setup-feedstock references",
        default="main",
    )


class GithubActionsConfig(BaseModel):
    model_config: ConfigDict = ConfigDict(extra="forbid")

    artifact_retention_days: Optional[int] = Field(
        description="The number of days to retain artifacts",
        default=14,
    )

    cancel_in_progress: Optional[bool] = Field(
        description="Whether to cancel jobs in the same build if one fails.",
        default=True,
    )

    free_disk_space: Optional[
        Union[bool, Nullable, list[Literal["apt", "cache", "docker"]]]
    ] = Field(
        default=False,
        deprecated=True,
        description=cleandoc("""
            Deprecated. Use `workflow_settings.free_disk_space` instead.
            This setting accepts a boolean or a list containing `apt`, `cache`,
            and `docker`. When set to `true`, only `apt` and `cache` are cleaned
            up. Set it to the full list to clean up all components.

            The replacement setting uses the values `skip`, `quick`, and `max`
            instead; the values accepted by this deprecated setting are not valid
            for the replacement setting.
            """),
    )

    max_parallel: Optional[Union[int, Nullable]] = Field(
        description="The maximum number of jobs to run in parallel",
        default=50,
    )

    resize_win_partitions: Optional[bool] = Field(
        description=cleandoc("""
        Deprecated. Use `workflow_settings.resize_partitions` instead.
        Whether to resize partitions to use all space on Windows
        """),
        default=False,
        deprecated=True,
    )

    self_hosted: Optional[bool] = Field(
        description="Deprecated. Whether to use self-hosted runners. "
        "Use `github_actions_labels` in `conda_build_config.yaml` instead.",
        default=False,
        deprecated=True,
    )

    store_build_artifacts: Optional[bool] = Field(
        description="Deprecated. Whether to store build artifacts. "
        "Use `workflow_settings.store_build_artifacts` instead.",
        default=False,
        deprecated=True,
    )

    timeout_minutes: Optional[int] = Field(
        default=360,
        description="The maximum amount of time (in minutes) that a \
            job can run before it is automatically canceled",
    )

    triggers: Optional[list] = Field(
        default=[],
        description="Triggers for Github Actions. Defaults to push, pull_request, \
            when not self-hosted and push when self-hosted",
    )

    upload_packages: Optional[bool] = Field(
        default=True,
        description="Whether to upload the packages to Anaconda.org. Useful for testing.",
    )


class CondaBuildConfig(BaseModel):
    model_config: ConfigDict = ConfigDict(extra="allow")

    pkg_format: Optional[Literal["tar", 1, 2, "1", "2"]] = Field(
        description="The package version format for conda build.",
        default=2,
    )

    zstd_compression_level: Optional[int] = Field(
        default=16,
        description=cleandoc(
            """The compression level for the zstd compression algorithm for
            .conda artifacts. conda-forge uses a default value of 16 for a good
            compromise of performance and compression."""
        ),
    )

    error_overlinking: Optional[bool] = Field(
        default=False,
        description=cleandoc("""
            Enable error when shared libraries from transitive dependencies are
            directly  linked  to any executables or shared libraries in  built
            packages. For more details, see the
            [conda build documentation](https://docs.conda.io/projects/conda-build/en/stable/resources/commands/conda-build.html).
            """),
    )


class LinterConfig(BaseModel):
    skip: Optional[list[LegacyLints | Lints]] = Field(
        default_factory=list,
        description="List of lints to skip",
    )


class CondaForgeDocker(BaseModel):
    model_config: ConfigDict = ConfigDict(extra="forbid")

    executable: Optional[str] = Field(
        description="The executable for Docker", default="docker"
    )

    fallback_image: Optional[str] = Field(
        description="The fallback image for Docker",
        default="quay.io/condaforge/linux-anvil-x86_64:alma10",
    )

    command: Optional[str] = Field(
        description="The command to run in Docker", default="bash"
    )

    run_args: Optional[str] = Field(
        description="Additional arguments to pass to `docker run`.",
        default="",
    )

    #########################################
    #### Deprecated Docker configuration ####
    #########################################
    interactive: Optional[Union[bool, Nullable]] = Field(
        description="Whether to run Docker in interactive mode",
        default=None,
        deprecated=True,
    )


class ShellCheck(BaseModel):
    model_config: ConfigDict = ConfigDict(extra="forbid")

    enabled: bool = Field(
        description="Whether to use shellcheck to lint shell scripts",
        default=False,
    )


class PlatformsAliases(StrEnum):
    linux = "linux"
    win = "win"
    osx = "osx"


def get_subdirs():
    return [platform.replace("-", "_") for platform in PLATFORMS]


Platforms = StrEnum("Platforms", get_subdirs())


class ChannelPriorityConfig(StrEnum):
    STRICT = "strict"
    FLEXIBLE = "flexible"
    DISABLED = "disabled"


class DefaultTestPlatforms(StrEnum):
    all = "all"
    native = "native"
    native_and_emulated = "native_and_emulated"


BuildPlatform = create_model(
    "build_platform",
    **{
        platform.value: (Optional[Platforms], Field(default=platform.value))
        for platform in Platforms
    },
)

OSVersion = create_model(
    "os_version",
    **{
        platform.value: (Optional[image_tags], Field(default=None))
        for platform in Platforms
        if platform.value.startswith("linux")
    },
)

ProviderType = Union[
    list[CIservices],
    CIservices,
    bool,
    Nullable,
]

Provider = create_model(
    "provider",
    **dict(
        [
            (str(plat), (Optional[ProviderType], Field(default=None)))
            for plat in list(PlatformsAliases) + list(Platforms)
        ]
        + [
            (
                str(plat),
                (Optional[ProviderType], Field(default=DEFAULT_PROVIDERS[plat])),
            )
            for plat in DEFAULT_PLATFORMS
        ]
    ),
)


@lru_cache
def conditional_value(typ: type, default: Any = None) -> BaseModel:
    return create_model(
        f"ConditionalValue_{typ}",
        os=(
            Optional[Union[list[PlatformsAliases], PlatformsAliases, Nullable]],
            Field(
                default=None,
                description=cleandoc("""
                Operating systems to set environment variable on (default: all)
                """),
            ),
        ),
        platform=(
            Optional[Union[list[Platforms], Platforms, Nullable]],
            Field(
                default=None,
                description=cleandoc("""
                Platforms to set environment variable on (default: all)
                """),
            ),
        ),
        provider=(
            Optional[
                Union[
                    list[CIservices],
                    CIservices,
                    Nullable,
                ]
            ],
            Field(
                default=None,
                description=cleandoc("""
                CI providers to set environment variable on (default: all)
                """),
            ),
        ),
        value=(
            typ,
            Field(
                description="Option value",
                default=default,
            ),
        ),
    )


class WorkflowSettings(BaseModel):
    store_build_artifacts: Optional[
        Union[bool, list[conditional_value(bool, False)], Nullable]
    ] = Field(
        default=[],
        description=cleandoc("""
        Store the outputs of the build process as uploaded CI artifacts.

        Up to three artifacts in .tar.zstd format (additionally put in a .zip
        on Azure) are created:

        - Build artifacts, containing the built packages (if any). This is
          always created, though it may contain no packages if none were built.
        - Environment artifacts, containing build, host and test environments.
          This is created if the build failed during one of the steps where
          environments were available, with the appropriate environments.
        - Work directory artifacts, containing the work directory and any other
          files not covered by the other archives. This is created if the build
          failed.

        The exact contents and paths in the archive will depend on the
        `conda_build_tool` used. If tar fails while creating the archive, it may
        not be complete -- in that case it will be uploaded with "-broken"
        suffix.
        """),
    )

    tools_install_dir: Optional[
        Union[str, list[conditional_value(str, None)], Nullable]
    ] = Field(
        default=[],
        description=cleandoc("""
        Directory to install build-time tools in.
        """),
    )

    build_workspace_dir: Optional[
        Union[str, list[conditional_value(str, None)], Nullable]
    ] = Field(
        default=[],
        description=cleandoc(r"""
        Directory to build in. On Linux, defaults to the feedstock's
        `build_artifacts` directory; it is mounted in the Docker container at
        `/conda-bld/feedstock_root/build_artifacts`, where the build happens.
        On macOS, defaults to `/Library/conda-bld`. On Windows, defaults to `\bld\`
        on the drive of `tools_install_dir`.
        """),
    )

    pagefile_size: Optional[
        Union[int, list[conditional_value(int, None)], Nullable]
    ] = Field(
        default=[],
        description=cleandoc("""
        Override the default paging (swap) file size, in GiB.
        For example, 8 means 8 GiB.
        """),
    )

    free_disk_space: Optional[
        Union[
            Literal["skip", "quick", "max"],
            list[conditional_value(Union[Literal["skip", "quick", "max"]], "skip")],
            Nullable,
        ]
    ] = Field(
        default=[],
        description=cleandoc(r"""
        Free up disk space before building.
        Takes one of the following values:

        - `skip`: does not do anything (the default)
        - `quick`: cleans a subset of components that balances space gained
          against the time necessary to do so
        - `max`: takes longer, but achieves more significant space gain

        On all platforms, `quick` removes a number of unnecessary system
        tools. On Linux, it additionally uninstall a few large system
        packages.

        The `max` option additionally prunes unnecessary Docker images
        on Linux.

        The extent of cleanup may change in the future. However, changes
        will only propagate through rerendering.

        Please note that on Windows only `C:\` drive is cleaned up, so
        using cleanup is only beneficial if this drive is used for
        `tools_install_dir`, `build_workspace_dir` or the page file.
        """),
    )

    resize_partitions: Optional[
        Union[
            bool,
            list[conditional_value(bool, False)],
            Nullable,
        ]
    ] = Field(
        description=cleandoc(r"""
        Whether to resize partitions to use all available space. Currently
        only supported for certain providers on GitHub Actions for Windows.
        """),
        default=[],
    )

    vm_image: Optional[
        Union[
            str,
            list[conditional_value(str, None)],
            Nullable,
        ]
    ] = Field(
        description=cleandoc(r"""
        Override the VM image used for building. The available values as well
        as defaults depend on the CI provider used.
        """),
        default=[],
    )

    extra_build_options: Optional[
        Union[
            str,
            list[conditional_value(str, None)],
            Nullable,
        ]
    ] = Field(
        description=cleandoc(r"""
        Additional command-line options to pass to the build tool selected by
        `conda_build_tool` when building on CI. The options must be supported
        by that tool. For example, with `rattler-build`:

        ```yaml
        conda_build_tool: rattler-build
        workflow_settings:
          extra_build_options:
            - os: win
              value: --allow-symlinks-on-windows
        ```

        The value is split on whitespace; quoting is not supported. If multiple
        entries match a workflow, only the last one is used. The options are
        not used while rerendering, nor for local builds.

        conda-forge feedstocks cannot use `--no-include-recipe`; rerendering
        fails if it is set.
        """),
        default=[],
    )


class GitHubTrustedPublisher(BaseModel):
    """A GitHub Actions workflow allowed to publish this feedstock."""

    model_config: ConfigDict = ConfigDict(extra="forbid")

    provider: Literal["github"]

    repository: str = Field(
        pattern=r"^[^/\s]+/[^/\s]+$",
        description="The repository the workflow runs in, as `owner/name`.",
    )

    workflow: str = Field(
        pattern=r"^[^/\s]+\.ya?ml$",
        description=cleandoc("""
        The file name of the workflow, such as `release.yml`. It must live in
        `repository`; if the job runs in a reusable workflow, name that file
        rather than the one that calls it.
        """),
    )

    repository_owner_id: int = Field(
        gt=0,
        description=cleandoc("""
        The numeric id of the account owning the repository, which pins the
        trust to that account rather than to a name that could be given up and
        taken by somebody else. Find it with:

        ```
        curl -s https://api.github.com/users/<owner> | jq .id
        ```
        """),
    )

    environment: Optional[str] = Field(
        default=None,
        description=cleandoc("""
        The name of a GitHub Actions environment that must be used by the CI
        job. This field can be used to gate version publishing on a reviewer or
        a branch.
        """),
    )


class GitLabTrustedPublisher(BaseModel):
    """A GitLab CI/CD job allowed to publish this feedstock."""

    model_config: ConfigDict = ConfigDict(extra="forbid")

    provider: Literal["gitlab"]

    project_path: str = Field(
        pattern=r"^[^/\s]+(/[^/\s]+)+$",
        description="The project the job runs in, as `group/subgroup/project`.",
    )

    url: str = Field(
        default="https://gitlab.com",
        pattern=r"^https://[^/\s]+$",
        description=cleandoc("""
        The GitLab instance, which is also the issuer its tokens carry. Set it
        for a self-managed instance, which has to be reachable over https. It
        is compared with the token's issuer as written, so no trailing slash.
        """),
    )

    namespace_id: int = Field(
        gt=0,
        description=cleandoc("""
        The numeric id of the group the project belongs to, which pins the
        trust to that group rather than to a path that could be given up and
        taken by somebody else. Find it with:

        ```
        curl -s <url>/api/v4/groups/<group> | jq .id
        ```
        """),
    )

    ref_type: Optional[Literal["branch", "tag"]] = Field(
        default=None,
        description=cleandoc("""
        Require the job to be running for a ref of this kind. Releases normally
        come from a tag, and saying so stops a push to a branch publishing.
        """),
    )

    ref_protected: Optional[bool] = Field(
        default=None,
        description="Require the ref to be protected.",
    )

    environment: Optional[str] = Field(
        default=None,
        description=cleandoc("""
        The name of a GitLab environment that must be used by the CI job. This
        field can be used to gate version publishing on a reviewer or a branch.
        """),
    )


TrustedPublisher = Annotated[
    Union[GitHubTrustedPublisher, GitLabTrustedPublisher],
    Field(discriminator="provider"),
]


class ConfigModel(BaseModel):
    """
    This model describes in detail the top-level fields in  `conda-forge.yml`.
    General configuration options are described below within the `Fields`
    specifications. Additional examples are provided as part of the object
    description. Values and options are subject to change, and will be
    flagged as Deprecated as appropriate.
    """

    model_config: ConfigDict = ConfigDict(extra="forbid")

    # Values which are not expected to be present in the model dump, are
    # flagged with exclude=True. This is to avoid confusion when comparing
    # the model dump with the default conda-forge.yml file used for smithy
    # or to avoid deprecated values been rendered.

    conda_build: Optional[CondaBuildConfig] = Field(
        default_factory=CondaBuildConfig,
        description=cleandoc("""
        Settings in this block are used to control how `conda build`
        runs and produces artifacts. An example of the such configuration is:

        ```yaml
        conda_build:
            pkg_format: 2
            zstd_compression_level: 16
            error_overlinking: False
        ```
        """),
    )

    linter: Optional[LinterConfig] = Field(
        default_factory=LinterConfig,
        description=cleandoc("""
        Settings in this block are used to control how `conda smithy` lints.
        An example of the such configuration is:

        ```yaml
        linter:
            skip:
                - lint_noarch_selectors
        ```
        """),
    )

    conda_build_tool: Optional[conda_build_tools] = Field(
        default="conda-build",
        description=cleandoc("""
        Use this option to choose which tool is used to build your recipe.
        """),
    )

    conda_install_tool: Optional[Literal["conda", "mamba", "micromamba", "pixi"]] = (
        Field(
            default="micromamba",
            description=cleandoc("""
                Use this option to choose which tool is used to provision the tooling in your
                feedstock. Defaults to micromamba.

                If conda or mamba are chosen, the latest Miniforge will be used to
                provision the base environment. If micromamba or pixi are chosen,
                Miniforge is not involved; the environment is created directly by
                micromamba or pixi.
                """),
        )
    )

    conda_forge_output_validation: Optional[bool] = Field(
        default=False,
        description=cleandoc("""
        This field must be set to `True` for feedstocks in the `conda-forge` GitHub
        organization. It enables the required feedstock artifact validation as described
        in [Output Validation and Feedstock Tokens](/docs/maintainer/infrastructure#output-validation).
        """),
    )

    conda_solver: Optional[Union[Literal["libmamba", "classic"], Nullable]] = Field(
        default="libmamba",
        description=cleandoc("""
        Choose which `conda` solver plugin to use for feedstock builds.
        """),
    )

    github: Optional[GithubConfig] = Field(
        default_factory=GithubConfig,
        description=cleandoc("""
        Mapping for GitHub-specific configuration options. The defaults are as follows:

        ```yaml
        github:
            user_or_org: conda-forge
            repo_name: "my_repo"
            branch_name: main
            tooling_branch_name: main
        ```
        """),
    )

    bot: Annotated[
        dict,
        WithJsonSchema(
            {
                "$ref": "https://raw.githubusercontent.com/conda-forge/conda-forge-bot/refs/heads/main/conda_forge_tick/cf_tick_schema.json"
            }
        ),
    ] = Field(
        default={},
        title="BotConfig",
    )

    build_platform: Optional[BuildPlatform] = Field(
        default_factory=BuildPlatform,
        description=cleandoc("""
        This is a mapping from the target platform to the build platform for the
        package to be built. For example, the following builds a `osx-64` package
        on the `linux-64` build platform using cross-compiling.

        ```yaml
        build_platform:
            osx_64: linux_64
        ```

        Leaving this field empty implicitly requests to build a package natively. i.e.

        ```yaml
        build_platform:
            linux_64: linux_64
            linux_ppc64le: linux_ppc64le
            linux_aarch64: linux_aarch64
            osx_64: osx_64
            osx_arm64: osx_arm64
            win_64: win_64
            win_arm64: win_arm64
        ```
        """),
    )

    channel_priority: Optional[ChannelPriorityConfig] = Field(
        default="strict",
        description=cleandoc("""
        The channel priority level for the conda solver during feedstock builds.
        For extra information, see the
        [Strict channel priority](https://conda.io/projects/conda/en/latest/user-guide/tasks/manage-channels.html#strict-channel-priority)
        section on conda documentation.
        """),
    )

    choco: Optional[list[str]] = Field(
        default_factory=list,
        description=cleandoc("""
        This parameter allows for conda-smithy to run chocoloatey installs on Windows
        when additional system packages are needed. This is a list of strings that
        represent package names and any additional parameters. For example,

        ```yaml
        choco:
            # install a package
            - nvidia-display-driver

            # install a package with a specific version
            - cuda --version=11.0.3
        ```

        This is currently only implemented for Azure Pipelines. The command that is run is
        `choco install {entry} -fdv -y --debug`.  That is, `choco install` is executed
        with a standard set of additional flags that are useful on CI.
        """),
    )

    docker: Optional[CondaForgeDocker] = Field(
        default_factory=CondaForgeDocker,
        description=cleandoc("""
        This is a mapping for Docker-specific configuration options.
        Some options are

        ```yaml
        docker:
            executable: docker
            command: "bash"
        ```
        """),
    )

    noarch_platforms: Optional[Union[Platforms, list[Platforms]]] = Field(
        default_factory=lambda: ["linux_64"],
        description=cleandoc("""
        Platforms on which to build noarch packages. The preferred default is a
        single build on `linux_64`.

        ```yaml
        noarch_platforms: linux_64
        ```

        To build on multiple platforms, e.g. for simple packages with platform-specific
        dependencies, provide a list.

        ```yaml
        noarch_platforms:
          - linux_64
          - win_64
        ```
        """),
    )

    os_version: Optional[OSVersion] = Field(
        default_factory=OSVersion,
        description=cleandoc("""
        This key is used to set the OS versions for `linux_*` platforms. Valid entries
        map a linux platform and arch to either `alma9`, `alma8` or `cos7`. For CUDA 11.8
        images, a choice equivalent to `alma8` is `ubi8`.

        Currently `alma9` is the default, though `alma10` is available for opt-in where
        necessary. `rocky10` may be added in the future.

        Note that the image version does not imply a matching `glibc` requirement (which
        can be set using `c_stdlib_version` in `recipe/conda_build_config.yaml`).

        If you need to opt into older images, here's an example how to do it:
        ```yaml
        os_version:
            linux_64: cos7
            linux_aarch64: cos7
            linux_ppc64le: cos7
        ```
        """),
    )

    provider: Optional[Provider] = Field(
        default_factory=Provider,
        description=cleandoc("""
        The `provider` field is a mapping from build platform (not target platform)
        to CI service. It determines which service handles each build platform.
        If a desired build platform is not available with a selected provider
        (either natively or with emulation), the build will be disabled.
        Use the `build_platform` field to manually specify cross-compilation when
        no providers offer a desired build platform.

        The following are available as supported build platforms:

        * `linux_64`
        * `osx_64`
        * `osx_arm64`
        * `win_64`
        * `win_arm64`
        * `linux_aarch64`
        * `linux_ppc64le`
        * `linux_riscv64`
        * `linux_s390x`
        * `linux_armv7l`

        The following CI services are recognized:

        * `azure`
        * `github_actions`
        * `None` or `False` to disable a build platform.
        * `default` to choose an appropriate CI (only if available)
        * `native` to choose an appropriate CI for native compiling (only if available)
        * `emulated` to choose an appropriate CI for compiling inside an emulation
          of the target platform (only if available)

        For example, making explicit that linux_64 and win_64 builds on github actions
        and switching osx_64 to Azure:

        ```yaml
        provider:
            linux_64: github_actions
            osx_64: azure
            win_64: github_actions
        ```

        Currently, x86_64 platforms are enabled, but other build platforms are
        disabled by default. i.e. an empty provider entry is equivalent to the
        following:

        ```yaml
        provider:
            linux_64: github_actions
            osx_64: azure
            win_64: github_actions
            linux_ppc64le: None
            linux_aarch64: None
            osx_arm64: None
            win_arm64: None
        ```

        To enable `linux_ppc64le` and `linux_aarch64` add the following:

        ```yaml
        provider:
            linux_ppc64le: default
            linux_aarch64: default
        ```
        """),
    )

    package: Optional[Union[str, Nullable]] = Field(
        default=None,
        exclude=True,  # Will not be rendered in the model dump
        description="Default location for a package feedstock directory basename.",
    )

    recipe_dir: Optional[str] = Field(
        default="recipe",
        description=cleandoc("""
        The relative path to the recipe directory. The default is:

        ```yaml
        recipe_dir: recipe
        ```
        """),
    )

    remote_ci_setup: Optional[Union[str, list[str]]] = Field(
        default_factory=lambda: [
            "conda-forge-ci-setup=4",
            "conda-build>=26.3",
        ],
        description=cleandoc("""
        This option can be used to override the default `conda-forge-ci-setup` package.
        Can be given with `${url or channel_alias}::package_name`,
        defaults to conda-forge channel_alias if no prefix is given.

        ```yaml
        remote_ci_setup: ["conda-forge-ci-setup=4", "conda-build>=26.3"]
        ```
        """),
    )

    shellcheck: Optional[Union[ShellCheck, Nullable]] = Field(
        default_factory=lambda: {"enabled": False},
        description=cleandoc("""
        Shell scripts used for builds or activation scripts can be linted with
        shellcheck. This option can be used to enable shellcheck and configure
        its behavior. This is not enabled by default, but can be enabled like so:

        ```yaml
        shellcheck:
            enabled: True
        ```
        """),
    )

    skip_render: Optional[list[str]] = Field(
        default_factory=list,
        description=cleandoc("""
        This option specifies a list of files which `conda smithy` will skip rendering.
        This is useful for files that are not templates, but are still in the recipe
        directory. The default value is an empty list `[]`, which will consider that
        all files can be rendered. For example, if you want to skip rendering
        the `.gitignore` and `LICENSE.txt` files, you can add the following:

        ```yaml
        skip_render:
            - .gitignore
            - LICENSE.txt
        ```
        """),
    )

    templates: Optional[dict[str, str]] = Field(
        default_factory=dict,
        description=cleandoc("""
        This is mostly an internal field for specifying where template files reside.
        You shouldn't need to modify it.
        """),
    )

    test_on_native_only: Optional[bool] = Field(
        default=False,
        deprecated=True,
        description=cleandoc("""
        This was used for disabling testing for cross-compiling.

        ```warning
        This has been deprecated in favor of the top-level `test` field.
        It is now mapped to `test: native_and_emulated`.
        ```
        """),
    )

    test: Optional[Union[DefaultTestPlatforms, Nullable]] = Field(
        default=None,
        description=cleandoc("""
        This is used to configure on which platforms a recipe is tested.

        ```yaml
        test: native_and_emulated
        ```

        Will do testing only if the platform is native or if there is an emulator.

        ```yaml
        test: native
        ```

        Will do testing only if the platform is native.
        """),
    )

    trusted_publishers: Optional[list[TrustedPublisher]] = Field(
        default_factory=list,
        description=cleandoc("""
        CI jobs allowed to ask conda-forge to update this feedstock's version
        via conda-forge's trusted publishing. A job sends the identity token its
        provider issued it and the claims are checked against these entries, so
        no secret is held by either side. Only the version is under the
        requester's control; the sources come from the recipe as always.

        ```yaml
        trusted_publishers:
          - provider: github
            repository: DIRACGrid/DIRAC
            repository_owner_id: 694842
            workflow: deploy.yml
          - provider: gitlab
            url: https://gitlab.cern.ch
            project_path: lhcb-core/LbEnv
            namespace_id: 783
            ref_type: tag
            ref_protected: true
        ```
        """),
    )

    upload_on_branch: Optional[Union[str, Nullable]] = Field(
        default=None,
        exclude=True,  # Will not be rendered in the model dump
        description=cleandoc("""
        This parameter restricts uploading access on work from certain branches of the
        same repo. Only the branch listed in `upload_on_branch` will trigger uploading
        of packages to the target channel. The default is to skip this check if the key
        `upload_on_branch` is not in `conda-forge.yml`. To restrict uploads to the
        main branch:

        ```yaml
        upload_on_branch: main
        ```
        """),
    )

    config_version: Optional[str] = Field(
        default="2",
        description=cleandoc("""
        The conda-smithy config version to be used for conda_build_config.yaml
        files in recipe and conda-forge-pinning. This should not be manually modified.
        """),
    )

    exclusive_config_file: Optional[Union[str, Nullable]] = Field(
        default=None,
        exclude=True,  # Will not be rendered in the model dump
        description=cleandoc("""
        Exclusive conda-build config file to replace `conda-forge-pinning`.
        For advanced usage only.
        """),
    )

    compiler_stack: Optional[str] = Field(
        default="comp7",
        deprecated=True,
        description=cleandoc("""
        Compiler stack environment variable. This is used to specify the compiler
        stack to use for builds. Deprecated.

        ```yaml
        compiler_stack: comp7
        ```
        """),
    )

    min_py_ver: Optional[str] = Field(
        default="27",
        deprecated=True,
        description=cleandoc("""
        Minimum Python version. This is used to specify the minimum Python version
        to use for builds. Deprecated.

        ```yaml
        min_py_ver: 27
        ```
        """),
    )

    max_py_ver: Optional[str] = Field(
        default="37",
        deprecated=True,
        description=cleandoc("""
        Maximum Python version. This is used to specify the maximum Python version
        to use for builds. Deprecated.

        ```yaml
        max_py_ver: 37
        ```
        """),
    )

    min_r_ver: Optional[str] = Field(
        default="34",
        deprecated=True,
        description=cleandoc("""
        Minimum R version. This is used to specify the minimum R version to
        use for builds. Deprecated.

        ```yaml
        min_r_ver: 34
        ```
        """),
    )

    max_r_ver: Optional[str] = Field(
        default="34",
        deprecated=True,
        description=cleandoc("""
        Maximum R version. This is used to specify the maximum R version to use
        for builds. Deprecated.

        ```yaml
        max_r_ver: 34
        ```
        """),
    )

    private_upload: Optional[bool] = Field(
        default=False,
        description=cleandoc("""
        Whether to upload to a private channel.

        ```yaml
        private_upload: False
        ```
        """),
    )

    secrets: Optional[list[str]] = Field(
        default_factory=list,
        description=cleandoc("""
        List of secrets to be used in GitHub Actions.
        The default is an empty list and will not be used.
        """),
    )

    clone_depth: Optional[Union[int, Nullable]] = Field(
        default=None,
        description=cleandoc("""
        The depth of the git clone.
        """),
    )

    workflow_settings: Optional[WorkflowSettings] = Field(
        default_factory=WorkflowSettings,
        description=cleandoc("""
        Per-workflow settings.

        ```yaml
        workflow_settings:
          store_build_artifacts:
            # there can be at most one value for each workflow
            - provider: github_actions
              platform: linux_aarch64
              value: true
            - platform: [linux_64, win_64]  # OR
              value: true
        ```
        """),
    )
    ###################################
    ####       CI Providers        ####
    ###################################
    azure: Optional[AzureConfig] = Field(
        default_factory=AzureConfig,
        description=cleandoc("""
        Azure Pipelines CI settings. This is usually read-only and should not
        normally be manually modified. Tools like conda-smithy may modify this, as needed.
        For example:

        ```yaml
        azure:
            # flag for forcing the building all supported providers
            force: False
            # toggle for storing the conda build_artifacts directory (including the
            # built packages) as an Azure pipeline artifact that can be downloaded
            store_build_artifacts: False
            # limit the amount of CI jobs running concurrently at a given time
            # each OS will get its proportional share of the configured value
            max_parallel: 25
        ```

        Freeing up disk space before a build is no longer configured here. Use the
        top-level `workflow_settings.free_disk_space` option instead, which accepts
        `skip` (default), `quick` or `max`.

        Below is an example configuration for setting up a self-hosted Azure agent for Linux:

        ```yaml
        azure:
            settings_linux:
                pool:
                    name: your_local_pool_name
                    demands:
                        - some_key -equals some_value
                workspace:
                    clean: all
                strategy:
                    maxParallel: 1
        ```

        Below is an example configuration for adding a swapfile on an Azure agent for Linux and Windows:

        ```yaml
        azure:
            settings_linux:
                swapfile_size: 10GiB
            settings_win:
                variables:
                    SET_PAGEFILE: 'True'
        ```

        If you need more space on Windows, you can use `C:` at the cost of IO performance:

        ```yaml
        azure:
            settings_win:
                variables:
                    CONDA_BLD_PATH: "C:\\bld"
                    MINIFORGE_HOME: "C:\\Miniforge"
        ```
        """),
    )

    github_actions: Optional[GithubActionsConfig] = Field(
        default_factory=GithubActionsConfig,
        description=cleandoc("""
        GitHub Actions CI settings. This is usually read-only and should not normally be
        manually modified. Tools like conda-smithy may modify this, as needed.
        """),
    )

    ###################################
    ####       Deprecated          ####
    ###################################

    # Deprecated values, only present for validation, will not show up in
    # the model dump due to exclude=True. Keep them in alphabetical order.

    appveyor: Optional[dict[str, Any]] = Field(
        default_factory=dict,
        exclude=True,
        deprecated=True,
        description=cleandoc("""
        AppVeyor settings. AppVeyor is no longer supported by conda-smithy, so this
        setting has no effect and can be removed.
        """),
    )

    build_with_mambabuild: Optional[bool] = Field(
        default=True,
        exclude=True,
        deprecated=True,
        description=cleandoc("""
        build_with_mambabuild is deprecated, use `conda_build_tool` instead.
        """),
    )

    circle: Optional[dict[str, Any]] = Field(
        default_factory=dict,
        exclude=True,
        deprecated=True,
        description=cleandoc("""
        CircleCI settings. CircleCI is no longer supported by conda-smithy, so this
        setting has no effect and can be removed.
        """),
    )

    drone: Optional[dict[str, str]] = Field(
        default_factory=dict,
        exclude=True,
        deprecated=True,
        description=cleandoc("""
        Drone CI settings. Drone CI is no longer supported by conda-smithy, so this
        setting has no effect and can be removed.
        """),
    )

    idle_timeout_minutes: Optional[Union[int, Nullable]] = Field(
        default=None,
        exclude=True,
        deprecated=True,
        description=cleandoc("""
        Configurable idle timeout. Used for packages that don't have chatty enough
        builds. It only applied to CircleCI and Travis CI, which are no longer
        supported by conda-smithy, so this setting has no effect and can be removed.
        """),
    )

    matrix: Optional[dict[str, Any]] = Field(
        default_factory=dict,
        exclude=True,
        deprecated=True,
        description=cleandoc("""
        Build matrices were used to specify a set of build configurations to run for each
        package pinned dependency. This has been deprecated in favor of the `provider` field.
        More information can be found in the
        [Build Matrices](/docs/maintainer/knowledge_base/#build-matrices) section of the
        conda-forge docs.
        """),
    )

    travis: Optional[dict[str, Any]] = Field(
        default_factory=dict,
        exclude=True,
        deprecated=True,
        description=cleandoc("""
        Travis CI settings. Travis CI is no longer supported by conda-smithy, so this
        setting has no effect and can be removed.
        """),
    )

    woodpecker: Optional[dict[str, str]] = Field(
        default_factory=dict,
        exclude=True,
        deprecated=True,
        description=cleandoc("""
        Woodpecker CI settings. Woodpecker CI is no longer supported by conda-smithy, so this
        setting has no effect and can be removed.
        """),
    )


if __name__ == "__main__":
    # This is used to generate the model dump for conda-smithy internal use
    # and for documentation purposes.
    # Run this code via `python -m conda_smithy.schema`

    model = ConfigModel()

    with CONDA_FORGE_YAML_SCHEMA_FILE.open(mode="w+", encoding="utf-8") as f:
        obj = model.model_json_schema()
        f.write(json.dumps(obj, indent=2))
        f.write("\n")

    with CONDA_FORGE_YAML_DEFAULTS_FILE.open(mode="w+", encoding="utf-8") as f:
        f.write(yaml.dump(model.model_dump(by_alias=True), indent=2))
