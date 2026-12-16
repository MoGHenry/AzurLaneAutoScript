from datetime import datetime

import pytest

from module.exercise.exercise import refresh_run_trigger, refresh_run_type

SERVER_UPDATE = '00:00, 12:00, 18:00'


class TestRefreshRunTrigger:
    def test_default_delay_runs_an_hour_after_each_refresh_point(self):
        assert refresh_run_trigger(SERVER_UPDATE, delay=60) == ['01:00', '13:00', '19:00']

    def test_a_delay_past_midnight_wraps_to_the_next_day(self):
        assert refresh_run_trigger('23:00', delay=120) == ['01:00']

    @pytest.mark.parametrize('delay, trigger', [
        (0, ['00:00', '12:00', '18:00']),
        (120, ['02:00', '14:00', '20:00']),
        (-5, ['00:00', '12:00', '18:00']),
        (200, ['02:00', '14:00', '20:00']),
    ], ids=['0_is_the_refresh_point', '120_is_the_upper_bound', 'below_0_counts_as_0', 'above_120_counts_as_120'])
    def test_delay_is_clamped_to_0_to_120_minutes(self, delay, trigger):
        assert refresh_run_trigger(SERVER_UPDATE, delay=delay) == trigger


class TestRefreshRunType:
    @pytest.mark.parametrize('now, run_type', [
        (datetime(2026, 12, 15, 13, 0, 0), 'refresh'),
        (datetime(2026, 12, 15, 17, 59, 59), 'refresh'),
        (datetime(2026, 12, 15, 23, 30, 0), 'refresh'),
        (datetime(2026, 12, 15, 12, 0, 0), 'other'),
        (datetime(2026, 12, 15, 12, 59, 59), 'other'),
        (datetime(2026, 12, 15, 0, 30, 0), 'other'),
    ], ids=['at_trigger', 'before_next_refresh_point', 'late_evening', 'at_refresh_point', 'before_trigger',
            'after_midnight_refresh_point'])
    def test_a_run_after_the_refresh_point_and_its_delay_is_a_refresh_run(self, now, run_type):
        assert refresh_run_type(now, SERVER_UPDATE, delay=60) == run_type

    def test_with_no_delay_every_run_is_a_refresh_run(self):
        assert refresh_run_type(datetime(2026, 12, 15, 12, 0, 0), SERVER_UPDATE, delay=0) == 'refresh'

    def test_a_delay_past_midnight_counts_from_the_refresh_point_of_the_day_before(self):
        assert refresh_run_type(datetime(2026, 12, 16, 0, 30, 0), '23:00', delay=120) == 'other'
        assert refresh_run_type(datetime(2026, 12, 16, 1, 0, 0), '23:00', delay=120) == 'refresh'
