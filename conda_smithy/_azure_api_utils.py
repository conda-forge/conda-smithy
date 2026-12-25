"""
Helpers to manage feedstock build definitions on Azure Pipelines.

This module talks to the Azure DevOps REST API directly with ``requests``.
Objects returned by the API (build definitions, queues, service endpoints,
...) are plain JSON dictionaries, as documented in
https://learn.microsoft.com/en-us/rest/api/azure/devops/

It replaced the deprecated, ``vsts``-based ``conda_smithy.azure_ci_utils``.
It is designed after it, matching all functions whenever possible.
"""

import os
import warnings
from typing import Any, Optional

import requests

from conda_smithy.azure_defaults import (
    AZURE_DEFAULT_ORG,
    AZURE_DEFAULT_PROJECT_NAME,
)
from conda_smithy.utils import file_permissions

AZURE_API_VERSION = "7.1"
AZURE_API_TIMEOUT = 60

JSONDict = dict[str, Any]


class AzureAPIError(RuntimeError):
    """Raised when the Azure DevOps REST API returns an error."""


class AzureConfig:
    _default_org = AZURE_DEFAULT_ORG
    _default_project_name = AZURE_DEFAULT_PROJECT_NAME

    def __init__(self, org_or_user=None, project_name=None, team_instance=None):
        self.org_or_user = org_or_user or os.getenv(
            "AZURE_ORG_OR_USER", self._default_org
        )
        # This will only need to be changed if you need to point to a non-standard azure
        # instance.
        self.instance_base_url = team_instance or os.getenv(
            "AZURE_INSTANCE", f"https://dev.azure.com/{self.org_or_user}"
        )
        self.project_name = project_name or os.getenv(
            "AZURE_PROJECT_NAME", self._default_project_name
        )

        try:
            azure_token_path = os.path.expanduser("~/.conda-smithy/azure.token")
            if file_permissions(azure_token_path) != "0o600":
                raise ValueError("Incorrect permissions")
            with open(azure_token_path) as fh:
                self.token = fh.read().strip()
            if not self.token:
                raise ValueError()
        except (OSError, ValueError):
            print(
                "No azure token. Create a token and\n"
                "put it in ~/.conda-smithy/azure.token"
                "with chmod 600."
            )
            self.token = None

        # By default for now don't report on the build information back to github
        self.azure_report_build_status = os.getenv("AZURE_REPORT_BUILD_STATUS", "true")

    @property
    def credentials(self) -> Optional[tuple[str, str]]:
        """Basic auth credentials for ``requests`` (PAT with an empty username)."""
        if self.token:
            return ("", self.token)
        else:
            warnings.warn("No token available.  No modifications will be possible!")
            return None

    @property
    def session(self) -> requests.Session:
        """A ``requests`` session authenticated against the Azure DevOps REST API."""
        session = requests.Session()
        session.auth = self.credentials
        session.headers["Accept"] = "application/json"
        return session


default_config = AzureConfig()


