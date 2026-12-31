"""Sensors of the EM2GO Home integration."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CONF_PHASE_POWER_X10,
    DEFAULT_PHASE_POWER_X10,
    ERROR_CODES,
    ERROR_OTHER,
    STATUS_CODES,
)
from .coordinator import Em2goConfigEntry, Em2goCoordinator
from .entity import Em2goEntity

PARALLEL_UPDATES = 0


def _tenths(raw: int) -> float:
    return raw / 10


@dataclass(frozen=True, kw_only=True)
class Em2goSensorDescription(SensorEntityDescription):
    """Sensor whose key is also its register name."""

    value_fn: Callable[[int], float | str | None] = lambda raw: raw


def _current(key: str, **kwargs) -> Em2goSensorDescription:
    return Em2goSensorDescription(
        key=key,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        value_fn=_tenths,
        **kwargs,
    )


def _voltage(key: str) -> Em2goSensorDescription:
    return Em2goSensorDescription(
        key=key,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        value_fn=_tenths,
    )


def _power(key: str, factor: int = 1) -> Em2goSensorDescription:
    return Em2goSensorDescription(
        key=key,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value_fn=lambda raw: raw * factor,
    )


def _energy(key: str) -> Em2goSensorDescription:
    return Em2goSensorDescription(
        key=key,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=_tenths,
    )


SENSORS: tuple[Em2goSensorDescription, ...] = (
    Em2goSensorDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=list(STATUS_CODES.values()),
        value_fn=STATUS_CODES.get,
    ),
    Em2goSensorDescription(
        key="error",
        device_class=SensorDeviceClass.ENUM,
        entity_category=EntityCategory.DIAGNOSTIC,
        options=[*ERROR_CODES.values(), ERROR_OTHER],
        value_fn=lambda raw: ERROR_CODES.get(raw, ERROR_OTHER),
    ),
    _power("power"),
    _current("current_l1"),
    _current("current_l2"),
    _current("current_l3"),
    _voltage("voltage_l1"),
    _voltage("voltage_l2"),
    _voltage("voltage_l3"),
    _energy("meter"),
    _energy("session_energy"),
    Em2goSensorDescription(
        key="session_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
    ),
    _current("evse_max_current", entity_category=EntityCategory.DIAGNOSTIC),
    _current("evse_min_current", entity_category=EntityCategory.DIAGNOSTIC),
    _current("cable_max_current", entity_category=EntityCategory.DIAGNOSTIC),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Em2goConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    # The guide documents phase power in W, but an EMH011AC1RW with software
    # E3C_1.7 reports about a tenth of it. Hence the option.
    x10 = entry.options.get(CONF_PHASE_POWER_X10, DEFAULT_PHASE_POWER_X10)
    phase_power = [_power(f"power_l{phase}", 10 if x10 else 1) for phase in (1, 2, 3)]
    async_add_entities(
        Em2goSensor(entry.runtime_data, description)
        for description in (*SENSORS, *phase_power)
    )


class Em2goSensor(Em2goEntity, SensorEntity):
    """A value read from the wallbox."""

    entity_description: Em2goSensorDescription

    def __init__(
        self, coordinator: Em2goCoordinator, description: Em2goSensorDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | str | None:
        """Return the converted value."""
        return None if self.raw is None else self.entity_description.value_fn(self.raw)

    @property
    def extra_state_attributes(self) -> dict[str, int | None] | None:
        """Expose the numeric code, which helps with undocumented values."""
        if self.entity_description.device_class is SensorDeviceClass.ENUM:
            return {"code": self.raw}
        return None
