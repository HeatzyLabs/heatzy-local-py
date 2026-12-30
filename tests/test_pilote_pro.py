import json
from pathlib import Path
import unittest

from heatzy_local.products import pilote_pro as codec

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "pilote_pro.json").read_text())["frames"]


def frame(name):
    return bytes.fromhex(FIXTURE[name])


class PiloteProCodecTests(unittest.TestCase):
    def test_decode_captured_states(self):
        state = codec.decode_state(frame("stopStatePayload"))
        self.assertNotIn("window_switch", state)
        for key, value in {"mode": "stop", "cur_mode": "stop", "lock_switch": 0,
                           "time_week": 5, "com_temp": 50, "cft_temp": 210,
                           "eco_temp": 140, "cur_temp": 122, "cur_humi": 85}.items():
            self.assertEqual(state[key], value, key)
        for day in range(1, 8):
            for block in range(1, 13):
                index = 1 + (day - 1) * 12 + block - 1
                self.assertEqual(state[f"p{day}_data{block}"], frame("stopStatePayload")[1 + index])
        self.assertEqual(state, codec.decode_state(frame("stopStatePayload")[1:]))
        eco = codec.decode_state(frame("ecoUnlockedStateReport")[8:])
        self.assertEqual((eco["mode"], eco["cur_mode"], eco["lock_switch"], eco["eco_temp"]),
                         ("eco", "eco", 0, 170))
        self.assertEqual(codec.decode_state(frame("comfortStateReport")[12:])["cur_mode"], "cft")
        self.assertEqual(codec.decode_state(frame("frostStateReport")[8:])["cur_mode"], "fro")
        boost = codec.decode_state(frame("boostAfterFrostStateReport")[8:])
        self.assertEqual((boost["mode"], boost["cur_mode"]), ("cft", "fro"))

    def test_mode_values_and_unknown_mode(self):
        payload = bytearray(frame("stopStatePayload"))
        for value, expected in ((0x41, "cft1"), (0x51, "cft2"), (0x61, None)):
            payload[102] = value
            self.assertEqual(codec.decode_state(payload)["cur_mode"], expected)

    def test_control_requests_match_captures(self):
        cases = [
            ("unlockControlRequest", 1, {"lock_switch": False}),
            ("lockControlRequest", 1, {"lock_switch": True}),
            ("clearDerogationModeControlRequest", 4, {"derog_mode": 0}),
            ("derogationTimeControlRequest", 4, {"derog_time": 6}),
            ("ecoModeControlRequest", 10, {"mode": "eco"}),
            ("timerOnControlRequest", 1, {"timer_switch": True}),
            ("calibrationControlRequest", 4, {"com_temp": 70}),
            ("ecoTemperatureControlRequest", 9, {"eco_temp": 160}),
            ("comfortTemperatureControlRequest", 11, {"cft_temp": 240}),
            ("presenceDerogationControlRequest", 1, {"derog_mode": 3}),
            ("mondayProgramControlRequest", 11, {"p1_data1": 0}),
            ("wednesdayProgramControlRequest", 1, {"p3_data1": 170}),
            ("thursdayProgramControlRequest", 2, {"p4_data1": 85}),
        ]
        for name, sequence, update in cases:
            with self.subTest(name=name):
                self.assertEqual(codec.create_control_request(sequence, update), frame(name))

    def test_temperatures_and_program_mask_boundaries(self):
        payload = codec.encode_control({"cft_temp": 300, "eco_temp": 190})
        self.assertEqual(payload[1], 0x18)
        self.assertEqual(payload[14 + 97:14 + 101].hex(), "012c00be")
        state = bytearray(frame("stopStatePayload"))
        state[98:100] = (300).to_bytes(2, "big")
        self.assertEqual((codec.decode_state(state)["cft_temp"], codec.decode_state(state)["eco_temp"]), (300, 140))
        for field in ("p1_data1", "p1_data6", "p1_data7", "p7_data12"):
            encoded = codec.encode_control({field: 255})
            self.assertEqual(sum(byte.bit_count() for byte in encoded[1:14]), 1)

    def test_applied_and_rejected_controls(self):
        state = codec.decode_state(frame("ecoUnlockedStateReport")[8:])
        self.assertTrue(codec.is_control_applied(state, {"mode": "eco", "lock_switch": False,
                                                        "eco_temp": 170, "com_temp": 50, "p1_data4": 170}))
        self.assertFalse(codec.is_control_applied(state, {"lock_switch": True}))
        invalid = ({}, {"window_switch": True}, {"time_hour": 24}, {"lock": True},
                   {"mode": "invalid"}, {"eco_temp": 200}, {"cft_temp": 301},
                   {"eco_temp": 99}, {"time_week": 0}, {"lock_switch": 1},
                   {"p8_data1": 2}, {"p1_data1": True}, {"derog_mode": 4})
        for command in invalid:
            with self.subTest(command=command), self.assertRaises(ValueError):
                codec.encode_control(command)
        for sequence in (-1, 2**32, True):
            with self.assertRaises(ValueError):
                codec.create_control_request(sequence, {"mode": "eco"})
        with self.assertRaises(ValueError):
            codec.decode_state(bytes(96))
        with self.assertRaises(TypeError):
            codec.decode_state("bad")
