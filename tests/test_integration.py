"""End-to-end tests against the simulated wallbox."""

import asyncio
import json
from pathlib import Path

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.em2go_home.client import (
    Em2goClient,
    Em2goConnectionError,
    Em2goDeviceError,
)
from custom_components.em2go_home.const import DOMAIN
from custom_components.em2go_home.diagnostics import async_get_config_entry_diagnostics

from .conftest import OTHER_HOST, SERIAL

PREFIX = "em2go_home_"
LIMIT = f"number.{PREFIX}charging_current_limit"
START = f"button.{PREFIX}start_charging"
MODE = f"select.{PREFIX}charge_mode"


async def setup(hass, entry):
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def value(hass, entity_id):
    state = hass.states.get(entity_id)
    assert state, f"{entity_id} missing; have {sorted(hass.states.async_entity_ids())}"
    return state.state


async def call(hass, domain, service, entity_id, **data):
    await hass.services.async_call(
        domain, service, {"entity_id": entity_id, **data}, blocking=True
    )
    await hass.async_block_till_done()


async def test_values(hass: HomeAssistant, wallbox, entry) -> None:
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    expected = {
        "sensor.status": "charging",
        "sensor.error": "no_error",
        "binary_sensor.cable": "on",
        "sensor.power": "5175",
        "sensor.power_l1": "1720",
        "sensor.current_l1": "7.5",
        "sensor.voltage_l1": "229.6",
        "sensor.total_energy": "6554.6",
        "sensor.session_energy": "11.4",
        "sensor.session_duration": "120.0",
        "sensor.cable_maximum_current": "16.0",
        "number.charging_current_limit": "10.4",
        "number.fallback_current": "7.0",
        "number.communication_timeout": "60",
        "select.charge_mode": "command",
        "select.charging_phases": "three_phases",
        "button.start_charging": "unknown",
    }
    for name, want in expected.items():
        domain, key = name.split(".")
        assert value(hass, f"{domain}.{PREFIX}{key}") == want, name
    assert (
        len(er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)) == 26
    )
    assert wallbox.connections == 1


async def test_controls(hass: HomeAssistant, wallbox, entry) -> None:
    await setup(hass, entry)
    await call(hass, "number", "set_value", LIMIT, value=12.3)
    assert value(hass, LIMIT) == "12.3"
    await call(
        hass,
        "select",
        "select_option",
        f"select.{PREFIX}charging_phases",
        option="one_phase",
    )
    await call(hass, "button", "press", START)
    await call(hass, "button", "press", f"button.{PREFIX}stop_charging")
    await call(hass, "select", "select_option", MODE, option="plug_and_charge")
    assert wallbox.writes == [(91, 123), (200, 1), (95, 1), (95, 2), (93, 0)]
    assert value(hass, START) == "unavailable"
    with pytest.raises(HomeAssistantError):
        await call(hass, "number", "set_value", LIMIT, value=17)


async def test_rejected_write(hass: HomeAssistant, wallbox, entry) -> None:
    await setup(hass, entry)
    wallbox.reject_writes = True
    with pytest.raises(HomeAssistantError, match="did not accept"):
        await call(hass, "number", "set_value", LIMIT, value=12)
    assert value(hass, LIMIT) == "10.4"


async def test_offline_and_recovery(hass: HomeAssistant, wallbox, entry) -> None:
    await setup(hass, entry)
    await wallbox.stop()
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert value(hass, f"sensor.{PREFIX}status") == "unavailable"
    await wallbox.start()
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert value(hass, f"sensor.{PREFIX}status") == "charging"


async def test_dropped_connection_is_reopened(hass, wallbox, entry) -> None:
    await setup(hass, entry)
    wallbox.drop_connections()
    await asyncio.sleep(0.05)
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.last_update_success
    assert wallbox.connections == 2


