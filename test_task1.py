"""Тесты проверок качества и очистки (задание 1) на маленьких искусственных фидах."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path

import clean
import quality
from clean import CleanFeed

TUE = dt.date(2026, 12, 8)      # вторник
SUN = dt.date(2026, 12, 13)


def hms(s):
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def build(tmp, trips, stop_times, calendar=None, calendar_dates="", frequencies=None, routes=None):
    """trips: [(trip_id, route, service, dir)], stop_times: {trip_id: [(stop, sec), ...]}."""
    d = Path(tmp)
    (d / "stops.txt").write_text("stop_id,stop_name,stop_lat,stop_lon\nA,A,60.0,30.0\nB,B,60.01,30.01\nC,C,60.02,30.02\n", encoding="utf-8")
    (d / "routes.txt").write_text("route_id,route_short_name,route_long_name,route_type\n" +
                                  "".join(f"{r},{r},{r},3\n" for r in (routes or ["R1"])), encoding="utf-8")
    (d / "trips.txt").write_text("route_id,service_id,trip_id,direction_id,shape_id\n" +
                                 "".join(f"{r},{s},{t},{dr},sh\n" for t, r, s, dr in trips), encoding="utf-8")
    (d / "stop_times.txt").write_text("trip_id,arrival_time,departure_time,stop_id,stop_sequence\n" + "".join(
        f"{t},{hms(sec)},{hms(sec)},{stop},{i}\n" for t, rows in stop_times.items() for i, (stop, sec) in enumerate(rows)), encoding="utf-8")
    (d / "calendar.txt").write_text("service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n" +
                                    (calendar if calendar is not None else "WD,1,1,1,1,1,0,0,20261101,20261231\n"), encoding="utf-8")
    (d / "calendar_dates.txt").write_text("service_id,date,exception_type\n" + calendar_dates, encoding="utf-8")
    if frequencies:
        (d / "frequencies.txt").write_text("trip_id,start_time,end_time,headway_secs,exact_times\n" + frequencies, encoding="utf-8")
    return d


def regular(n=6, start=7 * 3600, gap=600):
    trips = [(f"T{i}", "R1", "WD", "0") for i in range(n)]
    times = {f"T{i}": [("A", start + i * gap), ("B", start + i * gap + 120)] for i in range(n)}
    return trips, times


class CalendarTests(unittest.TestCase):
    def test_inverted_dates_strict_gives_zero_repair_works(self):
        trips, times = regular()
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, trips, times, calendar="WD,1,1,1,1,1,0,0,20261101,20191230\n")
            feed = CleanFeed(d, calendar="strict", frequencies="ignore")
            self.assertEqual(len(feed.active_trips(TUE)), 0)
            self.assertEqual(quality.check_calendar_inverted(feed, TUE).count, 1)
            feed.set_policy(calendar="repair")
            self.assertEqual(len(feed.active_trips(TUE)), 6)
            self.assertEqual(quality.check_no_service_on_date(feed, TUE).count, 6)

    def test_repair_keeps_valid_calendar_semantics(self):
        trips, times = regular(1)
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, trips, times, calendar="WD,1,1,1,1,1,0,0,20261101,20261130\n",
                      calendar_dates="WD,20261208,1\nWD,20261209,2\n")
            feed = CleanFeed(d, calendar="repair")
            # корректный end_date учитывается: 1 декабря вне 20261101–20261130
            self.assertFalse(clean.service_active_repair(feed, "WD", dt.date(2026, 12, 1)))
            self.assertTrue(clean.service_active_repair(feed, "WD", dt.date(2026, 11, 10)))     # будни внутри
            self.assertFalse(clean.service_active_repair(feed, "WD", dt.date(2026, 11, 14)))    # суббота
            self.assertFalse(clean.service_active_repair(feed, "WD", dt.date(2026, 10, 30)))    # до start_date
            self.assertTrue(clean.service_active_repair(feed, "WD", TUE))                        # исключение type=1
            self.assertFalse(clean.service_active_repair(feed, "WD", dt.date(2026, 12, 9)))      # исключение type=2

    def test_inverted_range_respects_start_date_and_weekdays(self):
        trips, times = regular(1)
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, trips, times, calendar="WD,1,1,1,1,1,0,0,20261201,20191230\n")
            feed = CleanFeed(d, calendar="repair")
            self.assertFalse(clean.service_active_repair(feed, "WD", dt.date(2026, 11, 20)))    # до start_date
            self.assertFalse(clean.service_active_repair(feed, "WD", SUN))                       # выходной
            self.assertTrue(clean.service_active_repair(feed, "WD", TUE))


class FrequenciesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        trips, times = regular(6, start=7 * 3600, gap=600)     # явные рейсы каждые 10 мин: 07:00–07:50
        freq = "".join(f"T{i},07:00:00,08:00:00,600,0\n" for i in range(6))
        self.feed = CleanFeed(build(self.tmp.name, trips, times, frequencies=freq), calendar="repair",
                              frequencies="expand", drop_no_stop_times=False, drop_duplicates=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_expand_multiplies_departures_ignore_does_not(self):
        self.assertEqual(self.feed.trip_instances_count(TUE), 6 * 6)    # 6 шаблонов × (3600/600) копий
        self.assertEqual(len(self.feed.departures("A", TUE)), 36)
        self.feed.set_policy(frequencies="ignore")
        self.assertEqual(self.feed.trip_instances_count(TUE), 6)
        self.assertEqual(len(self.feed.departures("A", TUE)), 6)

    def test_check_flags_duplicates_and_multiplier(self):
        f = quality.check_frequencies_duplicate(self.feed, TUE)
        self.assertEqual(f.count, 6)
        self.assertEqual(f.details["множитель"], 6.0)

    def test_single_template_trip_is_not_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            trips, times = regular(1)
            feed = CleanFeed(build(tmp, trips, times, frequencies="T0,07:00:00,08:00:00,600,0\n"),
                             calendar="repair", frequencies="expand")
            self.assertEqual(quality.check_frequencies_duplicate(feed, TUE).count, 0)


class TripTests(unittest.TestCase):
    def test_trips_without_stop_times(self):
        trips, times = regular(3)
        trips.append(("EMPTY", "R1", "WD", "0"))
        with tempfile.TemporaryDirectory() as tmp:
            feed = CleanFeed(build(tmp, trips, times), calendar="repair", drop_no_stop_times=False)
            f = quality.check_trips_without_stop_times(feed, TUE)
            self.assertEqual((f.count, f.details["из_них_активных_на_дату"]), (1, 1))
            self.assertEqual(len(feed.active_trips(TUE)), 4)
            feed.set_policy(drop_no_stop_times=True)
            self.assertEqual(len(feed.active_trips(TUE)), 3)

    def test_duplicate_trips(self):
        trips, times = regular(3)
        trips.append(("DUP", "R1", "WD", "0"))
        times["DUP"] = list(times["T1"])
        with tempfile.TemporaryDirectory() as tmp:
            feed = CleanFeed(build(tmp, trips, times), calendar="repair", drop_duplicates=False)
            self.assertEqual(quality.check_duplicate_trips(feed, TUE).count, 1)
            self.assertEqual(len(feed.active_trips(TUE)), 4)
            feed.set_policy(drop_duplicates=True)
            self.assertEqual(len(feed.active_trips(TUE)), 3)

    def test_night_trip_after_midnight_kept_in_service_day(self):
        trips = [("N", "R1", "WD", "0")]
        times = {"N": [("A", 24 * 3600 + 10 * 60), ("B", 25 * 3600 + 5 * 60)]}
        with tempfile.TemporaryDirectory() as tmp:
            feed = CleanFeed(build(tmp, trips, times), calendar="repair")
            deps = feed.departures("A", TUE)
            self.assertEqual([d.time for d in deps], [24 * 3600 + 600])   # 24:10 не обрезается и не переносится
            f = quality.check_night_trips(feed, TUE)
            self.assertEqual((f.count, f.details["начинаются_после_24:00"]), (1, 1))

    def test_route_structure(self):
        trips = [("T0", "R1", "WD", "0"), ("T1", "R1", "WD", "1"), ("T2", "R2", "WD", "0")]
        times = {t: [("A", 3600), ("B", 3700)] for t, *_ in trips}
        with tempfile.TemporaryDirectory() as tmp:
            feed = CleanFeed(build(tmp, trips, times, routes=["R1", "R2", "R3"]), calendar="repair")
            f = quality.check_route_structure(feed, TUE)
            self.assertEqual((f.details["без_рейсов"], f.details["одно_направление"]), (1, 1))


class CleanFeedInvariantTests(unittest.TestCase):
    def test_clean_feed_has_no_findings_and_source_untouched(self):
        trips, times = regular()
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, trips, times)
            before = {p.name: p.read_bytes() for p in d.iterdir()}
            feed = CleanFeed(d, calendar="strict", frequencies="expand")
            counts = {c.__name__: c(feed, TUE).count for c in quality.CHECKS}
            for name in ("check_calendar_inverted", "check_no_service_on_date", "check_frequencies_duplicate",
                         "check_trips_without_stop_times", "check_duplicate_trips"):
                self.assertEqual(counts[name], 0, name)
            self.assertEqual(before, {p.name: p.read_bytes() for p in d.iterdir()})   # исходные файлы не изменены


if __name__ == "__main__":
    unittest.main()
