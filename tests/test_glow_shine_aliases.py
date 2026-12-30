import unittest

from heatzy_local.products import glow_shine as codec
from heatzy_local.products import glow_shine_aliases as aliases


class GlowShineAliasTests(unittest.TestCase):
    def test_temperature_aliases_from_state(self):
        state = {"cft_tempL": 170, "cft_tempH": 1, "eco_tempL": 150, "eco_tempH": 0,
                 "cur_tempL": 140, "cur_tempH": 0, "com_temp": 5}
        self.assertEqual(aliases.apply_aliases(state), {"comfortTemp": 27, "ecoTemp": 15,
                                                       "currentTemp": 14, "com_temp": 5})
        self.assertEqual(state["cft_tempL"], 170)
        for value in ({"cft_tempL": 44}, {"cft_tempL": 255, "cft_tempH": 255},
                      {"cft_tempL": 200, "cft_tempH": 0, "comfortTemp": 23},
                      {"eco_tempL": True, "eco_tempH": 0}):
            self.assertEqual(aliases.apply_aliases(value), value)

    def test_temperature_command_aliases(self):
        for value, expected in ((25, (250, 0)), (25.5, (255, 0)),
                                (25.6, (156, 1)), (27, (170, 1)), (30, (200, 1))):
            self.assertEqual(aliases.expand_aliases({"comfortTemp": value}),
                             {"cft_tempL": expected[0], "cft_tempH": expected[1]})
        self.assertEqual(aliases.expand_aliases({"comfortTemp": 25, "ecoTemp": 11.5}),
                         {"cft_tempL": 250, "cft_tempH": 0, "eco_tempL": 115, "eco_tempH": 0})
        for command in ({"currentTemp": 20}, {"comfortTemp": 30.1}, {"comfortTemp": 25.55},
                        {"ecoTemp": 9.9}, {"comfortTemp": 27, "cft_tempL": 200},
                        {"ecoTemp": 11.5, "eco_tempH": 1}):
            with self.subTest(command=command), self.assertRaises(ValueError):
                aliases.expand_aliases(command)

    def test_read_program_and_vacation_modes(self):
        for value, program, derogation in ((0, False, "none"), (1, True, "none"), (2, False, "vacation")):
            state = {"LOCK_C": 1, "derog_mode": value, "derog_time": 10}
            self.assertEqual(aliases.apply_aliases(state), {"lock": True, "programSwitch": program,
                                                           "derogation": derogation, "derogationTime": 10})
            self.assertIn("derog_mode", state)
        for state in ({"derog_mode": 3}, {"LOCK_C": 2}, {"derog_mode": True},
                      {"derog_time": 1.5}, {"derog_mode": 2, "programSwitch": True},
                      {"derog_mode": 1, "derogation": "vacation"}, {"LOCK_C": 1, "lock": False}):
            self.assertEqual(aliases.apply_aliases(state), state)

    def test_programs_only_group_complete_valid_fields(self):
        state = {f"p{day}_data{block}": day * 10 + block
                 for day in range(1, 8) for block in range(1, 13)}
        result = aliases.apply_aliases(state)
        self.assertEqual((result["programs"][0][0], result["programs"][6][11]), (11, 82))
        self.assertNotIn("p1_data1", result)
        self.assertEqual(aliases.expand_aliases({"programs": result["programs"]}), state)
        del state["p7_data12"]
        self.assertEqual(aliases.apply_aliases(state), state)
        state["p7_data12"] = 1.5
        self.assertEqual(aliases.apply_aliases(state), state)
        state["p7_data12"] = 82
        state["programs"] = "existing"
        self.assertEqual(aliases.apply_aliases(state), state)

    def test_expand_aliases_and_encode(self):
        command = {"lock": True, "programSwitch": True, "derogationTime": 10}
        expected = {"LOCK_C": True, "derog_mode": 1, "derog_time": 10}
        self.assertEqual(aliases.expand_aliases(command), expected)
        self.assertEqual(codec.encode_control(aliases.expand_aliases(command)), codec.encode_control(expected))
        self.assertEqual(aliases.expand_aliases({"derogation": "vacation"}), {"derog_mode": 2})
        self.assertEqual(aliases.expand_aliases({"derogation": "none", "programSwitch": False}), {"derog_mode": 0})
        self.assertEqual(aliases.expand_aliases({"programs": [[85] * 12 for _ in range(7)]})["p7_data12"], 85)

    def test_invalid_and_conflicting_aliases(self):
        commands = ({"derogation": "boost"}, {"programSwitch": True, "derogation": "vacation"},
                    {"derogation": "vacation", "derog_mode": 1}, {"lock": True, "LOCK_C": False},
                    {"programSwitch": 1}, {"derogationTime": 1.5}, {"programs": [[1]]},
                    {"localTime": "12:00"}, {"currentTemp": 20})
        for command in commands:
            with self.subTest(command=command), self.assertRaises(ValueError):
                aliases.expand_aliases(command)
        with self.assertRaises(TypeError):
            aliases.apply_aliases([])
        with self.assertRaises(TypeError):
            aliases.expand_aliases([])