async def test_missing_register_and_unknown_codes(hass, wallbox, entry) -> None:
    del wallbox.registers[200]
    wallbox.registers.update({4: 99, 0: 0, 36: 0})
    await setup(hass, entry)
    assert value(hass, f"select.{PREFIX}charging_phases") == "unavailable"
    assert value(hass, f"sensor.{PREFIX}status") == "unknown"
    error = hass.states.get(f"sensor.{PREFIX}error")
    assert (error.state, error.attributes["code"]) == ("other", 99)
    assert hass.states.get(LIMIT).attributes["max"] == 16


async def test_timeout_warning(hass, wallbox, entry, caplog) -> None:
    wallbox.registers[89] = 10
    await setup(hass, entry)
    assert "communication timeout" in caplog.text


async def test_setup_retry_and_unload(hass, wallbox, entry) -> None:
    await wallbox.stop()
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    await wallbox.start()
    await hass.config_entries.async_reload(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_user_flow(hass, wallbox) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    port = wallbox.port
    await wallbox.stop()
    data = {"host": "127.0.0.1", "port": port}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], data)
    assert result["errors"] == {"base": "cannot_connect"}
    await wallbox.start()
    result = await hass.config_entries.flow.async_configure(result["flow_id"], data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == SERIAL
    assert wallbox.writes == []  # an empty timeout field changes nothing
    await hass.async_block_till_done()
    # The same wallbox under another name is recognized by its serial number.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": OTHER_HOST, "port": port}
    )
    assert result["reason"] == "already_configured"


async def test_user_flow_sets_timeout(hass, wallbox) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    field = next(k for k in result["data_schema"].schema if k == "comm_timeout")
    assert field.description == {"suggested_value": 60}
    data = {"host": "127.0.0.1", "port": wallbox.port}
    wallbox.reject_writes = True
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**data, "comm_timeout": 60}
    )
    assert result["errors"] == {"base": "rejected"}
    wallbox.reject_writes = False
    wallbox.registers[89] = 10
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**data, "comm_timeout": 60}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].data == data
    await hass.async_block_till_done()
    assert wallbox.writes == [(89, 60)]
    assert value(hass, f"number.{PREFIX}communication_timeout") == "60"


async def test_reconfigure(hass, wallbox, entry) -> None:
    await setup(hass, entry)
    for serial, reason in (
        (0x9999, "wrong_device"),
        (0x3023, "reconfigure_successful"),
    ):
        wallbox.registers[38] = serial
        result = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": OTHER_HOST, "port": wallbox.port}
        )
        assert result["reason"] == reason
    await hass.async_block_till_done()
    assert entry.data["host"] == OTHER_HOST


async def test_options(hass, wallbox, entry) -> None:
    await setup(hass, entry)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval": 30, "phase_power_x10": False}
    )
    await hass.async_block_till_done()
    assert value(hass, f"sensor.{PREFIX}power_l1") == "172"
    assert entry.runtime_data.update_interval.total_seconds() == 30


async def test_diagnostics_has_no_private_data(hass, wallbox, entry) -> None:
    await setup(hass, entry)
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    assert SERIAL not in text and "127.0.0.1" not in text


async def test_client_errors(wallbox) -> None:
    client = Em2goClient("127.0.0.1", wallbox.port, request_timeout=0.2)
    with pytest.raises(Em2goDeviceError):
        await client.read(0, 4)
    assert await client.read(12, 2) == [0, 5175]
    wallbox.silent = True
    with pytest.raises(Em2goConnectionError):
        await client.read(0)
    wallbox.silent = False
    assert await client.read(0) == [4]
    await client.close()


def test_translations_match() -> None:
    folder = Path(__file__).parents[1] / "custom_components/em2go_home/translations"

    def keys(node, path=""):
        if isinstance(node, dict):
            return {
                k for name, sub in node.items() for k in keys(sub, f"{path}/{name}")
            }
        return {path}

    english, german = (
        json.loads((folder / f"{x}.json").read_text()) for x in ("en", "de")
    )
    assert keys(english) == keys(german)
