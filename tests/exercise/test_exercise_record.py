import os
from datetime import datetime, timedelta, timezone

import pytest

from module.exercise.exercise_record import (
    exercise_period, format_baseline, parse_baseline, read_period_count, record_exercise, update_baseline
)

JST = timezone(timedelta(hours=9))

HEADER = (
    'time,type,opponent,opponent_rank,opponent_baseline_rank,opponent_title,opponent_main_power,'
    'self_rank_before,self_score_before,result,self_rank_after,self_score_after'
)


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    os.mkdir('config')
    return tmp_path / 'config'


def fight(**kwargs):
    row = dict(
        type='refresh', opponent=2, opponent_rank=526, opponent_baseline_rank=540, opponent_title='中尉',
        opponent_main_power=6145, self_rank_before=615, self_score_before=359,
        result='win', self_rank_after=601, self_score_after=371,
    )
    row.update(kwargs)
    return row


class TestRecordExercise:
    def test_a_new_file_gets_the_header_then_the_row(self, config_dir):
        record_exercise('alas', fight(), now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines == [
            HEADER,
            '2026-12-15T18:01:23+09:00,refresh,2,526,540,中尉,6145,615,359,win,601,371',
        ]

    def test_an_existing_file_gets_only_the_new_row(self, config_dir):
        record_exercise('alas', fight(), now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))
        record_exercise('alas', fight(result='lose'), now=datetime(2026, 12, 15, 18, 2, 0, tzinfo=JST))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines[0] == HEADER
        assert lines[1:] == [
            '2026-12-15T18:01:23+09:00,refresh,2,526,540,中尉,6145,615,359,win,601,371',
            '2026-12-15T18:02:00+09:00,refresh,2,526,540,中尉,6145,615,359,lose,601,371',
        ]

    def test_values_unread_are_empty_cells(self, config_dir):
        row = fight(opponent_baseline_rank=None, opponent_title='', self_score_after=None)
        record_exercise('alas', row, now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines[1] == '2026-12-15T18:01:23+09:00,refresh,2,526,,,6145,615,359,win,601,'

    def test_time_in_another_zone_is_written_in_jst(self, config_dir):
        # 04:01:23 New York (UTC-5) is 18:01:23 JST
        ny = timezone(timedelta(hours=-5))
        record_exercise('alas', fight(), now=datetime(2026, 12, 15, 4, 1, 23, tzinfo=ny))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines[1].startswith('2026-12-15T18:01:23+09:00,')

    def test_a_file_that_cannot_be_written_does_not_raise(self, config_dir):
        os.rmdir('config')

        record_exercise('alas', fight(), now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))


class TestExercisePeriod:
    @pytest.mark.parametrize('now, start, end', [
        (datetime(2026, 12, 14, 0, 0, 0, tzinfo=JST), datetime(2026, 12, 14), datetime(2026, 12, 28)),
        (datetime(2026, 12, 27, 23, 59, 59, tzinfo=JST), datetime(2026, 12, 14), datetime(2026, 12, 28)),
        (datetime(2026, 12, 28, 0, 0, 0, tzinfo=JST), datetime(2026, 12, 28), datetime(2027, 1, 11)),
        (datetime(2026, 12, 13, 23, 59, 59, tzinfo=JST), datetime(2026, 11, 30), datetime(2026, 12, 14)),
    ], ids=['first_second', 'last_second', 'next_period', 'before_2026_12_14'])
    def test_period_is_14_days_from_monday_jst(self, now, start, end):
        assert exercise_period(now) == (start.replace(tzinfo=JST), end.replace(tzinfo=JST))

    def test_time_in_another_zone_counts_in_jst(self):
        # 10:00 New York (UTC-5) on 2026-12-27 is 00:00 JST on 2026-12-28
        ny = timezone(timedelta(hours=-5))
        start, end = exercise_period(datetime(2026, 12, 27, 10, 0, 0, tzinfo=ny))
        assert start == datetime(2026, 12, 28, tzinfo=JST)


class TestReadPeriodCount:
    def test_counts_wins_losses_and_opportunistic_losses_of_the_current_period_only(self, config_dir):
        # Last period
        record_exercise('alas', fight(result='win'), now=datetime(2026, 12, 13, 23, 59, 59, tzinfo=JST))
        record_exercise('alas', fight(result='lose'), now=datetime(2026, 12, 13, 23, 59, 59, tzinfo=JST))
        # Current period, 2026-12-14 to 2026-12-28
        record_exercise('alas', fight(result='win'), now=datetime(2026, 12, 14, 0, 0, 0, tzinfo=JST))
        record_exercise('alas', fight(result='win'), now=datetime(2026, 12, 20, 13, 0, 0, tzinfo=JST))
        record_exercise('alas', fight(result='lose'), now=datetime(2026, 12, 21, 1, 0, 0, tzinfo=JST))
        record_exercise('alas', fight(type='opportunistic', result='lose'),
                        now=datetime(2026, 12, 22, 9, 0, 0, tzinfo=JST))
        record_exercise('alas', fight(type='opportunistic', result='win'),
                        now=datetime(2026, 12, 23, 9, 0, 0, tzinfo=JST))
        # Next period
        record_exercise('alas', fight(result='win'), now=datetime(2026, 12, 28, 0, 0, 0, tzinfo=JST))

        count = read_period_count('alas', now=datetime(2026, 12, 27, 23, 59, 59, tzinfo=JST))
        assert count == {'win': 3, 'lose': 2, 'opportunistic_lose': 1}

    def test_no_file_counts_nothing(self, config_dir):
        count = read_period_count('alas', now=datetime(2026, 12, 20, tzinfo=JST))
        assert count == {'win': 0, 'lose': 0, 'opportunistic_lose': 0}

    def test_a_row_with_a_broken_time_is_skipped(self, config_dir):
        record_exercise('alas', fight(result='win'), now=datetime(2026, 12, 20, tzinfo=JST))
        with open(config_dir / 'alas.exercise.csv', 'a', encoding='utf-8') as f:
            f.write('2026-12-2,refresh,1,,,,,,,win,,\n')
            f.write('\n')

        count = read_period_count('alas', now=datetime(2026, 12, 20, tzinfo=JST))
        assert count == {'win': 1, 'lose': 0, 'opportunistic_lose': 0}


class TestBaselineRank:
    def test_only_empty_slots_take_the_rank_read_now(self):
        baseline = update_baseline([540, None, 700, None], ranks=[526, 657, 671, 801])
        assert baseline == [540, 657, 700, 801]

    def test_an_unreadable_rank_leaves_its_slot_empty(self):
        baseline = update_baseline([None, None, None, None], ranks=[526, 0, 671, 801])
        assert baseline == [526, None, 671, 801]

    def test_kept_as_text_in_config(self):
        assert format_baseline([526, None, 671, 801]) == '526,,671,801'
        assert parse_baseline('526,,671,801') == [526, None, 671, 801]

    @pytest.mark.parametrize('text', ['', '526,657', 'a,b,c,d'], ids=['empty', 'too_few', 'not_numbers'])
    def test_text_that_is_not_4_ranks_reads_as_no_baseline(self, text):
        assert parse_baseline(text) == [None, None, None, None]
