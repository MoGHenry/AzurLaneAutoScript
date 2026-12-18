import os

import pytest

from module.exercise.rank_choice import (
    rank_choice_order, read_exercise_page, read_opponent_titles, score_choice_order
)

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')


class TestRankChoiceOrder:
    def test_opponents_above_come_first_by_main_power_then_the_rest_by_rank(self):
        # Self 612. Above: 0 (19, 16067), 1 (138, 4875), 2 (474, 15882). Below: 3 (801, 5954)
        order = rank_choice_order(self_rank=612, ranks=[19, 138, 474, 801], powers=[16067, 4875, 15882, 5954])
        assert order == [1, 2, 0, 3]

    def test_with_no_one_above_the_lower_powered_of_the_2_highest_ranked_comes_first(self):
        # Self 50. Highest ranked: 2 (60, 15000) and 0 (75, 9000); 0 has the lower main power
        order = rank_choice_order(self_rank=50, ranks=[75, 120, 60, 90], powers=[9000, 3000, 15000, 4000])
        assert order == [0, 2, 3, 1]

    def test_ties_go_to_the_leftmost(self):
        # Self 500. Above: 1 and 3 at main power 6000. Rest: 0 and 2 at rank 700
        order = rank_choice_order(self_rank=500, ranks=[700, 300, 700, 400], powers=[1000, 6000, 1000, 6000])
        assert order == [1, 3, 0, 2]

    def test_ties_in_the_2_highest_ranked_go_to_the_leftmost(self):
        order = rank_choice_order(self_rank=10, ranks=[40, 20, 30, 20], powers=[5000, 8000, 1000, 8000])
        assert order == [1, 3, 2, 0]

    @pytest.mark.parametrize('self_rank, ranks', [
        (0, [526, 657, 671, 801]),
        (615, [526, 0, 671, 801]),
    ], ids=['self_rank_0', 'opponent_rank_0'])
    def test_an_unreadable_rank_gives_no_order(self, self_rank, ranks):
        order = rank_choice_order(self_rank=self_rank, ranks=ranks, powers=[6145, 16513, 7719, 5954])
        assert order is None


class TestScoreChoiceOrder:
    def test_opponents_scored_above_self_come_by_main_power(self):
        # Self 1150. Above: 0 (1160, 9000), 2 (1300, 4000). Not above: 1 (1150), 3 (1100)
        order = score_choice_order(self_score=1150, scores=[1160, 1150, 1300, 1100], powers=[9000, 1000, 4000, 2000])
        assert order == [2, 0]

    def test_an_opponent_of_unknown_score_is_left_out(self):
        order = score_choice_order(self_score=1150, scores=[None, 1200, None, None], powers=[1000, 9000, 1000, 1000])
        assert order == [1]

    def test_no_one_scored_above_self_gives_no_opponent(self):
        assert score_choice_order(self_score=1150, scores=[1100, 1150, None, 1000], powers=[1, 2, 3, 4]) == []

    def test_ties_go_to_the_leftmost(self):
        order = score_choice_order(self_score=1150, scores=[1200, 1160, 1170, 1200], powers=[5000, 3000, 3000, 5000])
        assert order == [1, 2, 0, 3]

    def test_own_score_unread_gives_none(self):
        assert score_choice_order(self_score=0, scores=[1200, 1200, 1200, 1200], powers=[1, 2, 3, 4]) is None


class TestReadExercisePage:
    """Readings from #55's JP screenshots of page_exercise."""

    @pytest.fixture(autouse=True)
    def jp(self, monkeypatch):
        import module.config.server as server
        from module.exercise.assets import OCR_SELF_RANK, OCR_SELF_SCORE
        monkeypatch.setattr(server, 'server', 'jp')
        for button in [OCR_SELF_SCORE, OCR_SELF_RANK]:
            button.resource_release()
        yield
        for button in [OCR_SELF_SCORE, OCR_SELF_RANK]:
            button.resource_release()

    @staticmethod
    def read(name):
        from module.base.utils import load_image
        return read_exercise_page(load_image(os.path.join(FIXTURES, name)))

    def test_page_with_all_opponents_above(self):
        reading = self.read('page_ranks_all_above.png')
        assert reading == (359, 612, [19, 138, 474, 525], [16067, 4875, 15882, 16742])

    def test_page_after_restart(self):
        reading = self.read('page_ranks_after_restart.png')
        assert reading == (359, 615, [526, 657, 671, 801], [6145, 16513, 7719, 5954])

    @staticmethod
    def read_titles(name):
        from module.base.utils import load_image
        return read_opponent_titles(load_image(os.path.join(FIXTURES, name)))

    def test_titles_on_page_with_all_opponents_above(self):
        assert self.read_titles('page_ranks_all_above.png') == ['大尉', '大尉', '大尉', '中尉']

    def test_titles_on_page_after_restart(self):
        assert self.read_titles('page_ranks_after_restart.png') == ['中尉', '中尉', '中尉', '中尉']
