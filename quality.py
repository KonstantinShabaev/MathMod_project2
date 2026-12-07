"""Проверки качества фида (задание 1, п. 2–3). Каждая проверка — функция, её можно перезапустить.

    python3 quality.py data/ru-spb-feed.zip --date 2026-12-08 --out results/task1_problems.csv

Проверка возвращает Finding: сколько записей/рейсов/маршрутов затронуто и примеры.
Гипотезы о причине и принятые решения записаны в HYPOTHESIS/DECISION (отражаются в таблице отчёта).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from clean import CleanFeed, service_active_repair
from gtfs_tools import Feed, format_time

CITY_BBOX = (59.6, 60.2, 29.4, 30.8)   # lat_min, lat_max, lon_min, lon_max (грубо: Санкт-Петербург без области)


@dataclass
class Finding:
    key: str
    title: str
    how: str
    count: int
    unit: str
    details: dict = field(default_factory=dict)
    examples: list = field(default_factory=list)
    severity: str = "warn"          # blocker — без исправления расчёт невозможен; distort — искажает числа; warn — учесть


def _repaired_active(feed: Feed, day: dt.date) -> list[str]:
    return [t for t, v in feed.trips.items() if service_active_repair(feed, v["service_id"], day)]


def _first_dep(rows):
    return rows[0].dep if rows[0].dep is not None else rows[0].arr


def check_calendar_inverted(feed: Feed, day: dt.date) -> Finding:
    bad = [s for s, r in feed.calendar.items() if r["start_date"] > r["end_date"]]
    trips = sum(1 for v in feed.trips.values() if v["service_id"] in set(bad))
    ends = Counter(feed.calendar[s]["end_date"] for s in bad)
    return Finding("calendar_inverted", "В calendar.txt start_date > end_date",
                   "сравнение start_date и end_date по каждой строке calendar.txt",
                   len(bad), "строк calendar.txt",
                   {"из_всего_строк": len(feed.calendar), "затронуто_рейсов": trips, "частые_end_date": ends.most_common(2)},
                   [f"service_id={s}: {feed.calendar[s]['start_date']}..{feed.calendar[s]['end_date']}" for s in bad[:3]],
                   "blocker")


def check_no_service_on_date(feed: Feed, day: dt.date) -> Finding:
    strict = sum(1 for v in feed.trips.values() if Feed.service_active(feed, v["service_id"], day))  # как в спецификации
    repaired = len(_repaired_active(feed, day))
    dates = sorted({d for v in feed.calendar_dates.values() for d, e in v.items() if e == "1"})
    return Finding("no_service_on_date", f"По календарю «как есть» на {day} нет рейсов",
                   "число рейсов, активных по стартовому загрузчику, против исправленного календаря",
                   repaired - strict, "рейсов потеряно",
                   {"дата": str(day), "рейсов_как_есть": strict, "рейсов_после_исправления": repaired,
                    "последнее_добавление_в_calendar_dates": dates[-1] if dates else None},
                   [], "blocker")


def check_frequencies_duplicate(feed: Feed, day: dt.date) -> Finding:
    """Рейсы уже перечислены в stop_times, и при этом у каждого есть строка frequencies.txt."""
    active = [t for t in _repaired_active(feed, day) if feed.stop_times.get(t)]
    groups = defaultdict(list)
    for t in active:
        v = feed.trips[t]
        groups[(v["route_id"], v["direction_id"], v["service_id"])].append(t)
    flagged, shown = 0, []
    for key, trips in groups.items():
        by_window = defaultdict(list)
        for t in trips:
            for s, e, h in feed.frequencies.get(t, []):
                first = _first_dep(feed.stop_times[t])
                if s <= first < e:
                    by_window[(s, e)].append(t)
        for (s, e), ts in by_window.items():
            if len(ts) >= 2:           # в окне уже несколько явных рейсов — размножать нельзя
                flagged += len(ts)
                if len(shown) < 3:
                    shown.append(f"маршрут {feed.route_name(key[0])} напр.{key[1]}: {len(ts)} явных рейсов в окне "
                                 f"{format_time(s)}–{format_time(e)}, headway во frequencies = {feed.frequencies[ts[0]][0][2]} с")
    ex = sum(len(Feed._trip_instances(feed, t)) for t in active) if feed.expand_frequencies else None
    stored = len(active)
    with_freq = sum(1 for t in active if feed.frequencies.get(t))
    return Finding("frequencies_duplicate", "frequencies.txt дублирует явные рейсы из stop_times.txt",
                   "в окне frequencies у маршрута/направления уже ≥2 явных рейса в stop_times",
                   flagged, "рейсов",
                   {"активных_рейсов": stored, "из_них_со_строкой_frequencies": with_freq,
                    "рейсов_при_размножении": ex, "множитель": round(ex / stored, 1) if ex else None},
                   shown, "distort")


def check_trips_without_stop_times(feed: Feed, day: dt.date) -> Finding:
    missing = [t for t in feed.trips if not feed.stop_times.get(t)]
    active = set(_repaired_active(feed, day))
    act_missing = [t for t in missing if t in active]
    return Finding("trips_without_stop_times", "Рейсы без записей в stop_times.txt",
                   "trips.txt минус trip_id из stop_times.txt",
                   len(missing), "рейсов",
                   {"из_них_активных_на_дату": len(act_missing),
                    "маршрутов_среди_активных": len({feed.trips[t]['route_id'] for t in act_missing})},
                   [f"trip_id={t}, маршрут {feed.route_name(feed.trips[t]['route_id'])}" for t in missing[:3]])


def check_duplicate_trips(feed: Feed, day: dt.date) -> Finding:
    groups = defaultdict(list)
    for t, v in feed.trips.items():
        rows = feed.stop_times.get(t)
        if rows:
            groups[(v["route_id"], v["direction_id"], v["service_id"], _first_dep(rows))].append(t)
    dup = {k: v for k, v in groups.items() if len(v) > 1}
    extra = sum(len(v) - 1 for v in dup.values())
    same_stops = sum(1 for v in dup.values()
                     if len({tuple(r.stop_id for r in feed.stop_times[t]) for t in v}) == 1)
    return Finding("duplicate_trips", "Совпадающие рейсы одного маршрута",
                   "ключ (маршрут, направление, service_id, время первого отправления) встречается >1 раза",
                   extra, "лишних рейсов",
                   {"групп": len(dup), "из_них_с_одинаковыми_остановками": same_stops},
                   [f"маршрут {feed.route_name(k[0])} напр.{k[1]} в {format_time(k[3])}: рейсы {v}"
                    for k, v in list(dup.items())[:3]])


def check_route_structure(feed: Feed, day: dt.date) -> Finding:
    dirs = defaultdict(set)
    for v in feed.trips.values():
        dirs[v["route_id"]].add(v["direction_id"])
    no_trips = [r for r in feed.routes if r not in dirs]
    one_dir = [r for r, d in dirs.items() if len(d) == 1]
    circular = [r for r in one_dir if feed.routes[r].get("circular") == "1"]
    return Finding("route_structure", "Маршруты без рейсов или с одним направлением",
                   "routes.txt против trips.txt; direction_id по маршруту",
                   len(no_trips) + len(one_dir), "маршрутов",
                   {"без_рейсов": len(no_trips), "одно_направление": len(one_dir), "из_них_кольцевых": len(circular)},
                   [f"{feed.route_name(r)} (route_id={r})" for r in (no_trips + one_dir)[:3]])


def check_stops_outside_city(feed: Feed, day: dt.date) -> Finding:
    la0, la1, lo0, lo1 = CITY_BBOX
    out = [s for s in feed.stops.values() if not (la0 <= float(s["stop_lat"]) <= la1 and lo0 <= float(s["stop_lon"]) <= lo1)]
    return Finding("stops_outside_city", "Остановки далеко за пределами города",
                   f"координаты вне прямоугольника lat {la0}–{la1}, lon {lo0}–{lo1}",
                   len(out), "остановок",
                   {"из_всего": len(feed.stops)},
                   [f"{s['stop_name']} ({s['stop_lat']}, {s['stop_lon']})" for s in out[:3]])


def check_route_name_collisions(feed: Feed, day: dt.date) -> Finding:
    by_name = defaultdict(list)
    for r in feed.routes:
        by_name[feed.route_name(r)].append(r)
    dup = {n: v for n, v in by_name.items() if len(v) > 1}
    return Finding("route_name_collisions", "Один номер у разных маршрутов (route_id)",
                   "route_short_name встречается у нескольких route_id",
                   len(dup), "номеров",
                   {"route_id_затронуто": sum(len(v) for v in dup.values())},
                   [f"«{n}»: " + ", ".join(f"{r}/{feed.routes[r].get('transport_type', feed.routes[r]['route_type'])}" for r in v)
                    for n, v in list(dup.items())[:3]])


def check_encoding_and_empty(feed: Feed, day: dt.date) -> Finding:
    moji = [(k, v) for k, v in
            [("agency_name", a) for a in [r.get("agency_name", "") for r in feed._read("agency.txt", required=False)]]
            if any(ch in v for ch in "ÐÑ")]
    empty_shape = sum(1 for v in feed.trips.values() if not (v.get("shape_id") or "").strip())
    return Finding("odd_fields", "Нестандартные значения полей",
                   "поиск «кракозябр» (UTF-8, прочитанный как Latin-1) и пустых shape_id",
                   len(moji) + empty_shape, "значений",
                   {"agency_name_с_битой_кодировкой": len(moji), "рейсов_без_shape_id": empty_shape},
                   [f"{k} = {v!r}" for k, v in moji[:1]])


def check_night_trips(feed: Feed, day: dt.date) -> Finding:
    active = [t for t in _repaired_active(feed, day) if feed.stop_times.get(t)]
    late = [t for t in active if feed.stop_times[t][-1].arr is not None and feed.stop_times[t][-1].arr >= 86400]
    start_late = [t for t in active if _first_dep(feed.stop_times[t]) >= 86400]
    return Finding("night_trips", "Время ≥ 24:00:00 (рейсы после полуночи)",
                   "максимальное время прибытия по рейсам активной даты",
                   len(late), "рейсов",
                   {"начинаются_после_24:00": len(start_late),
                    "макс_время": format_time(max((feed.stop_times[t][-1].arr for t in active), default=None))},
                   [], "warn")


CHECKS = [check_calendar_inverted, check_no_service_on_date, check_frequencies_duplicate,
          check_trips_without_stop_times, check_duplicate_trips, check_route_structure,
          check_stops_outside_city, check_route_name_collisions, check_encoding_and_empty, check_night_trips]

HYPOTHESIS = {
    "calendar_inverted": "end_date записывается константой 20191230 при генерации фида; start_date — начало действия версии расписания",
    "no_service_on_date": "следствие calendar_inverted: активными остаются лишь даты с calendar_dates type=1 (последняя — раньше даты публикации)",
    "frequencies_duplicate": "генератор выгружает и развёрнутые рейсы, и «окна» frequencies как справочную информацию (exact_times=0)",
    "trips_without_stop_times": "рейсы без привязки остановок (не выгружены или отфильтрованы при генерации)",
    "duplicate_trips": "один рейс выгружен дважды в разных сервисах/вариантах",
    "route_structure": "кольцевые и однонаправленные маршруты, архивные маршруты без рейсов",
    "stops_outside_city": "пригородные маршруты в Ленинградскую область",
    "route_name_collisions": "одинаковые номера у автобуса, трамвая и троллейбуса",
    "odd_fields": "двойное кодирование строк; пустой shape_id у части рейсов",
    "night_trips": "рейсы ночью относятся к сутки начала (особенность GTFS, не ошибка)",
}
DECISION = {
    "calendar_inverted": "исправить: end_date<start_date считать открытым (политика calendar=repair)",
    "no_service_on_date": "исправить (то же); считать только даты после max(start_date версий) — см. docs/ASSUMPTIONS.md",
    "frequencies_duplicate": "не размножать: frequencies игнорируется (политика frequencies=ignore)",
    "trips_without_stop_times": "отбросить",
    "duplicate_trips": "оставить один рейс из группы",
    "route_structure": "оставить; маршруты без рейсов не участвуют в расчётах",
    "stops_outside_city": "оставить; район определять по координатам (см. задание 2), вне выбранных районов — не считать",
    "route_name_collisions": "идентифицировать маршрут по route_id, номер — только для подписи",
    "odd_fields": "оставить (на расчёт не влияет); названия брать из stops/routes",
    "night_trips": "оставить; времена ≥ 24:00 хранить как секунды от начала суток обслуживания",
}


def run_all(feed: Feed, day: dt.date) -> list[Finding]:
    return [check(feed, day) for check in CHECKS]


def write_csv(findings: list[Finding], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["проблема", "как обнаружена", "число", "единица", "тяжесть", "детали", "гипотеза о причине", "решение"])
        for x in findings:
            w.writerow([x.title, x.how, x.count, x.unit, x.severity,
                        "; ".join(f"{k}={v}" for k, v in x.details.items()),
                        HYPOTHESIS[x.key], DECISION[x.key]])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("feed")
    p.add_argument("--date", default="2026-12-08")
    p.add_argument("--out", type=Path, default=Path("results/task1_problems.csv"))
    a = p.parse_args()
    feed = CleanFeed(a.feed, calendar="strict", frequencies="expand")
    day = feed.parse_date(a.date)
    findings = run_all(feed, day)
    for x in findings:
        print(f"[{x.severity}] {x.title}: {x.count} {x.unit}")
        for k, v in x.details.items():
            print(f"    {k}: {v}")
        for e in x.examples:
            print(f"    · {e}")
    write_csv(findings, a.out)
    print(f"Сохранено: {a.out}")


if __name__ == "__main__":
    main()
