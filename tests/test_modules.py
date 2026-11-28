"""The hand-copied module table agrees with the PO text (§ 5 Abs. 2, § 4 Abs. 2)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import modules as M  # noqa: E402


class ModuleTable(unittest.TestCase):
    def test_totals_match_the_regulation_text(self):
        # § 5 Abs. 2: compulsory 36 / 27, electives 51 / 60, key competence 3; § 4 Abs. 2: 120 in total
        for version, compulsory, elective in (("2024", 36, 51), ("2017", 27, 60)):
            t = M.get_modules(version)["ects_totals"]
            self.assertEqual((t["compulsory"], t["elective"], t["key_competence"], t["thesis"]),
                             (compulsory, elective, 3, 30))
            self.assertEqual(M.get_modules(version)["ects_total_program"], 120)

    def test_deep_learning_is_new_in_2024(self):
        self.assertEqual(len(M.get_modules("2024", "deep learning")["modules"]), 1)
        self.assertEqual(M.get_modules("2017", "deep learning")["modules"], [])

    def test_filters_are_parameters_not_sql(self):
        self.assertEqual(M.get_modules("2024", "x' OR '1'='1")["modules"], [])
        self.assertIn("error", M.get_modules("2017; DROP TABLE modules"))
        self.assertEqual([m["nr"] for m in M.get_modules("2024", category="compulsory")["modules"]], [2, 3, 4, 5])

    def test_semesters_are_lists(self):
        methods = M.get_modules("2017", "methods")["modules"][0]
        self.assertEqual((methods["semesters"], methods["study_achievement"], methods["exam"]), ([1], "V", "PL"))


if __name__ == "__main__":
    unittest.main()
