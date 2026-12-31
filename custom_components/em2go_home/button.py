"""Buttons of the EM2GO Home integration."""

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CHARGE_MODE_COMMAND, COMMAND_START, COMMAND_STOP
from .coordinator import Em2goConfigEntry, Em2goCoordinator
from .entity import Em2goEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Em2goConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    async_add_entities(
        [
            Em2goCommandButton(entry.runtime_data, "start_charging", COMMAND_START),
            Em2goCommandButton(entry.runtime_data, "stop_charging", COMMAND_STOP),
        ]
    )


class Em2goCommandButton(Em2goEntity, ButtonEntity):
    """Send a charge command."""

    def __init__(self, coordinator: Em2goCoordinator, key: str, command: int) -> None:
        """Initialize the button."""
        super().__init__(coordinator, key, "charge_mode")
        self._command = command

    @property
    def available(self) -> bool:
        """The wallbox accepts commands only in the command charge mode."""
        return super().available and self.raw == CHARGE_MODE_COMMAND

    async def async_press(self) -> None:
        """Send the command."""
        await self.coordinator.async_command(self._command)
