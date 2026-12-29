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
    'self_rank_before', 'self_score_before', 'result', 'self_rank_after', 'self_score_after', 'base', 'bonus',
    # From the ranking page: the opponent's score if in the top 100, and the score of rank 100
    'opponent_score', 'rank100_score',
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
        row (dict): Values of EXERCISE_FIELDS but `time`, `base` and `bonus`. None for a value unread.
        now (datetime): Defaults to now.
    """
    file = filepath_exercise_record(config_name)
    upgrade_exercise_record(file)
    row = dict(row)
    row['base'], row['bonus'] = exercise_row_score(row)
    append_record(file, EXERCISE_FIELDS, row, now=now)
    rebuild_exercise_period(config_name)


def upgrade_exercise_record(file):
    """
    Rewrite a record of older columns to EXERCISE_FIELDS.
    Old rows get `base` and `bonus` from their own scores, the same way new rows do,
    and `opponent_score` and `rank100_score` empty, as the ranking page was not read for them.

    Args:
        file (str):
    """
    try:
        with open(file, 'r', encoding='utf-8', newline='') as f:
            reader = csv.DictReader(f)
            if reader.fieldnames is None or reader.fieldnames == EXERCISE_FIELDS:
                return
            rows = list(reader)
    except OSError:
        # No record yet
        return

    logger.info(f'Upgrade exercise record to columns: {EXERCISE_FIELDS}')
    for row in rows:
        row['base'], row['bonus'] = exercise_row_score(row)

    temp = f'{file}.tmp'
    try:
        with open(temp, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=EXERCISE_FIELDS, lineterminator='\n', extrasaction='ignore')
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temp, file)
    except OSError as e:
        logger.warning(f'Failed to upgrade {file}: {e}')


def append_record(file, fields, row, now=None):
    """
    Append one row to a CSV record, times in JST. A new or deleted file gets the header first.

    Args:
        file (str):
        fields (list[str]): Columns, `time` included
        row (dict): Values of fields but `time`. None for a value unread.
        now (datetime): Defaults to now.
    """
    if now is None:
        now = datetime.now(JST)
    row = dict(row)
    row['time'] = now.astimezone(JST).replace(microsecond=0).isoformat()

    new = not os.path.exists(file)
    try:
        with open(file, 'a', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
            if new:
                writer.writeheader()
            writer.writerow(row)
    except OSError as e:
        # Only a record, exercise must not stop for it
        logger.warning(f'Failed to write {file}: {e}')


PATROL_FIELDS = [
    'time', 'self_rank', 'self_score',
    'opponent_1_rank', 'opponent_1_baseline_rank', 'opponent_2_rank', 'opponent_2_baseline_rank',
    'opponent_3_rank', 'opponent_3_baseline_rank', 'opponent_4_rank', 'opponent_4_baseline_rank',
    'opportunistic',
]


def filepath_patrol_record(config_name):
    """
    Args:
        config_name (str): Name of the Alas instance

    Returns:
        str: A file beside the instance config, one row a patrol that read ranks.
    """
    return f'./config/{config_name}.patrol.csv'


def record_patrol(config_name, self_rank, self_score, ranks, baseline, opportunistic, now=None):
    """
    Append one patrol to the patrol record.

    Args:
        config_name (str):
        self_rank (int): 0 if unread
        self_score (int): 0 if unread
        ranks (list[int]): Rank of each opponent now, 0 if unread
        baseline (list[int, None]): Baseline rank of each opponent, None if not read yet
        opportunistic (int): Index of the opponent chosen for opportunistic attack, 0 to 3. None if no one.
        now (datetime): Defaults to now.
    """
    def unread_to_none(value):
        # Digit gives 0 when it reads nothing
        if value:
            return value
        else:
            return None

    row = {'self_rank': unread_to_none(self_rank), 'self_score': unread_to_none(self_score)}
    for index, (rank, base) in enumerate(zip(ranks, baseline)):
        row[f'opponent_{index + 1}_rank'] = unread_to_none(rank)
        row[f'opponent_{index + 1}_baseline_rank'] = base
    if opportunistic is None:
        row['opportunistic'] = None
    else:
        row['opportunistic'] = opportunistic + 1
    append_record(filepath_patrol_record(config_name), PATROL_FIELDS, row, now=now)


# Base score of a win by the title before it, from BWiki 演习: (lowest score of the title, base score).
# General ranks need the top 1000 as well, see exercise_base().
# BWiki says a colonel above 1050 out of the top 1000 has base 10 as well, not yet seen in game.
# A general's bonus by score difference (opponent's score - own score), from BWiki 演习 revision 411861,
# also used by a colonel of 1050 and above out of the top 1000, and at most 9:
#   <= -71: -3, -70 to -35: -2, -34 to -1: -1, 0 to 34: 0, 35 to 70: +1, >= 71: +2
# Seen in game: 40 gives +1. The other rows are not, and BWiki is not sure of the negative ones.
TITLE_BASE = [
    (850, 12),  # Colonel
    (400, 15),  # Captain to Commander
    (300, 17),  # Lieutenant
    (200, 20),  # Ensign
    (100, 22),  # Sergeant
    (0, 25),  # Private
]
GENERAL_SCORE = 1050
GENERAL_RANK = 1000
GENERAL_BASE = 10


def exercise_base(score, rank):
    """
    Args:
        score (int): Own score before the fight
        rank (int): Own rank before the fight, None if unread

    Returns:
        int: Base score a win gets. None if the score is of a general but rank unread, so the title is unknown.
    """
    if score >= GENERAL_SCORE:
        if rank is None:
            return None
        if rank <= GENERAL_RANK:
            return GENERAL_BASE
    for lowest, base in TITLE_BASE:
        if score >= lowest:
            return base
    return TITLE_BASE[-1][1]


def exercise_win_base(result, score_before, rank_before):
    """
    Args:
        result (str): 'win', 'lose', 'quit' for a low HP retreat, or None if unknown
        score_before (int): None if unread
        rank_before (int): None if unread

    Returns:
        int: Base score the fight got, 0 for a loss or a retreat. None if result or title unknown, or score unread.
    """
    if result in ['lose', 'quit']:
        return 0
    elif result == 'win':
        if score_before is None:
            return None
        return exercise_base(score_before, rank_before)
    else:
        return None


def exercise_bonus(result, score_before, score_after, rank_before):
    """
    A win scores base and bonus, bonus = score after - score before - base. A loss or a retreat scores nothing.

    Args:
        result (str): 'win', 'lose', 'quit' for a low HP retreat, or None if unknown
        score_before (int): None if unread
        score_after (int): None if unread
        rank_before (int): None if unread

    Returns:
        int: Bonus score, None if result or title unknown, or a score unread
    """
    if result in ['lose', 'quit']:
        return 0
    elif result == 'win':
        if score_before is None or score_after is None:
            return None
        base = exercise_base(score_before, rank_before)
        if base is None:
            return None
        return score_after - score_before - base
    else:
        return None


def exercise_row_score(row):
    """
    Args:
        row (dict): A row of exercise record, values in int or str. None or '' for a value unread.

    Returns:
        int: Base score, see exercise_win_base(). 0 if it can't be told.
        int: Bonus score, see exercise_bonus(). 0 if it can't be told.
    """
    result = row.get('result')
    score_before = cell_int(row.get('self_score_before'))
    score_after = cell_int(row.get('self_score_after'))
    rank_before = cell_int(row.get('self_rank_before'))
    base = exercise_win_base(result, score_before, rank_before)
    bonus = exercise_bonus(result, score_before, score_after, rank_before)
    # An unread fight counts as 0 for now, until misread scores are handled
    if base is None:
        base = 0
    if bonus is None:
        bonus = 0
    return base, bonus


def read_exercise_rows(config_name, start=None, end=None):
    """
    Args:
        config_name (str):
        start (datetime): Aware datetime. None for no lower bound.
        end (datetime): Aware datetime. None for no upper bound.

    Returns:
        list[dict]: Rows of exercise record from start to end, values in str, with `time` parsed to datetime
    """
    try:
        with open(filepath_exercise_record(config_name), 'r', encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
    except OSError:
        return []

    out = []
    for row in rows:
        try:
            time = datetime.fromisoformat(row['time'])
        except (TypeError, ValueError):
            # A row cut short or edited by hand
            continue
        if start is not None and time < start:
            continue
        if end is not None and time >= end:
            continue
        row['time'] = time
        row['result'] = exercise_row_result(row)
        out.append(row)
    return out


def exercise_row_result(row):
    """
    A low HP retreat was recorded as 'lose' until 2026-12-29. Those retried have own rank and score after it empty,
    as the game was not back on page_exercise, while a lost fight has them read.

    Args:
        row (dict): A row of exercise record, values in str

    Returns:
        str: 'win', 'lose', 'quit' for a low HP retreat, or '' if unknown
    """
    result = row.get('result')
    if result == 'lose' and not row.get('self_rank_after') and not row.get('self_score_after'):
        return 'quit'
    return result


def cell_int(value):
    """
    Args:
        value (str): A cell of exercise record

    Returns:
        int: None if empty or not a number
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def summarize_exercise_rows(rows):
    """
    Args:
        rows (list[dict]): Rows of exercise record

    Returns:
        dict: count, win, lose, quit, base, bonus, and own rank and score before the first fight and after the last.
            Count is wins and losses, the fights that use an exercise attempt.
            A low HP retreat uses none, so it is in quit only. A fight of unknown result is left out.
            Base and bonus add 0 for a fight with them unread. Rank and score are None if unread or no fight.
    """
    summary = {
        'count': 0, 'win': 0, 'lose': 0, 'quit': 0, 'base': 0, 'bonus': 0,
        'self_rank_before': None, 'self_score_before': None, 'self_rank_after': None, 'self_score_after': None,
    }
    for row in rows:
        result = row.get('result')
        if result == 'quit':
            summary['quit'] += 1
            continue
        if result not in ['win', 'lose']:
            continue
        summary['count'] += 1
        summary[result] += 1
        base, bonus = exercise_row_score(row)
        summary['base'] += base
        summary['bonus'] += bonus
    if rows:
        summary['self_rank_before'] = cell_int(rows[0].get('self_rank_before'))
        summary['self_score_before'] = cell_int(rows[0].get('self_score_before'))
        summary['self_rank_after'] = cell_int(rows[-1].get('self_rank_after'))
        summary['self_score_after'] = cell_int(rows[-1].get('self_score_after'))
    return summary


