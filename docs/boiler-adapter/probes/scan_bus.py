"""Read-only scan of an ectoControl device on a Modbus RTU line.

The script sends only standard read requests (0x03/0x04) and the broadcast
``PROG_READ`` (0x46). It never writes registers or changes an address.
"""

from __future__ import annotations

import argparse
import time

import serial

ADDRESSES = list(range(1, 33)) + [0xF0]
HEADER_REGISTERS = 4


def crc16(data: bytes) -> int:
    """Return the Modbus CRC16 with the polynomial 0xA001."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def request(address: int, function: int, start: int, count: int) -> bytes:
    """Build one RTU request."""
    body = bytes([address, function]) + start.to_bytes(2, "big") + count.to_bytes(2, "big")
    crc = crc16(body)
    return body + bytes([crc & 0xFF, crc >> 8])


def valid_crc(frame: bytes) -> bool:
    """Check the RTU checksum of a received frame."""
    if len(frame) < 4:
        return False
    crc = crc16(frame[:-2])
    return frame[-2] == (crc & 0xFF) and frame[-1] == (crc >> 8)


def decode_header(frame: bytes) -> str:
    """Decode the four device-header registers from a read response."""
    if len(frame) < 13 or not valid_crc(frame) or frame[1] not in (0x03, 0x04):
        return ""
    if frame[2] != 8:
        return ""
    values = [
        int.from_bytes(frame[3 + index * 2 : 5 + index * 2], "big")
        for index in range(HEADER_REGISTERS)
    ]
    uid = ((values[0] & 0xFF) << 16) | values[1]
    bus_address = values[2] & 0xFF
    device_type = values[3] >> 8
    channels = values[3] & 0xFF
    return (
        f"UID={uid:06X} ADDR={bus_address} TYPE=0x{device_type:02X} "
        f"CHN_CNT={channels}"
    )


def scan(port: str, baud: int, timeout: float) -> None:
    """Scan the known address range and print every answer."""
    with serial.Serial(
        port, baud, bytesize=8, parity="N", stopbits=1, timeout=timeout
    ) as line:
        for function in (0x03, 0x04):
            for address in ADDRESSES:
                line.reset_input_buffer()
                line.write(request(address, function, 0, HEADER_REGISTERS))
                time.sleep(0.03)
                answer = line.read(64)
                if answer:
                    extra = decode_header(answer)
                    print(
                        f"fc=0x{function:02X} addr=0x{address:02X}: "
                        f"{answer.hex(' ')} {extra}".rstrip()
                    )
        line.reset_input_buffer()
        crc = crc16(bytes([0x00, 0x46]))
        line.write(bytes([0x00, 0x46, crc & 0xFF, crc >> 8]))
        time.sleep(0.1)
        answer = line.read(64)
        print(
            "broadcast PROG_READ: "
            + (answer.hex(" ") if answer else "no response")
        )


def main() -> None:
    """Parse arguments and run the scan."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="serial port, for example COM6")
    parser.add_argument("--baud", type=int, default=19200)
    parser.add_argument("--timeout", type=float, default=0.25)
    args = parser.parse_args()
    scan(args.port, args.baud, args.timeout)


if __name__ == "__main__":
    main()
