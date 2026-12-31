"""Data update coordinator for the EM2GO Home integration."""

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import Em2goClient, Em2goConnectionError, Em2goDeviceError, Em2goError
from .const import (
    CHARGE_COMMAND,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    REGISTERS,
    SERIAL_NUMBER,
    Register,
)

_LOGGER = logging.getLogger(__name__)

# Time the wallbox gets to apply a write before the value is read back.
READ_BACK_DELAY = 0.1

type Em2goConfigEntry = ConfigEntry[Em2goCoordinator]
type Em2goData = dict[str, int | None]


async def async_read_serial(client: Em2goClient) -> str | None:
    """Return the 12-digit serial number, or None if the wallbox has none set."""
    words = await client.read(SERIAL_NUMBER.address, SERIAL_NUMBER.count)
    if not any(words):
        return None
    return "".join(f"{word:04X}" for word in words)


async def _async_read(client: Em2goClient, register: Register) -> int:
    value = 0
    for word in await client.read(register.address, register.count):
        value = value << 16 | word
    return value


class Em2goCoordinator(DataUpdateCoordinator[Em2goData]):
    """Poll all registers in one cycle and write settings."""

    config_entry: Em2goConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: Em2goConfigEntry, client: Em2goClient
    ) -> None:
        """Initialize the coordinator."""
        self._scan_interval = int(
            entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=self._scan_interval),
        )
        self.client = client
        # Keeps a poll that started before a write from restoring the old value.
        self._cycle_lock = asyncio.Lock()
        self._unsupported: set[str] = set()
        self._timeout_warned = False

    async def _async_update_data(self) -> Em2goData:
        data: Em2goData = {}
        async with self._cycle_lock:
            for key, register in REGISTERS.items():
                try:
                    data[key] = await _async_read(self.client, register)
                except Em2goConnectionError as err:
                    raise UpdateFailed(f"Wallbox not reachable: {err}") from err
                except Em2goDeviceError as err:
                    if key == "status":
                        raise UpdateFailed(f"Wallbox rejected request: {err}") from err
                    # Other firmware may lack a register. Keep the rest working.
                    data[key] = None
                    if key not in self._unsupported:
                        self._unsupported.add(key)
                        _LOGGER.warning("Wallbox cannot read '%s': %s", key, err)
        self._check_timeout(data["comm_timeout"])
        return data

    def _check_timeout(self, timeout: int | None) -> None:
        too_short = timeout is not None and 0 < timeout <= self._scan_interval
        if too_short and not self._timeout_warned:
            _LOGGER.warning(
                "The wallbox communication timeout (%s s) is not longer than the "
                "polling interval (%s s); the wallbox may switch to its fallback "
                "current between polls",
                timeout,
                self._scan_interval,
            )
        self._timeout_warned = too_short

    async def async_write(self, key: str, value: int) -> None:
        """Write a setting and publish the value the wallbox reports afterwards."""
        register = REGISTERS[key]
        async with self._cycle_lock:
            await self._async_write_register(register, value)
            await asyncio.sleep(READ_BACK_DELAY)
            try:
                actual = await _async_read(self.client, register)
            except Em2goError as err:
                _LOGGER.debug("Reading back '%s' failed: %s", key, err)
            else:
                self.async_set_updated_data({**self.data, key: actual})
                return
        await self.async_request_refresh()

    async def async_command(self, command: int) -> None:
        """Send a charge command."""
        async with self._cycle_lock:
            await self._async_write_register(CHARGE_COMMAND, command)
            await asyncio.sleep(READ_BACK_DELAY)
        await self.async_request_refresh()

    async def _async_write_register(self, register: Register, value: int) -> None:
        try:
            await self.client.write(register.address, value)
        except Em2goError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"error": str(err)},
            ) from err
