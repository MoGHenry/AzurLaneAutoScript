from datetime import datetime, timedelta

import pytest

from module.exercise.exercise import (
    cross_month_in_sprint, exercise_next_run, fight_after_search, restart_after_sprint, sprint_active,
    sprint_preserve, sprint_today
)


SERVER_UPDATE = '00:00, 12:00, 18:00'
# The exercise period of 2026-12-14 ends at Monday 2026-12-28 00:00 JST
PERIOD_END = datetime(2026, 12, 28, 0, 0, 0)


def remain(days=0, hours=0, minutes=0):
    return timedelta(days=days, hours=hours, minutes=minutes)


def next_run(now, sprints):
    return exercise_next_run(now, PERIOD_END - now, sprints=sprints, server_update=SERVER_UPDATE, delay=60)


class TestSprintPreserve:
    def test_with_no_sprint_checked_every_exercise_is_used(self):
        assert sprint_preserve(remain(days=10), sprints=[]) == 0

    def test_with_a_sprint_checked_5_exercises_are_kept_outside_it(self):
        assert sprint_preserve(remain(days=10), sprints=['sat18']) == 5

    @pytest.mark.parametrize('sprint, period_remain, preserve', [
        ('sat18', remain(hours=30, minutes=16), 5),
        ('sat18', remain(hours=30, minutes=15), 0),
        ('sat18', remain(hours=30), 0),
        ('sat18', remain(hours=24, minutes=1), 0),
        ('sat18', remain(hours=24), 5),
        ('fri18', remain(hours=54, minutes=15), 0),
        ('fri18', remain(hours=48), 5),
        ('sun18', remain(hours=6, minutes=15), 0),
        ('sun18', remain(hours=1), 0),
    ], ids=['sat18_before_R-15', 'sat18_at_R-15', 'sat18_at_R', 'sat18_before_sun0', 'sat18_at_sun0',
            'fri18_at_R-15', 'fri18_at_sat0', 'sun18_at_R-15', 'sun18_before_period_end'])
    def test_from_R_minus_15_to_the_next_refresh_point_every_exercise_is_used(self, sprint, period_remain, preserve):
        assert sprint_preserve(period_remain, sprints=[sprint]) == preserve

    @pytest.mark.parametrize('period_remain, preserve', [
        (remain(hours=6, minutes=1), 5),
        (remain(hours=6), 0),
        (remain(minutes=30), 0),
    ], ids=['before_sun18', 'at_sun18', 'before_period_end'])
    def test_in_the_last_6_hours_every_exercise_is_used_without_sun18_checked(self, period_remain, preserve):
        assert sprint_preserve(period_remain, sprints=['sat18']) == preserve


class TestPeriodRemainUnread:
    def test_5_exercises_are_kept_with_a_sprint_checked(self):
        assert sprint_preserve(timedelta(0), sprints=['sun18']) == 5

    def test_it_is_no_sprint(self):
        assert sprint_active(timedelta(0), sprints=['sun18']) is None


class TestSprintActive:
    def test_a_run_in_a_checked_sprint_is_in_that_sprint(self):
        assert sprint_active(remain(hours=30, minutes=10), sprints=['fri18', 'sat18']) == 'sat18'

    def test_a_run_in_an_unchecked_sprint_is_in_no_sprint(self):
        assert sprint_active(remain(hours=30, minutes=10), sprints=['fri18', 'sun18']) is None

    def test_the_last_6_hours_are_no_sprint_without_sun18_checked(self):
        assert sprint_active(remain(hours=1), sprints=['sat18']) is None


class TestExerciseNextRun:
    def test_with_no_sprint_checked_the_next_run_is_the_refresh_run(self):
        assert next_run(datetime(2026, 12, 26, 10, 0, 0), sprints=[]) == datetime(2026, 12, 26, 13, 0, 0)

    def test_a_sprint_wakes_15_minutes_before_its_refresh_point(self):
        assert next_run(datetime(2026, 12, 26, 10, 0, 0), sprints=['sat12']) == datetime(2026, 12, 26, 11, 45, 0)

    def test_a_refresh_run_before_the_sprint_comes_first(self):
        assert next_run(datetime(2026, 12, 26, 10, 0, 0), sprints=['sat18']) == datetime(2026, 12, 26, 13, 0, 0)

    def test_after_the_preserved_exercise_the_sprint_runs_again_at_its_refresh_point_without_delay(self):
        assert next_run(datetime(2026, 12, 26, 11, 50, 0), sprints=['sat12']) == datetime(2026, 12, 26, 12, 0, 0)

    def test_after_a_sprint_the_next_refresh_point_takes_its_delay(self):
        assert next_run(datetime(2026, 12, 26, 12, 30, 0), sprints=['sat12']) == datetime(2026, 12, 26, 19, 0, 0)

    def test_a_sprint_right_after_another_wakes_before_its_refresh_point(self):
        assert next_run(datetime(2026, 12, 26, 12, 30, 0), sprints=['sat12', 'sat18']) \
               == datetime(2026, 12, 26, 17, 45, 0)

    def test_a_sprint_across_midnight_wakes_on_the_day_before(self):
        assert next_run(datetime(2026, 12, 26, 20, 0, 0), sprints=['sun0']) == datetime(2026, 12, 26, 23, 45, 0)

    def test_after_sun18_the_next_run_is_the_refresh_run_of_the_new_period(self):
        assert next_run(datetime(2026, 12, 27, 19, 0, 0), sprints=['sun18']) == datetime(2026, 12, 28, 1, 0, 0)

    def test_with_period_remain_unread_the_next_run_is_the_refresh_run(self):
        now = datetime(2026, 12, 26, 10, 0, 0)
        assert exercise_next_run(now, timedelta(0), sprints=['sat12'], server_update=SERVER_UPDATE, delay=60) \
               == datetime(2026, 12, 26, 13, 0, 0)

    @pytest.mark.parametrize('delay, run', [
        (0, datetime(2026, 12, 26, 12, 0, 0)),
        (-5, datetime(2026, 12, 26, 12, 0, 0)),
        (120, datetime(2026, 12, 26, 14, 0, 0)),
        (200, datetime(2026, 12, 26, 14, 0, 0)),
    ], ids=['0_is_the_refresh_point', 'below_0_counts_as_0', '120_is_the_upper_bound', 'above_120_counts_as_120'])
    def test_the_refresh_delay_is_clamped_to_0_to_120_minutes(self, delay, run):
        now = datetime(2026, 12, 26, 10, 0, 0)
        assert exercise_next_run(now, PERIOD_END - now, sprints=[], server_update=SERVER_UPDATE, delay=delay) == run

    def test_a_delay_past_midnight_runs_on_the_next_day(self):
        now = datetime(2026, 12, 22, 23, 30, 0)
        assert exercise_next_run(now, PERIOD_END - now, sprints=[], server_update='23:00', delay=120) \
               == datetime(2026, 12, 23, 1, 0, 0)


