def calculate_metrics(departures, start, end, threshold=10):
    """Рассчитать три метрики. Все времена заданы в минутах."""
    if end <= start:
        raise ValueError("Конец окна должен быть позже начала")

    departures = sorted(set(departures))

    # Максимальный интервал между рейсами внутри окна.
    in_window = [time for time in departures if start <= time <= end]
    max_interval = max(
        (right - left for left, right in zip(in_window, in_window[1:])),
        default=None,
    )

    total_wait = 0
    long_wait_minutes = 0
    left = start

    for departure in departures:
        if departure <= left:
            continue

        right = min(departure, end)
        duration = right - left

        # На этом участке ожидание линейно уменьшается.
        wait_at_left = departure - left
        wait_at_right = departure - right
        total_wait += duration * (wait_at_left + wait_at_right) / 2

        # Сколько минут участка соответствует ожиданию дольше порога.
        long_wait_minutes += max(0, min(right, departure - threshold) - left)

        left = right
        if left == end:
            window_minutes = end - start
            return (
                total_wait / window_minutes,
                max_interval,
                long_wait_minutes / window_minutes,
            )

    # Расписание не покрывает конец окна. Метрики ожидания не определены.
    return None, max_interval, None
