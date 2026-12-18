import os

import pytest

from module.exercise.ranking import ranking_merge, ranking_rows, ranking_score

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')

# A top 100 like the one read on JP on 2026-12-19, where rank 1 scored 1240 and rank 100 1212
TOP_SCORES = {rank: 1234 for rank in range(1, 101)}
TOP_SCORES.update({1: 1240, 6: 1234, 73: 1219, 100: 1212})


class TestRankingScore:
    def test_an_opponent_in_the_top_100_gets_the_score_of_its_rank(self):
        assert ranking_score(TOP_SCORES, 73) == 1219

    def test_rank_100_is_in_the_top_100(self):
        assert ranking_score(TOP_SCORES, 100) == 1212

    def test_an_opponent_out_of_the_top_100_gets_no_score(self):
        assert ranking_score(TOP_SCORES, 218) is None

    def test_an_opponent_rank_unread_gets_no_score(self):
        # Digit gives 0 when it reads nothing
        assert ranking_score(TOP_SCORES, 0) is None

    def test_a_rank_the_ranking_page_left_unread_gets_no_score(self):
        assert ranking_score({1: 1240, 2: 1239}, 6) is None

    def test_no_ranking_read_gives_no_score(self):
        assert ranking_score({}, 6) is None


class TestRankingMerge:
    def test_consecutive_rows_are_added(self):
        top_scores = {1: 1240}
        assert ranking_merge(top_scores, [(4, 1234), (5, 1234), (6, 1234)])
        assert top_scores == {1: 1240, 4: 1234, 5: 1234, 6: 1234}

    def test_a_screen_with_a_rank_misread_is_left_out(self):
        # Seen on JP: the last row of the medals read as rank 0 once the list was dragged
        top_scores = {1: 1240}
        assert not ranking_merge(top_scores, [(0, 1236), (4, 1234)])
        assert top_scores == {1: 1240}

    def test_a_score_unread_is_left_out(self):
        top_scores = {}
        ranking_merge(top_scores, [(99, 1212), (100, 0)])
        assert top_scores == {99: 1212}


class TestRankingRows:
    """Readings from JP screenshots of the ranking page, 2026-12-19."""

    @pytest.fixture(autouse=True)
    def jp(self, monkeypatch):
        import module.config.server as server
        from module.exercise.assets import RANKING_LIST, TEMPLATE_RANKING_STAR
        monkeypatch.setattr(server, 'server', 'jp')
        for button in [RANKING_LIST, TEMPLATE_RANKING_STAR]:
            button.resource_release()
        yield
        for button in [RANKING_LIST, TEMPLATE_RANKING_STAR]:
            button.resource_release()

    @staticmethod
    def read(name, top=False):
        from module.base.utils import load_image
        return ranking_rows(load_image(os.path.join(FIXTURES, name)), top=top)

    def test_the_list_at_its_top_gives_ranks_1_to_3_by_their_medals_place(self):
        assert self.read('ranking_top.png', top=True) == [(1, 1240), (2, 1239), (3, 1236)]

    def test_rows_in_the_middle_read_rank_and_score(self):
        assert self.read('ranking_48_to_50.png') == [(48, 1221), (49, 1221), (50, 1221)]

    def test_the_last_screen_reads_rank_100(self):
        assert self.read('ranking_98_to_100.png') == [(98, 1212), (99, 1212), (100, 1212)]