class TestCrossMonthInSprint:
    # OpsiCrossMonth runs at 23:50, 10 minutes before OpSi resets on the 1st.
    # sun0 sprint of the period ending 2026-12-28: R at 2026-12-27 00:00, from 12-26 23:45
    def test_exercise_yields_when_opsi_cross_month_runs_around_its_refresh_point(self):
        assert cross_month_in_sprint(datetime(2026, 12, 26, 23, 50, 0), PERIOD_END, 'sun0')

    def test_exercise_does_not_yield_when_opsi_cross_month_runs_after_the_sprint(self):
        assert not cross_month_in_sprint(datetime(2026, 12, 27, 23, 50, 0), PERIOD_END, 'sun0')

    def test_exercise_does_not_yield_when_opsi_cross_month_runs_before_the_sprint(self):
        assert not cross_month_in_sprint(datetime(2026, 12, 26, 23, 40, 0), PERIOD_END, 'sun0')

    @pytest.mark.parametrize('sprint, cross_month', [
        ('sun18', datetime(2026, 12, 27, 23, 50, 0)),
        ('sat18', datetime(2026, 12, 26, 23, 50, 0)),
    ], ids=['sun18_and_the_1st_on_period_end', 'sat18_and_the_1st_on_sunday'])
    def test_exercise_does_not_yield_when_opsi_cross_month_runs_hours_after_the_refresh_point(
            self, sprint, cross_month):
        # Exercise has finished the sprint by then, yielding would lose it
        assert not cross_month_in_sprint(cross_month, PERIOD_END, sprint)


class TestRestartAfterSprint:
    def test_a_sprint_across_midnight_pushes_restart_to_the_next_day(self):
        # sat0 sprint: R at 2026-12-26 00:00, from 12-25 23:45 to 12-26 12:00
        assert restart_after_sprint(datetime(2026, 12, 26, 0, 0, 0), PERIOD_END, 'sat0') \
               == datetime(2026, 12, 27, 0, 0, 0)

    def test_a_sprint_not_across_midnight_keeps_restart(self):
        assert restart_after_sprint(datetime(2026, 12, 27, 0, 0, 0), PERIOD_END, 'sat18') is None


class TestSprintToday:
    def test_a_day_with_a_checked_sprint_later_is_a_sprint_day(self):
        # Saturday 03:00, sat18 at Saturday 18:00
        assert sprint_today(datetime(2026, 12, 26, 3, 0, 0), PERIOD_END, sprints=['sat18'])

    def test_a_day_with_a_checked_sprint_earlier_is_a_sprint_day(self):
        # Friday 21:00, fri18 at Friday 18:00
        assert sprint_today(datetime(2026, 12, 25, 21, 0, 0), PERIOD_END, sprints=['fri18'])

    def test_sat0_falls_on_saturday(self):
        assert not sprint_today(datetime(2026, 12, 25, 21, 0, 0), PERIOD_END, sprints=['sat0'])
        assert sprint_today(datetime(2026, 12, 26, 3, 0, 0), PERIOD_END, sprints=['sat0'])

    def test_a_day_without_a_checked_sprint_is_not(self):
        assert not sprint_today(datetime(2026, 12, 26, 3, 0, 0), PERIOD_END, sprints=['fri18', 'sun0'])

    def test_the_weekend_a_week_before_period_end_is_not(self):
        assert not sprint_today(datetime(2026, 12, 19, 3, 0, 0), PERIOD_END, sprints=['sat18'])

    def test_no_sprint_checked_is_no_sprint_day(self):
        assert not sprint_today(datetime(2026, 12, 26, 3, 0, 0), PERIOD_END, sprints=[])


class TestFightAfterSearch:
    def test_a_sprint_fights_whoever_is_left(self):
        assert fight_after_search(in_sprint=True, remain=1)

    def test_a_refresh_run_fights_what_would_overflow_at_the_next_refresh_point(self):
        # 10 at most, a refresh point adds 5
        assert fight_after_search(in_sprint=False, remain=6)

    def test_a_refresh_run_keeps_what_would_not_overflow(self):
        assert not fight_after_search(in_sprint=False, remain=5)
