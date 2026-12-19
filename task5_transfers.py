"""Задание 5. Расчёт показателей поездок с пересадкой"""

import csv
from itertools import product
from datetime import date
from pathlib import Path
from clean import CleanFeed
from passenger_access import read_access
from transfer_metrics import (load_pairs, walking_time, get_rides, calculate_metrics)


# даты обслуживания
DAYS = [
    date(2026, 12, 8),
    date(2026, 12, 13),
]

# временные окна в часах
WINDOWS = [
    (7, 9),
    (12, 14),
]

# запасы на пересадку в минутах
BUFFERS = (3, 5, 7)

# извлекает route_id и direction_id из записи маршрута
def parse_route(value):

    route_data = value.split("[")[1].rstrip("]")
    route_id, direction_id = route_data.split("/")

    return route_id, direction_id


def main():

    feed = CleanFeed("data/ru-spb-feed.zip")
    access = read_access(feed)
    pairs = load_pairs()

    results = []

    for day in DAYS:
        print(f"\nДата: {day}")

        for number, pair in enumerate(pairs, start=1):

            print(
                f"Пара {number}: "
                f"{pair['origin']} -> {pair['destination']}"
            )

            # идентификаторы маршрутов и направлений
            route1, direction1 = parse_route(pair["incoming"])
            route2, direction2 = parse_route(pair["outgoing"])

            # первый участок поездки
            first = get_rides(
                feed, day,
                pair["origin_id"],
                pair["alight_id"],
                access,
                route_id=route1,
                direction_id=direction1
            )

            # второй участок поездки
            second = get_rides(
                feed, day,
                pair["board_id"],
                pair["destination_id"],
                access,
                route_id=route2,
                direction_id=direction2
            )

            # проверка наличия прямых рейсов
            direct = get_rides(
                feed, day,
                pair["origin_id"],
                pair["destination_id"],
                access
            )

            print(f"Прямых рейсов за сутки: {len(direct)}")

            # продолжительность пешего перехода
            walk = walking_time(pair["walk_m"])

            for (start, end), buffer in product(WINDOWS, BUFFERS): # всевозможные сочетания

                metrics = calculate_metrics(
                    first,
                    second,
                    walk_seconds=walk,
                    buffer_minutes=buffer,
                    window_start=start * 3600,
                    window_end=end * 3600,
                    direct_rides=direct
                )

                results.append({
                    "date": day.isoformat(),
                    "pair_id": number,
                    "group": pair["group"],
                    "origin": pair["origin"],
                    "destination": pair["destination"],
                    "incoming": pair["incoming"],
                    "outgoing": pair["outgoing"],
                    "walk_m": pair["walk_m"],
                    "walk_seconds": walk,
                    "window": f"{start:02d}:00-{end:02d}:00",
                    "buffer_minutes": buffer,
                    "direct_rides_count": len(direct),
                    "available": metrics["available"],
                    "unavailable": metrics["unavailable"],
                    "mean_total_time_min": (
                        round(metrics["mean_total_time"], 2)
                        if metrics["mean_total_time"] is not None
                        else None
                    ),
                    "mean_transfer_wait_min": (
                        round(metrics["mean_transfer_wait"], 2)
                        if metrics["mean_transfer_wait"] is not None
                        else None
                    ),
                    "mean_direct_time_min": (
                        round(metrics["mean_direct_time"], 2)
                        if metrics["mean_direct_time"] is not None
                        else None
                    ),
                    "mean_difference_min": (
                        round(metrics["mean_difference"], 2)
                        if metrics["mean_difference"] is not None
                        else None
                    ),
                    "compared": metrics["compared"],
                    "transfer_faster_percent": (
                        round(metrics["transfer_faster_percent"], 2)
                        if metrics["transfer_faster_percent"] is not None
                        else None
                    ),
                })

    # сохранение результатов
    output = Path("results/task5_metrics.csv")
    output.parent.mkdir(exist_ok=True)

    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)

    print("Количество строк:", len(results))


if __name__ == "__main__":
    main()
