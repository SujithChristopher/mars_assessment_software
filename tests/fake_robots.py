"""Stand-ins for the serial ports of MARS and PLUTO.

FakeSerial speaks enough of the JEDI protocol for the real communication code
to run against it: it streams sensor packets at rest and reports the button.
"""

import struct
import threading
import time


def _frame(payload: bytes) -> bytes:
    head = bytes([0xFF, 0xFF, len(payload) + 1])
    return head + payload + bytes([sum(head + payload) % 256])


class FakeSerial:
    """Replacement for serial.Serial. Ports are named MARS*, PLUTO* or fail."""

    open_ports: dict[str, "FakeSerial"] = {}

    def __init__(self, port=None, baudrate=115200, **_):
        import serial
        if not port.startswith(("MARS", "PLUTO")):
            raise serial.SerialException(f"could not open port {port}")
        if port in self.open_ports:
            raise serial.SerialException(f"{port} is already open")
        self.port = port
        self.is_open = True
        self.button = 1             # 1 is released
        self.written = []
        self._start = time.monotonic()
        self._packets = 0
        self._buffer = b""
        self._lock = threading.Lock()
        self.open_ports[port] = self

    def _packet(self) -> bytes:
        runtime = self._packets * 10        # milliseconds
        if self.port.startswith("MARS"):
            status, actuated, floats, tail = 0x10, self.button << 4, 12, b""
        else:
            status, actuated, floats = 0x00, 0, 5
            tail = bytes([0, 0, 0, self.button])
        return _frame(
            bytes([status, 0, 0, actuated])
            + struct.pack("<HI", self._packets % 256, runtime)
            + struct.pack(f"<{floats}f", *([0.0] * floats)) + tail)

    @property
    def in_waiting(self) -> int:
        with self._lock:
            # 100 packets a second, like the robots.
            due = int((time.monotonic() - self._start) * 100)
            while self._packets < due:
                self._packets += 1
                self._buffer += self._packet()
            return len(self._buffer)

    def inWaiting(self) -> int:
        return self.in_waiting

    def isOpen(self) -> bool:
        return self.is_open

    def read(self, size: int = 1) -> bytes:
        with self._lock:
            data, self._buffer = self._buffer[:size], self._buffer[size:]
            return data

    def write(self, data) -> int:
        self.written.append(bytes(data))
        return len(data)

    def close(self) -> None:
        self.is_open = False
        self.open_ports.pop(self.port, None)
