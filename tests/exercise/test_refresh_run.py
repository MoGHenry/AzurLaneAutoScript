import pytest

from module.exercise.exercise import refresh_run_trigger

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
