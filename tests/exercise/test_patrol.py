import os
from datetime import datetime

import pytest

from module.exercise.exercise import exercise_next_run, opportunistic_choice, patrol_due
from module.exercise.exercise_record import JST, record_patrol

SERVER_UPDATE = '00:00, 12:00, 18:00'
# The exercise period of 2026-12-14 ends at Monday 2026-12-28 00:00 JST
PERIOD_END = datetime(2026, 12, 28, 0, 0, 0)


def next_run(now, sprints=(), patrol=True):
    return exercise_next_run(now, PERIOD_END - now, sprints=list(sprints), server_update=SERVER_UPDATE, delay=60,
                             patrol=patrol)


def due(now, last_run, sprints=()):
    return patrol_due(now, last_run, PERIOD_END - now, sprints=list(sprints), server_update=SERVER_UPDATE, delay=60)


class TestOpportunisticChoice:
    def test_an_opponent_risen_by_25_percent_and_above_self_is_attacked(self):
        assert opportunistic_choice(self_rank=700, ranks=[600, 900, 950, 990], baseline=[800, 900, 950, 990]) == 0

    def test_a_rise_just_short_of_25_percent_is_not_attacked(self):
        assert opportunistic_choice(self_rank=700, ranks=[601, 900, 950, 990], baseline=[800, 900, 950, 990]) is None

    def test_a_risen_opponent_still_below_self_is_not_attacked(self):
        assert opportunistic_choice(self_rank=500, ranks=[600, 900, 950, 990], baseline=[800, 900, 950, 990]) is None

    def test_of_several_risen_opponents_the_one_risen_most_by_ratio_is_attacked(self):
        # 800 to 400 rises 50%, 300 to 100 rises 67%
        assert opportunistic_choice(self_rank=700, ranks=[400, 100, 950, 990], baseline=[800, 300, 950, 990]) == 1

    def test_an_unreadable_rank_attacks_no_one(self):
        assert opportunistic_choice(self_rank=700, ranks=[400, 0, 950, 990], baseline=[800, 900, 950, 990]) is None

    def test_an_unreadable_own_rank_attacks_no_one(self):
        assert opportunistic_choice(self_rank=0, ranks=[400, 900, 950, 990], baseline=[800, 900, 950, 990]) is None

    def test_an_opponent_without_baseline_rank_is_not_attacked(self):
        assert opportunistic_choice(self_rank=700, ranks=[400, 900, 950, 990], baseline=[None, 900, 950, 990]) is None


class TestPatrolDue:
    def test_a_wake_with_no_refresh_point_since_the_last_run_patrols(self):
        assert due(datetime(2026, 12, 22, 15, 0, 5), last_run=datetime(2026, 12, 22, 13, 4, 0))

    def test_a_late_wake_that_missed_several_patrol_times_patrols_once(self):
        # Last run after the 00:00 refresh run, woken at 11:00 after missing 03:00, 06:00 and 09:00
        assert due(datetime(2026, 12, 22, 11, 0, 0), last_run=datetime(2026, 12, 22, 1, 5, 0))

    def test_a_late_wake_past_a_refresh_point_is_not_a_patrol(self):
        assert not due(datetime(2026, 12, 22, 12, 30, 0), last_run=datetime(2026, 12, 22, 9, 2, 0))

    def test_the_refresh_run_after_a_run_between_the_refresh_point_and_its_delay_is_not_a_patrol(self):
        # Woken late at 18:30 for the 15:00 patrol, that run was no patrol and ended at 18:40
        assert not due(datetime(2026, 12, 22, 19, 0, 0), last_run=datetime(2026, 12, 22, 18, 40, 0))

    def test_the_refresh_run_after_its_delay_is_not_a_patrol(self):
        assert not due(datetime(2026, 12, 22, 13, 0, 0), last_run=datetime(2026, 12, 22, 9, 2, 0))

    def test_a_wake_in_a_sprint_is_not_a_patrol(self):
        # sat0 lasts from Fri 23:45 to Sat 12:00
        assert not due(datetime(2026, 12, 26, 3, 0, 0), last_run=datetime(2026, 12, 26, 0, 10, 0), sprints=['sat0'])