def read_exercise_summary(config_name, start, end, run_type=None):
    """
    Sum up the exercises Alas fought from start to end.

    Args:
        config_name (str):
        start (datetime): Aware datetime
        end (datetime): Aware datetime
        run_type (str): Count only this type, such as 'sprint'. None for every type.

    Returns:
        dict: See summarize_exercise_rows()
    """
    rows = read_exercise_rows(config_name, start, end)
    if run_type is not None:
        rows = [row for row in rows if row.get('type') == run_type]
    return summarize_exercise_rows(rows)


# Types of exercise run that the period record splits, as `Exercise.run_type` sets
PERIOD_TYPES = ['sprint', 'refresh', 'other', 'opportunistic']
PERIOD_FIELDS = [
    'period_start', 'count', 'win', 'lose', 'quit', 'base', 'bonus',
    'sprint_count', 'sprint_bonus', 'refresh_count', 'refresh_bonus',
    'other_count', 'other_bonus', 'opportunistic_count', 'opportunistic_bonus',
]


def filepath_exercise_period(config_name):
    """
    Args:
        config_name (str): Name of the Alas instance

    Returns:
        str: A file beside the instance config, one row an exercise period.
    """
    return f'./config/{config_name}.exercise_period.csv'


def rebuild_exercise_period(config_name):
    """
    Rewrite the period record from the whole exercise record, so the two always agree.

    Args:
        config_name (str):
    """
    periods = {}
    for row in read_exercise_rows(config_name):
        start, _ = exercise_period(row['time'])
        periods.setdefault(start, []).append(row)

    out = []
    for start in sorted(periods):
        rows = periods[start]
        summary = summarize_exercise_rows(rows)
        period = {
            'period_start': start.date().isoformat(),
            'count': summary['count'],
            'win': summary['win'],
            'lose': summary['lose'],
            'quit': summary['quit'],
            'base': summary['base'],
            'bonus': summary['bonus'],
        }
        for run_type in PERIOD_TYPES:
            summary = summarize_exercise_rows([row for row in rows if row.get('type') == run_type])
            period[f'{run_type}_count'] = summary['count']
            period[f'{run_type}_bonus'] = summary['bonus']
        out.append(period)

    file = filepath_exercise_period(config_name)
    temp = f'{file}.tmp'
    try:
        with open(temp, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=PERIOD_FIELDS, lineterminator='\n')
            writer.writeheader()
            writer.writerows(out)
        os.replace(temp, file)
    except OSError as e:
        # Only a record, exercise must not stop for it
        logger.warning(f'Failed to write {file}: {e}')


