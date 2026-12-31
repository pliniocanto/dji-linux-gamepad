import argparse
import struct
import time

import serial
from evdev import UInput, AbsInfo, ecodes as e

from duml import (
    send_duml,
    calc_checksum,
    calc_pkt55_hdr_checksum,
)

buffer = bytearray()
TIMEOUT_SECONDS = 1.0


def read_packets(port):
    buffer.extend(port.read(port.in_waiting or 1))

    while len(buffer) >= 4:
        if buffer[0] != 0x55:
            del buffer[0]
            continue

        length = struct.unpack_from(
            "<H", buffer, 1
        )[0] & 0x3ff

        if length < 13 or buffer[3] != (
            calc_pkt55_hdr_checksum(0x77, buffer, 3)
        ):
            del buffer[0]
            continue

        if len(buffer) < length:
            return

        packet = bytes(buffer[:length])
        del buffer[:length]

        crc = int.from_bytes(packet[-2:], "little")

        if calc_checksum(packet, length - 2) == crc:
            yield packet


def normalize(value):
    value = round((value - 1024) * 32767 / 660)
    return max(-32767, min(32767, value))


def axis(packet, offset):
    return normalize(
        int.from_bytes(
            packet[offset:offset + 2], "little"
        )
    )


axis_info = AbsInfo(
    value=0,
    min=-32767,
    max=32767,
    fuzz=0,
    flat=0,
    resolution=0
)

axes = [
    e.ABS_X,
    e.ABS_Y,
    e.ABS_RX,
    e.ABS_RY,
]

capabilities = {
    e.EV_ABS: [
        (code, axis_info) for code in axes
    ],
    e.EV_KEY: [
        e.BTN_SOUTH,
        e.BTN_EAST,
        e.BTN_NORTH,
        e.BTN_WEST,
        e.BTN_START,
        e.BTN_SELECT,
    ],
}


def apply_axis_state(gamepad, packet):
    rh = axis(packet, 13)
    rv = axis(packet, 16)
    lv = axis(packet, 19)
    lh = axis(packet, 22)
    cam = axis(packet, 25)

    gamepad.write(e.EV_ABS, e.ABS_X, lh)
    gamepad.write(e.EV_ABS, e.ABS_Y, -lv)
    gamepad.write(e.EV_ABS, e.ABS_RX, rh)
    gamepad.write(e.EV_ABS, e.ABS_RY, -rv)

    gamepad.write(
        e.EV_KEY, e.BTN_NORTH,
        int(cam > 30000)
    )
    gamepad.write(
        e.EV_KEY, e.BTN_EAST,
        int(cam < -30000)
    )

    gamepad.syn()


def reset_outputs(gamepad):
    for code in axes:
        gamepad.write(e.EV_ABS, code, 0)

    gamepad.write(e.EV_KEY, e.BTN_NORTH, 0)
    gamepad.write(e.EV_KEY, e.BTN_EAST, 0)
    gamepad.syn()


def is_timed_out(last_valid, now, timeout=TIMEOUT_SECONDS):
    return now - last_valid > timeout


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "-p", "--port", default="/dev/ttyACM0"
    )
    args = parser.parse_args(argv)

    try:
        with serial.Serial(
            args.port,
            115200,
            timeout=0.005,
            exclusive=True
        ) as port, UInput(
            capabilities,
            name="DJI RC-Nx Virtual Gamepad",
            bustype=e.BUS_USB,
            vendor=0x2ca3,
            product=0x1020
        ) as gamepad:

            print(f"Controle conectado: {port.name}")
            print(f"Gamepad criado: {gamepad.device.path}")

            port.reset_input_buffer()

            send_duml(
                port, 0x0a, 0x06,
                0x40, 0x06, 0x24,
                bytes([0x01])
            )

            print("Gamepad ativo. Ctrl+C para sair.")

            next_poll = 0
            last_valid = time.monotonic()
            last_print = 0

            while True:
                now = time.monotonic()

                if now >= next_poll:
                    send_duml(
                        port, 0x0a, 0x06,
                        0x40, 0x06, 0x01
                    )
                    next_poll = now + 0.02

                for packet in read_packets(port):
                    if len(packet) != 38:
                        continue

                    if packet[9:11] != b"\x06\x01":
                        continue

                    apply_axis_state(gamepad, packet)
                    last_valid = time.monotonic()

                    if now - last_print >= 0.1:
                        lh = axis(packet, 22)
                        lv = axis(packet, 19)
                        rh = axis(packet, 13)
                        rv = axis(packet, 16)
                        print(
                            f"\rLH={lh:6d} LV={lv:6d} "
                            f"RH={rh:6d} RV={rv:6d}",
                            end="",
                            flush=True
                        )
                        last_print = now

                if is_timed_out(last_valid, time.monotonic()):
                    reset_outputs(gamepad)

    except KeyboardInterrupt:
        print("\nGamepad encerrado.")

    except (OSError, serial.SerialException) as error:
        print(f"\nErro: {error}")


if __name__ == "__main__":
    main()
