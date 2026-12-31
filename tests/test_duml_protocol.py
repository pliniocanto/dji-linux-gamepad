import struct
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Stub hardware-only dependencies so the protocol logic can be tested offline.
serial_mod = types.ModuleType("serial")


class SerialException(Exception):
    pass


serial_mod.SerialException = SerialException
serial_mod.Serial = object
sys.modules.setdefault("serial", serial_mod)

evdev_mod = types.ModuleType("evdev")


class UInput:
    pass


class AbsInfo:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class _Ecodes:
    EV_ABS = 3
    EV_KEY = 1
    ABS_X = 0
    ABS_Y = 1
    ABS_RX = 3
    ABS_RY = 4
    BTN_SOUTH = 304
    BTN_EAST = 305
    BTN_NORTH = 307
    BTN_WEST = 308
    BTN_START = 315
    BTN_SELECT = 314
    BUS_USB = 0x03


evdev_mod.UInput = UInput
evdev_mod.AbsInfo = AbsInfo
evdev_mod.ecodes = _Ecodes
sys.modules.setdefault("evdev", evdev_mod)

import duml
import main


class FakePort:
    def __init__(self, chunks=()):
        self.chunks = list(chunks)
        self.written = bytearray()

    @property
    def in_waiting(self):
        return len(self.chunks[0]) if self.chunks else 0

    def read(self, size=1):
        if not self.chunks:
            return b""
        return self.chunks.pop(0)

    def write(self, data):
        self.written.extend(data)


class FakeGamepad:
    def __init__(self):
        self.events = []
        self.synced = 0

    def write(self, event_type, code, value):
        self.events.append((event_type, code, value))

    def syn(self):
        self.synced += 1


def make_packet(payload=None, cmd_set=0x06, cmd_id=0x01):
    port = FakePort()
    duml.send_duml(
        port, 0x0a, 0x06, 0x40, cmd_set, cmd_id, payload
    )
    return bytes(port.written)


def make_axis_packet(raw_values):
    payload = bytearray(25)
    for raw, index in zip(raw_values, (2, 5, 8, 11, 14)):
        struct.pack_into("<H", payload, index, raw)
    return make_packet(bytes(payload))


class TestChecksumVectors(unittest.TestCase):
    def test_crc16_known_vector(self):
        self.assertEqual(duml.calc_checksum(b"123456789", 9), 0x7109)

    def test_header_crc8_known_vectors(self):
        self.assertEqual(
            duml.calc_pkt55_hdr_checksum(
                0x77, bytes([0x55, 0x0d, 0x04]), 3
            ),
            0x33,
        )
        self.assertEqual(
            duml.calc_pkt55_hdr_checksum(
                0x77, bytes([0x55, 0x0e, 0x04]), 3
            ),
            0x66,
        )


class TestFraming(unittest.TestCase):
    def test_send_duml_without_payload(self):
        port = FakePort()
        duml.send_duml(port, 0x0a, 0x06, 0x40, 0x06, 0x24)
        packet = bytes(port.written)
        self.assertEqual(
            packet,
            bytes.fromhex("550d04330a06eb34400624db52"),
        )
        self.assertEqual(len(packet), 13)
        self.assertEqual(
            duml.calc_pkt55_hdr_checksum(0x77, packet, 3), packet[3]
        )
        self.assertEqual(int.from_bytes(packet[-2:], "little"), 0x52db)

    def test_send_duml_with_payload(self):
        port = FakePort()
        duml.send_duml(
            port, 0x0a, 0x06, 0x40, 0x06, 0x24, b"\x01"
        )
        packet = bytes(port.written)
        self.assertEqual(
            packet,
            bytes.fromhex("550e04660a06eb3440062401d9ec"),
        )
        self.assertEqual(packet[1:3], bytes([0x0e, 0x04]))
        self.assertEqual(packet[-3:], b"\x01\xd9\xec")
        self.assertEqual(
            duml.calc_checksum(packet[:-2], len(packet) - 2),
            int.from_bytes(packet[-2:], "little"),
        )


