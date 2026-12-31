"""Binary sensors of the EM2GO Home integration."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import Em2goConfigEntry
from .entity import Em2goEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Em2goConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    async_add_entities([Em2goCableSensor(entry.runtime_data, "cable", "cable")])


class Em2goCableSensor(Em2goEntity, BinarySensorEntity):
    """Whether a charging cable is connected."""

    _attr_device_class = BinarySensorDeviceClass.PLUG

    @property
    def is_on(self) -> bool | None:
        """Return true if connected, None for an undocumented value."""
        return None if self.raw is None else {0: False, 1: True}.get(self.raw)