def read_period_count(config_name, now=None):
    """
    Count the exercises Alas fought in the current exercise period and their bonus, for GUI to show.

    Args:
        config_name (str):
        now (datetime): Aware datetime. Defaults to now.

    Returns:
        dict: Such as {'win': 12, 'quit': 2, 'lose': 3, 'bonus': 7}
    """
    start, end = exercise_period(now)
    summary = read_exercise_summary(config_name, start, end)
    return {'win': summary['win'], 'quit': summary['quit'], 'lose': summary['lose'], 'bonus': summary['bonus']}


def sprint_push_text(config_name, sprint, sprint_summary, period_summary):
    """
    Args:
        config_name (str):
        sprint (str): Such as 'sat18'
        sprint_summary (dict): read_exercise_summary() of the sprint
        period_summary (dict): read_exercise_summary() of the exercise period

    Returns:
        str: Title
        str: Content
    """
    def show(value):
        return '?' if value is None else str(value)

    fights = sprint_summary
    period = period_summary
    title = f'{config_name} 演习冲刺'
    content = '\n'.join([
        f'冲刺 {sprint}：打了 {fights["count"]} 场，胜 {fights["win"]} 撤 {fights["quit"]} 负 {fights["lose"]}，'
        f'额外积分 {fights["bonus"]}',
        f'排名 {show(fights["self_rank_before"])} → {show(fights["self_rank_after"])}，'
        f'积分 {show(fights["self_score_before"])} → {show(fights["self_score_after"])}',
        f'本期累计：胜 {period["win"]} 撤 {period["quit"]} 负 {period["lose"]}，额外积分 {period["bonus"]}',
    ])
    return title, content
