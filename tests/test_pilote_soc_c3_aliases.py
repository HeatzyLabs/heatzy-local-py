import unittest

from heatzy_local.products import pilote_soc_c3 as codec
from heatzy_local.products import pilote_soc_c3_aliases as aliases


class AliasTests(unittest.TestCase):
    def test_alias_expansion_and_half_hour_rounding(self):
        programs = [[85] * 12 for _ in range(7)]
        result = aliases.expand_aliases({"lock": True, "programSwitch": False,
                                      "derogation": "boost", "derogationTime": 30,
                                      "dayOfWeek": 4, "localTime": "18:30", "programs": programs})
        for key, value in {"lock_switch": True, "timer_switch": False, "derog_mode": 2,
                           "derog_time": 30, "time_week": 4, "time_hour": 37,
                           "p1_data1": 85, "p7_data12": 85}.items():
            self.assertEqual(result[key], value)
        codec.encode_control(result)
        for value, slot in (("00:00", 0), ("18:15", 36), ("18:29", 36),
                            ("18:30", 37), ("18:59", 37), ("23:59", 47)):
            self.assertEqual(aliases.expand_aliases({"localTime": value}), {"time_hour": slot})
        for command in ({"programs": programs, "p7_data12": 0}, {"lock": True, "lock_switch": False},
                        {"derogation": "presence"}, {"localTime": "24:00"},
                        {"programSwitch": 1}, {"programs": [[1]]}, {"currentTemp": 20}):
            with self.subTest(command=command), self.assertRaises(ValueError):
                aliases.expand_aliases(command)

    def test_state_aliases_and_preservation(self):
        raw = {"mode": "eco", "lock_switch": 1, "derog_mode": 2, "timer_switch": 0, "p1_data1": 85}
        self.assertEqual(aliases.apply_aliases(raw), {"mode": "eco", "lock": True,
                                                    "derogation": "boost", "programSwitch": False,
                                                    "p1_data1": 85})
        self.assertIn("lock_switch", raw)
        for raw, expected in (({"time_hour": 37}, {"localTime": "18:30"}),
                              ({"time_hour": 48}, {"time_hour": 48}),
                              ({"time_week": 0}, {"time_week": 0}),
                              ({"lock_switch": 1, "lock": False}, {"lock_switch": 1, "lock": False})):
            self.assertEqual(aliases.apply_aliases(raw), expected)
        state = {f"p{day}_data{block}": (day - 1) * 12 + block - 1
                 for day in range(1, 8) for block in range(1, 13)}
        aliased = aliases.apply_aliases(state)
        self.assertEqual(aliased["programs"][6][11], 83)
        self.assertEqual(len(aliased), 1)
        del state["p7_data12"]
        self.assertEqual(aliases.apply_aliases(state), state)