class TestPacketStream(unittest.TestCase):
    def setUp(self):
        main.buffer = bytearray()

    def feed(self, chunks):
        return list(main.read_packets(FakePort(chunks)))

    def test_fragmented_packet_is_buffered_until_complete(self):
        packet = make_packet()
        self.assertEqual(self.feed([packet[:3]]), [])
        self.assertEqual(self.feed([packet[3:8]]), [])
        self.assertEqual(self.feed([packet[8:13]]), [packet])

    def test_multiple_packets_in_one_chunk(self):
        first = make_packet(b"\x01")
        second = make_packet(b"\x02")
        self.assertEqual(self.feed([first + second]), [first, second])

    def test_noise_before_packet_is_skipped(self):
        packet = make_packet()
        self.assertEqual(self.feed([b"\x00\x55\x00" + packet]), [packet])

    def test_corrupted_crc_is_dropped(self):
        packet = bytearray(make_packet())
        packet[-1] ^= 0xff
        self.assertEqual(self.feed([bytes(packet) + make_packet()]),
                         [make_packet()])

    def test_bad_header_checksum_is_dropped(self):
        packet = bytearray(make_packet())
        packet[3] ^= 0xff
        self.assertEqual(
            self.feed([bytes(packet)]),
            [],
        )

    def test_packet_shorter_than_minimum_is_dropped(self):
        short = bytes.fromhex("550804330a06eb34400624")
        self.assertEqual(self.feed([short + make_packet()]),
                         [make_packet()])


class TestAxisNormalization(unittest.TestCase):
    def test_center_is_zero(self):
        self.assertEqual(main.normalize(1024), 0)

    def test_exact_endpoints(self):
        self.assertEqual(main.normalize(1684), 32767)
        self.assertEqual(main.normalize(364), -32767)

    def test_out_of_range_is_clamped(self):
        self.assertEqual(main.normalize(0), -32767)
        self.assertEqual(main.normalize(4095), 32767)

    def test_axis_reads_little_endian_pair(self):
        packet = bytearray(32)
        struct.pack_into("<H", packet, 4, 1024 + 660)
        struct.pack_into("<H", packet, 8, 1024 - 660)
        self.assertEqual(main.axis(bytes(packet), 4), 32767)
        self.assertEqual(main.axis(bytes(packet), 8), -32767)


class TestTimeoutAndState(unittest.TestCase):
    def test_timeout_boundary(self):
        self.assertFalse(main.is_timed_out(10.0, 11.0))
        self.assertTrue(main.is_timed_out(10.0, 11.0001))

    def test_timeout_resets_axes_and_buttons(self):
        gamepad = FakeGamepad()
        main.reset_outputs(gamepad)
        self.assertEqual(
            gamepad.events,
            [
                (_Ecodes.EV_ABS, _Ecodes.ABS_X, 0),
                (_Ecodes.EV_ABS, _Ecodes.ABS_Y, 0),
                (_Ecodes.EV_ABS, _Ecodes.ABS_RX, 0),
                (_Ecodes.EV_ABS, _Ecodes.ABS_RY, 0),
                (_Ecodes.EV_KEY, _Ecodes.BTN_NORTH, 0),
                (_Ecodes.EV_KEY, _Ecodes.BTN_EAST, 0),
            ],
        )
        self.assertEqual(gamepad.synced, 1)

    def test_apply_axis_state_endpoints_and_buttons(self):
        gamepad = FakeGamepad()
        packet = make_axis_packet(
            [1684, 364, 1024, 4095, 1684]
        )
        main.apply_axis_state(gamepad, packet)
        self.assertEqual(
            gamepad.events,
            [
                (_Ecodes.EV_ABS, _Ecodes.ABS_X, 32767),
                (_Ecodes.EV_ABS, _Ecodes.ABS_Y, 0),
                (_Ecodes.EV_ABS, _Ecodes.ABS_RX, 32767),
                (_Ecodes.EV_ABS, _Ecodes.ABS_RY, 32767),
                (_Ecodes.EV_KEY, _Ecodes.BTN_NORTH, 1),
                (_Ecodes.EV_KEY, _Ecodes.BTN_EAST, 0),
            ],
        )
        self.assertEqual(gamepad.synced, 1)


if __name__ == "__main__":
    unittest.main()
