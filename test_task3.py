import unittest

from route_metrics import calculate_metrics

# Время отправлений в минутах от начала часового окна.
schedules = {
    "Равномерное": [0, 12, 24, 36, 48, 60],
    "Рейсы парами": [0, 2, 24, 26, 48, 60],
    "Длинный перерыв": [0, 5, 10, 50, 55, 60],
}
window_minutes = 60
wait_threshold = 10


class TestRouteMetrics(unittest.TestCase):
    def check_schedule(self, name, expected_mean, expected_max, expected_probability):
        mean, maximum, probability = calculate_metrics(
            schedules[name], start=0, end=window_minutes, threshold=wait_threshold
        )
        self.assertAlmostEqual(mean, expected_mean)
        self.assertEqual(maximum, expected_max)
        self.assertAlmostEqual(probability, expected_probability)

    # Для полных интервалов h среднее ожидание равно сумме h² / (2 * 60).
    # Для вероятности делим число минут с ожиданием дольше 10 минут на 60.
    def test_regular(self):
        self.check_schedule("Равномерное", 6, 12, 10 / 60)

    def test_pairs(self):
        # Интервалы 2, 22, 2, 22, 12 минут.
        self.check_schedule("Рейсы парами", 1120 / 120, 22, 26 / 60)

    def test_long_gap(self):
        # Интервалы 5, 5, 40, 5, 5 минут.
        self.check_schedule("Длинный перерыв", 1700 / 120, 40, 30 / 60)

    def test_empty(self):
        self.assertEqual(calculate_metrics([], 0, 20), (None, None, None))

    def test_single_at_end(self):
        self.assertEqual(calculate_metrics([20], 0, 20), (10, None, 0.5))

    def test_missing_last_departure(self):
        self.assertEqual(calculate_metrics([5, 15], 0, 20), (None, 10, None))

    def test_duplicates(self):
        self.assertEqual(calculate_metrics([20, 0, 10, 10], 0, 20), (5, 10, 0))

    def test_departure_after_window(self):
        # Пассажиры, пришедшие с 15-й до 20-й минуты, ждут рейс на 30-й.
        self.assertEqual(calculate_metrics([5, 15, 30], 0, 20), (6.25, 10, 0.25))

    def test_after_midnight(self):
        # 23:50, 24:00 и 24:10 в минутах от начала суток обслуживания.
        self.assertEqual(calculate_metrics([1430, 1440, 1450], 1430, 1450), (5, 10, 0))

    def test_invalid_window(self):
        for end in (10, 5):
            with self.subTest(end=end), self.assertRaises(ValueError):
                calculate_metrics([10, 20], start=10, end=end)


if __name__ == "__main__":
    for name, departures in schedules.items():
        mean_wait, max_interval, long_wait_probability = calculate_metrics(
            departures, start=0, end=window_minutes, threshold=wait_threshold
        )
        print(f"\n{name}")
        print(f"Среднее ожидание: {mean_wait:.2f} мин")
        print(f"Максимальный интервал: {max_interval} мин")
        print(f"Вероятность ждать больше 10 мин: {long_wait_probability:.1%}")

    unittest.main()
