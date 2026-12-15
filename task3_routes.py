import csv
from pathlib import Path

from clean import CleanFeed
from route_metrics import calculate_metrics

# Номер автобуса, stop_id, route_id, direction_id.
routes = [
    ("22", "20438", "225", "0"),
    ("2", "24756", "1338", "1"),
    ("21", "17850", "347", "1"),
    ("324", "14819", "7519", "1"),
    ("327", "1416", "1360", "0"),
]

dates = ["2026-12-08", "2026-12-13"]
windows = [
    ("07:00–09:00", 7 * 60, 9 * 60),
    ("12:00–14:00", 12 * 60, 14 * 60),
]

feed = CleanFeed("data/ru-spb-feed.zip")
stop_ids = [stop_id for _, stop_id, _, _ in routes]

results = []

for date in dates:
    day = feed.parse_date(date)
    departures_by_stop = feed.departures_many(stop_ids, day)

    for number, stop_id, route_id, direction_id in routes:
        departures = [
            departure.time / 60
            for departure in departures_by_stop.get(stop_id, [])
            if departure.route_id == route_id and departure.direction_id == direction_id
        ]

        for window_name, start, end in windows:
            mean_wait, max_interval, long_wait_probability = calculate_metrics(
                departures, start=start, end=end, threshold=10
            )
            results.append(
                {
                    "date": date,
                    "route": number,
                    "stop_id": stop_id,
                    "direction_id": direction_id,
                    "window": window_name,
                    "mean_wait_min": mean_wait,
                    "max_interval_min": max_interval,
                    "probability_over_10": long_wait_probability,
                }
            )

            mean_text = f"{mean_wait:.2f} мин" if mean_wait is not None else "н/д"
            max_text = f"{max_interval:.2f} мин" if max_interval is not None else "н/д"
            probability_text = (
                f"{long_wait_probability:.1%}"
                if long_wait_probability is not None
                else "н/д"
            )

            print(
                f"{date} | автобус {number} | {window_name} | "
                f"среднее ожидание: {mean_text} | "
                f"макс. интервал: {max_text} | "
                f"вероятность ждать > 10 мин: {probability_text}"
            )

# Сохранение результатов в CSV
output_path = Path("results/task3_routes.csv")
output_path.parent.mkdir(exist_ok=True)

with output_path.open("w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(file, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)

print(f"\nРезультаты сохранены в {output_path}")
print(f"Количество строк: {len(results)}")