class AzureClient:
    """Minimal client for the parts of the Azure DevOps REST API used by smithy."""

    def __init__(self, config: AzureConfig = default_config):
        self.config = config
        self._session = config.session

    def _request(
        self,
        method: str,
        project: str,
        route: str,
        params: Optional[dict] = None,
        json: Optional[JSONDict] = None,
    ) -> Any:
        url = f"{self.config.instance_base_url.rstrip('/')}/{project}/_apis/{route}"
        params = {k: v for k, v in (params or {}).items() if v is not None}
        params["api-version"] = AZURE_API_VERSION
        response = self._session.request(
            method, url, params=params, json=json, timeout=AZURE_API_TIMEOUT
        )
        if not response.ok:
            # Only report the server-side message: never echo the request body
            # since it may contain secrets.
            try:
                message = response.json().get("message", response.reason)
            except ValueError:
                message = response.reason
            raise AzureAPIError(
                f"Azure API request {method} {route} failed with "
                f"status {response.status_code}: {message}"
            )
        if not response.content:
            return None
        return response.json()

    def _list(self, project: str, route: str, params: Optional[dict] = None):
        return self._request("GET", project, route, params=params)["value"]

    # service endpoints
    def get_service_endpoints(self, project: str, type: Optional[str] = None):
        return self._list(project, "serviceendpoint/endpoints", {"type": type})

    # agent queues
    def get_agent_queues(self, project: str) -> list[JSONDict]:
        return self._list(project, "distributedtask/queues")

    # source providers
    def list_repositories(
        self,
        project: str,
        provider_name: str,
        service_endpoint_id: Optional[str] = None,
        repository: Optional[str] = None,
    ) -> JSONDict:
        return self._request(
            "GET",
            project,
            f"sourceProviders/{provider_name}/repositories",
            params={
                "serviceEndpointId": service_endpoint_id,
                "repository": repository,
            },
        )

    # build definitions
    def get_definitions(
        self, project: str, name: Optional[str] = None
    ) -> list[JSONDict]:
        return self._list(project, "build/definitions", {"name": name})

    def get_definition(self, definition_id: int, project: str) -> JSONDict:
        return self._request("GET", project, f"build/definitions/{definition_id}")

    def create_definition(self, definition: JSONDict, project: str) -> JSONDict:
        return self._request("POST", project, "build/definitions", json=definition)

    def update_definition(
        self, definition: JSONDict, definition_id: int, project: str
    ) -> JSONDict:
        return self._request(
            "PUT", project, f"build/definitions/{definition_id}", json=definition
        )


def build_client(config: AzureConfig = default_config) -> AzureClient:
    return AzureClient(config)


def get_service_endpoint(config: AzureConfig = default_config) -> JSONDict:
    endpoints = build_client(config).get_service_endpoints(
        project=config.project_name, type="GitHub"
    )
    for service_endpoint in endpoints:
        if service_endpoint["name"] == config.org_or_user:
            return service_endpoint
    else:
        raise KeyError("Service endpoint not found")


def get_queues(config: AzureConfig = default_config) -> list[JSONDict]:
    return build_client(config).get_agent_queues(config.project_name)


def get_default_queue(config: AzureConfig = default_config) -> JSONDict:
    for q in get_queues(config):
        if q["name"] == "Default":
            return q
    else:
        raise ValueError("Default queue not found")


def get_repo_reference(config: AzureConfig, github_org, repo_name) -> JSONDict:
    service_endpoint = get_service_endpoint(config)
    repos = build_client(config).list_repositories(
        project=config.project_name,
        provider_name="github",
        repository=f"{github_org}/{repo_name}",
        service_endpoint_id=service_endpoint["id"],
    )
    return repos["repositories"][0]


def secret_variable(value: str) -> JSONDict:
    """A build definition variable holding a secret."""
    return {"allowOverride": False, "isSecret": True, "value": value}


def get_definition_variables(definition: JSONDict) -> dict[str, JSONDict]:
    """Return the variables of an existing build definition.

    Azure never returns the values of secret variables. Drop the empty
    ``value`` fields so that sending the variables back does not clear them.
    """
    return {
        name: {k: v for k, v in (variable or {}).items() if v is not None}
        for name, variable in (definition.get("variables") or {}).items()
    }


