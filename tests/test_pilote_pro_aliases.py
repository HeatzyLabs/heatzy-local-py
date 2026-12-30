import unittest

from heatzy_local.products import pilote_pro as codec
from heatzy_local.products import pilote_pro_aliases as aliases


class PiloteProAliasTests(unittest.TestCase):
    def test_expand_shared_and_presence_aliases(self):
        command = {"derogation": "presence", "derogationTime": 30, "dayOfWeek": 5,
                   "programSwitch": True, "lock": False}
        expected = {"derog_mode": 3, "derog_time": 30, "time_week": 5,
                    "timer_switch": True, "lock_switch": False}
        self.assertEqual(aliases.expand_aliases(command), expected)
        codec.encode_control(expected)
        self.assertEqual(command["derogation"], "presence")

    def test_read_aliases_and_preserve_original(self):
        state = {"mode": "eco", "cur_mode": "fro", "lock_switch": 1, "timer_switch": 0,
                 "derog_mode": 3, "derog_time": 30, "time_hour": 37, "time_week": 4}
        self.assertEqual(aliases.apply_aliases(state), {
            "mode": "eco", "cur_mode": "fro", "lock": True, "programSwitch": False,
            "derogation": "presence", "derogationTime": 30, "localTime": "18:30", "dayOfWeek": 4})
        self.assertEqual(state["lock_switch"], 1)

    def test_temperatures_and_compensation(self):
        state = {"cft_temp": 215, "eco_temp": 170, "cur_temp": 122, "com_temp": 30}
        self.assertEqual(aliases.apply_aliases(state), {"comfortTemp": 21.5, "ecoTemp": 17,
                                                        "currentTemp": 12.2, "compensation": -2})
        self.assertEqual(aliases.expand_aliases({"comfortTemp": 21.5, "ecoTemp": 17, "compensation": -2}),
                         {"cft_temp": 215, "eco_temp": 170, "com_temp": 30})
        for raw, converted in ((0, -5), (50, 0), (100, 5)):
            self.assertEqual(aliases.apply_aliases({"com_temp": raw}), {"compensation": converted})
            self.assertEqual(aliases.expand_aliases({"compensation": converted}), {"com_temp": raw})
        self.assertEqual(aliases.apply_aliases({"cur_temp": "invalid"}), {"cur_temp": "invalid"})
        self.assertEqual(aliases.apply_aliases({"cft_temp": 301}), {"cft_temp": 301})
        self.assertEqual(aliases.apply_aliases({"cft_temp": 215, "comfortTemp": 20}),
                         {"cft_temp": 215, "comfortTemp": 20})

    def test_programs_and_unrecognized_values(self):
        state = {"time_hour": 48, "time_week": 8}
        for day in range(1, 8):
            for block in range(1, 13):
                state[f"p{day}_data{block}"] = day * 10 + block
        result = aliases.apply_aliases(state)
        self.assertEqual((result["time_hour"], result["time_week"], result["programs"][6][11]), (48, 8, 82))
        self.assertNotIn("p7_data12", result)
        self.assertEqual(aliases.expand_aliases({"programs": result["programs"]})["p7_data12"], 82)
        codec.encode_control(aliases.expand_aliases({"programs": result["programs"]}))

    def test_reject_unsupported_invalid_and_conflicting_commands(self):
        cases = ({"localTime": "18:30"}, {"currentTemp": 20}, {"comfortTemp": 21.55},
                 {"ecoTemp": 20}, {"compensation": float("nan")}, {"comfortTemp": True},
                 {"derogation": "presence", "derog_mode": 0}, {"comfortTemp": 21.5, "cft_temp": 210},
                 {"lock": True, "lock_switch": False})
        for command in cases:
            with self.subTest(command=command), self.assertRaises(ValueError):
                aliases.expand_aliases(command)
        self.assertEqual(aliases.expand_aliases({"comfortTemp": 21.5, "cft_temp": 215}), {"cft_temp": 215})
        with self.assertRaises(TypeError):
            aliases.apply_aliases([])
        with self.assertRaises(TypeError):
            aliases.expand_aliases([])
