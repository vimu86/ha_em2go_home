"""Diagnostics download without the address and serial number."""

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import Em2goConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: Em2goConfigEntry
) -> dict[str, Any]:
    """Return the options and the raw register values."""
    coordinator = entry.runtime_data
    return {
        "options": dict(entry.options),
        "last_update_success": coordinator.last_update_success,
        "registers": coordinator.data,
    }
