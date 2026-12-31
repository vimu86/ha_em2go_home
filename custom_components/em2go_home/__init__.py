"""The EM2GO Home wallbox integration."""

from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant

from .client import Em2goClient
from .coordinator import Em2goConfigEntry, Em2goCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: Em2goConfigEntry) -> bool:
    """Set up a wallbox from a config entry."""
    client = Em2goClient(entry.data[CONF_HOST], entry.data[CONF_PORT])
    # Also runs when the setup below fails.
    entry.async_on_unload(client.close)
    coordinator = Em2goCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: Em2goConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
