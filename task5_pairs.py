"""Задание 5. Выбор пар остановок на основании графа задания 2"""

import csv
from collections import defaultdict
from datetime import date
from functools import cache
from itertools import product
from clean import CleanFeed
from passenger_access import read_access, name_limits
from network_graphs import (
    build_network,
    district_stops,
    distance_m,
    direction_label,
)


# даты обслуживания
days = (date(2026, 12, 8), date(2026, 12, 13))

feed = CleanFeed("data/ru-spb-feed.zip")
pickup, drop, _ = read_access(feed)

# определение принадлежности остановок районам
district = district_stops(
    feed,
    "data/team1_districts.geojson"
)

# графы маршрутов из задания 2
n1, n2 = [build_network(feed, day) for day in days]


# группировка активных рейсов по датам и направлениям
trips = defaultdict(list)

for day in days:
    for tid in feed.active_trips(day):
        t = feed.trips[tid]

        key = (t["route_id"], t.get("direction_id", ""))

        trips[day, key].append(tid)

# название остановки по её идентификатору
def name(s):
    return feed.stops[s]["stop_name"]

# допустимые рейсы между остановками a и b
@cache # для быстроты реализации
def rides(day, key, a, b):

    result = []

    # ограничения посадки и высадки
    if name_limits(name(a))[0] or name_limits(name(b))[1]:
        return result

    # проверка типа платформы
    if any(
        (feed.stops[s].get("location_type") or "0").strip() != "0"
        for s in (a, b)
    ):
        return result

    for tid in trips[day, key]:
        dep = None

        for r in feed.stop_times[tid]:

            # посадка
            if (
                r.stop_id == a
                and (tid, r.seq, a) not in pickup
                and r.dep is not None
            ):
                dep = r.dep

            # высадка
            if (
                r.stop_id == b
                and dep is not None
                and r.arr is not None
                and r.arr >= dep
                and (tid, r.seq, b) not in drop
            ):
                result.append((dep, r.arr))
                break

    return result

# проверка наличия прямой поездки и поездки с пересадкой
def feasible(first, second, direct):

    for hour in (7, 12):
        lo = hour * 3600
        hi = (hour + 2) * 3600

        # наличие прямого рейса в рассматриваемом окне
        if not any(lo <= t < hi for t, _ in direct):
            return False

        # наиболее раннее прибытие на пересадку
        earliest = min(
            (v for u, v in first if lo <= u < hi),
            default=hi
        )

        # проверяем максимальный запас 7 минут
        if not any(
            earliest + 420 <= t < hi
            for t, _ in second
        ):
            return False

    return True

# координаты остановок
coords = {
    s: (
        float(feed.stops[s]["stop_lat"]),
        float(feed.stops[s]["stop_lon"])
    )
    for s in district
}

# расстояние между остановками в метрах
@cache
def dist(a, b):
    return distance_m(coords[a], coords[b])

# направления, позволяющие доехать напрямую от a до c
links = defaultdict(set)

# множество достижимых остановок
targets = defaultdict(set)

for key, paths in n1.patterns.items():

    # общие последовательности остановок для двух дат
    common_paths = paths & n2.patterns.get(key, set())

    for path in common_paths:

        stops = [s for s in path if s in district]

        for i, a in enumerate(stops):
            for c in stops[i + 1:]:

                if district[a] == district[c] and dist(a, c) > 300:
                    links[a, c].add(key)
                    targets[a].add(c)

best = {}

for (a, c), routes in links.items():

    # одно общее прямое направление
    if len(routes) != 1:
        continue

    # исключаем слишком короткие поездки
    if dist(a, c) <= 1200:
        continue

    # исключаем начальные остановки по требованию
    if "по требованию" in name(a).lower():
        continue

    direct = next(iter(routes))
    group = district[a]

    # перебираем возможные остановки пересадки
    for b in targets[a]:

        if (b, c) not in links:
            continue

        # минимальная длина каждого участка
        if min(dist(a, b), dist(b, c)) < 500:
            continue

        # исключаем большие географические крюки
        if dist(a, b) + dist(b, c) > 1.4 * dist(a, c):
            continue

        # перебираем сочетания двух маршрутов
        for k, l in product(links[a, b], links[b, c]):

            # все три маршрута должны быть различными
            if len({k[0], l[0], direct[0]}) != 3:
                continue

            # пересадка на одной платформе в обоих графах
            if not all(
                (b, b, 0) in n.directions.get_edge_data(
                    k, l, {}
                ).get("platforms", [])
                for n in (n1, n2)
            ):
                continue

            # получение расписаний для обеих дат
            data = [
                (
                    rides(d, k, a, b),
                    rides(d, l, b, c),
                    rides(d, direct, a, c)
                )
                for d in days
            ]

            # проверка допустимости поездок
            if not all(feasible(*row) for row in data):
                continue

            # предпочтение редкому прямому маршруту и частым маршрутам с пересадкой
            score = (
                sum(len(z) for x, y, z in data), # минимизируем суммарное количество прямых рейсов за две даты
                -min(
                    len(r)
                    for x, y, z in data
                    for r in (x, y)
                ),
                a, b, c, k, l, direct
            )

            if group not in best or score < best[group]:
                best[group] = score


# чтение исходных пар задания 2
with open(
    "results/task2_candidate_pairs.csv",
    encoding="utf-8-sig"
) as f:
    header, *old = csv.reader(f)


rows = []

# три пары с прямым сообщением
for group in (
    "Адмиралтейский",
    "Колпинский",
    "Центральный"
):

    _, _, a, b, c, k, l, direct = best[group]

    print(
        group,
        a, b, c,
        direction_label(n1.directions, direct)
    )

    rows.append([
        group,
        a, name(a),
        c, name(c),
        b, name(b),
        b, name(b),
        direction_label(n1.directions, k),
        direction_label(n1.directions, l),
        0.0
    ])


# две исходные пары из задания 2
for group in ("за пределы районов", "между районами"):
    rows.append(next(row for row in old if row[0] == group))


# сохранение выбранных пар
with open(
    "results/task5_pairs.csv",
    "w",
    encoding="utf-8",
    newline=""
) as f:
    csv.writer(f, lineterminator="\n").writerows([header, *rows])

print("Количество пар:", len(rows))