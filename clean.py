"""Очистка данных фида как отдельный воспроизводимый шаг (задание 1, п. 4–5).

Исходный архив НЕ редактируется: политики обработки применяются «на лету» к объекту Feed.

Политики (все переключаемы на живом объекте, чтобы не перечитывать 190 МБ stop_times):
  calendar     "strict"   — как в спецификации/стартовом загрузчике: start_date <= дата <= end_date;
               "repair"   — если end_date < start_date (в настоящем фиде так у ВСЕХ записей),
                            end_date считается незаданным; корректные end_date учитываются.
  frequencies  "expand"   — как в спецификации: рейс из frequencies.txt — шаблон, размножается по интервалу;
               "ignore"   — в этом фиде рейсы уже перечислены в stop_times.txt, frequencies.txt игнорируется.
  drop_no_stop_times      — не считать рейсы без записей stop_times.txt.
  drop_duplicates         — один рейс из набора (маршрут, направление, service_id, первое отправление).
"""
from __future__ import annotations

import datetime as dt

from gtfs_tools import Feed

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def service_active_repair(feed: Feed, service_id: str, day: dt.date) -> bool:
    """Как Feed.service_active, но инвертированный интервал (end < start) считается открытым справа."""
    key = day.strftime("%Y%m%d")
    exception = feed.calendar_dates.get(service_id, {}).get(key)
    if exception == "1":
        return True
    if exception == "2":
        return False
    row = feed.calendar.get(service_id)
    if not row:
        return False
    start, end = row["start_date"], row["end_date"]
    if key < start:
        return False
    if end >= start and key > end:
        return False
    return row[WEEKDAYS[day.weekday()]] == "1"


class CleanFeed(Feed):
    def __init__(self, path, calendar: str = "repair", frequencies: str = "ignore",
                 drop_no_stop_times: bool = True, drop_duplicates: bool = True):
        super().__init__(path, expand_frequencies=(frequencies == "expand"))
        self.calendar_policy = calendar
        self.drop_no_stop_times = drop_no_stop_times
        self.drop_duplicates = drop_duplicates

    def set_policy(self, calendar=None, frequencies=None, drop_no_stop_times=None, drop_duplicates=None):
        if calendar is not None:
            self.calendar_policy = calendar
        if frequencies is not None:
            self.expand_frequencies = frequencies == "expand"
        if drop_no_stop_times is not None:
            self.drop_no_stop_times = drop_no_stop_times
        if drop_duplicates is not None:
            self.drop_duplicates = drop_duplicates
        return self

    def service_active(self, service_id, day):
        if self.calendar_policy == "repair":
            return service_active_repair(self, service_id, day)
        return super().service_active(service_id, day)

    def active_trips(self, day):
        trips = super().active_trips(day)
        if self.drop_no_stop_times:
            trips = [t for t in trips if self.stop_times.get(t)]
        if self.drop_duplicates:
            seen, unique = set(), []
            for tid in trips:
                rows = self.stop_times.get(tid)
                trip = self.trips[tid]
                first = (rows[0].dep if rows[0].dep is not None else rows[0].arr) if rows else None
                key = (trip["route_id"], trip.get("direction_id", ""), trip["service_id"], first)
                if rows and key in seen:
                    continue
                seen.add(key)
                unique.append(tid)
            trips = unique
        return trips

    def trip_instances_count(self, day) -> int:
        """Число рейсов с учётом размножения по frequencies (если включено)."""
        return sum(len(self._trip_instances(t)) for t in self.active_trips(day) if self.stop_times.get(t))

    def departures_count(self, day) -> int:
        """Число отправлений со всех остановок за сутки без создания объектов Departure."""
        total = 0
        for tid in self.active_trips(day):
            rows = self.stop_times.get(tid)
            if rows:
                total += (len(rows) - 1) * len(self._trip_instances(tid))
        return total
