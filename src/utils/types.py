"""Shared type aliases for generator configuration and template rendering."""

from typing import Mapping

ConfigValue = str | int | float | bool | None | list[str] | dict[str, str]
GeneratorConfig = Mapping[str, ConfigValue]

RenderValue = ConfigValue
RenderVars = Mapping[str, RenderValue]
MutableRenderVars = dict[str, RenderValue]

TemplateValue = str | bool | list[str]
TemplateVars = Mapping[str, TemplateValue]
