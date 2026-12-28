"""Shared type aliases for generator configuration, template rendering and parsed JSON."""

from collections.abc import Mapping

ConfigValue = str | int | float | bool | None | list[str] | dict[str, str]
GeneratorConfig = Mapping[str, ConfigValue]

RenderValue = ConfigValue
RenderVars = Mapping[str, RenderValue]

TemplateValue = str | bool | list[str]
TemplateVars = Mapping[str, TemplateValue]

JsonValue = str | int | float | bool | None | list["JsonValue"] | dict[str, "JsonValue"]
