import copy
import importlib
import json
import sys
from unittest import mock

import pytest

from conda_smithy import _azure_api_utils as azure_api_utils
from conda_smithy.anaconda_token_rotation import rotate_token_in_azure
from conda_smithy.feedstock_tokens import add_feedstock_token_to_azure

ORG = "conda-forge"
PROJECT = "feedstock-builds"
BASE = f"https://dev.azure.com/{ORG}/{PROJECT}/_apis"


class FakeResponse:
    def __init__(self, status_code=200, payload=None, reason="OK"):
        self.status_code = status_code
        self.reason = reason
        self._payload = payload
        self.content = b"" if payload is None else json.dumps(payload).encode()

    @property
    def ok(self):
        return self.status_code < 400

    def json(self):
        if self._payload is None:
            raise ValueError("no content")
        return self._payload


class FakeAzure:
    """A tiny in-memory stand-in for the Azure DevOps REST API."""

    def __init__(self, definitions=None):
        self.calls = []
        self.definitions = {d["id"]: d for d in (definitions or [])}

    def request(self, method, url, params=None, json=None, timeout=None):
        params = params or {}
        json = json or {}
        assert params["api-version"] == azure_api_utils.AZURE_API_VERSION
        assert timeout
        self.calls.append((method, url, params, copy.deepcopy(json)))
        route = url[len(BASE) + 1 :]

        if (method, route) == ("GET", "serviceendpoint/endpoints"):
            assert params["type"] == "GitHub"
            return FakeResponse(
                payload={
                    "count": 2,
                    "value": [
                        {"id": "se-other", "name": "someone-else"},
                        {"id": "se-cf", "name": ORG},
                    ],
                }
            )
        if (method, route) == ("GET", "distributedtask/queues"):
            return FakeResponse(
                payload={
                    "count": 2,
                    "value": [
                        {"id": 1, "name": "Hosted", "pool": {"id": 10}},
                        {"id": 2, "name": "Default", "pool": {"id": 20}},
                    ],
                }
            )
        if (method, route) == ("GET", "sourceProviders/github/repositories"):
            assert params["serviceEndpointId"] == "se-cf"
            full_name = params["repository"]
            return FakeResponse(
                payload={
                    "repositories": [
                        {
                            "id": full_name,
                            "name": full_name.split("/")[1],
                            "defaultBranch": "main",
                            "sourceProviderName": "GitHub",
                            "url": f"https://github.com/{full_name}",
                            "properties": {
                                "fullName": full_name,
                                "cloneUrl": f"https://github.com/{full_name}.git",
                                "apiUrl": f"https://api.github.com/repos/{full_name}",
                            },
                        }
                    ]
                }
            )
        if (method, route) == ("GET", "build/definitions"):
            refs = [
                {k: d[k] for k in ("id", "name", "revision", "project")}
                for d in self.definitions.values()
                if d["name"] == params.get("name")
            ]
            return FakeResponse(payload={"count": len(refs), "value": refs})
        if method == "GET" and route.startswith("build/definitions/"):
            def_id = int(route.rsplit("/", 1)[1])
            return FakeResponse(payload=copy.deepcopy(self.definitions[def_id]))
        if (method, route) == ("POST", "build/definitions"):
            new = dict(json, id=99, revision=1, project={"id": "p1", "name": PROJECT})
            self.definitions[99] = new
            return FakeResponse(payload=new)
        if method == "PUT" and route.startswith("build/definitions/"):
            def_id = int(route.rsplit("/", 1)[1])
            if json.get("revision") != self.definitions[def_id]["revision"]:
                return FakeResponse(
                    409, {"message": "revision mismatch"}, reason="Conflict"
                )
            self.definitions[def_id] = dict(
                json,
                revision=json["revision"] + 1,
                project=self.definitions[def_id]["project"],
            )
            return FakeResponse(payload=self.definitions[def_id])
        raise AssertionError(f"unexpected request {method} {url}")

    def writes(self):
        return [c for c in self.calls if c[0] in ("POST", "PUT")]


def existing_definition(name="foo-feedstock", variables=None):
    return {
        "id": 7,
        "name": name,
        "revision": 3,
        "project": {"id": "p1", "name": PROJECT},
        "repository": {"properties": {"reportBuildStatus": "false"}},
        "variables": variables,
        "_links": {"self": {"href": "https://example.invalid"}},
    }


