from datetime import datetime

from module.config.config_updater import ConfigUpdater
from module.config.deep import deep_get


def load(exercise):
    """
    Load an instance config the way Alas does at the start of each task.
    """
    return ConfigUpdater().config_update({'Exercise': {'Exercise': exercise}})


class TestHiddenExerciseRecordsSurviveLoading:
    def test_last_run_is_kept(self):
        new = load({'RunRecord': '2026-12-16 15:25:51'})
        assert deep_get(new, 'Exercise.Exercise.RunRecord') == datetime(2026, 12, 16, 15, 25, 51)

    def test_last_opportunistic_attack_is_kept(self):
        new = load({'OpportunisticRecord': '2026-12-16 16:05:00'})
        assert deep_get(new, 'Exercise.Exercise.OpportunisticRecord') == datetime(2026, 12, 16, 16, 5, 0)

    def test_baseline_rank_is_kept(self):
        new = load({'BaselineRank': '526,,671,801'})
        assert deep_get(new, 'Exercise.Exercise.BaselineRank') == '526,,671,801'
