import os
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from module.exercise.exercise_record import (
    JST, exercise_base, exercise_bonus, exercise_period, format_baseline, parse_baseline, read_period_count, record_exercise,
    read_exercise_summary, sprint_push_text, update_baseline
)

FIXTURE_OLD_HEADER = os.path.join(os.path.dirname(__file__), 'fixtures', 'exercise_old_header.csv')

HEADER = (
    'time,type,opponent,opponent_rank,opponent_baseline_rank,opponent_title,opponent_main_power,'
    'self_rank_before,self_score_before,result,self_rank_after,self_score_after,base,bonus,'
    'opponent_score,rank100_score'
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
        # Lieutenant, base 17
        result='win', self_rank_after=601, self_score_after=379,
        # Rank 526 is out of the top 100
        opponent_score=None, rank100_score=1212,
    )
    row.update(kwargs)
    return row


class TestRecordExercise:
    def test_a_new_file_gets_the_header_then_the_row(self, config_dir):
        record_exercise('alas', fight(), now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines == [
            HEADER,
            '2026-12-15T18:01:23+09:00,refresh,2,526,540,中尉,6145,615,359,win,601,379,17,3,,1212',
        ]

    def test_an_existing_file_gets_only_the_new_row(self, config_dir):
        record_exercise('alas', fight(), now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))
        record_exercise('alas', fight(result='lose', self_rank_after=615, self_score_after=359),
                        now=datetime(2026, 12, 15, 18, 2, 0, tzinfo=JST))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines[0] == HEADER
        assert lines[1:] == [
            '2026-12-15T18:01:23+09:00,refresh,2,526,540,中尉,6145,615,359,win,601,379,17,3,,1212',
            '2026-12-15T18:02:00+09:00,refresh,2,526,540,中尉,6145,615,359,lose,615,359,0,0,,1212',
        ]

    def test_values_unread_are_empty_cells_and_an_unread_bonus_is_0(self, config_dir):
        row = fight(opponent_baseline_rank=None, opponent_title='', self_score_after=None)
        record_exercise('alas', row, now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines[1] == '2026-12-15T18:01:23+09:00,refresh,2,526,,,6145,615,359,win,601,,17,0,,1212'

    def test_an_unknown_result_has_base_and_bonus_0(self, config_dir):
        record_exercise('alas', fight(result=None), now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines[1] == '2026-12-15T18:01:23+09:00,refresh,2,526,540,中尉,6145,615,359,,601,379,0,0,,1212'

    def test_a_win_with_the_score_before_unread_has_base_and_bonus_0(self, config_dir):
        record_exercise('alas', fight(self_score_before=None), now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines[1] == '2026-12-15T18:01:23+09:00,refresh,2,526,540,中尉,6145,615,,win,601,379,0,0,,1212'

    def test_time_in_another_zone_is_written_in_jst(self, config_dir):
        # 04:01:23 New York (UTC-5) is 18:01:23 JST
        ny = timezone(timedelta(hours=-5))
        record_exercise('alas', fight(), now=datetime(2026, 12, 15, 4, 1, 23, tzinfo=ny))

        lines = (config_dir / 'alas.exercise.csv').read_text(encoding='utf-8').splitlines()
        assert lines[1].startswith('2026-12-15T18:01:23+09:00,')

    def test_an_old_header_is_upgraded_and_its_rows_get_base_and_bonus(self, config_dir):
        # The 10 fights the phone Alas recorded in the period from 2026-12-14, before base and bonus were columns
        shutil.copy(FIXTURE_OLD_HEADER, config_dir / 'alas.exercise.csv')

        record_exercise('alas', fight(), now=datetime(2026, 12, 17, 13, 0, 0, tzinfo=JST))

        with open(config_dir / 'alas.exercise.csv', encoding='utf-8', newline='') as f:
            lines = f.read().splitlines()
        assert lines[0] == HEADER
        assert len(lines) == 12
        # Captain to Commander, base 15. Bonus from BWiki, checked by hand on 2026-12-17.
        assert [line.split(',')[-4:-2] for line in lines[1:11]] == [
            ['15', '3'], ['15', '0'], ['15', '0'], ['15', '0'], ['15', '1'],
            ['15', '3'], ['15', '0'], ['15', '0'], ['15', '0'], ['15', '0'],
        ]
        assert lines[1] == '2026-12-16T19:53:36+09:00,refresh,1,12,12,中佐,7931,465,684,win,357,702,15,3,,'
        assert lines[11] == '2026-12-17T13:00:00+09:00,refresh,2,526,540,中尉,6145,615,359,win,601,379,17,3,,1212'

    def test_old_rows_of_a_loss_or_a_score_unread_follow_the_same_rules(self, config_dir):
        old_header = HEADER[:-len(',base,bonus,opponent_score,rank100_score')]
        with open(config_dir / 'alas.exercise.csv', 'w', encoding='utf-8', newline='') as f:
            f.write(old_header + '\n')
            f.write('2026-12-16T19:53:36+09:00,refresh,1,12,12,中佐,7931,465,684,lose,465,684\n')
            f.write('2026-12-16T19:54:12+09:00,refresh,1,278,278,中佐,11642,465,684,win,,\n')
            f.write('2026-12-16T19:54:55+09:00,refresh,2,203,203,中佐,14982,465,,win,357,702\n')
            f.write('2026-12-16T19:55:17+09:00,refresh,1,69,69,中佐,1557,465,684,,357,702\n')

        record_exercise('alas', fight(), now=datetime(2026, 12, 17, 13, 0, 0, tzinfo=JST))

        with open(config_dir / 'alas.exercise.csv', encoding='utf-8', newline='') as f:
            lines = f.read().splitlines()
        assert [line.split(',')[-4:-2] for line in lines[1:5]] == [
            ['0', '0'], ['15', '0'], ['0', '0'], ['0', '0'],
        ]

    def test_a_header_without_ranking_columns_is_upgraded_and_old_rows_leave_them_empty(self, config_dir):
        # The header of #69, with base and bonus
        old_header = HEADER[:-len(',opponent_score,rank100_score')]
        with open(config_dir / 'alas.exercise.csv', 'w', encoding='utf-8', newline='') as f:
            f.write(old_header + '\n')
            f.write('2026-12-16T19:53:36+09:00,refresh,1,12,12,中佐,7931,465,684,win,357,702,15,3\n')

        record_exercise('alas', fight(opponent_rank=73, opponent_score=1219),
                        now=datetime(2026, 12, 17, 13, 0, 0, tzinfo=JST))

        with open(config_dir / 'alas.exercise.csv', encoding='utf-8', newline='') as f:
            lines = f.read().splitlines()
        assert lines == [
            HEADER,
            '2026-12-16T19:53:36+09:00,refresh,1,12,12,中佐,7931,465,684,win,357,702,15,3,,',
            '2026-12-17T13:00:00+09:00,refresh,2,73,540,中尉,6145,615,359,win,601,379,17,3,1219,1212',
        ]

    def test_a_file_that_cannot_be_written_does_not_raise(self, config_dir):
        os.rmdir('config')

        record_exercise('alas', fight(), now=datetime(2026, 12, 15, 18, 1, 23, tzinfo=JST))


PERIOD_HEADER = (
    'period_start,count,win,lose,quit,base,bonus,sprint_count,sprint_bonus,refresh_count,refresh_bonus,'
    'other_count,other_bonus,opportunistic_count,opportunistic_bonus'
)


class TestExercisePeriodRecord:
    def read_period_lines(self, config_dir):
        with open(config_dir / 'alas.exercise_period.csv', encoding='utf-8', newline='') as f:
            return f.read().splitlines()

    def test_the_real_fights_of_a_period_sum_up_to_bonus_7(self, config_dir):
        shutil.copy(FIXTURE_OLD_HEADER, config_dir / 'alas.exercise.csv')

        record_exercise('alas', fight(type='other', result='lose', self_rank_after=615, self_score_after=359),
                        now=datetime(2026, 12, 17, 13, 0, 0, tzinfo=JST))

        assert self.read_period_lines(config_dir) == [
            PERIOD_HEADER,
            # 10 wins of base 15, bonus 3+0+0+0+1+3+0+0+0+0
            '2026-12-14,11,10,1,0,150,7,0,0,10,7,1,0,0,0',
        ]

    def test_each_period_gets_a_row_split_by_type(self, config_dir):
        # Lieutenant, base 17, bonus 3
        record_exercise('alas', fight(type='sprint'), now=datetime(2026, 12, 26, 18, 0, 0, tzinfo=JST))
        record_exercise('alas', fight(type='refresh', result='lose', self_rank_after=615, self_score_after=359),
                        now=datetime(2026, 12, 27, 0, 30, 0, tzinfo=JST))
        record_exercise('alas', fight(type='opportunistic', self_score_after=382),
                        now=datetime(2026, 12, 27, 6, 0, 0, tzinfo=JST))
        # Next period
        record_exercise('alas', fight(type='other', self_score_after=377),
                        now=datetime(2026, 12, 28, 0, 30, 0, tzinfo=JST))

        assert self.read_period_lines(config_dir) == [
            PERIOD_HEADER,
            '2026-12-14,3,2,1,0,34,9,1,3,1,0,0,0,1,6',
            '2026-12-28,1,1,0,0,17,1,0,0,0,0,1,1,0,0',
        ]

    def test_a_bonus_unread_or_a_result_unknown_adds_no_bonus(self, config_dir):
        record_exercise('alas', fight(), now=datetime(2026, 12, 26, 18, 0, 0, tzinfo=JST))
        record_exercise('alas', fight(self_score_after=None), now=datetime(2026, 12, 26, 18, 1, 0, tzinfo=JST))
        record_exercise('alas', fight(result=None), now=datetime(2026, 12, 26, 18, 2, 0, tzinfo=JST))

        assert self.read_period_lines(config_dir) == [
            PERIOD_HEADER,
            '2026-12-14,2,2,0,0,34,3,0,0,2,3,0,0,0,0',
        ]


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
    def test_counts_wins_losses_and_bonus_of_the_current_period_only(self, config_dir):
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
        # Each win bonus 3
        assert count == {'win': 3, 'quit': 0, 'lose': 2, 'bonus': 9}

    def test_no_file_counts_nothing(self, config_dir):
        count = read_period_count('alas', now=datetime(2026, 12, 20, tzinfo=JST))
        assert count == {'win': 0, 'quit': 0, 'lose': 0, 'bonus': 0}

    def test_a_row_with_a_broken_time_is_skipped(self, config_dir):
        record_exercise('alas', fight(result='win'), now=datetime(2026, 12, 20, tzinfo=JST))
        with open(config_dir / 'alas.exercise.csv', 'a', encoding='utf-8') as f:
            f.write('2026-12-2,refresh,1,,,,,,,win,,\n')
            f.write('\n')

        count = read_period_count('alas', now=datetime(2026, 12, 20, tzinfo=JST))
        assert count == {'win': 1, 'quit': 0, 'lose': 0, 'bonus': 3}


class TestRetreat:
    NOW = datetime(2026, 12, 29, 1, 8, 0, tzinfo=JST)

    def test_a_retreat_counts_apart_from_wins_and_losses(self, config_dir):
        record_exercise('alas', fight(result='quit', self_rank_after=None, self_score_after=None), now=self.NOW)
        record_exercise('alas', fight(result='win'), now=self.NOW)
        record_exercise('alas', fight(result='lose', self_score_after=359), now=self.NOW)

        assert read_period_count('alas', now=self.NOW) == {'win': 1, 'quit': 1, 'lose': 1, 'bonus': 3}
        lines = (config_dir / 'alas.exercise_period.csv').read_text(encoding='utf-8').splitlines()
        # A retreat uses no attempt, so it is not in count
        assert lines[1].startswith('2026-12-28,2,1,1,1,17,3,')

    def test_a_retreat_that_is_the_last_try_is_a_retreat_too(self, config_dir):
        # Back on page_exercise, so own rank and score are read
        record_exercise('alas', fight(result='quit', self_rank_after=615, self_score_after=359), now=self.NOW)
        assert read_period_count('alas', now=self.NOW) == {'win': 0, 'quit': 1, 'lose': 0, 'bonus': 0}

    def test_an_old_row_of_a_retreat_recorded_as_lose_is_a_retreat(self, config_dir):
        # Recorded by the phone Alas, retried and won
        with open(config_dir / 'alas.exercise.csv', 'w', encoding='utf-8') as f:
            f.write(HEADER + '\n')
            f.write('2026-12-28T13:12:47+09:00,refresh,1,1307,1307,,17065,1412,39,lose,,,0,0,,242\n')
            f.write('2026-12-30T01:07:15+09:00,refresh,2,582,582,少佐,16419,589,570,lose,,,0,0,,647\n')
        assert read_period_count('alas', now=self.NOW) == {'win': 0, 'quit': 2, 'lose': 0, 'bonus': 0}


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


class TestExerciseBase:
    @pytest.mark.parametrize('score, rank, base', [
        (99, 5000, 25),
        (100, 5000, 22),
        (200, 5000, 20),
        (300, 5000, 17),
        (400, 5000, 15),
        (700, 5000, 15),
        (849, 5000, 15),
        (850, 5000, 12),
        (1050, 1000, 10),
        (1050, 1001, 12),
        (1049, 1, 12),
    ], ids=['private', 'sergeant_at_100', 'ensign_at_200', 'lieutenant_at_300', 'captain_at_400',
            'commander_at_700', 'commander_at_849', 'colonel_at_850', 'general_at_1050_in_top_1000',
            'colonel_at_1050_out_of_top_1000', 'colonel_below_1050_in_top_1000'])
    def test_a_win_scores_the_base_of_the_title_before_it(self, score, rank, base):
        assert exercise_base(score, rank) == base

    def test_a_score_of_general_with_rank_unread_has_no_base(self):
        # General or Colonel, decided by the rank
        assert exercise_base(1050, None) is None

    def test_a_score_below_general_needs_no_rank(self):
        assert exercise_base(849, None) == 15


class TestExerciseBonus:
    def test_a_win_scores_its_bonus_above_the_base(self):
        # Captain, base 15
        assert exercise_bonus('win', score_before=420, score_after=438, rank_before=601) == 3

    def test_a_loss_scores_no_bonus(self):
        assert exercise_bonus('lose', score_before=420, score_after=420, rank_before=601) == 0

    @pytest.mark.parametrize('before, after', [(None, 438), (420, None)], ids=['before_unread', 'after_unread'])
    def test_a_win_with_a_score_unread_has_no_bonus(self, before, after):
        assert exercise_bonus('win', score_before=before, score_after=after, rank_before=601) is None

    def test_a_fight_of_unknown_result_has_no_bonus(self):
        assert exercise_bonus(None, score_before=420, score_after=438, rank_before=601) is None


def jst(day, hour, minute):
    return datetime(2026, 12, day, hour, minute, 0, tzinfo=JST)


class TestReadExerciseSummary:
    # sat18 sprint of the period ending 2026-12-28, from 12-26 17:45 to 12-27 00:00
    SPRINT_START = jst(26, 17, 45)
    SPRINT_END = jst(27, 0, 0)

    @pytest.fixture
    def sprint_record(self, config_dir):
        # Captain, base 15
        record_exercise('alas', fight(type='refresh', self_rank_before=640, self_score_before=400,
                                      self_rank_after=601, self_score_after=420), now=jst(26, 13, 0))
        record_exercise('alas', fight(type='sprint', self_rank_before=601, self_score_before=420,
                                      self_rank_after=590, self_score_after=438), now=jst(26, 17, 46))
        record_exercise('alas', fight(type='sprint', result='lose', self_rank_before=590, self_score_before=438,
                                      self_rank_after=590, self_score_after=438), now=jst(26, 17, 47))
        record_exercise('alas', fight(type='sprint', self_rank_before=590, self_score_before=438,
                                      self_rank_after=570, self_score_after=455), now=jst(26, 18, 1))
        record_exercise('alas', fight(type='refresh', self_rank_before=570, self_score_before=455,
                                      self_rank_after=560, self_score_after=472), now=jst(27, 1, 0))

    def test_a_sprint_counts_its_own_fights(self, sprint_record):
        summary = read_exercise_summary('alas', self.SPRINT_START, self.SPRINT_END, run_type='sprint')
        assert summary == {
            'count': 3, 'win': 2, 'lose': 1, 'quit': 0, 'base': 30, 'bonus': 5,
            'self_rank_before': 601, 'self_score_before': 420, 'self_rank_after': 570, 'self_score_after': 455,
        }

    def test_a_period_counts_every_fight_in_it(self, sprint_record):
        start, end = exercise_period(jst(27, 2, 0))
        summary = read_exercise_summary('alas', start, end)
        # Bonus 5 + 3 + 0 + 2 + 2
        assert (summary['count'], summary['win'], summary['lose'], summary['bonus']) == (5, 4, 1, 12)

    def test_a_win_with_a_score_unread_adds_no_bonus(self, config_dir):
        record_exercise('alas', fight(type='sprint', self_rank_before=601, self_score_before=420,
                                      self_rank_after=590, self_score_after=438), now=jst(26, 17, 46))
        record_exercise('alas', fight(type='sprint', self_rank_before=590, self_score_before=438,
                                      self_rank_after=None, self_score_after=None), now=jst(26, 17, 47))
        summary = read_exercise_summary('alas', self.SPRINT_START, self.SPRINT_END, run_type='sprint')
        assert (summary['win'], summary['bonus'], summary['self_score_after']) == (2, 3, None)

    def test_no_record_is_an_empty_summary(self, config_dir):
        summary = read_exercise_summary('alas', self.SPRINT_START, self.SPRINT_END, run_type='sprint')
        assert summary == {
            'count': 0, 'win': 0, 'lose': 0, 'quit': 0, 'base': 0, 'bonus': 0,
            'self_rank_before': None, 'self_score_before': None, 'self_rank_after': None, 'self_score_after': None,
        }


class TestSprintPushText:
    SPRINT = {
        'count': 3, 'win': 2, 'lose': 1, 'quit': 2, 'bonus': 5,
        'self_rank_before': 601, 'self_score_before': 420, 'self_rank_after': 570, 'self_score_after': 455,
    }
    PERIOD = {
        'count': 23, 'win': 20, 'lose': 3, 'quit': 4, 'bonus': 12,
        'self_rank_before': 980, 'self_score_before': 120, 'self_rank_after': 570, 'self_score_after': 455,
    }

    def test_the_title_names_the_instance(self):
        title, _ = sprint_push_text('alas', 'sat18', self.SPRINT, self.PERIOD)
        assert title == 'alas 演习冲刺'

    def test_the_content_sums_up_the_sprint_and_the_period(self):
        _, content = sprint_push_text('alas', 'sat18', self.SPRINT, self.PERIOD)
        assert content.splitlines() == [
            '冲刺 sat18：打了 3 场，胜 2 撤 2 负 1，额外积分 5',
            '排名 601 → 570，积分 420 → 455',
            '本期累计：胜 20 撤 4 负 3，额外积分 12',
        ]

    def test_values_unread_show_as_question_marks(self):
        sprint = dict(self.SPRINT, self_rank_after=None, self_score_after=None)
        _, content = sprint_push_text('alas', 'sat18', sprint, self.PERIOD)
        assert content.splitlines()[1] == '排名 601 → ?，积分 420 → ?'