@pytest.fixture
def config():
    with (
        mock.patch(
            "conda_smithy._azure_api_utils.file_permissions", return_value="0o600"
        ),
        mock.patch("builtins.open", mock.mock_open(read_data="the-pat\n")),
    ):
        cfg = azure_api_utils.AzureConfig(org_or_user=ORG, project_name=PROJECT)
    assert cfg.token == "the-pat"
    return cfg


@pytest.fixture
def fake_azure(config):
    fake = FakeAzure()
    with (
        mock.patch.object(azure_api_utils, "default_config", config),
        mock.patch("requests.Session.request", side_effect=fake.request),
    ):
        yield fake


def test_session_uses_pat_basic_auth(config):
    assert config.credentials == ("", "the-pat")
    session = config.session
    assert session.auth == ("", "the-pat")
    assert session.headers["Accept"] == "application/json"


def test_no_token_warns():
    with mock.patch(
        "conda_smithy._azure_api_utils.file_permissions", side_effect=OSError
    ):
        cfg = azure_api_utils.AzureConfig(org_or_user=ORG, project_name=PROJECT)
    assert cfg.token is None
    with pytest.warns(UserWarning, match="No token available"):
        assert cfg.session.auth is None


def test_default_build_definition(fake_azure, config):
    bdef = azure_api_utils.get_default_build_definition(
        ORG, "foo-feedstock", config=config, id=7, revision=3
    )
    repo = bdef["repository"]
    assert repo["type"] == "GitHub"
    assert repo["id"] == f"{ORG}/foo-feedstock"
    assert repo["name"] == f"{ORG}/foo-feedstock"
    assert repo["url"] == f"https://github.com/{ORG}/foo-feedstock.git"
    assert repo["defaultBranch"] == "main"
    assert repo["clean"] == "false"
    # properties from the source provider are kept...
    assert repo["properties"]["apiUrl"].startswith("https://api.github.com")
    # ... and ours are added
    assert repo["properties"]["reportBuildStatus"] == "true"
    assert repo["properties"]["fetchDepth"] == "0"

    assert bdef["name"] == "foo-feedstock"
    assert bdef["type"] == "build"
    assert bdef["queue"]["name"] == "Default"
    assert bdef["process"]["yamlFilename"] == "/azure-pipelines.yml"
    assert bdef["process"]["resources"] == {
        "queues": [{"id": 1, "alias": "Hosted"}, {"id": 2, "alias": "Default"}],
        "endpoints": [{"id": "se-cf", "alias": ORG}],
    }
    pr_trigger = bdef["triggers"][0]
    assert pr_trigger["triggerType"] == "pullRequest"
    assert pr_trigger["forks"] == {"enabled": True, "allowSecrets": False}
    assert bdef["id"] == 7
    assert bdef["revision"] == 3
    assert "variables" not in bdef
    assert fake_azure.writes() == []


def test_missing_service_endpoint(fake_azure, config):
    config.org_or_user = "not-there"
    with pytest.raises(KeyError, match="Service endpoint not found"):
        azure_api_utils.get_service_endpoint(config)


def test_register_new_repo(fake_azure, config):
    assert not azure_api_utils.repo_registered(ORG, "foo-feedstock", config)
    azure_api_utils.register_repo(ORG, "foo-feedstock", config)

    ((method, url, _, body),) = fake_azure.writes()
    assert (method, url) == ("POST", f"{BASE}/build/definitions")
    assert body["name"] == "foo-feedstock"
    assert "id" not in body
    assert azure_api_utils.repo_registered(ORG, "foo-feedstock", config)


def test_register_existing_repo(fake_azure, config):
    fake_azure.definitions[7] = existing_definition()
    azure_api_utils.register_repo(ORG, "foo-feedstock", config)

    ((method, url, _, body),) = fake_azure.writes()
    assert (method, url) == ("PUT", f"{BASE}/build/definitions/7")
    assert body["id"] == 7
    assert body["revision"] == 3


def test_enable_reporting(fake_azure, config):
    fake_azure.definitions[7] = existing_definition()
    azure_api_utils.enable_reporting("foo-feedstock", config)

    ((method, url, _, body),) = fake_azure.writes()
    assert (method, url) == ("PUT", f"{BASE}/build/definitions/7")
    assert body["repository"]["properties"]["reportBuildStatus"] == "true"
    # the rest of the definition is sent back untouched
    assert body["_links"] == existing_definition()["_links"]


