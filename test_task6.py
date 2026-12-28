"""Проверки свойств и контрпримеры для исходных функций заданий 3–5."""

import unittest
from itertools import combinations
from math import inf
from types import SimpleNamespace

from gtfs_tools import StopTime
from passenger_access import event_sets
from route_metrics import calculate_metrics as route_metrics
from stop_metrics import describe, wait_metrics
from task6_validation import compare_group, hourly_rate
from transfer_metrics import best_transfer, calculate_metrics, get_rides


def ride(trip, route, departure, arrival):
    return dict(trip_id=trip, route_id=route, departure=60 * departure, arrival=60 * arrival)


def subsets(values):
    for size in range(len(values) + 1):
        yield from combinations(values, size)


def sample_feed(stops, routes, trips):
    origin, change, destination = stops
    first, second = trips
    return SimpleNamespace(
        expand_frequencies=False,
        stops={stop: {"stop_name": name} for stop, name in zip(stops, ("A", "B", "C"))},
        trips={trip: {"route_id": route, "direction_id": "0"} for trip, route in zip(trips, routes)},
        stop_times={
            first: [StopTime(origin, 1, 300, 300), StopTime(change, 2, 600, 600)],
            second: [StopTime(change, 1, 900, 900), StopTime(destination, 2, 1200, 1200)],
        },
        active_trips=lambda day: trips,
    )


