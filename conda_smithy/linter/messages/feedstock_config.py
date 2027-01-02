"""
Messages concerning feedstock configuration (`conda-forge.yml`)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from inspect import cleandoc
from textwrap import indent
from typing import TYPE_CHECKING

import jsonschema.exceptions

from conda_smithy.linter.messages.base import LinterMessage

if TYPE_CHECKING:
    from typing import Any

CATEGORIES = {
    "FC": "Feedstock configuration in `conda-forge.yml`",
}


@dataclass(kw_only=True)
class _CondaForgeYmlMessage:
    """
    A message concerning conda-forge.yml files
    """

    path: str = "conda-forge.yml"


@dataclass(kw_only=True)
class NoDuplicateKeys(LinterMessage, _CondaForgeYmlMessage):
    """
    `conda-forge.yml` must not contain duplicate keys.
    """

    kind = "lint"
    identifier = "FC-001"
    added_in = "<3.56"
    message = "The ``conda-forge.yml`` file is not allowed to have duplicate keys."


@dataclass(kw_only=True)
class OsVersionLower(LinterMessage, _CondaForgeYmlMessage):
    """
    The feedstock has been configured to use an older `os_version` value in `conda-forge.yml`.
    Usually this is needed for _newer_ versions of the Linux image (e.g. opt-in early for
    `alma10` while the default is still `alma9`). In most cases, an older version probably
    means that the override was not updated when the default value caught up.
    """

    kind = "hint"
    identifier = "FC-002"
    added_in = "<3.56"
    message = (
        "The feedstock is lowering the image versions for one or more platforms: ${platforms} "
        "(the default is ${default}). Unless you are in the very rare case of repackaging binary "
        "artifacts, consider removing these overrides from conda-forge.yml "
        "in the top feedstock directory."
    )
    platforms: dict[str, str]
    default: str
    skippable = True


@dataclass(kw_only=True)
class LegacyLinterSkip(LinterMessage, _CondaForgeYmlMessage):
    """The `linter.skip` list is using a legacy value."""

    kind = "hint"
    identifier = "FC-003"
    added_in = "2026.12"
    message = (
        "The `linter.skip` list includes a legacy value: ${legacy_value}. "
        "Replace it with: ${replacement}."
    )
    legacy_value: str
    replacement: list[str]


@dataclass(kw_only=True)
class SchemaValidationError(LinterMessage, _CondaForgeYmlMessage):
    """The document failed validaton."""

    kind = "lint"
    identifier = "FC-004"
    added_in = "2026.12"
    message = "${filename} failed schema validation: ${error}"
    filename: str
    help_url: str
    error: jsonschema.exceptions.ValidationError

    def _render_attributes(self) -> dict[str, str]:
        """Use the data on the validation error to generate improved reporting.

        If available, get the help URL from the first level of the JSON path:

            $(.top_level_key.2nd_level_key)
        """
        help_url = self.help_url
        path = self.error.json_path.split(".")
        descriptionless_schema = {}
        subschema_text = ""

        if self.error.schema:
            descriptionless_schema = {
                k: v for (k, v) in self.error.schema.items() if k != "description"
            }

        if len(path) > 1:
            help_url += f"""/#{path[1].split("[")[0].replace("_", "-")}"""
            subschema_text = json.dumps(descriptionless_schema, indent=2)

        return {
            "filename": self.filename,
            "error": cleandoc(f"""
                [`{self.error.json_path}`]({help_url}) `=` `{self.error.instance}`.
{indent(self.error.message, " " * 20 + "> ")}
                    <details>
                    <summary>Schema</summary>

                    ```json
{indent(subschema_text, " " * 20)}
                    ```

                    </details>
                """),
        }

    def as_json(self) -> dict[str, Any]:
        ret = super().as_json()
        # Convert ValidationError to JSON
        ret["data"]["error"] = {
            "instance": self.error.instance,
            "message": self.error.message,
            "path": list(self.error.path),
            "schema": self.error.schema,
            "schema_path": list(self.error.schema_path),
            "validator": self.error.validator,
        }
        return ret


@dataclass(kw_only=True)
class SchemaDeprecatedKey(LinterMessage, _CondaForgeYmlMessage):
    """The document uses a deprecated key."""

    kind = "hint"
    identifier = "FC-005"
    added_in = "2026.12"
    message = "${filename}: '${title}' is deprecated.\n${description}"
    filename: str
    help_url: str
    title: str
    description: str

    def _render_attributes(self) -> dict[str, str]:
        return {
            "filename": self.filename,
            "title": self.title,
            "description": indent(self.description, "    "),
        }