def test_get_build_id(fake_azure, config):
    fake_azure.definitions[7] = existing_definition()
    assert azure_api_utils.get_build_id("foo-feedstock", config) == {
        "user_or_org": ORG,
        "project_name": PROJECT,
        "build_id": 7,
        "project_id": "p1",
    }


def test_get_build_id_not_registered(fake_azure, config):
    with pytest.raises(RuntimeError, match="not registered"):
        azure_api_utils.get_build_id("foo-feedstock", config)


def test_api_error_does_not_leak_body(fake_azure, config):
    client = azure_api_utils.AzureClient(config)
    fake_azure.definitions[7] = existing_definition()
    with pytest.raises(azure_api_utils.AzureAPIError) as exc:
        client.update_definition(
            {"revision": 1, "variables": {"X": {"value": "s3cret"}}}, 7, PROJECT
        )
    assert "409" in str(exc.value)
    assert "revision mismatch" in str(exc.value)
    assert "s3cret" not in str(exc.value)


@pytest.mark.parametrize("clobber", [True, False])
@pytest.mark.parametrize("has_token", [True, False])
def test_add_feedstock_token_to_azure(fake_azure, clobber, has_token):
    # Azure does not return the values of secret variables
    variables = {"OTHER": {"isSecret": True, "value": None, "allowOverride": False}}
    if has_token:
        variables["FEEDSTOCK_TOKEN"] = {"isSecret": True, "value": None}
    fake_azure.definitions[7] = existing_definition(variables=variables)

    add_feedstock_token_to_azure(ORG, "foo-feedstock", "tok", clobber)

    writes = fake_azure.writes()
    if has_token and not clobber:
        assert writes == []
        return

    ((method, url, _, body),) = writes
    assert (method, url) == ("PUT", f"{BASE}/build/definitions/7")
    assert body["id"] == 7
    assert body["revision"] == 3
    assert body["variables"] == {
        "OTHER": {"isSecret": True, "allowOverride": False},
        "FEEDSTOCK_TOKEN": {"isSecret": True, "allowOverride": False, "value": "tok"},
    }


def test_add_feedstock_token_to_azure_not_registered(fake_azure):
    with pytest.raises(RuntimeError, match="not already registerd"):
        add_feedstock_token_to_azure(ORG, "foo-feedstock", "tok", True)


@pytest.mark.parametrize("variables", [None, {}, {"BINSTAR_TOKEN": {"isSecret": True}}])
def test_rotate_token_in_azure(fake_azure, variables):
    fake_azure.definitions[7] = existing_definition(variables=variables)

    rotate_token_in_azure(ORG, "foo-feedstock", "new-tok", "BINSTAR_TOKEN")

    ((method, url, _, body),) = fake_azure.writes()
    assert (method, url) == ("PUT", f"{BASE}/build/definitions/7")
    assert body["variables"] == {
        "BINSTAR_TOKEN": {"isSecret": True, "allowOverride": False, "value": "new-tok"}
    }


def test_rotate_token_in_azure_not_registered(fake_azure):
    with pytest.raises(RuntimeError, match="not already registerd"):
        rotate_token_in_azure(ORG, "foo-feedstock", "new-tok", "BINSTAR_TOKEN")


def test_new_module_does_not_import_vsts(fake_azure, config):
    fake_azure.definitions[7] = existing_definition()
    with mock.patch.dict("sys.modules", {"vsts": None, "msrest": None}):
        azure_api_utils.register_repo(ORG, "foo-feedstock", config)
        azure_api_utils.enable_reporting("foo-feedstock", config)
        azure_api_utils.get_build_id("foo-feedstock", config)
        rotate_token_in_azure(ORG, "foo-feedstock", "new-tok", "BINSTAR_TOKEN")
        add_feedstock_token_to_azure(ORG, "foo-feedstock", "tok", True)


def test_azure_ci_utils_is_deprecated():
    pytest.importorskip("vsts.build.v4_1.build_client")
    with mock.patch.dict("sys.modules"):
        sys.modules.pop("conda_smithy.azure_ci_utils", None)
        with pytest.deprecated_call(match="conda_smithy.azure_ci_utils is"):
            importlib.import_module("conda_smithy.azure_ci_utils")
