"""Config flow for the EM2GO Home integration."""

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .client import Em2goClient, Em2goDeviceError, Em2goError
from .const import (
    CONF_COMM_TIMEOUT,
    CONF_PHASE_POWER_X10,
    DEFAULT_PHASE_POWER_X10,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_COMM_TIMEOUT,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    MIN_SETUP_COMM_TIMEOUT,
    REGISTERS,
    SUGGESTED_COMM_TIMEOUT,
)
from .coordinator import async_read_serial

CONNECTION_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): cv.port,
    }
)

USER_SCHEMA = CONNECTION_SCHEMA.extend(
    {
        # A suggestion instead of a default, so that the field can be left empty.
        vol.Optional(
            CONF_COMM_TIMEOUT, description={"suggested_value": SUGGESTED_COMM_TIMEOUT}
        ): vol.All(
            NumberSelector(
                NumberSelectorConfig(
                    min=MIN_SETUP_COMM_TIMEOUT,
                    max=MAX_COMM_TIMEOUT,
                    step=1,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Coerce(int),
        ),
    }
)

OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
            NumberSelector(
                NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL,
                    max=MAX_SCAN_INTERVAL,
                    step=1,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Coerce(int),
        ),
        vol.Required(CONF_PHASE_POWER_X10, default=DEFAULT_PHASE_POWER_X10): bool,
    }
)


async def _async_probe(data: dict[str, Any]) -> str | None:
    """Connect to the wallbox and return its serial number."""
    client = Em2goClient(data[CONF_HOST], data[CONF_PORT])
    try:
        return await async_read_serial(client)
    finally:
        await client.close()


async def _async_set_comm_timeout(data: dict[str, Any], timeout: int) -> None:
    """Store the communication timeout in the wallbox."""
    client = Em2goClient(data[CONF_HOST], data[CONF_PORT])
    try:
        await client.write(REGISTERS["comm_timeout"].address, timeout)
    finally:
        await client.close()


class Em2goConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a wallbox from the UI."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address of the wallbox."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                CONF_HOST: user_input[CONF_HOST].strip(),
                CONF_PORT: user_input[CONF_PORT],
            }
            timeout = user_input.get(CONF_COMM_TIMEOUT)
            self._async_abort_entries_match({CONF_HOST: data[CONF_HOST]})
            try:
                if serial := await _async_probe(data):
                    await self.async_set_unique_id(serial)
                    self._abort_if_unique_id_configured(updates=data)
                if timeout is not None:
                    await _async_set_comm_timeout(data, timeout)
            except Em2goDeviceError:
                errors["base"] = "rejected"
            except Em2goError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title="EM2GO Home", data=data)
            # Keep the field empty if the user cleared it.
            user_input = {CONF_COMM_TIMEOUT: None, **user_input}
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of an existing wallbox."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            # Do not probe an unchanged address: the running entry may be holding
            # the only connection the wallbox accepts.
            if user_input == dict(entry.data):
                return self.async_abort(reason="reconfigure_successful")
            try:
                serial = await _async_probe(user_input)
            except Em2goError:
                errors["base"] = "cannot_connect"
            else:
                if entry.unique_id:
                    await self.async_set_unique_id(serial)
                    self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(entry, data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                CONNECTION_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> "Em2goOptionsFlow":
        """Return the options flow."""
        return Em2goOptionsFlow()


class Em2goOptionsFlow(OptionsFlowWithReload):
    """Change polling and scaling options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
