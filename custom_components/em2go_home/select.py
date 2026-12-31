"""Select controls of the EM2GO Home integration."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CHARGE_MODE_COMMAND, CHARGE_MODE_PLUG
from .coordinator import Em2goConfigEntry, Em2goCoordinator
from .entity import Em2goEntity

PARALLEL_UPDATES = 1

SELECTS: dict[str, dict[int, str]] = {
    "charge_mode": {
        CHARGE_MODE_PLUG: "plug_and_charge",
        CHARGE_MODE_COMMAND: "command",
    },
    "phases": {1: "one_phase", 3: "three_phases"},
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Em2goConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the select controls."""
    async_add_entities(
        Em2goSelect(entry.runtime_data, key, values) for key, values in SELECTS.items()
    )


class Em2goSelect(Em2goEntity, SelectEntity):
    """A setting with a fixed list of values."""

    def __init__(
        self, coordinator: Em2goCoordinator, key: str, values: dict[int, str]
    ) -> None:
        """Initialize the select."""
        super().__init__(coordinator, key, key)
        self._values = values
        self._attr_options = list(values.values())

    @property
    def current_option(self) -> str | None:
        """Return the active option, None for an undocumented value."""
        return None if self.raw is None else self._values.get(self.raw)

    async def async_select_option(self, option: str) -> None:
        """Write the option."""
        value = next(raw for raw, name in self._values.items() if name == option)
        await self.coordinator.async_write(self._data_key, value)
