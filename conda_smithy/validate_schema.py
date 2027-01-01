from __future__ import annotations

import json
import os
from collections.abc import Generator
from pathlib import Path

import requests
from jsonschema import Draft202012Validator, validators
from jsonschema.exceptions import ValidationError
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from conda_smithy.deprecations import deprecated
from conda_smithy.linter import messages as msg
from conda_smithy.linter.messages.base import LinterMessage

CONDA_FORGE_YAML_DEFAULTS_FILE = (
    Path(__file__).resolve().parent / "data" / "conda-forge.yml"
)

CONDA_FORGE_YAML_SCHEMA_FILE = (
    Path(__file__).resolve().parent / "data" / "conda-forge.json"
)


@deprecated(
    "2026.12",
    "2027.3",
    addendum="Internal class",
)
class DeprecatedValidator:
    def __init__(self):
        self.hints: list[str] = []

    def __call__(self, validator, value, instance, schema):
        if value and instance is not None:
            self.hints.append(
                f"'{schema['title']}' is deprecated.\n{schema['description']}"
            )


class _DeprecatedValidator:
    def __init__(self):
        self.deprecations: set[tuple[str, str]] = set()

    def __call__(self, validator, value, instance, schema):
        # NB: We can't yield exceptions here. Even if we were to use a subclass
        # that would make them distinct from actual validation errors, they
        # would be collapsed under oneOf/anyOf validation errors.
        if value and instance is not None:
            self.deprecations.add((schema["title"], schema["description"]))


def get_validator_class(deprecated_validator):
    all_validators = dict(Draft202012Validator.VALIDATORS)
    all_validators["deprecated"] = deprecated_validator

    return validators.create(
        meta_schema=Draft202012Validator.META_SCHEMA, validators=all_validators
    )


def _validate_json_schema(
    config,
    schema_file: str | Path | None = None,
) -> Generator[LinterMessage]:
    # Validate the merged configuration against a JSON schema
    if not schema_file:
        schema_file = CONDA_FORGE_YAML_SCHEMA_FILE

    with open(schema_file, encoding="utf-8") as fh:
        _json_schema = json.loads(fh.read())

    def _get_json_schema(uri: str):
        if uri.startswith("file://"):
            assert Path(uri[7:]).is_file()
            val = json.loads(Path(uri[7:]).read_text(encoding="utf-8"))
        else:
            response = requests.get(uri)
            response.raise_for_status()
            val = response.json()

        return Resource.from_contents(val, default_specification=DRAFT202012)

    # allow the URI to be set dynamically
    if "CONDA_SMITHY_BOT_SCHEMA_URI" in os.environ:
        _json_schema["properties"]["bot"]["$ref"] = os.environ[
            "CONDA_SMITHY_BOT_SCHEMA_URI"
        ]

    deprecated_validator = _DeprecatedValidator()
    validator = get_validator_class(deprecated_validator)(
        _json_schema, registry=Registry(retrieve=_get_json_schema)
    )
    for validation_error in validator.iter_errors(config):
        yield msg.fc.SchemaValidationError(
            filename="conda-forge.yml",
            help_url="https://conda-forge.org/docs/maintainer/conda_forge_yml",
            error=validation_error,
        )
    for title, description in sorted(deprecated_validator.deprecations):
        yield msg.fc.SchemaDeprecatedKey(
            filename="conda-forge.yml",
            help_url="https://conda-forge.org/docs/maintainer/conda_forge_yml",
            title=title,
            description=description,
        )


@deprecated(
    "2026.12",
    "2027.3",
    addendum="Internal function.",
)
def validate_json_schema(
    config,
    schema_file: str | Path | None = None,
) -> tuple[list[ValidationError], list[str]]:
    errors = []
    hints = []

    for lint in _validate_json_schema(config, schema_file):
        if isinstance(lint, msg.fc.SchemaValidationError):
            errors.append(lint.error)
        elif isinstance(lint, msg.fc.SchemaDeprecatedKey):
            hints.append(str(lint))
        else:
            assert False, "unexpected result from _validate_json_schema()"

    return errors, hints
