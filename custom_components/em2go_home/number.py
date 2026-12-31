"""Number controls of the EM2GO Home integration."""

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
)
from homeassistant.const import EntityCategory, UnitOfElectricCurrent, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MAX_COMM_TIMEOUT
from .coordinator import Em2goConfigEntry
from .entity import Em2goEntity

PARALLEL_UPDATES = 1

DEFAULT_MIN_CURRENT = 6.0
DEFAULT_MAX_CURRENT = 16.0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Em2goConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the number controls."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            Em2goCurrentNumber(coordinator, "current_limit", "current_limit"),
            Em2goFallbackNumber(coordinator, "fallback_current", "fallback_current"),
            Em2goTimeoutNumber(coordinator, "comm_timeout", "comm_timeout"),
        ]
    )


class Em2goCurrentNumber(Em2goEntity, NumberEntity):
    """A current setting, stored by the wallbox in 0.1 A."""

    _attr_device_class = NumberDeviceClass.CURRENT
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE
    _attr_native_step = 0.1
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> float | None:
        """Return the setting in ampere."""
        return None if self.raw is None else self.raw / 10

    @property
    def native_min_value(self) -> float:
        """Return the minimum the wallbox reports."""
        minimum = self.coordinator.data["evse_min_current"]
        return minimum / 10 if minimum else DEFAULT_MIN_CURRENT

    @property
    def native_max_value(self) -> float:
        """Return the lower of the wallbox and cable maximum."""
        data = self.coordinator.data
        maximum = data["evse_max_current"]
        result = maximum / 10 if maximum else DEFAULT_MAX_CURRENT
        # Ignore a cable value below the minimum, such as 0 without a cable.
        cable = (data["cable_max_current"] or 0) / 10
        if cable >= self.native_min_value:
            result = min(result, cable)
        return result

    async def async_set_native_value(self, value: float) -> None:
        """Write the setting."""
        await self.coordinator.async_write(self._data_key, round(value * 10))


class Em2goFallbackNumber(Em2goCurrentNumber):
    """Current allowed after a communication timeout."""

    _attr_entity_category = EntityCategory.CONFIG


class Em2goTimeoutNumber(Em2goEntity, NumberEntity):
    """Seconds without communication until the fallback current applies."""

    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_native_min_value = 10
    _attr_native_max_value = MAX_COMM_TIMEOUT
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def native_value(self) -> int | None:
        """Return the timeout."""
        return self.raw

    async def async_set_native_value(self, value: float) -> None:
        """Write the timeout."""
        await self.coordinator.async_write(self._data_key, round(value))
