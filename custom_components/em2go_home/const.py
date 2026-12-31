"""Constants and register map for the EM2GO Home integration.

Addresses, types and units follow the manufacturer's "ModBus TCP Registers for
EM2GO Home series" guide (V1 022024).
"""

from dataclasses import dataclass

DOMAIN = "em2go_home"

DEFAULT_PORT = 502
DEFAULT_SCAN_INTERVAL = 10
MIN_SCAN_INTERVAL = 5
MAX_SCAN_INTERVAL = 300

# The timeout is stored in the wallbox. This value is only offered during setup.
CONF_COMM_TIMEOUT = "comm_timeout"
SUGGESTED_COMM_TIMEOUT = 60
MIN_SETUP_COMM_TIMEOUT = 15
MAX_COMM_TIMEOUT = 65535

CONF_PHASE_POWER_X10 = "phase_power_x10"
DEFAULT_PHASE_POWER_X10 = True

CHARGE_MODE_PLUG = 0
CHARGE_MODE_COMMAND = 1
COMMAND_START = 1
COMMAND_STOP = 2


@dataclass(frozen=True)
class Register:
    """A holding register, or a big-endian pair when count is 2."""

    address: int
    count: int = 1


SERIAL_NUMBER = Register(38, 3)
CHARGE_COMMAND = Register(95)

# Read on every poll. The guide limits one request to three registers, and the
# documented addresses have gaps, so each value is read on its own.
REGISTERS: dict[str, Register] = {
    "status": Register(0),
    "cable": Register(2),
    "error": Register(4),
    "current_l1": Register(6),
    "current_l2": Register(8),
    "current_l3": Register(10),
    "power": Register(12, 2),
    "power_l1": Register(16, 2),
    "power_l2": Register(20, 2),
    "power_l3": Register(24, 2),
    "meter": Register(28, 2),
    "evse_max_current": Register(32),
    "evse_min_current": Register(34),
    "cable_max_current": Register(36),
    "session_energy": Register(72),
    "session_duration": Register(78, 2),
    "fallback_current": Register(87),
    "comm_timeout": Register(89),
    "current_limit": Register(91),
    "charge_mode": Register(93),
    "voltage_l1": Register(109),
    "voltage_l2": Register(111),
    "voltage_l3": Register(113),
    "phases": Register(200),
}

# Code 0 means "unknown" and is reported as Home Assistant's own unknown state.
STATUS_CODES: dict[int, str] = {
    1: "standby",
    2: "connected",
    3: "starting",
    4: "charging",
    5: "start_failed",
    6: "charging_end",
    7: "system_fail",
    8: "scheduled",
    9: "firmware_update",
    10: "power_on",
}

ERROR_OTHER = "other"
ERROR_CODES: dict[int, str] = {
    0: "no_error",
    11: "cp_fault",
    12: "emergency_stop",
    13: "under_voltage",
    14: "over_voltage",
    15: "over_temperature",
    16: "meter_fault",
    17: "leakage_fault",
    18: "output_short",
    19: "over_current",
    21: "vehicle_fault",
    22: "vehicle_timeout",
    23: "relay_fault",
    24: "rcd_fault",
    25: "pe_fault",
    26: "start_up_fault",
}
