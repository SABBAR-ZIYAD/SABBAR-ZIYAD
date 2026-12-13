import importlib.util
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("refresh_snapshot", Path(__file__).with_name("refresh_snapshot.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.first = date(2026, 12, 11)
        self.last = date(2026, 12, 13)

    def response(self, login="SABBAR-ZIYAD", missing=False):
        days = [
            {"date": (self.first + timedelta(days=i)).isoformat(), "contributionCount": i}
            for i in range(3)
        ]
        if missing:
            days.pop(1)
        return {"viewer": {"login": login}, "user": {"contributionsCollection": {"contributionCalendar": {"weeks": [{"contributionDays": days}]}}}}

    def test_current_day_and_private_counts_replace_history(self):
        with patch.object(module, "graphql", return_value=self.response()):
            days = module.calendar_days("SABBAR-ZIYAD", self.first, self.last, "fake")
        self.assertEqual(days[-1], {"date": "2026-12-13", "contribution_count": 2})
        self.assertEqual(len(days), 3)

    def test_wrong_account_rejected(self):
        with patch.object(module, "graphql", return_value=self.response(login="someone-else")):
            with self.assertRaisesRegex(RuntimeError, "another GitHub account"):
                module.calendar_days("SABBAR-ZIYAD", self.first, self.last, "fake")

    def test_incomplete_calendar_rejected(self):
        with patch.object(module, "graphql", return_value=self.response(missing=True)):
            with self.assertRaisesRegex(RuntimeError, "Incomplete contribution calendar"):
                module.calendar_days("SABBAR-ZIYAD", self.first, self.last, "fake")


if __name__ == "__main__":
    unittest.main()
