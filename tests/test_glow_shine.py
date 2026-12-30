import json
from pathlib import Path
import unittest

from heatzy_local.products import glow_shine as codec

FRAMES = json.loads((Path(__file__).parent / "fixtures" / "glow_shine.json").read_text())["frames"]


def frame(name):
    return bytes.fromhex(FRAMES[name])


def report(first, current, derogation=0, duration=0):
    return (bytes([4, first, 0xc8, 0, 0x96, 0, 0, 0x80, 0, 1, 0, 0x2b])
            + bytes([0x55]) * 84 + bytes([0, derogation, 0, 0, current, 0, 5, duration]))


class GlowShineCodecTests(unittest.TestCase):
    def test_mode_power_and_current_mode(self):
        for first, mode, power, current in ((5, "fro", 1, 2), (1, "cft", 1, 0),
                                            (1, "cft", 1, 1), (3, "eco", 1, 1),
                                            (2, "eco", 0, 1), (7, "stop", 1, 1)):
            state = codec.decode_state(report(first, current))
            self.assertEqual((state["mode"], state["on_off"], state["cur_mode"]), (mode, power, current))
            self.assertEqual(state, codec.decode_state(report(first, current)[1:]))

    def test_captured_lock_reports(self):
        for name, lock in (("lock_report", 1), ("unlock_report", 0)):
            state = codec.decode_state(frame(name)[8:])
            self.assertEqual((state["LOCK_C"], state["cur_mode"], state["derog_mode"], state["derog_time"]),
                             (lock, 2, 1, 10))
            self.assertTrue(codec.is_control_applied(state, {"LOCK_C": bool(lock)}))

    def test_program_reports(self):
        cases = (("program_report_extended", 12, [[0, 0, 0] + [170] * 6 + [85] * 3] * 5 + [[85] * 12, [0] * 12]),
                 ("program_report", 8, [[170] * 12] + [[0, 0, 0] + [170] * 6 + [85] * 3] * 4 + [[0] * 12, [170] * 12]))
        for name, offset, days in cases:
            state = codec.decode_state(frame(name)[offset:])
            for day in range(1, 8):
                for block in range(1, 13):
                    self.assertEqual(state[f"p{day}_data{block}"], days[day - 1][block - 1])

    def test_captured_commands(self):
        cases = (("lock_command", 1, {"LOCK_C": 1}), ("unlock_command", 2, {"LOCK_C": 0}),
                 ("partial_program_command", 2, {f"p1_data{i}": 170 for i in (1, 2, 3, 10, 11, 12)}),
                 ("day_six_command", 4, {f"p6_data{i}": 0 for i in range(1, 13)}),
                 ("clear_derogation_command", 1, {"derog_mode": 0}),
                 ("program_on_command", 1, {"derog_mode": 1, "on_off": 1}))
        for name, sequence, update in cases:
            with self.subTest(name=name):
                self.assertEqual(codec.create_control_request(sequence, update), frame(name))

    def test_independent_mode_and_power(self):
        for mode, sequence, value in (("cft", 1, 1), ("eco", 2, 3), ("fro", 3, 5)):
            first = codec.create_control_request(sequence, {"on_off": 1, "mode": mode})
            second = codec.create_control_request(sequence, {"mode": mode, "on_off": 1})
            self.assertEqual(first, second)
            self.assertEqual(first[25:27], bytes([3, value]))
            self.assertTrue(codec.is_control_applied(codec.decode_state(report(value, 1)), {"mode": mode, "on_off": 1}))

    def test_duration_and_full_day_masks(self):
        result = codec.create_control_request(3, {"derog_time": 10})
        self.assertEqual(result[:14].hex(), "000000037c000093000000030180")
        self.assertEqual(result[-1], 10)
        for day, value, mask in ((6, 0, "00000fff000000000000000000"), (7, 170, "00fff000000000000000000000")):
            update = {f"p{day}_data{i}": value for i in range(1, 13)}
            result = codec.create_control_request(3, update)
            self.assertEqual(result[13:26].hex(), mask)
            self.assertEqual(result[26 + 11 + (day - 1) * 12:26 + 11 + day * 12], bytes([value]) * 12)
        state = codec.decode_state(report(3, 1, 1, 10))
        self.assertTrue(codec.is_control_applied(state, {"on_off": True, "derog_mode": 1, "derog_time": 10}))
        self.assertFalse(codec.is_control_applied(state, {"on_off": False}))

    def test_invalid_inputs(self):
        for update in ({}, {"p1_data1": 256}, {"p1_data1": -1}, {"p1_data1": 0.5},
                       {"p0_data1": 0}, {"p1_data13": 0}, {"mode": "invalid"}, {"LOCK_C": 2},
                       {"derog_mode": 6}, {"derog_time": True}, {"on_off": 1.0}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                codec.encode_control(update)
        for sequence in (-1, 2**32, True):
            with self.assertRaises(ValueError):
                codec.create_control_request(sequence, {"mode": "eco"})
        with self.assertRaises(ValueError):
            codec.decode_state(bytes(96))
        with self.assertRaises(TypeError):
            codec.decode_state("invalid")
