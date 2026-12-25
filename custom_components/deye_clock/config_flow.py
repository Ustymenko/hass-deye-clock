"""Config and options flow for Deye Clock."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TimeSelector,
)
import probatio

from .const import (
    CONF_MAX_DRIFT,
    CONF_SOURCE_ENTRY,
    CONF_TIME,
    DEFAULT_MAX_DRIFT,
    DEFAULT_TIME,
    DOMAIN,
    SOURCE_DOMAIN,
)


class DeyeClockConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DeyeClockOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        sources = {
            entry.entry_id: entry.title
            for entry in self.hass.config_entries.async_entries(SOURCE_DOMAIN)
        }
        if not sources:
            return self.async_abort(reason="no_inverter")
        used = self._async_current_ids()
        free = {entry_id: title for entry_id, title in sources.items() if entry_id not in used}
        if not free:
            return self.async_abort(reason="already_configured")

        if user_input is not None:
            source = user_input[CONF_SOURCE_ENTRY]
            await self.async_set_unique_id(source)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=free[source], data={CONF_SOURCE_ENTRY: source})

        options = [SelectOptionDict(value=key, label=title) for key, title in free.items()]
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_SOURCE_ENTRY, default=next(iter(free))): SelectSelector(
                        SelectSelectorConfig(options=options)
                    )
                }
            ),
        )


class DeyeClockOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_TIME, default=options.get(CONF_TIME, DEFAULT_TIME)
                    ): TimeSelector(),
                    probatio.Required(
                        CONF_MAX_DRIFT, default=options.get(CONF_MAX_DRIFT, DEFAULT_MAX_DRIFT)
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=10,
                            max=600,
                            step=1,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement=UnitOfTime.SECONDS,
                        )
                    ),
                }
            ),
        )
