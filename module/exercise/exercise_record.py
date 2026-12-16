import csv
import os
from datetime import datetime, timedelta, timezone

from module.logger import logger

# Exercise refresh points and periods follow JP server time
JST = timezone(timedelta(hours=9))

# A Monday 00:00 JST that an exercise period starts at, checked with the remaining time on page_exercise in #55
PERIOD_ORIGIN = datetime(2026, 12, 14, tzinfo=JST)
PERIOD_LENGTH = timedelta(days=14)


def exercise_period(now=None):
    """
    Args:
        now (datetime): Aware datetime. Defaults to now.

    Returns:
        datetime: Start of the current exercise period, in JST.
        datetime: End of it, which is the start of the next one.
    """
    if now is None:
        now = datetime.now(JST)
    count = (now - PERIOD_ORIGIN) // PERIOD_LENGTH
    start = PERIOD_ORIGIN + PERIOD_LENGTH * count
    return start, start + PERIOD_LENGTH


def parse_baseline(text):
    """
    Args:
        text (str): Baseline rank kept in config, such as '526,,671,801'.

    Returns:
        list[int, None]: Baseline rank of each opponent, from left to right. None if not read yet.
    """
    parts = str(text).split(',')
    if len(parts) != 4:
        return [None, None, None, None]
    baseline = []
    for part in parts:
        part = part.strip()
        if part == '':
            baseline.append(None)
        elif part.isdigit():
            baseline.append(int(part))
        else:
            # Edited by hand
            return [None, None, None, None]
    return baseline


def format_baseline(baseline):
    """
    Args:
        baseline (list[int, None]):

    Returns:
        str: Such as '526,,671,801'
    """
    return ','.join(['' if rank is None else str(rank) for rank in baseline])


def update_baseline(baseline, ranks):
    """
    Baseline rank is the rank of an opponent when first read in the current set of 4.

    Args:
        baseline (list[int, None]): Baseline rank of each opponent. All None after Alas fought or refreshed.
        ranks (list[int]): Rank of each opponent read now, 0 if unreadable.

    Returns:
        list[int, None]: Empty slots take the rank read now.
    """
    new = []
    for old, rank in zip(baseline, ranks):
        if old is None and rank > 0:
            new.append(rank)
        else:
            new.append(old)
    return new


EXERCISE_FIELDS = [
    'time', 'type', 'opponent', 'opponent_rank', 'opponent_baseline_rank', 'opponent_title', 'opponent_main_power',
    'self_rank_before', 'self_score_before', 'result', 'self_rank_after', 'self_score_after',
]


def filepath_exercise_record(config_name):
    """
    Args:
        config_name (str): Name of the Alas instance

    Returns:
        str: A file beside the instance config, one row an exercise.
    """
    return f'./config/{config_name}.exercise.csv'


def record_exercise(config_name, row, now=None):
    """
    Append one exercise to the record. A new or deleted file gets the header first.

    Args:
        config_name (str):
        row (dict): Values of EXERCISE_FIELDS but `time`. None for a value unread.
        now (datetime): Defaults to now.
    """
    if now is None:
        now = datetime.now(JST)
    row = dict(row)
    row['time'] = now.astimezone(JST).replace(microsecond=0).isoformat()

    file = filepath_exercise_record(config_name)
    new = not os.path.exists(file)
    try:
        with open(file, 'a', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=EXERCISE_FIELDS, lineterminator='\n')
            if new:
                writer.writeheader()
            writer.writerow(row)
    except OSError as e:
        # Only a record, exercise must not stop for it
        logger.warning(f'Failed to write exercise record: {e}')


def read_period_count(config_name, now=None):
    """
    Count the exercises Alas fought in the current exercise period, for GUI to show.

    Args:
        config_name (str):
        now (datetime): Aware datetime. Defaults to now.

    Returns:
        dict: Such as {'win': 12, 'lose': 3, 'opportunistic_lose': 1}
    """
    start, end = exercise_period(now)
    count = {'win': 0, 'lose': 0, 'opportunistic_lose': 0}
    try:
        with open(filepath_exercise_record(config_name), 'r', encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
    except OSError:
        return count

    for row in rows:
        try:
            time = datetime.fromisoformat(row['time'])
        except (TypeError, ValueError):
            # A row cut short or edited by hand
            continue
        if not start <= time < end:
            continue
        result = row.get('result')
        if result == 'win':
            count['win'] += 1
        elif result == 'lose':
            count['lose'] += 1
            if row.get('type') == 'opportunistic':
                count['opportunistic_lose'] += 1
    return count
