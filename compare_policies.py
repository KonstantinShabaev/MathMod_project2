"""Сравнение политик обработки (задание 1, п. 4): число действующих рейсов и один показатель.

Показатель — средний интервал между отправлениями маршрута (route_id) с его первой остановки
в направлении 0 в окне 07:00–10:00 (секунды; меньше — чаще ходит).

    python3 compare_policies.py data/ru-spb-feed.zip --date 2026-12-08 --route-id 3812 --out results/task1_policies.csv
"""
import argparse
import csv
import statistics
from pathlib import Path

from clean import CleanFeed
from gtfs_tools import gaps

WINDOW = (7 * 3600, 10 * 3600)

POLICIES = [
    ("A. по спецификации (календарь как есть, frequencies размножаются)", dict(calendar="strict", frequencies="expand", drop_no_stop_times=False, drop_duplicates=False)),
    ("B. календарь исправлен, frequencies размножаются", dict(calendar="repair", frequencies="expand", drop_no_stop_times=False, drop_duplicates=False)),
    ("C. календарь исправлен, frequencies игнорируются", dict(calendar="repair", frequencies="ignore", drop_no_stop_times=False, drop_duplicates=False)),
    ("D. = C + без рейсов без stop_times и без дублей (выбранная)", dict(calendar="repair", frequencies="ignore", drop_no_stop_times=True, drop_duplicates=True)),
]


def route_headway(feed, day, route_id, direction="0"):
    trips = [t for t in feed.active_trips(day)
             if feed.trips[t]["route_id"] == route_id and feed.trips[t]["direction_id"] == direction and feed.stop_times.get(t)]
    if not trips:
        return None, None, 0
    stop = feed.stop_times[trips[0]][0].stop_id
    deps = [d.time for d in feed.departures(stop, day)
            if d.route_id == route_id and d.direction_id == direction and WINDOW[0] <= d.time < WINDOW[1]]
    g = gaps(deps)
    return (statistics.mean(g) if g else None), stop, len(deps)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("feed")
    p.add_argument("--date", default="2026-12-08")
    p.add_argument("--route-id", default="3812", help="route_id маршрута 193")
    p.add_argument("--out", type=Path, default=Path("results/task1_policies.csv"))
    a = p.parse_args()
    feed = CleanFeed(a.feed)
    day = feed.parse_date(a.date)
    rows = []
    for name, policy in POLICIES:
        feed.set_policy(**policy)
        trips = len(feed.active_trips(day))
        instances = feed.trip_instances_count(day)
        deps_total = feed.departures_count(day)
        headway, stop, n = route_headway(feed, day, a.route_id)
        rows.append({"политика": name, "активных_рейсов": trips, "рейсов_с_учётом_frequencies": instances,
                     "отправлений_в_сети": deps_total, "маршрут": feed.route_name(a.route_id), "остановка": stop,
                     "отправлений_07_10": n, "средний_интервал_с": None if headway is None else round(headway, 1)})
        print(rows[-1])
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Сохранено: {a.out}")


if __name__ == "__main__":
    main()
