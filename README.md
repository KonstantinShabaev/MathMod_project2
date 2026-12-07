# Исследовательский проект «Качество маршрутной сети» (GTFS, Санкт-Петербург)

Показатели качества обслуживания маршрутов, остановок и поездок с пересадкой по расписанию (GTFS). Задание: [docs/task.pdf](docs/task.pdf), план и чек-листы: [docs/TASKS.md](docs/TASKS.md).

## Данные

Фид `ru-spb-feed.zip` (≈35 МБ) **не лежит в git**, зафиксированная копия — в релизе:
https://github.com/KonstantinShabaev/MathMod_project2/releases/tag/feed-2026-12-06
(версия от 2026-12-06, SHA-256 и источник — в [data/FEED_VERSION.md](data/FEED_VERSION.md)).
Ссылка `latest` у источника обновляется ~2 раза в сутки, поэтому **все работают только с этой копией**:

```bash
python3 fetch_feed.py            # скачает data/ru-spb-feed.zip из релиза и проверит SHA-256
python3 fetch_feed.py --verify   # проверить уже лежащий файл (должно быть «СОВПАДАЕТ»)
```

Файл лежит как `data/ru-spb-feed.zip` (в `.gitignore`). Python 3.10+, внешних библиотек нет (для графов/графиков можно добавить, записывайте в `requirements.txt`).

## Быстрый старт

```bash
python3 -m unittest -v test_smoke test_task1                    # тесты
python3 explore.py data/sample_feed.zip --info                  # учебный фид
python3 quality.py data/ru-spb-feed.zip --date 2026-12-08       # проверки качества данных (задание 1)
python3 compare_policies.py data/ru-spb-feed.zip                # сравнение политик обработки
```

В своём коде для **расчётов использовать `CleanFeed` из `clean.py`**, а не `Feed` из `gtfs_tools.py`: стартовый загрузчик на настоящем фиде даёт 0 рейсов или в ~24 раза больше (см. задание 1).

```python
from clean import CleanFeed
feed = CleanFeed("data/ru-spb-feed.zip")          # календарь исправлен, frequencies игнорируются, дубли и пустые рейсы отброшены
day = feed.parse_date("2026-12-08")                # вторник; выходной — 2026-12-13
deps = feed.departures("24920", day)
```

## Структура

| Путь | Назначение |
|---|---|
| `gtfs_tools.py`, `explore.py`, `make_sample_feed.py`, `test_smoke.py` | стартовый каркас |
| `fetch_feed.py` | скачивание и фиксация версии фида |
| `clean.py` | политики очистки (`CleanFeed`) |
| `quality.py` | проверки качества данных |
| `compare_policies.py` | сравнение политик обработки |
| `test_task1.py` | тесты на искусственных фидах |
| `results/` | CSV результатов (в git — небольшие) |
| `docs/` | задание, план, допущения |
| `report/` | заготовка отчёта |

## Воспроизведение результатов

| Задание | Что | Команда |
|---|---|---|
| 1 | таблица проблем | `python3 quality.py data/ru-spb-feed.zip --date 2026-12-08 --out results/task1_problems.csv` |
| 1 | сравнение политик | `python3 compare_policies.py data/ru-spb-feed.zip --date 2026-12-08 --out results/task1_policies.csv` |
| 1 | тесты | `python3 -m unittest -v test_task1` |
