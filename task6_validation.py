"""Воспроизводимые сравнения показателей качества с частотой отправлений."""

import argparse
import csv
from collections import defaultdict
from datetime import date
from itertools import combinations
from pathlib import Path

from clean import CleanFeed
from fetch_feed import verify
from passenger_access import event_sets, read_access
from route_metrics import calculate_metrics as route_metrics
from stop_metrics import describe as describe_corridor
from task5_transfers import parse_route
from transfer_metrics import calculate_metrics as transfer_metrics
from transfer_metrics import get_rides, load_pairs, walking_time


ROOT = Path(__file__).resolve().parent
DAYS = (date(2026, 12, 8), date(2026, 12, 13))
WINDOWS = ((7 * 3600, 9 * 3600), (12 * 3600, 14 * 3600))
# Те же остановки и направления, что в task3_routes.py.
ROUTES = (
    ("22", "20438", "225", "0"),
    ("2", "24756", "1338", "1"),
    ("21", "17850", "347", "1"),
    ("324", "14819", "7519", "1"),
    ("327", "1416", "1360", "0"),
)
METRICS = {
    "route": ("mean_wait_min", "max_interval_min", "probability_over_10"),
    "corridor": ("mean_wait_min", "probability_over_10"),
    "transfer": ("mean_total_time_min", "mean_transfer_wait_min"),
}
EPS = 1e-10


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def hourly_rate(times, start, end):
    return sum(start <= t < end for t in times) / ((end - start) / 3600)


def label(start, end):
    return f"{start // 3600:02}:00–{end // 3600:02}:00"


def route_rows(feed, day):
    by_stop = feed.departures_many([item[1] for item in ROUTES], day)
    for number, stop_id, route_id, direction in ROUTES:
        times = [
            d.time for d in by_stop.get(stop_id, [])
            if d.route_id == route_id and d.direction_id == direction
        ]
        for start, end in WINDOWS:
            mean, interval, risk = route_metrics(
                [t / 60 for t in times], start / 60, end / 60
            )
            yield dict(
                date=day, window=label(start, end),
                object_id=f"{route_id}/{direction}@{stop_id}",
                object_name=f"№{number}, {feed.stops[stop_id]['stop_name']}",
                departures_per_hour=hourly_rate(times, start, end),
                mean_wait_min=mean, max_interval_min=interval,
                probability_over_10=risk,
            )


def corridor_rows(feed, events):
    corridors = sorted(set().union(*(day_events.keys() for day_events in events.values())))
    for day, day_events in events.items():
        for origin, destination in corridors:
            rides = day_events.get((origin, destination), [])
            for start, end in WINDOWS:
                metrics = describe_corridor(rides, start, end)
                yield dict(
                    date=day, window=label(start, end), object_id=f"{origin}→{destination}",
                    object_name=(
                        f"{feed.stops[origin]['stop_name']} → "
                        f"{feed.stops[destination]['stop_name']}"
                    ),
                    departures_per_hour=metrics["departures"] / ((end - start) / 3600),
                    mean_wait_min=metrics["mean_wait_min"],
                    probability_over_10=metrics["probability_over_10"],
                    coverage=metrics["coverage"],
                )


def transfer_rows(feed, day, access, pairs):
    for number, pair in enumerate(pairs, start=1):
        route1, direction1 = parse_route(pair["incoming"])
        route2, direction2 = parse_route(pair["outgoing"])
        first = get_rides(
            feed, day, pair["origin_id"], pair["alight_id"], access, route1, direction1
        )
        second = get_rides(
            feed, day, pair["board_id"], pair["destination_id"], access, route2, direction2
        )
        walk = walking_time(pair["walk_m"])
        for start, end in WINDOWS:
            first_rate = hourly_rate((r["departure"] for r in first), start, end)
            second_rate = hourly_rate((r["departure"] for r in second), start, end)
            metrics = transfer_metrics(first, second, walk, 5, start, end)
            yield dict(
                date=day, window=label(start, end), object_id=str(number),
                object_name=f"{pair['origin']} → {pair['destination']}",
                departures_per_hour=min(first_rate, second_rate),
                first_departures_per_hour=first_rate, second_departures_per_hour=second_rate,
                buffer_minutes=5, available=metrics["available"],
                unavailable=metrics["unavailable"], mean_total_time_min=metrics["mean_total_time"],
                mean_transfer_wait_min=metrics["mean_transfer_wait"],
            )


