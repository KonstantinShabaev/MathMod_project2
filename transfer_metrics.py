"""Задание 5. Функции расчета метрик для поездок с пересадкой"""

import csv
from math import ceil
from statistics import mean
from pathlib import Path
from clean import CleanFeed
from passenger_access import read_access, name_limits


# параметры модели
WALK_SPEED = 1.3  # скорость пешехода, м/с
TRANSFER_BUFFERS = (3, 5, 7)  # запас на пересадку, минуты

# загружает пары остановок по графу задания 2
def load_pairs(path="results/task5_pairs.csv"):
    pairs = []

    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        for row in reader:
            pairs.append({
                "group": row["группа"],
                "origin_id": row["origin_id"],
                "origin": row["origin"],
                "destination_id": row["destination_id"],
                "destination": row["destination"],
                "alight_id": row["alight_id"],
                "board_id": row["board_id"],
                "incoming": row["incoming"],
                "outgoing": row["outgoing"],
                "walk_m": float(row["walk_m"]),
            })

    return pairs

# возвращает время пешего перехода в секундах
def walking_time(distance_m):
    return ceil(distance_m / WALK_SPEED)

# находит допустимые рейсы между двумя остановками
def get_rides(feed, day, origin_id, destination_id, access, route_id=None, direction_id=None):

    pickup, drop, _ = access # ограничения посадки и высадки
    rides = []
    origin = feed.stops[origin_id] # остановка посадки
    destination = feed.stops[destination_id] # остановка высадки

    # проверяем, что обе остановки являются платформами
    if (origin.get("location_type") or "0").strip() != "0":
        return []

    if (destination.get("location_type") or "0").strip() != "0":
        return []

    # проверяем ограничения посадки и высадки по названиям
    if name_limits(origin["stop_name"])[0]:
        return []

    if name_limits(destination["stop_name"])[1]:
        return []

    # активные рейсы на дату
    for trip_id in feed.active_trips(day):
        trip = feed.trips[trip_id]

        # проверяем маршрут и направление
        if route_id is not None and trip["route_id"] != route_id:
            continue

        if direction_id is not None and trip.get("direction_id") != direction_id:
            continue

        departure = None

        for stop in feed.stop_times[trip_id]:

            # посадка на начальной остановке
            if stop.stop_id == origin_id:
                if (trip_id, stop.seq, origin_id) in pickup:
                    continue

                if stop.dep is not None:
                    departure = stop.dep

            # высадка на конечной остановке
            if stop.stop_id == destination_id and departure is not None:
                if (trip_id, stop.seq, destination_id) in drop:
                    continue

                if stop.arr is None or stop.arr < departure:
                    continue

                rides.append({
                    "trip_id": trip_id,
                    "route_id": trip["route_id"],
                    "departure": departure,
                    "arrival": stop.arr,
                })

                break

    return sorted(rides, key=lambda ride: ride["departure"]) # сортируем по времени отправления рейсов

# находит поездку с одной пересадкой и наиболее ранним прибытием
def best_transfer(first_rides, second_rides, start_time, walk_seconds, buffer_minutes):

    buffer_seconds = buffer_minutes * 60 # дополнительный запас в минутах
    best = None

    for first in first_rides:

        # пассажир должен успеть на первый транспорт
        if first["departure"] < start_time: # момент выхода пассажира (сек)
            continue

        # минимальное время отправления второго транспорта
        ready_time = first["arrival"] + walk_seconds + buffer_seconds

        for second in second_rides:

            # проверяем возможность пересадки
            if second["departure"] < ready_time:
                continue

            # пересадка между разными маршрутами
            if first["route_id"] == second["route_id"]:
                continue

            # рассчитываем составляющие поездки
            initial_wait = first["departure"] - start_time

            transfer_wait = (
                second["departure"]
                - first["arrival"]
                - walk_seconds 	# продолжительность пешего перехода (сек)
            )

            total_time = second["arrival"] - start_time

            journey = {
                "first_trip": first["trip_id"],
                "second_trip": second["trip_id"],
                "first_departure": first["departure"],
                "first_arrival": first["arrival"],
                "second_departure": second["departure"],
                "second_arrival": second["arrival"],
                "initial_wait": initial_wait,
                "walk_seconds": walk_seconds,
                "transfer_wait": transfer_wait,
                "total_time": total_time,
            }

            # выбираем наиболее раннее прибытие
            if best is None or (
                journey["second_arrival"],
                journey["transfer_wait"]
            ) < (
                best["second_arrival"],
                best["transfer_wait"]
            ):
                best = journey

    return best

# находит прямую поездку с наиболее ранним прибытием
def best_direct(direct_rides, start_time):

    best_arrival = None

    for ride in direct_rides:

        if ride["departure"] < start_time:
            continue

        if best_arrival is None or ride["arrival"] < best_arrival:
            best_arrival = ride["arrival"]

    if best_arrival is None:
        return None

    return best_arrival - start_time

# рассчитывает показатели и сравнивает варианты поездки
def calculate_metrics(first_rides, second_rides, walk_seconds, buffer_minutes, window_start, window_end, direct_rides=None):

    total_times = []
    transfer_waits = []
    direct_times = []
    differences = []

    unavailable = 0
    transfer_faster = 0

    for start_time in range(window_start, window_end, 60):

        # поездка с пересадкой
        journey = best_transfer(
            first_rides,
            second_rides,
            start_time,
            walk_seconds,
            buffer_minutes
        )

        if journey is None:
            unavailable += 1
            continue

        total_times.append(journey["total_time"])
        transfer_waits.append(journey["transfer_wait"])

        # прямой вариант для того же момента выхода
        if direct_rides:

            direct_time = best_direct(direct_rides, start_time)

            if direct_time is not None:

                direct_times.append(direct_time)

                difference = direct_time - journey["total_time"]
                differences.append(difference)

                if difference > 0:
                    transfer_faster += 1

    return {
        "available": len(total_times),
        "unavailable": unavailable,
        "mean_total_time": (
            mean(total_times) / 60 if total_times else None
        ),
        "mean_transfer_wait": (
            mean(transfer_waits) / 60 if transfer_waits else None
        ),
        "mean_direct_time": (
            mean(direct_times) / 60 if direct_times else None
        ),
        "mean_difference": (
            mean(differences) / 60 if differences else None
        ),
        "compared": len(differences), # количество моментов выхода, когда доступны оба варианта
        "transfer_faster_percent": ( # процент случаев, когда пересадка быстрее
            transfer_faster / len(differences) * 100
            if differences else None
        ),
    }