class Task6Properties(unittest.TestCase):
    def test_wait_is_invariant_to_order_and_coincident_departures(self):
        for times in subsets((0, 4, 12, 20, 32)):
            rearranged = [*reversed(times), *times]
            with self.subTest(times=times):
                self.assertEqual(route_metrics(times, 0, 30), route_metrics(rearranged, 0, 30))
                self.assertEqual(
                    wait_metrics([60 * t for t in times], 0, 1800),
                    wait_metrics([60 * t for t in rearranged], 0, 1800),
                )

    def test_adding_departures_cannot_worsen_stop_wait_or_route_wait_with_coverage(self):
        for times in subsets((0, 4, 12, 20, 32)):
            for added in (3, 10, 25, 30, 40):
                expanded = [*times, added]
                with self.subTest(times=times, added=added):
                    before = wait_metrics([t * 60 for t in times], 0, 1800)
                    after = wait_metrics([t * 60 for t in expanded], 0, 1800)
                    self.assertLessEqual(after.probability_over_10, before.probability_over_10)
                    self.assertGreaterEqual(after.coverage, before.coverage)
                    before_mean = inf if before.mean_wait_min is None else before.mean_wait_min
                    after_mean = inf if after.mean_wait_min is None else after.mean_wait_min
                    self.assertLessEqual(after_mean, before_mean)

                    old_mean, _, old_risk = route_metrics(times, 0, 30)
                    new_mean, _, new_risk = route_metrics(expanded, 0, 30)
                    if old_mean is not None:
                        self.assertIsNotNone(new_mean)
                        self.assertLessEqual(new_mean, old_mean)
                        self.assertLessEqual(new_risk, old_risk)

    def test_stop_and_transfer_metrics_are_invariant_to_identifier_renaming(self):
        access = (set(), set(), {})
        original = sample_feed(("a", "b", "c"), ("1", "2"), ("F", "S"))
        renamed = sample_feed(("8", "17", "6"), ("51", "24"), ("Y", "X"))
        for feed, stops, routes in (
            (original, ("a", "b", "c"), ("1", "2")),
            (renamed, ("8", "17", "6"), ("51", "24")),
        ):
            origin, change, destination = stops
            _, allowed, _ = event_sets(feed, None, access)
            for segment in ((origin, change), (change, destination)):
                metrics = describe(allowed[segment], 0, 300)
                self.assertEqual(len(allowed[segment]), 1)
                self.assertEqual(metrics["probability_over_10"], float(segment[0] == change))
                self.assertAlmostEqual(metrics["mean_wait_min"], 2.5 if segment[0] == origin else 12.5)
            first = get_rides(feed, None, origin, change, access, routes[0], "0")
            second = get_rides(feed, None, change, destination, access, routes[1], "0")
            metrics = calculate_metrics(first, second, 0, 5, 0, 360)
            self.assertEqual(metrics["available"], 6)
            self.assertEqual(metrics["mean_total_time"], 17.5)
            self.assertEqual(metrics["mean_transfer_wait"], 5)

    def test_more_transfer_buffer_cannot_improve_pointwise_earliest_arrival(self):
        first = [ride("F1", "1", 5, 10), ride("F2", "1", 15, 20)]
        second = [ride("S1", "2", 17, 25), ride("S2", "2", 24, 80)]
        for start in range(0, 16 * 60, 60):
            with self.subTest(start=start):
                durations = []
                for buffer in (3, 5, 7):
                    best = best_transfer(first, second, start, 0, buffer)
                    durations.append(inf if best is None else best["total_time"])
                self.assertEqual(durations, sorted(durations))

    def test_equalizing_adjacent_intervals_does_not_worsen_service(self):
        for span in (12, 20, 36):
            balanced = [0, span // 2, span]
            balanced_route = route_metrics(balanced, 0, span)
            balanced_stop = wait_metrics([60 * t for t in balanced], 0, 60 * span)
            for middle in range(1, span):
                times = [0, middle, span]
                with self.subTest(span=span, middle=middle):
                    for after, before in zip(balanced_route, route_metrics(times, 0, span)):
                        self.assertLessEqual(after, before)
                    original_stop = wait_metrics([60 * t for t in times], 0, 60 * span)
                    self.assertLessEqual(balanced_stop.mean_wait_min, original_stop.mean_wait_min)
                    self.assertLessEqual(
                        balanced_stop.probability_over_10, original_stop.probability_over_10
                    )

    def test_shifting_timetable_and_window_preserves_metrics_even_past_midnight(self):
        times = [0, 4, 20, 32]
        original_route = route_metrics(times, 0, 30)
        original_stop = wait_metrics([60 * t for t in times], 0, 1800)
        transfer_results = []
        for shift in (0, 37, 1435):
            with self.subTest(shift=shift):
                shifted = [t + shift for t in times]
                self.assertEqual(route_metrics(shifted, shift, shift + 30), original_route)
                self.assertEqual(
                    wait_metrics([60 * t for t in shifted], 60 * shift, 60 * (shift + 30)),
                    original_stop,
                )
                first = [ride("F1", "1", shift + 5, shift + 10)]
                second = [ride("S1", "2", shift + 17, shift + 25)]
                direct = [ride("D1", "3", shift + 6, shift + 26)]
                transfer_results.append(calculate_metrics(
                    first, second, 0, 5, 60 * shift, 60 * (shift + 8), direct_rides=direct
                ))
        self.assertEqual(transfer_results[0]["available"], 6)
        self.assertEqual(transfer_results[1:], transfer_results[:1] * 2)

    def test_splitting_window_recombines_means_with_their_sample_weights(self):
        for times in ([0, 4, 20, 36], [0, 4, 20]):
            with self.subTest(times=times):
                seconds = [60 * t for t in times]
                whole, left, right = [
                    wait_metrics(seconds, start * 60, end * 60)
                    for start, end in ((0, 30), (0, 12), (12, 30))
                ]
                for field in ("probability_over_10", "coverage"):
                    weighted = (12 * getattr(left, field) + 18 * getattr(right, field)) / 30
                    self.assertAlmostEqual(getattr(whole, field), weighted)
                route_whole, route_left, route_right = [
                    route_metrics(times, start, end)
                    for start, end in ((0, 30), (0, 12), (12, 30))
                ]
                if times[-1] >= 30:
                    self.assertAlmostEqual(
                        whole.mean_wait_min, (12 * left.mean_wait_min + 18 * right.mean_wait_min) / 30
                    )
                    for index in (0, 2):
                        weighted = (12 * route_left[index] + 18 * route_right[index]) / 30
                        self.assertAlmostEqual(route_whole[index], weighted)
                else:
                    self.assertIsNone(whole.mean_wait_min)
                    self.assertIsNone(right.mean_wait_min)
                    self.assertIsNone(route_whole[0])

        first = [ride("F1", "1", 2, 8), ride("F2", "1", 7, 15)]
        second = [ride("S1", "2", 15, 25), ride("S2", "2", 24, 40)]
        whole, left, right = [
            calculate_metrics(first, second, 0, 5, start * 60, end * 60)
            for start, end in ((0, 16), (0, 2), (2, 16))
        ]
        self.assertEqual((left["available"], right["available"], whole["available"]), (2, 6, 8))
        self.assertEqual(whole["unavailable"], left["unavailable"] + right["unavailable"])
        for field in ("mean_total_time", "mean_transfer_wait"):
            weighted = (2 * left[field] + 6 * right[field]) / 8
            self.assertAlmostEqual(whole[field], weighted)
        self.assertNotAlmostEqual(
            whole["mean_total_time"], (2 * left["mean_total_time"] + 14 * right["mean_total_time"]) / 16
        )

    def test_case_one_max_interval_can_grow_after_adding_a_useful_trip(self):
        before = route_metrics([20, 30, 60], 0, 50)
        after = route_metrics([5, 20, 30, 60], 0, 50)
        self.assertEqual(before, (13, 10, 0.6))
        self.assertEqual(after, (11.5, 15, 0.5))

    def test_case_two_conditional_transfer_mean_can_fall_when_coverage_falls(self):
        first = [ride("F1", "1", 5, 10), ride("F2", "1", 15, 20)]
        second = [ride("S1", "2", 17, 25), ride("S2", "2", 24, 80)]
        small = calculate_metrics(first, second, 0, 3, 0, 16 * 60)
        large = calculate_metrics(first, second, 0, 7, 0, 16 * 60)
        self.assertEqual((small["available"], small["mean_total_time"]), (16, 51.875))
        self.assertEqual((large["available"], large["mean_total_time"]), (6, 22.5))
        self.assertEqual((small["unavailable"], large["unavailable"]), (0, 10))

    def test_equal_frequency_can_hide_transfer_misalignment(self):
        first = [ride("F1", "1", 10, 20), ride("F2", "1", 40, 50), ride("F3", "1", 70, 80)]
        aligned = [ride("S1", "2", 25, 35), ride("S2", "2", 55, 65), ride("S3", "2", 85, 95)]
        early = [ride("S1", "2", 24, 34), ride("S2", "2", 54, 64), ride("S3", "2", 85, 95)]
        for rides in (first, aligned, early):
            self.assertEqual(hourly_rate((r["departure"] for r in rides), 0, 3600), 2)
        good = calculate_metrics(first, aligned, 0, 5, 0, 3600)
        bad = calculate_metrics(first, early, 0, 5, 0, 3600)
        self.assertEqual((good["available"], bad["available"]), (60, 60))
        self.assertAlmostEqual(good["mean_total_time"], 39.5)
        self.assertAlmostEqual(bad["mean_total_time"], 59 + 49 / 60)

    def test_rank_comparison_separates_reversals_ties_and_missing_values(self):
        rows = [
            {"departures_per_hour": rate, "wait": wait}
            for rate, wait in ((6, 10), (4, 8), (4, 10), (2, None))
        ]
        summary, example = compare_group(rows, "wait")
        self.assertEqual((summary["objects"], summary["defined"]), (4, 3))
        self.assertEqual((summary["comparable_pairs"], summary["reversals"]), (1, 1))
        self.assertEqual(summary["frequency_ties"], 1)
        self.assertEqual(summary["metric_ties_with_unequal_frequency"], 1)
        self.assertEqual(example, (rows[0], rows[1]))


if __name__ == "__main__":
    unittest.main()