def compare_group(rows, metric):
    """Посчитать строгие расхождения и вернуть пару с наибольшим разрывом метрики."""
    valid = [row for row in rows if row[metric] is not None]
    comparable = reversals = frequency_ties = metric_ties = 0
    strongest = None
    max_gap = 0.0
    for left, right in combinations(valid, 2):
        freq_diff = left["departures_per_hour"] - right["departures_per_hour"]
        metric_diff = left[metric] - right[metric]
        if abs(freq_diff) <= EPS:
            frequency_ties += 1
        elif abs(metric_diff) <= EPS:
            metric_ties += 1
        else:
            comparable += 1
            if freq_diff * metric_diff > 0:
                reversals += 1
                gap = abs(metric_diff)
                if gap > max_gap:
                    max_gap = gap
                    strongest = (left, right) if freq_diff > 0 else (right, left)
    summary = dict(
        objects=len(rows), defined=len(valid), frequency_ties=frequency_ties,
        metric_ties_with_unequal_frequency=metric_ties,
        comparable_pairs=comparable, reversals=reversals,
        reversal_share=reversals / comparable if comparable else None,
    )
    return summary, strongest


def rankings(datasets):
    summaries = []
    examples = []
    for dataset, rows in datasets.items():
        groups = defaultdict(list)
        for row in rows:
            groups[row["date"], row["window"]].append(row)
        for (day, window), group in sorted(groups.items()):
            for metric in METRICS[dataset]:
                base = dict(dataset=dataset, date=day, window=window, metric=metric)
                summary, example = compare_group(group, metric)
                summaries.append({**base, **summary})
                if example:
                    higher, lower = example
                    examples.append(dict(
                        **base,
                        higher_id=higher["object_id"], higher_name=higher["object_name"],
                        higher_rate=higher["departures_per_hour"], higher_metric=higher[metric],
                        lower_id=lower["object_id"], lower_name=lower["object_name"],
                        lower_rate=lower["departures_per_hour"], lower_metric=lower[metric],
                    ))
    return summaries, examples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", type=Path, default=ROOT / "data/ru-spb-feed.zip")
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    if not args.feed.is_file():
        parser.error(f"Нет фида {args.feed}. В корне проекта выполните python fetch_feed.py.")
    if not verify(args.feed):
        parser.error("Нужен фид, указанный в data/FEED_VERSION.md.")

    feed = CleanFeed(args.feed)
    # Границы и список платформ уже зафиксированы заданием 4. Значения метрик пересчитываем.
    scope = {row["stop_id"] for row in read_csv(ROOT / "results/task4_all_platforms.csv")}
    pairs = load_pairs(ROOT / "results/task5_pairs.csv")
    access = read_access(feed)
    datasets = {"route": [], "transfer": []}
    events = {}
    for day in DAYS:
        print(f"Расчёт за {day}", flush=True)
        datasets["route"].extend(route_rows(feed, day))
        _, events[day], _ = event_sets(feed, day, access, scope)
        datasets["transfer"].extend(transfer_rows(feed, day, access, pairs))
    datasets["corridor"] = list(corridor_rows(feed, events))

    summaries, examples = rankings(datasets)
    args.out.mkdir(parents=True, exist_ok=True)
    for dataset, rows in datasets.items():
        write_csv(args.out / f"task6_{dataset}_frequency.csv", rows)
        print(f"{dataset}: {len(rows)} строк")
    write_csv(args.out / "task6_rankings.csv", summaries)
    write_csv(args.out / "task6_reversals.csv", examples)
    print(f"Результаты: {args.out}")


if __name__ == "__main__":
    main()
