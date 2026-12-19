"""Задание 5. Проверка показателей на искусственных расписаниях."""

import unittest
from transfer_metrics import (
    walking_time,
    best_transfer,
    best_direct,
    calculate_metrics,
)


# перевод времени в секунды
def time(h, m):
    return h * 3600 + m * 60


# создание искусственного рейса
def ride(trip_id, route_id, departure, arrival):
    return {
        "trip_id": trip_id,
        "route_id": route_id,
        "departure": departure,
        "arrival": arrival,
    }


class TestTransferMetrics(unittest.TestCase):

    # искусственное расписание
    def setUp(self):

        self.first = [
            ride("A1", "1", time(8, 10), time(8, 20))
        ]

        self.second = [
            ride("B1", "2", time(8, 30), time(8, 45))
        ]

        self.walk = walking_time(156)

    # время пешего перехода
    def test_walking_time(self):

        self.assertEqual(walking_time(156), 120)
        self.assertEqual(walking_time(0), 0)
        self.assertEqual(walking_time(79.4), 62)

    # средняя продолжительность поездки
    def test_mean_total_time(self):

        result = calculate_metrics(
            self.first,
            self.second,
            walk_seconds=self.walk,
            buffer_minutes=5,
            window_start=time(8, 0),
            window_end=time(8, 11)
        )

        self.assertEqual(result["available"], 11)
        self.assertEqual(result["unavailable"], 0)
        self.assertAlmostEqual(result["mean_total_time"], 40)

    # среднее ожидание при пересадке
    def test_mean_transfer_wait(self):

        result = calculate_metrics(
            self.first,
            self.second,
            walk_seconds=self.walk,
            buffer_minutes=5,
            window_start=time(8, 0),
            window_end=time(8, 11)
        )

        self.assertAlmostEqual(result["mean_transfer_wait"], 8)

    # пересадка точно на границе допустимости
    def test_exact_transfer(self):

        second = [
            ride("B2", "2", time(8, 27), time(8, 45))
        ]

        result = best_transfer(
            self.first,
            second,
            start_time=time(8, 0),
            walk_seconds=self.walk,
            buffer_minutes=5
        )

        self.assertIsNotNone(result)
        self.assertEqual(result["transfer_wait"], 300)

    # если едостаточно времени на пересадку
    def test_impossible_transfer(self):

        second = [
            ride("B3", "2", time(8, 26), time(8, 45))
        ]

        result = best_transfer(
            self.first,
            second,
            start_time=time(8, 0),
            walk_seconds=self.walk,
            buffer_minutes=5
        )

        self.assertIsNone(result)

    # пустое расписание
    def test_empty_schedule(self):

        result = calculate_metrics(
            [],
            [],
            walk_seconds=0,
            buffer_minutes=5,
            window_start=time(8, 0),
            window_end=time(9, 0)
        )

        self.assertEqual(result["available"], 0)
        self.assertEqual(result["unavailable"], 60)
        self.assertIsNone(result["mean_total_time"])
        self.assertIsNone(result["mean_transfer_wait"])

    # выбор наиболее раннего прибытия
    def test_earliest_arrival(self):

        second = [
            ride("B1", "2", time(8, 30), time(8, 50)),
            ride("B2", "2", time(8, 35), time(8, 45))
        ]

        result = best_transfer(
            self.first,
            second,
            start_time=time(8, 0),
            walk_seconds=self.walk,
            buffer_minutes=5
        )

        self.assertEqual(result["second_trip"], "B2")
        self.assertEqual(result["total_time"], 45 * 60)

    # поездка после полуночи
    def test_after_midnight(self):

        first = [
            ride("A1", "1", time(23, 50), time(24, 0))
        ]

        second = [
            ride("B1", "2", time(24, 10), time(24, 25))
        ]

        result = best_transfer(
            first,
            second,
            start_time=time(23, 45),
            walk_seconds=0,
            buffer_minutes=5
        )

        self.assertEqual(result["total_time"], 40 * 60)

    # сравнение прямого маршрута и пересадки
    def test_direct_comparison(self):

        direct = [
            ride("C1", "3", time(8, 20), time(8, 55))
        ]

        direct_time = best_direct(direct, time(8, 0))

        self.assertEqual(direct_time, 55 * 60)

        result = calculate_metrics(
            self.first,
            self.second,
            walk_seconds=self.walk,
            buffer_minutes=5,
            window_start=time(8, 0),
            window_end=time(8, 11),
            direct_rides=direct
        )

        self.assertAlmostEqual(result["mean_direct_time"], 50)
        self.assertAlmostEqual(result["mean_difference"], 10)
        self.assertAlmostEqual(result["transfer_faster_percent"], 100)
        self.assertEqual(result["compared"], 11)


if __name__ == "__main__":
    unittest.main()