class TestNextRunWithPatrol:
    def test_after_the_refresh_run_the_next_run_is_the_next_patrol_time(self):
        assert next_run(datetime(2026, 12, 22, 13, 4, 0)) == datetime(2026, 12, 22, 15, 0, 0)

    def test_after_a_patrol_the_next_run_is_the_next_patrol_time(self):
        assert next_run(datetime(2026, 12, 22, 3, 2, 0)) == datetime(2026, 12, 22, 6, 0, 0)

    def test_after_the_last_patrol_before_a_refresh_point_the_next_run_is_the_refresh_run(self):
        assert next_run(datetime(2026, 12, 22, 15, 2, 0)) == datetime(2026, 12, 22, 19, 0, 0)

    def test_the_patrol_at_21_comes_before_the_refresh_run_after_midnight(self):
        assert next_run(datetime(2026, 12, 22, 19, 5, 0)) == datetime(2026, 12, 22, 21, 0, 0)

    def test_without_patrol_the_next_run_is_the_refresh_run(self):
        assert next_run(datetime(2026, 12, 22, 13, 4, 0), patrol=False) == datetime(2026, 12, 22, 19, 0, 0)

    def test_patrol_times_in_a_sprint_are_skipped(self):
        # sat0 lasts from Fri 23:45 to Sat 12:00, so 03:00, 06:00 and 09:00 are skipped
        assert next_run(datetime(2026, 12, 26, 0, 10, 0), sprints=['sat0']) == datetime(2026, 12, 26, 13, 0, 0)


PATROL_HEADER = (
    'time,self_rank,self_score,opponent_1_rank,opponent_1_baseline_rank,opponent_2_rank,opponent_2_baseline_rank,'
    'opponent_3_rank,opponent_3_baseline_rank,opponent_4_rank,opponent_4_baseline_rank,opportunistic'
)


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    os.mkdir('config')
    return tmp_path / 'config'


class TestRecordPatrol:
    def test_a_new_file_gets_the_header_then_the_row(self, config_dir):
        record_patrol('alas', self_rank=700, self_score=410, ranks=[600, 900, 950, 990],
                      baseline=[800, 900, 950, 990], opportunistic=0,
                      now=datetime(2026, 12, 22, 15, 1, 23, tzinfo=JST))

        lines = (config_dir / 'alas.patrol.csv').read_text(encoding='utf-8').splitlines()
        assert lines == [
            PATROL_HEADER,
            '2026-12-22T15:01:23+09:00,700,410,600,800,900,900,950,950,990,990,1',
        ]

    def test_an_existing_file_gets_only_the_new_row(self, config_dir):
        for hour in [15, 21]:
            record_patrol('alas', self_rank=700, self_score=410, ranks=[600, 900, 950, 990],
                          baseline=[800, 900, 950, 990], opportunistic=None,
                          now=datetime(2026, 12, 22, hour, 0, 0, tzinfo=JST))

        lines = (config_dir / 'alas.patrol.csv').read_text(encoding='utf-8').splitlines()
        assert lines == [
            PATROL_HEADER,
            '2026-12-22T15:00:00+09:00,700,410,600,800,900,900,950,950,990,990,',
            '2026-12-22T21:00:00+09:00,700,410,600,800,900,900,950,950,990,990,',
        ]

    def test_values_unread_are_empty_cells(self, config_dir):
        record_patrol('alas', self_rank=0, self_score=410, ranks=[600, 0, 950, 990],
                      baseline=[None, 900, 950, 990], opportunistic=None,
                      now=datetime(2026, 12, 22, 15, 0, 0, tzinfo=JST))

        lines = (config_dir / 'alas.patrol.csv').read_text(encoding='utf-8').splitlines()
        assert lines[1] == '2026-12-22T15:00:00+09:00,,410,600,,,900,950,950,990,990,'
