from datetime import datetime, timedelta

import pytest

import module.config.server as server
import module.exercise.exercise as exercise_module
from module.exercise.combat import ExerciseCombat
from module.exercise.exercise import Exercise

# Rank choice attacks 1, 0, 2, 3
READING = {
    'self_score': 1100, 'self_rank': 500, 'ranks': [400, 430, 442, 637], 'powers': [15358, 1201, 19129, 14041],
    'titles': ['', '', '', ''], 'baseline': [400, 430, 442, 637],
}


class TestRetreat:
    """A low HP retreat attacks the next candidate, and opponents are refreshed only when all have failed."""

    @staticmethod
    def fight(monkeypatch, choose, retreats):
        """
        Args:
            choose (str): Method that chooses and fights
            retreats (int): Fights that retreat before one is won

        Returns:
            list: Opponents fought, and 'new' for each refresh
        """
        monkeypatch.setattr(server, 'server', 'jp')
        exercise = Exercise.__new__(Exercise)
        exercise.run_type = 'sprint'
        exercise.top_scores = {}
        events = []

        def combat(self, opponent):
            events.append(opponent)
            fights = len([event for event in events if event != 'new'])
            self.combat_results.append('quit' if fights <= retreats else 'win')
            return fights > retreats

        def read_page():
            exercise.page_reading = READING
            return READING

        monkeypatch.setattr(ExerciseCombat, '_combat', combat)
        monkeypatch.setattr(exercise, '_read_exercise_page', read_page)
        monkeypatch.setattr(exercise, '_ranking_scores', lambda ranks: {100: 1200})
        monkeypatch.setattr(exercise, '_reset_baseline', lambda: None)
        monkeypatch.setattr(exercise, '_record_combat', lambda opponent, result, before, after: None)
        monkeypatch.setattr(exercise, '_new_opponent', lambda: events.append('new'))
        assert getattr(exercise, choose)()
        return events

    def test_rank_choice_attacks_the_next_one(self, monkeypatch):
        assert self.fight(monkeypatch, '_exercise_rank_choice', retreats=1) == [1, 0]

    def test_rank_choice_refreshes_after_4_retreats(self, monkeypatch):
        assert self.fight(monkeypatch, '_exercise_rank_choice', retreats=4) == [1, 0, 2, 3, 'new', 1]

    def test_score_choice_attacks_the_next_one(self, monkeypatch):
        assert self.fight(monkeypatch, '_exercise_score_choice', retreats=1) == [1, 0]

    def test_score_choice_refreshes_after_all_scored_above_self_retreat(self, monkeypatch):
        # Rank 637 is estimated below own score
        assert self.fight(monkeypatch, '_exercise_score_choice', retreats=3) == [1, 0, 2, 'new', 1]


    def test_a_retreat_is_recorded_as_quit(self, monkeypatch):
        rows = []
        exercise = Exercise.__new__(Exercise)
        exercise.config = type('Config', (), {'config_name': 'alas'})()
        exercise.top_scores = {}
        monkeypatch.setattr(exercise_module, 'record_exercise', lambda name, row: rows.append(row))
        exercise._record_combat(1, result='quit', before=READING, after=None)
        assert rows[0]['result'] == 'quit'


class TestSprintRestart:
    def test_restart_is_delayed_after_the_refresh_point(self, monkeypatch):
        # On JP, 2026-12-25: delayed 15 minutes before the refresh point, Restart was over 24 hours away,
        # so limit_next_run() set it to run at once
        events = []

        class Config:
            Scheduler_ServerUpdate = '00:00, 12:00, 18:00'
            Exercise_RefreshDelay = 60

            def set_record(self, **kwargs):
                pass

            def task_delay(self, **kwargs):
                pass

            def multi_set(self):
                return pytest.MonkeyPatch.context()

        exercise = Exercise.__new__(Exercise)
        exercise.config = Config()
        exercise.device = type('Device', (), {'image': None})()
        now = datetime.now()
        monkeypatch.setattr(exercise_module, 'server_time_offset', lambda: timedelta())
        # 10 minutes before sat0
        monkeypatch.setattr(exercise_module.OCR_PERIOD_REMAIN, 'ocr', lambda image: timedelta(hours=48, minutes=10))
        monkeypatch.setattr(exercise, '_get_sprints', lambda: ['sat0'])
        monkeypatch.setattr(exercise, '_get_opponent_change_count', lambda: 0)
        monkeypatch.setattr(exercise, 'ui_ensure', lambda page: None)
        for name in ['_sprint_yield_to_cross_month', '_patrol_due', '_patrol_on', '_game_restart',
                     '_exercise_to_preserve']:
            monkeypatch.setattr(exercise, name, lambda *args: False)
        monkeypatch.setattr(exercise, '_sprint_after_refresh', lambda point: events.append(('wait', point > now)))
        monkeypatch.setattr(exercise, '_sprint_delay_restart', lambda end, sprint: events.append(('restart', sprint)))
        monkeypatch.setattr(exercise, '_sprint_push', lambda sprint, start, end: events.append(('push', sprint)))
        exercise.run()
        assert events == [('wait', True), ('restart', 'sat0'), ('push', 'sat0')]
