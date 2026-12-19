"""
Messages concerning feedstock configuration (`conda-forge.yml`)
"""

from dataclasses import dataclass

import jsonschema.exceptions

from conda_smithy.linter.messages.base import LinterMessage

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


@dataclass(kw_only=True)
class SchemaValidationHint(LinterMessage, _CondaForgeYmlMessage):
    """The document validaton triggered hints."""

    kind = "hint"
    identifier = "FC-005"
    added_in = "2026.12"
    message = "${filename} validation triggered a hint: ${hint}"
    filename: str
    help_url: str
    hint: str