def get_default_build_definition(
    github_org,
    repo_name,
    config: AzureConfig = default_config,
    **kwargs,
) -> JSONDict:
    """Build the definition for a feedstock.

    Extra keyword arguments (e.g. ``variables``, ``id``, ``revision``) are added
    as top-level fields of the definition.
    """
    source_repo = get_repo_reference(config, github_org, repo_name)

    properties = dict(source_repo.get("properties") or {})
    properties.update(
        {
            "cleanOptions": "0",
            "skipSyncSource": "false",
            "gitLfsSupport": "false",
            "checkoutNestedSubmodules": "false",
            "labelSources": "0",
            "fetchDepth": "0",
            "labelSourcesFormat": "$(build.buildNumber)",
            "reportBuildStatus": config.azure_report_build_status,
        }
    )
    repository = {
        "type": "GitHub",
        "id": source_repo["id"],
        "name": properties["fullName"],
        "url": properties["cloneUrl"],
        "defaultBranch": source_repo.get("defaultBranch"),
        "properties": properties,
        # this is a string in the API so that it can reference variables
        "clean": "false",
    }

    queues = get_queues(config)
    default_queue = get_default_queue(config)
    service_endpoint = get_service_endpoint(config)

    build_definition = {
        "process": {
            "type": 2,
            # These might be optional;
            "resources": {
                "queues": [{"id": q["id"], "alias": q["name"]} for q in queues],
                "endpoints": [
                    {"id": service_endpoint["id"], "alias": service_endpoint["name"]}
                ],
            },
            "yamlFilename": "/azure-pipelines.yml",
        },
        # queue works
        "queue": default_queue,
        # now onto this
        "repository": repository,
        "name": repo_name,
        # configure trigger for our builds.
        "triggers": [
            {
                "branchFilters": ["+*"],
                "forks": {"enabled": True, "allowSecrets": False},
                "pathFilters": [],
                "isCommentRequiredForPullRequest": False,
                "triggerType": "pullRequest",
            },
            {
                "branchFilters": ["+*"],
                "pathFilters": [],
                "batchChanges": False,
                "maxConcurrentBuildsPerBranch": 1,
                "pollingInterval": 0,
                "triggerType": "continuousIntegration",
            },
        ],
        "type": "build",
    }
    build_definition.update(kwargs)

    return build_definition


def get_existing_definition(
    repo_name: str, config: AzureConfig = default_config
) -> Optional[JSONDict]:
    """Return the full build definition registered for ``repo_name``, if any."""
    bclient = build_client(config)
    existing_definitions = bclient.get_definitions(
        project=config.project_name, name=repo_name
    )
    if not existing_definitions:
        return None
    assert len(existing_definitions) == 1
    return bclient.get_definition(
        existing_definitions[0]["id"], project=config.project_name
    )


def update_definition_variables(
    github_org: str,
    repo_name: str,
    variables: dict[str, JSONDict],
    existing_definition: JSONDict,
    config: AzureConfig = default_config,
) -> JSONDict:
    """Reset the build definition of a feedstock to the defaults, with ``variables``."""
    build_definition = get_default_build_definition(
        github_org,
        repo_name,
        config=config,
        variables=variables,
        id=existing_definition["id"],
        revision=existing_definition["revision"],
    )
    return build_client(config).update_definition(
        definition=build_definition,
        definition_id=existing_definition["id"],
        project=existing_definition["project"]["name"],
    )


def register_repo(github_org, repo_name, config: AzureConfig = default_config):
    bclient = build_client(config)
    build_definition = get_default_build_definition(
        github_org,
        repo_name,
        config=config,
    )

    # clean up existing builds for the same feedstock if present
    existing_definitions = bclient.get_definitions(
        project=config.project_name, name=repo_name
    )
    if existing_definitions:
        assert len(existing_definitions) == 1
        ed = existing_definitions[0]
        build_definition["id"] = ed["id"]
        build_definition["revision"] = ed["revision"]
        bclient.update_definition(
            definition=build_definition,
            definition_id=ed["id"],
            project=ed["project"]["name"],
        )
    else:
        bclient.create_definition(
            definition=build_definition, project=config.project_name
        )


def repo_registered(
    github_org: str, repo_name: str, config: AzureConfig = default_config
) -> bool:
    existing_definitions = build_client(config).get_definitions(
        project=config.project_name, name=repo_name
    )
    return bool(existing_definitions)


def enable_reporting(repo, config: AzureConfig = default_config) -> None:
    bdef = get_existing_definition(repo, config)
    if bdef is None:
        raise RuntimeError(f"{repo} is not registered on azure CI!")
    bdef["repository"]["properties"]["reportBuildStatus"] = "true"
    build_client(config).update_definition(bdef, bdef["id"], bdef["project"]["name"])


def get_build_id(repo, config: AzureConfig = default_config) -> dict:
    """Get the necessary build information to persist in the config file to allow rendering
    of badges.
    This is needed by non-conda-forge use cases"""
    bdef = get_existing_definition(repo, config)
    if bdef is None:
        raise RuntimeError(f"{repo} is not registered on azure CI!")

    return dict(
        user_or_org=config.org_or_user,
        project_name=config.project_name,
        build_id=bdef["id"],
        project_id=bdef["project"]["id"],
    )
