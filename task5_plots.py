"""Задание 5. Графики продолжительности поездок в течение дня"""

from pathlib import Path
import matplotlib.pyplot as plt
from clean import CleanFeed
from passenger_access import read_access
from transfer_metrics import (
    load_pairs,
    walking_time,
    get_rides,
    best_transfer,
    best_direct,
)
from task5_transfers import DAYS, parse_route


# базовый запас на пересадку
BUFFER = 5

# интервал визуализации
START_HOUR = 6
END_HOUR = 23

# расчёт продолжительности поездок в течение дня
def calculate_day(feed, access, pair, day):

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

    # прямые рейсы
    direct = get_rides(
        feed, day,
        pair["origin_id"],
        pair["destination_id"],
        access
    )

    walk = walking_time(pair["walk_m"])

    times = []
    transfer_times = []
    direct_times = []

    # перебираем моменты выхода с шагом в одну минуту
    for t in range(START_HOUR * 3600, END_HOUR * 3600, 60):

        journey = best_transfer(
            first,
            second,
            start_time=t,
            walk_seconds=walk,
            buffer_minutes=BUFFER
        )

        direct_time = best_direct(direct, t)

        # время выхода в часах
        times.append(t / 3600)

        # продолжительность поездок в минутах
        transfer_times.append(
            journey["total_time"] / 60
            if journey is not None
            else float("nan")
        )

        direct_times.append(
            direct_time / 60
            if direct_time is not None
            else float("nan")
        )

    return times, transfer_times, direct_times

# построение графиков для одной пары остановок
def plot_pair(feed, access, pair, number):

    fig, axes = plt.subplots(
        2, 1,
        figsize=(14, 8),
        sharex=True,
        sharey=True
    )

    day_names = ["Будний день", "Выходной день"]

    for ax, day, day_name in zip(axes, DAYS, day_names):

        times, transfer_times, direct_times = calculate_day(
            feed, access, pair, day
        )

        ax.plot(
            times,
            transfer_times,
            color="blue",
            linewidth=1.3,
            label="С пересадкой"
        )

        ax.plot(
            times,
            direct_times,
            color="red",
            linewidth=1.3,
            label="Прямой маршрут"
        )

        ax.set_title(
            f"{day_name}, {day.strftime('%d.%m.%Y')}",
            fontsize=12
        )

        ax.set_ylabel("Время в пути, мин", fontsize=11)

        ax.set_xlim(START_HOUR, END_HOUR)

        ax.grid(
            True,
            linestyle="--",
            alpha=0.35
        )

        ax.legend(loc="upper right")

    # общий масштаб вертикальной оси для обоих дней
    axes[0].autoscale(enable=True, axis="y")
    axes[0].set_ylim(bottom=0)

    # подписи оси времени
    hours = list(range(START_HOUR, END_HOUR + 1))

    axes[-1].set_xticks(hours)

    axes[-1].set_xticklabels(
        [f"{hour:02d}:00" for hour in hours],
        rotation=45
    )

    axes[-1].set_xlabel(
        "Момент выхода пассажира",
        fontsize=11
    )

    fig.suptitle(
        f"Пара № {number}. {pair['origin']} → {pair['destination']}\n"
        f"Запас на пересадку — {BUFFER} минут",
        fontsize=13,
        fontweight="bold"
    )

    fig.tight_layout()

    # сохранение изображения
    output = Path(f"results/task5_pair{number}.png")

    fig.savefig(
        output,
        dpi=200,
        bbox_inches="tight"
    )

    plt.close(fig)


def main():

    feed = CleanFeed("data/ru-spb-feed.zip")
    access = read_access(feed)

    pairs = load_pairs("results/task5_pairs.csv")

    # строим графики для первых двух пар
    for number, pair in enumerate(pairs[:2], start=1):

        print(f"Построение графика для пары № {number}")

        plot_pair(feed, access, pair, number)


if __name__ == "__main__":
    main()
