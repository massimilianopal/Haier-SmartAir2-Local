"""Ordinary codec regression suite; all frames constructed synthetically."""

import unittest

from custom_components.haier_smartair2_local.protocol import (
    Command,
    Direction,
    Fan,
    FrameType,
    IdentityError,
    Mode,
    ProtocolError,
    StreamDecoder,
    UnsupportedCommand,
    decode_frame,
    decode_state,
    encode_request,
)
from custom_components.haier_smartair2_local.protocol.framing import (
    MAX_CHUNK,
    encode_temperature_trial,
    encode_fan_trial,
    encode_swing_trial,
    encode_mode_trial,
    encode_expanded_mode_trial,
    encode_non_heat_temperature_trial,
    normalize_identity,
)
from tests.synthetic import IDENTITY, OTHER_IDENTITY, auxiliary_report, changed, status


class FramingTests(unittest.TestCase):
    def test_request_checksums_and_sizes(self):
        for command, wanted in ((Command.QUERY, 0x59), (Command.ON, 0x5A), (Command.OFF, 0x5B)):
            for seq in (0, 1, 255):
                with self.subTest(command=command, seq=seq):
                    data = encode_request(IDENTITY, seq, command)
                    self.assertEqual(len(data), 93)
                    self.assertEqual(data[:4], bytes.fromhex("00002714"))
                    self.assertEqual(data[40:52], IDENTITY.encode("ascii"))
                    self.assertEqual(data[72:80], bytes((0, 0, 0, seq, 0, 0, 0, 13)))
                    self.assertEqual(data[-1], wanted)
                    frame = decode_frame(data, IDENTITY, Direction.REQUEST)
                    self.assertEqual(frame.command, command)
                    self.assertEqual(frame.sequence, seq)

    def test_fixed_temperature_trial_payload(self):
        for target in range(16, 31):
            check = 0xD6 + target - 16
            packet = encode_temperature_trial(IDENTITY, 42, target)
            expected = bytes.fromhex(
                "ffff22000000000000014d5f00000000000000000000000200010003000100000000"
            ) + bytes((0, target - 16, check))
            self.assertEqual(packet[80:], expected)
            with self.assertRaises(UnsupportedCommand):
                decode_frame(packet, IDENTITY, Direction.REQUEST)
            frame = decode_frame(packet, IDENTITY, Direction.REQUEST, allow_temperature_trial=True)
            self.assertEqual(frame.command, Command.GROUP_SET)
            for offset in (84, 92, 102, 105, 107, 109, 111, 113, 114, 115):
                tampered = changed(packet, offset, packet[offset] ^ 1, repair_checksum=True)
                if offset == 115:
                    tampered = changed(packet, offset, 15, repair_checksum=True)
                with self.assertRaises(UnsupportedCommand):
                    decode_frame(
                        tampered, IDENTITY, Direction.REQUEST, allow_temperature_trial=True
                    )
        for value in (True, False, 15, 31, 23.0, "24", None):
            with self.assertRaises(UnsupportedCommand):
                encode_temperature_trial(IDENTITY, 42, value)
        with self.assertRaises(ProtocolError):
            encode_temperature_trial(IDENTITY, 256, 24)

    def test_fan_trial_exact_payload_and_gate(self):
        for target in range(16, 31):
            for fan in Fan:
                packet = encode_fan_trial(IDENTITY, 42, target, fan)
                expected = bytes.fromhex("ffff22000000000000014d5f00000000000000000000000200")
                expected += bytes((fan.value,)) + bytes.fromhex("0003000100000000")
                expected += bytes((0, target - 16, 0xD5 + fan.value + target - 16))
                self.assertEqual(packet[80:], expected)
                frame = decode_frame(packet, IDENTITY, Direction.REQUEST, allow_fan_trial=True)
                self.assertEqual(frame.command, Command.GROUP_SET)
                if fan is not Fan.MEDIUM:
                    with self.assertRaises(UnsupportedCommand):
                        decode_frame(
                            packet, IDENTITY, Direction.REQUEST, allow_temperature_trial=True
                        )
        packet = encode_fan_trial(IDENTITY, 42, 23, Fan.HIGH)
        for offset, value in (
            (84, 1),
            (92, 1),
            (102, 1),
            (104, 1),
            (105, 4),
            (107, 1),
            (109, 0x11),
            (111, 1),
            (113, 1),
            (114, 1),
            (115, 15),
        ):
            tampered = changed(packet, offset, value, repair_checksum=True)
            with self.assertRaises(UnsupportedCommand):
                decode_frame(tampered, IDENTITY, Direction.REQUEST, allow_fan_trial=True)
        for invalid in (0, True, 4, "high", None):
            with self.assertRaises(UnsupportedCommand):
                encode_fan_trial(IDENTITY, 42, 23, invalid)

    def test_swing_trial_exact_mask_and_gate(self):
        for target in range(16, 31):
            for fan in Fan:
                for swing in range(4):
                    packet = encode_swing_trial(IDENTITY, 42, target, fan, swing)
                    expected = bytes.fromhex("ffff22000000000000014d5f00000000000000000000000200")
                    expected += bytes((fan.value, 0, swing)) + bytes.fromhex("000100000000")
                    expected += bytes((0, target - 16, 0xD2 + fan.value + swing + target - 16))
                    self.assertEqual(packet[80:], expected)
                    self.assertEqual(
                        decode_frame(
                            packet, IDENTITY, Direction.REQUEST, allow_swing_trial=True
                        ).command,
                        Command.GROUP_SET,
                    )
                    if swing != 3:
                        with self.assertRaises(UnsupportedCommand):
                            decode_frame(packet, IDENTITY, Direction.REQUEST, allow_fan_trial=True)
        packet = encode_swing_trial(IDENTITY, 42, 23, Fan.HIGH, 0)
        for offset, value in (
            (84, 1),
            (92, 1),
            (102, 1),
            (104, 1),
            (105, 4),
            (106, 1),
            (107, 4),
            (109, 0x11),
            (111, 1),
            (113, 1),
            (114, 1),
            (115, 15),
        ):
            with self.assertRaises(UnsupportedCommand):
                decode_frame(
                    changed(packet, offset, value, repair_checksum=True),
                    IDENTITY,
                    Direction.REQUEST,
                    allow_swing_trial=True,
                )
        for invalid in (False, True, -1, 4, "both", None):
            with self.assertRaises(UnsupportedCommand):
                encode_swing_trial(IDENTITY, 42, 23, Fan.HIGH, invalid)

    def test_mode_trial_exact_profile_and_gate(self):
        for mode in (Mode.HEAT, Mode.COOL, Mode.DRY, Mode.SMART):
            packet = encode_mode_trial(IDENTITY, 42, mode)
            expected = bytes.fromhex("ffff22000000000000014d5f0000000000000000000000")
            expected += bytes((mode.value,)) + bytes.fromhex("000300000001000000000008")
            expected += bytes((0xDB + mode.value,))
            self.assertEqual(packet[80:], expected)
            self.assertEqual(
                decode_frame(packet, IDENTITY, Direction.REQUEST, allow_mode_trial=True).command,
                Command.GROUP_SET,
            )
            if mode is not Mode.HEAT:
                with self.assertRaises(UnsupportedCommand):
                    decode_frame(packet, IDENTITY, Direction.REQUEST, allow_swing_trial=True)
        for invalid in (Mode.FAN, 1, True, None, "cool"):
            with self.assertRaises(UnsupportedCommand):
                encode_mode_trial(IDENTITY, 42, invalid)
        packet = encode_mode_trial(IDENTITY, 42, Mode.COOL)
        for offset, value in (
            (84, 1),
            (92, 1),
            (102, 1),
            (103, 3),
            (105, 2),
            (107, 1),
            (109, 0x11),
            (111, 1),
            (113, 1),
            (114, 1),
            (115, 9),
        ):
            with self.assertRaises(UnsupportedCommand):
                decode_frame(
                    changed(packet, offset, value, repair_checksum=True),
                    IDENTITY,
                    Direction.REQUEST,
                    allow_mode_trial=True,
                )
        decoder = StreamDecoder(IDENTITY, Direction.REQUEST, allow_mode_trial=True)
        self.assertEqual(decoder.feed(packet)[0].command, Command.GROUP_SET)

    def test_non_heat_temperature_fixed_payload_and_gate(self):
        for mode in (Mode.COOL, Mode.DRY):
            for target in range(16, 31):
                for fan in Fan:
                    for swing in range(4):
                        packet = encode_non_heat_temperature_trial(
                            IDENTITY, 42, mode, target, fan, swing
                        )
                        expected = bytes.fromhex("ffff22000000000000014d5f0000000000000000000000")
                        expected += bytes((mode.value, 0, fan.value, 0, swing))
                        expected += bytes.fromhex("000100000000")
                        expected += bytes(
                            (0, target - 16, 0xD0 + mode.value + fan.value + swing + target - 16)
                        )
                        self.assertEqual(packet[80:], expected)
                        self.assertEqual(
                            decode_frame(
                                packet,
                                IDENTITY,
                                Direction.REQUEST,
                                allow_non_heat_temperature_trial=True,
                            ).command,
                            Command.GROUP_SET,
                        )
                        if (target, fan, swing) != (24, Fan.AUTO, 0):
                            with self.assertRaises(UnsupportedCommand):
                                decode_frame(
                                    packet,
                                    IDENTITY,
                                    Direction.REQUEST,
                                    allow_swing_trial=True,
                                    allow_mode_trial=True,
                                )
        packet = encode_non_heat_temperature_trial(IDENTITY, 42, Mode.DRY, 23, Fan.LOW, 3)
        for offset, value in (
            (84, 1),
            (92, 1),
            (102, 1),
            (103, 0),
            (103, 3),
            (104, 1),
            (105, 4),
            (106, 1),
            (107, 4),
            (109, 0x11),
            (111, 1),
            (113, 1),
            (114, 1),
            (115, 15),
        ):
            with self.assertRaises(UnsupportedCommand):
                decode_frame(
                    changed(packet, offset, value, repair_checksum=True),
                    IDENTITY,
                    Direction.REQUEST,
                    allow_non_heat_temperature_trial=True,
                )
        for mode in (Mode.SMART, Mode.HEAT, Mode.FAN, 1, None):
            with self.assertRaises(UnsupportedCommand):
                encode_non_heat_temperature_trial(IDENTITY, 42, mode, 23, Fan.LOW, 3)
        for invalid in (15, 31, 23.0, True):
            with self.assertRaises(UnsupportedCommand):
                encode_non_heat_temperature_trial(IDENTITY, 42, Mode.DRY, invalid, Fan.LOW, 3)
        with self.assertRaises(UnsupportedCommand):
            encode_mode_trial(IDENTITY, 42, Mode.SMART, 25)
        decoder = StreamDecoder(IDENTITY, Direction.REQUEST, allow_non_heat_temperature_trial=True)
        self.assertEqual(decoder.feed(packet)[0].command, Command.GROUP_SET)

    def test_expanded_mode_fixed_mask_and_gate(self):
        for mode in (Mode.HEAT, Mode.COOL, Mode.DRY, Mode.SMART):
            for target in range(16, 31):
                for fan in Fan:
                    for swing in range(4):
                        packet = encode_expanded_mode_trial(IDENTITY, 42, mode, target, fan, swing)
                        data = packet[80:]
                        self.assertEqual(
                            data[22:36],
                            bytes(
                                (
                                    0,
                                    mode.value,
                                    0,
                                    fan.value,
                                    0,
                                    swing,
                                    0,
                                    1,
                                    0,
                                    0,
                                    0,
                                    0,
                                    0,
                                    target - 16,
                                )
                            ),
                        )
                        self.assertEqual(
                            data[-1], (0xD0 + mode.value + fan.value + swing + target - 16)
                        )
                        self.assertEqual(
                            decode_frame(
                                packet, IDENTITY, Direction.REQUEST, allow_expanded_mode_trial=True
                            ).command,
                            Command.GROUP_SET,
                        )
                        if mode is Mode.SMART and (target, fan, swing) != (24, Fan.AUTO, 0):
                            with self.assertRaises(UnsupportedCommand):
                                decode_frame(
                                    packet,
                                    IDENTITY,
                                    Direction.REQUEST,
                                    allow_mode_trial=True,
                                    allow_non_heat_temperature_trial=True,
                                    allow_swing_trial=True,
                                )
        packet = encode_expanded_mode_trial(IDENTITY, 42, Mode.SMART, 23, Fan.MEDIUM, 3)
        for offset, value in (
            (84, 1),
            (92, 1),
            (102, 1),
            (103, 3),
            (104, 1),
            (105, 4),
            (106, 1),
            (107, 4),
            (109, 0),
            (109, 0x11),
            (111, 1),
            (113, 1),
            (114, 1),
            (115, 15),
        ):
            with self.assertRaises(UnsupportedCommand):
                decode_frame(
                    changed(packet, offset, value, repair_checksum=True),
                    IDENTITY,
                    Direction.REQUEST,
                    allow_expanded_mode_trial=True,
                )
        for mode in (Mode.FAN, 2, None, True):
            with self.assertRaises(UnsupportedCommand):
                encode_expanded_mode_trial(IDENTITY, 42, mode, 23, Fan.MEDIUM, 3)
        decoder = StreamDecoder(IDENTITY, Direction.REQUEST, allow_expanded_mode_trial=True)
        self.assertEqual(decoder.feed(packet)[0].command, Command.GROUP_SET)

    def test_group_and_other_commands_are_unavailable(self):
        for command in (
            Command.GROUP_SET,
            Command.STATUS,
            Command.AUXILIARY_REPORT,
            0x6001,
            0x4D01,
        ):
            with self.subTest(command=command), self.assertRaises(UnsupportedCommand):
                encode_request(IDENTITY, 42, command)
        data = changed(encode_request(IDENTITY, 1, Command.OFF), 91, 0x5F, repair_checksum=True)
        with self.assertRaises(UnsupportedCommand):
            decode_frame(data, IDENTITY, Direction.REQUEST)

    def test_sequences_and_identity_validation(self):
        for invalid in (-1, 256, True, 1.5, "1"):
            with self.subTest(invalid=invalid), self.assertRaises(ProtocolError):
                encode_request(IDENTITY, invalid, Command.QUERY)
        for valid in ("02000000000a", "02:00:00:00:00:0a", "02-00-00-00-00-0a"):
            self.assertEqual(normalize_identity(valid), "02000000000A")
        for invalid in ("", "02:00:00:00:00", "02:00-00:00:00:01", "ZZ0000000001", None):
            with self.subTest(invalid=invalid), self.assertRaises(IdentityError):
                normalize_identity(invalid)
        with self.assertRaises(IdentityError):
            decode_frame(status(identity=OTHER_IDENTITY), IDENTITY, Direction.RESPONSE)

    def test_every_split_point_for_both_directions(self):
        for direction, data in (
            (Direction.RESPONSE, status()),
            (Direction.REQUEST, encode_request(IDENTITY, 42, Command.QUERY)),
        ):
            for split in range(len(data) + 1):
                with self.subTest(direction=direction, split=split):
                    decoder = StreamDecoder(IDENTITY, direction)
                    result = decoder.feed(data[:split]) + decoder.feed(data[split:])
                    self.assertEqual(len(result), 1)
                    self.assertEqual(result[0].sequence, 42)
                    self.assertEqual(decoder.buffered_bytes, 0)

    def test_bytewise_and_coalesced(self):
        data = status(seq=42) + status(seq=0, kind=6)
        decoder = StreamDecoder(IDENTITY)
        frames = []
        for byte in data:
            frames.extend(decoder.feed(bytes((byte,))))
        self.assertEqual(
            [f.kind for f in frames], [FrameType.CORRELATED_STATUS, FrameType.PUSH_STATUS]
        )
        decoder = StreamDecoder(IDENTITY)
        self.assertEqual(len(decoder.feed(data * 16)), 32)
        self.assertEqual(decoder.buffered_bytes, 0)

    def test_startup_report_and_status_every_tcp_split(self):
        report = auxiliary_report()
        self.assertEqual(len(report), 99)
        self.assertEqual(report[-1], 0x7D)  # synthetic reserved bytes are zero
        data = report + status(seq=0, kind=6) + status(seq=1) + status(seq=0, kind=6)
        for split in range(len(data) + 1):
            with self.subTest(split=split):
                decoder = StreamDecoder(IDENTITY)
                frames = decoder.feed(data[:split]) + decoder.feed(data[split:])
                self.assertEqual(
                    [f.kind for f in frames],
                    [
                        FrameType.AUXILIARY_REPORT,
                        FrameType.PUSH_STATUS,
                        FrameType.CORRELATED_STATUS,
                        FrameType.PUSH_STATUS,
                    ],
                )
                self.assertEqual([f.sequence for f in frames], [0, 0, 1, 0])
                self.assertEqual(decoder.buffered_bytes, 0)
                self.assertEqual(frames[0].command, Command.AUXILIARY_REPORT)
        frame = decode_frame(auxiliary_report(payload=b"\x01" * 6), IDENTITY, Direction.RESPONSE)
        with self.assertRaises(ProtocolError):
            decode_state(frame)

    def test_auxiliary_report_remains_strict(self):
        report = auxiliary_report()
        invalid = (
            auxiliary_report(identity=OTHER_IDENTITY),
            auxiliary_report(seq=1),
            changed(report, 89, 6, repair_checksum=True),
            changed(report, 90, 0x6D, repair_checksum=True),
            changed(report, 82, 15, repair_checksum=True),
            changed(report, 83, 1, repair_checksum=True),
            changed(report, 98, 0),
            changed(report, 79, 18),
            changed(report, 72, 1),
            changed(report, 76, 1),
            changed(
                changed(changed(status(seq=0), 89, 4), 90, 0x0F),
                91,
                0x5A,
                repair_checksum=True,
            ),
        )
        for bad in invalid:
            with self.subTest(data=bad.hex()):
                decoder = StreamDecoder(IDENTITY)
                with self.assertRaises(ProtocolError):
                    decoder.feed(bad + status())
                with self.assertRaises(ProtocolError):
                    decoder.feed(status())
        with self.assertRaises(ProtocolError):
            decode_frame(changed(report, 3, 0x14), IDENTITY, Direction.REQUEST)

    def test_bad_frame_matrix(self):
        original = status()
        invalid = [
            changed(original, 3, 0x14),  # wrong direction
            changed(original, 72, 1),  # sequence high byte
            changed(original, 76, 1),  # length high byte
            changed(original, 79, 255),
            changed(original, 40, ord("a")),
            changed(original, 80, 0),
            changed(original, 82, 33, repair_checksum=True),
            changed(original, 83, 0x40, repair_checksum=True),
            changed(original, 83, 1, repair_checksum=True),
            changed(original, 89, 1, repair_checksum=True),
            changed(original, 90, 0x60, repair_checksum=True),
            changed(original, 90, 0x4D, repair_checksum=True),
            changed(original, 89, 6, repair_checksum=True),  # push nonzero seq
            changed(original, 116, original[116] ^ 1),
            original[:-1],
            original + b"\x00",
        ]
        for number, data in enumerate(invalid):
            with self.subTest(number=number), self.assertRaises(ProtocolError):
                decode_frame(data, IDENTITY, Direction.RESPONSE)

    def test_invalid_direction_and_request_class_or_length(self):
        with self.assertRaises(ProtocolError):
            StreamDecoder(IDENTITY, 0x2715)
        with self.assertRaises(ProtocolError):
            decode_frame(status(), IDENTITY, 0x2715)
        with self.assertRaises(ProtocolError):
            decode_frame(status()[:79], IDENTITY, Direction.RESPONSE)
        request = encode_request(IDENTITY, 1, Command.QUERY)
        bad_class = changed(request, 89, 2, repair_checksum=True)
        with self.assertRaises(ProtocolError):
            decode_frame(bad_class, IDENTITY, Direction.REQUEST)
        wrong_length = bytearray(status())
        wrong_length[3] = 0x14
        wrong_length[89:92] = bytes.fromhex("014d01")
        wrong_length[-1] = sum(wrong_length[82:-1]) & 255
        with self.assertRaises(ProtocolError):
            decode_frame(bytes(wrong_length), IDENTITY, Direction.REQUEST)

    def test_response_reserved_byte_not_assumed_zero(self):
        data = changed(status(), 88, 0x17, repair_checksum=True)
        frame = decode_frame(data, IDENTITY, Direction.RESPONSE)
        self.assertEqual(frame.inner[8], 0x17)

    def test_failure_is_fatal_and_buffers_bounded(self):
        decoder = StreamDecoder(IDENTITY)
        self.assertEqual(decoder.feed(status()[:116]), [])
        self.assertEqual(decoder.buffered_bytes, 116)
        with self.assertRaises(ProtocolError):
            decoder.end_of_stream()
        self.assertEqual(decoder.buffered_bytes, 0)
        with self.assertRaises(ProtocolError):
            decoder.feed(status())
        decoder = StreamDecoder(IDENTITY)
        with self.assertRaises(ProtocolError):
            decoder.feed(b"x" * (MAX_CHUNK + 1))
        self.assertEqual(decoder.buffered_bytes, 0)
        with self.assertRaises(ProtocolError):
            decoder.feed(status())
        decoder = StreamDecoder(IDENTITY)
        with self.assertRaises(ProtocolError):
            decoder.feed(status() + changed(status(), 116, 0))
        self.assertEqual(decoder.buffered_bytes, 0)

    def test_clean_eof_invalidates_decoder(self):
        decoder = StreamDecoder(IDENTITY)
        decoder.feed(status())
        decoder.end_of_stream()
        with self.assertRaises(ProtocolError):
            decoder.feed(status())

    def test_frame_repr_redacts_identity_and_raw_data(self):
        frame = decode_frame(status(), IDENTITY, Direction.RESPONSE)
        self.assertNotIn(IDENTITY, repr(frame))
        self.assertNotIn("inner=", repr(frame))


