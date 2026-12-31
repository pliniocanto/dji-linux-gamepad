import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argparse
import struct
import time
import serial

from duml import (
    send_duml,
    calc_checksum,
    calc_pkt55_hdr_checksum,
)

parser = argparse.ArgumentParser()
parser.add_argument("-p", "--port", default="/dev/ttyACM0")
args = parser.parse_args()

buffer = bytearray()

def read_packet(port):
    deadline = time.monotonic() + 1

    while time.monotonic() < deadline:
        buffer.extend(port.read(port.in_waiting or 1))

        while buffer:
            if buffer[0] != 0x55:
                del buffer[0]
                continue

            if len(buffer) < 4:
                break

            length = struct.unpack_from("<H", buffer, 1)[0] & 0x3ff

            if length < 13 or buffer[3] != calc_pkt55_hdr_checksum(
                0x77, buffer, 3
            ):
                del buffer[0]
                continue

            if len(buffer) < length:
                break

            packet = bytes(buffer[:length])
            del buffer[:length]

            crc = int.from_bytes(packet[-2:], "little")

            if calc_checksum(packet, length - 2) == crc:
                return packet

    return None

def axis(packet, offset):
    return int.from_bytes(
        packet[offset:offset + 2], "little"
    )

try:
    with serial.Serial(
        args.port,
        115200,
        timeout=0.1,
        exclusive=True
    ) as port:

        print(f"Conectado: {port.name}")

        port.reset_input_buffer()

        send_duml(
            port, 0x0a, 0x06,
            0x40, 0x06, 0x24,
            bytes([0x01])
        )

        time.sleep(0.2)

        print("Movimente os joysticks. Ctrl+C para sair.")

        while True:
            send_duml(
                port, 0x0a, 0x06,
                0x40, 0x06, 0x01
            )

            packet = read_packet(port)

            if packet is None:
                print("Sem resposta DUML válida")
                continue

            if len(packet) == 38 and packet[9:11] == b"\x06\x01":
                rh = axis(packet, 13)
                rv = axis(packet, 16)
                lv = axis(packet, 19)
                lh = axis(packet, 22)
                cam = axis(packet, 25)

                print(
                    f"\rLH={lh:4d} LV={lv:4d} "
                    f"RH={rh:4d} RV={rv:4d} "
                    f"CAM={cam:4d}",
                    end="",
                    flush=True
                )
            else:
                print(packet.hex(" "), flush=True)

            time.sleep(0.02)

except KeyboardInterrupt:
    print("\nEncerrado.")

except serial.SerialException as error:
    print(f"\nErro serial: {error}")
