import json
from pathlib import Path
import unittest

from heatzy_local.products import pilote_soc_c3 as codec

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "pilote_soc_c3.json").read_text())


class CodecTests(unittest.TestCase):
    def test_captured_states(self):
        for name in ("stateReport", "localFrostStateReport", "frostStateReport"):
            frame = bytes.fromhex(FIXTURE["frames"][name])
            state = codec.decode_state(frame[8:])
            for key, value in FIXTURE["expected"][name].items():
                self.assertEqual(state[key], value, (name, key))
            self.assertEqual(len([key for key in state if key.startswith("p")]), 84)
            for day in range(1, 8):
                for block in range(1, 13):
                    self.assertEqual(state[f"p{day}_data{block}"], frame[9 + 1 + (day - 1) * 12 + block - 1])
            self.assertEqual(state, codec.decode_state(frame[9:]))

    def test_frost_frame_exact_reference(self):
        self.assertEqual(codec.create_control_request(1, {"mode": "fro"}).hex(),
                         FIXTURE["frames"]["frostControlRequest"])

    def test_control_masks_and_validation(self):
        payload = codec.encode_control({"mode": "eco", "lock_switch": True})
        self.assertEqual(payload[1:13].hex(), "008000000000000000000001")
        self.assertEqual((payload[13], payload[13 + 87]), (1, 1))
        payload = codec.encode_control({"derog_mode": 2, "time_hour": 37,
                                        "timer_switch": True, "p7_data12": 85})
        self.assertEqual(payload[1:13].hex(), "0a3000000000000000000000")
        for command in ({}, {"mode": "other"}, {"lock_switch": 1}, {"time_week": 0},
                        {"time_hour": 48}, {"p8_data1": 0}, {"p1_data1": 256},
                        {"time_min": 0}, {"timer_switch": 0}, {"derog_time": True}):
            with self.subTest(command=command), self.assertRaises(ValueError):
                codec.encode_control(command)
        for sequence in (-1, 2 ** 32, True):
            with self.assertRaises(ValueError):
                codec.create_control_request(sequence, {"mode": "fro"})
        with self.assertRaises(ValueError):
            codec.decode_state(b"short")

    def test_control_confirmation(self):
        state = codec.decode_state(bytes.fromhex(FIXTURE["frames"]["frostStateReport"])[8:])
        self.assertTrue(codec.is_control_applied(state, {"mode": "fro", "lock_switch": False, "p1_data4": 85}))
        self.assertFalse(codec.is_control_applied(state, {"lock_switch": True}))


