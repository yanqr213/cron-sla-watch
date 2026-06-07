import unittest
from datetime import datetime

from cron_sla_watch.cron import CronParseError, CronSchedule, parse_crontab, parse_field


class CronFieldTests(unittest.TestCase):
    def test_star_field(self):
        self.assertEqual(parse_field("*", 0, 2), {0, 1, 2})

    def test_step_field(self):
        self.assertEqual(parse_field("*/20", 0, 59), {0, 20, 40})

    def test_range_step_uses_range_start(self):
        self.assertEqual(parse_field("5-10/2", 0, 59), {5, 7, 9})

    def test_comma_list(self):
        self.assertEqual(parse_field("1,3-5", 0, 10), {1, 3, 4, 5})

    def test_weekday_seven_is_sunday(self):
        self.assertEqual(parse_field("0,7", 0, 7, weekday=True), {0})

    def test_invalid_descending_range(self):
        with self.assertRaises(CronParseError):
            parse_field("9-2", 0, 10)

    def test_invalid_zero_step(self):
        with self.assertRaises(CronParseError):
            parse_field("*/0", 0, 10)


class CronScheduleTests(unittest.TestCase):
    def test_schedule_matches(self):
        schedule = CronSchedule.parse("*/15 9-17 * * 1-5")
        self.assertTrue(schedule.matches(datetime(2026, 6, 5, 9, 30)))
        self.assertFalse(schedule.matches(datetime(2026, 6, 6, 9, 30)))

    def test_day_or_weekday_semantics_when_both_restricted(self):
        schedule = CronSchedule.parse("0 8 1 * 5")
        self.assertTrue(schedule.matches(datetime(2026, 6, 1, 8, 0)))
        self.assertTrue(schedule.matches(datetime(2026, 6, 5, 8, 0)))

    def test_next_after(self):
        schedule = CronSchedule.parse("0 */6 * * *")
        self.assertEqual(schedule.next_after(datetime(2026, 6, 7, 12, 1)), datetime(2026, 6, 7, 18, 0))

    def test_previous(self):
        schedule = CronSchedule.parse("30 2 * * *")
        self.assertEqual(schedule.previous(datetime(2026, 6, 7, 3, 0)), datetime(2026, 6, 7, 2, 30))

    def test_parse_crontab_name_marker(self):
        entries = parse_crontab("*/5 * * * * /bin/run # name:runner\n")
        self.assertEqual(entries[0][0], "runner")

    def test_parse_crontab_rejects_short_line(self):
        with self.assertRaises(CronParseError):
            parse_crontab("* * * * /too-short")


if __name__ == "__main__":
    unittest.main()
