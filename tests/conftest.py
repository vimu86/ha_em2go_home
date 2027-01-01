"""Simulated wallbox and fixtures."""

import asyncio
import struct
from collections.abc import AsyncIterator

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.em2go_home.const import DOMAIN

# Second name of the simulated wallbox. It is not "localhost", because that may
# resolve to IPv6, which the test plugin blocks.
OTHER_HOST = "wallbox.test"
SERIAL = "302304260001"  # the example from the register guide


class FakeWallbox:
    """Modbus TCP server that enforces the rules of the register guide."""

    def __init__(self) -> None:
        """Initialize the registers with a charging session."""
        self.registers = {
            0: 4, 2: 1, 4: 0, 6: 75, 8: 76, 10: 74, 12: 0, 13: 5175,
            16: 0, 17: 172, 20: 0, 21: 174, 24: 0, 25: 171, 28: 1, 29: 10,
            32: 160, 34: 60, 36: 160, 38: 0x3023, 39: 0x0426, 40: 0x0001,
            72: 114, 78: 0, 79: 7200, 87: 70, 89: 60, 91: 104, 93: 1, 95: 0,
            109: 2296, 111: 2300, 113: 2304, 200: 3,
        }  # fmt: skip
        self.writes: list[tuple[int, int]] = []
        self.reject_writes = False
        self.silent = False
        self.connections = 0
        self.port = 0
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()

    async def start(self) -> None:
        """Listen, on the previous port if there was one."""
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    def drop_connections(self) -> None:
        """Close client connections but keep listening."""
        for writer in self._writers:
            writer.close()

    async def stop(self) -> None:
        """Go offline."""
        if self._server:
            self._server.close()
            self.drop_connections()
            await self._server.wait_closed()
            self._server = None

    async def _serve(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self.connections += 1
        self._writers.add(writer)
        try:
            while True:
                tid, _, length, unit = struct.unpack(
                    ">HHHB", await reader.readexactly(7)
                )
                pdu = await reader.readexactly(length - 1)
                if self.silent:
                    continue
                answer = self._answer(unit, pdu)
                writer.write(
                    struct.pack(">HHHB", tid, 0, len(answer) + 1, unit) + answer
                )
                await writer.drain()
        except (EOFError, OSError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()

    def _answer(self, unit: int, pdu: bytes) -> bytes:
        function, address, count = struct.unpack(">BHH", pdu[:5])
        wanted = range(address, address + count)
        if unit != 255 or count > 3 or any(a not in self.registers for a in wanted):
            return bytes([function | 0x80, 0xFF])
        if function == 3:
            values = [self.registers[a] for a in wanted]
            return struct.pack(f">BB{count}H", 3, 2 * count, *values)
        if function == 16 and not self.reject_writes:
            value = struct.unpack(">H", pdu[6:])[0]
            self.writes.append((address, value))
            self.registers[address] = value
            return pdu[:5]
        return bytes([function | 0x80, 1])


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration."""


@pytest.fixture
async def wallbox(
    socket_enabled: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[FakeWallbox]:
    """Run the simulated wallbox."""
    connect = asyncio.open_connection

    async def open_connection(host: str, port: int):
        return await connect("127.0.0.1" if host == OTHER_HOST else host, port)

    monkeypatch.setattr(asyncio, "open_connection", open_connection)
    box = FakeWallbox()
    await box.start()
    yield box
    await box.stop()


@pytest.fixture
def entry(wallbox: FakeWallbox) -> MockConfigEntry:
    """Return a config entry for the simulated wallbox."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="EM2GO Home",
        unique_id=SERIAL,
        data={"host": "127.0.0.1", "port": wallbox.port},
    )
