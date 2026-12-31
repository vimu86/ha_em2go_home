"""Base entity for the EM2GO Home integration."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import Em2goCoordinator


class Em2goEntity(CoordinatorEntity[Em2goCoordinator]):
    """Entity belonging to one wallbox."""

    _attr_has_entity_name = True
    # Coordinator data the entity needs. It is unavailable while this is missing.
    _data_key: str

    def __init__(self, coordinator: Em2goCoordinator, key: str, data_key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        device_id = entry.unique_id or entry.entry_id
        self._data_key = data_key
        self._attr_translation_key = key
        self._attr_unique_id = f"{device_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            manufacturer="EM2GO",
            model="Home",
            name=entry.title,
            serial_number=entry.unique_id,
        )

    @property
    def raw(self) -> int | None:
        """Return the raw register value."""
        return self.coordinator.data.get(self._data_key)

    @property
    def available(self) -> bool:
        """Return whether the wallbox delivers this value."""
        return super().available and self.raw is not None