class StateTests(unittest.TestCase):
    def decode(self, **kw):
        return decode_state(decode_frame(status(**kw), IDENTITY, Direction.RESPONSE))

    def test_confirmed_reference_values(self):
        state = self.decode(ambient=17, mode=2, fan=1, swing=1, flags=1, target=23)
        self.assertEqual((state.ambient_temperature, state.target_temperature), (17, 23))
        self.assertEqual((state.mode, state.fan), (Mode.HEAT, Fan.MEDIUM))
        self.assertTrue(state.power)
        self.assertTrue(state.vertical_oscillation)
        self.assertFalse(state.horizontal_oscillation)

    def test_all_oscillator_combinations(self):
        for word in range(4):
            with self.subTest(word=word):
                state = self.decode(swing=word)
                self.assertEqual(state.vertical_oscillation, bool(word & 1))
                self.assertEqual(state.horizontal_oscillation, bool(word & 2))

    def test_power_independent_of_dynamic_flag(self):
        for flags in (0, 1, 0x10, 0x11):
            self.assertEqual(self.decode(flags=flags).power, bool(flags & 1))

    def test_ambient_guard_never_falls_back_to_byte15(self):
        for ambient in (0, 10, 51, 256, 65535):
            self.assertIsNone(self.decode(ambient=ambient, byte15=25).ambient_temperature)
        for ambient in (11, 17, 26, 50):
            self.assertEqual(self.decode(ambient=ambient).ambient_temperature, ambient)

    def test_unknown_mode_fan_setpoint_preserved_as_unknown(self):
        state = self.decode(mode=255, fan=255, target=31, swing=0x104)
        self.assertIsNone(state.mode)
        self.assertIsNone(state.fan)
        self.assertIsNone(state.target_temperature)
        self.assertEqual(state.raw_mode, 255)
        self.assertEqual(state.raw_fan, 255)
        self.assertEqual(state.airflow_word, 0x104)

    def test_paired_push_and_response_decode_identically(self):
        self.assertEqual(self.decode(seq=42), self.decode(seq=0, kind=6))

    def test_request_is_not_status(self):
        frame = decode_frame(
            encode_request(IDENTITY, 1, Command.QUERY), IDENTITY, Direction.REQUEST
        )
        with self.assertRaises(ProtocolError):
            decode_state(frame)


if __name__ == "__main__":
    unittest.main()
