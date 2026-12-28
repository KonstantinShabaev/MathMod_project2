# Исследовательский проект «Качество маршрутной сети» (GTFS, Санкт-Петербург)

Показатели качества обслуживания маршрутов, остановок и поездок с пересадкой по расписанию (GTFS). Задание: [docs/task.pdf](docs/task.pdf), план и чек-листы: [docs/TASKS.md](docs/TASKS.md).

Команда 1: Адмиралтейский, Центральный и Колпинский районы.

## Данные

Фид `ru-spb-feed.zip` (≈35 МБ) **не лежит в git**, зафиксированная копия — в релизе:
https://github.com/KonstantinShabaev/MathMod_project2/releases/tag/feed-2026-12-06
(версия от 2026-12-06, SHA-256 и источник — в [data/FEED_VERSION.md](data/FEED_VERSION.md)).
Ссылка `latest` у источника обновляется ~2 раза в сутки, поэтому **все работают только с этой копией**:

```bash
python3 fetch_feed.py            # скачает data/ru-spb-feed.zip из релиза и проверит SHA-256
python3 fetch_feed.py --verify   # проверить уже лежащий файл (должно быть «СОВПАДАЕТ»)
```

Файл лежит как `data/ru-spb-feed.zip` (в `.gitignore`). Python 3.10+, задание 1 не требует сторонних библиотек. Зависимости задания 2 — в `requirements-task2.txt`.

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
| `network_graphs.py`, `task2_graphs.py` | построение графов и воспроизведение результатов задания 2 |
| `results/` | CSV результатов (в git — небольшие) |
| `docs/` | задание, план, допущения |
| `report/` | заготовка отчёта |

## Воспроизведение результатов

| Задание | Что | Команда |
|---|---|---|
| 1 | таблица проблем | `python3 quality.py data/ru-spb-feed.zip --date 2026-12-08 --out results/task1_problems.csv` |
| 1 | сравнение политик | `python3 compare_policies.py data/ru-spb-feed.zip --date 2026-12-08 --out results/task1_policies.csv` |
| 1 | тесты | `python3 -m unittest -v test_task1` |
| 2 | оба графа, характеристики, пары и рисунок за 8 декабря | `python3 task2_graphs.py data/ru-spb-feed.zip --date 2026-12-08 --out out/task2-2026-12-08` |
| 2 | те же результаты за 13 декабря | `python3 task2_graphs.py data/ru-spb-feed.zip --date 2026-12-13 --out out/task2-2026-12-13` |
| 2 | тесты | `python3 -m unittest -v test_task2` |

Перед запуском задания 2 установите зависимости в виртуальном окружении:

```bash
python3 -m venv out/venv
source out/venv/bin/activate
python3 -m pip install -r requirements-task2.txt
python3 fetch_feed.py               # если фид ещё не скачан
python3 fetch_feed.py --verify
python3 -m unittest -v              # все тесты
for day in 2026-12-08 2026-12-13; do
    python3 task2_graphs.py data/ru-spb-feed.zip --date "$day" --out "out/task2-$day"
done
```

Команда сохраняет списки вершин и рёбер обоих графов, точки пересадки,
таблицу характеристик и рисунок отдельно для каждой даты в `out/task2-YYYY-MM-DD/`.
Раздел отчёта с интерпретацией — [report/task2.md](report/task2.md).

## Задание 3 — показатели маршрутов

`python3 task3_routes.py` воспроизводит `results/task3_routes.csv`; `python3 -m unittest -v test_task3` — проверки. См. [report/task3.md](report/task3.md).

## Задание 4 — показатели всех остановок трёх районов

```bash
python3 -m pip install -r requirements-task2.txt
python3 fetch_feed.py --verify
python3 -m unittest -v test_task4 test_access
python3 task4_stops.py data/ru-spb-feed.zip
```

Полный охват: `results/task4_all_platforms.csv`, `results/task4_all_corridors.csv`, `results/task4_district_summary.csv`; сравнения: `results/task4_route_comparison.csv`; искусственные расписания: `results/task4_synthetic.csv`. Восемь иллюстраций: `results/task4_stops.csv`, `results/task4_example_selection.csv`, `results/task4_stops.png`. Общие распределения: `results/task4_all_districts.png`. Методика и выводы: [report/task4.md](report/task4.md), [карточки](report/cards/task4_metrics.md). Команды из корня репозитория.

V3: `passenger_access.py`, `task4_diagnostics.py`, `test_access.py`; аудит `results/task4_access_inventory.csv`, `results/task4_access_exclusions.csv`, `results/task4_access_fields.csv`; чувствительность `results/task4_sensitivity.csv`, корреляции `results/task4_correlations.csv`, рисунок `results/task4_diagnostics.png`.

## Задание 5 — поездки с пересадкой

```bash
python3 -m pip install -r requirements-task2.txt
python3 fetch_feed.py --verify
python3 -m unittest -v test_task5
python3 task5_pairs.py
python3 task5_transfers.py
python3 task5_plots.py
```

Команды выполняются из корня репозитория в указанном порядке. Для выбора пар используется `results/task2_candidate_pairs.csv` из задания 2.

Выбор пяти пар остановок по графу маршрутов — `results/task5_pairs.csv`. Показатели поездок, сравнение с прямыми маршрутами и анализ чувствительности к запасу 3, 5 и 7 минут — `results/task5_metrics.csv`. Графики времени в пути — `results/task5_pair1.png` и `results/task5_pair2.png`.

Методика и выводы — [report/task5.md](report/task5.md), [карточки показателей](report/cards/task5_metrics.md).

## Задание 6 — проверка показателей

Команды из корня репозитория. При отсутствии фида скачайте его командой `python3 fetch_feed.py`.

```bash
python3 fetch_feed.py --verify
python3 -m unittest -v test_task6
python3 task6_validation.py
```

Тесты проверяют свойства показателей заданий 3–5 и воспроизводят два контрпримера. Для задания 6 достаточно стандартной библиотеки Python.

Три файла `results/task6_*_frequency.csv` содержат частоты и показатели для маршрутов, остановочных перегонов и пар с пересадкой. Сводка и примеры расхождений — `results/task6_rankings.csv` и `results/task6_reversals.csv`. Методика и выводы приведены в [report/task6.md](report/task6.md).
