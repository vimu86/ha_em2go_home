"""Minimal asyncio Modbus TCP client for the EM2GO Home wallbox.

The wallbox supports only function codes 03 (read) and 16 (write), so a small
client is enough. It also avoids depending on a specific pymodbus version, which
Home Assistant pins for its own Modbus integration.
"""

import asyncio
import contextlib
import struct

UNIT_ID = 255
READ_HOLDING = 0x03
WRITE_MULTIPLE = 0x10
REQUEST_TIMEOUT = 5.0
# Pause between requests, so that the wallbox is not flooded.
REQUEST_GAP = 0.03


class Em2goError(Exception):
    """Base error."""


class Em2goConnectionError(Em2goError):
    """The wallbox cannot be reached or does not answer properly."""


class Em2goDeviceError(Em2goError):
    """The wallbox answered with a Modbus exception."""

    def __init__(self, code: int) -> None:
        """Store the Modbus exception code."""
        super().__init__(f"Modbus exception code {code}")
        self.code = code


class Em2goClient:
    """Serialized access to one wallbox over one persistent connection."""

    def __init__(
        self, host: str, port: int, request_timeout: float = REQUEST_TIMEOUT
    ) -> None:
        """Initialize without connecting."""
        self._host = host
        self._port = port
        self._timeout = request_timeout
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._transaction = 0

    async def read(self, address: int, count: int = 1) -> list[int]:
        """Read holding registers."""
        data = await self._request(struct.pack(">BHH", READ_HOLDING, address, count))
        if len(data) != 1 + 2 * count or data[0] != 2 * count:
            await self.close()
            raise Em2goConnectionError("Unexpected length of read response")
        return list(struct.unpack(f">{count}H", data[1:]))

    async def write(self, address: int, value: int) -> None:
        """Write one register with function code 16."""
        await self._request(struct.pack(">BHHBH", WRITE_MULTIPLE, address, 1, 2, value))

    async def close(self) -> None:
        """Close the connection. The next request opens a new one."""
        writer = self._drop()
        if writer is not None:
            with contextlib.suppress(OSError, TimeoutError):
                async with asyncio.timeout(1):
                    await writer.wait_closed()

    def _drop(self) -> asyncio.StreamWriter | None:
        writer = self._writer
        self._reader = self._writer = None
        if writer is not None:
            writer.close()
        return writer

    async def _request(self, pdu: bytes) -> bytes:
        """Send a request and return the response data after the function code."""
        async with self._lock:
            # A kept-open connection may have gone stale, so retry that case once.
            # Repeating a write is safe: it sets the same register to the same value.
            retry = self._writer is not None
            while True:
                try:
                    response = await self._transact(pdu)
                    break
                except (OSError, EOFError) as err:  # TimeoutError is an OSError
                    if not retry:
                        raise Em2goConnectionError(str(err) or "Timeout") from err
                    retry = False
            await asyncio.sleep(REQUEST_GAP)

        if response[0] == pdu[0] | 0x80:
            raise Em2goDeviceError(response[1] if len(response) > 1 else 0)
        return response[1:]

    async def _transact(self, pdu: bytes) -> bytes:
        try:
            async with asyncio.timeout(self._timeout):
                if self._reader is None or self._writer is None:
                    self._reader, self._writer = await asyncio.open_connection(
                        self._host, self._port
                    )
                self._transaction = (self._transaction + 1) & 0xFFFF
                self._writer.write(
                    struct.pack(">HHHB", self._transaction, 0, len(pdu) + 1, UNIT_ID)
                    + pdu
                )
                await self._writer.drain()
                header = await self._reader.readexactly(7)
                transaction, protocol, length, _unit = struct.unpack(">HHHB", header)
                if (
                    transaction != self._transaction
                    or protocol != 0
                    or not 2 <= length <= 254
                ):
                    raise ConnectionError("Invalid Modbus TCP response header")
                response = await self._reader.readexactly(length - 1)
                if response[0] & 0x7F != pdu[0]:
                    raise ConnectionError("Unexpected function code in response")
                return response
        except BaseException:
            # Also on cancellation: a late answer must not be read as the next one.
            self._drop()
            raise
