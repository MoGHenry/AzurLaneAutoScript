import os

import pytest

import numpy as np

import module.exercise.ranking as ranking_module
from module.exercise.ranking import (
    RANKING_DRAG, RANKING_FIND_MAX, RANKING_ROW, ExerciseRanking, opponent_score, ranking_fill_medals, ranking_merge,
    ranking_position, ranking_rows, ranking_score, ranking_target, ranking_thumb, ranking_thumb_position, ranking_thumb_top
)

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')

# Some of the top 100 read on JP on 2026-12-18
TOP_SCORES = {1: 1240, 2: 1239, 6: 1234, 73: 1217, 99: 1212, 100: 1212}


class TestRankingScore:
    def test_an_opponent_in_the_top_100_gets_the_score_of_its_rank(self):
        assert ranking_score(TOP_SCORES, 73) == 1217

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


class TestOpponentScore:
    def test_an_opponent_out_of_the_top_100_is_estimated_between_self_and_rank_100(self):
        # From the issue: self 250th with 1141, rank 100 with 1200, an opponent 150th is about 1180
        assert opponent_score({100: 1200}, 150, self_rank=250, self_score=1141) == 1180

    def test_an_opponent_in_the_top_100_takes_its_score_on_the_ranking_page(self):
        assert opponent_score(TOP_SCORES, 73, self_rank=250, self_score=1141) == 1217

    def test_an_opponent_below_self_is_estimated_below_own_score(self):
        # Self 250th with 1141, rank 100 with 1200: 59 over 150 ranks, 400th is 59 below self
        assert opponent_score({100: 1200}, 400, self_rank=250, self_score=1141) == 1082

    def test_self_in_the_top_100_takes_scores_of_opponents_in_it(self):
        assert opponent_score(TOP_SCORES, 6, self_rank=73, self_score=1217) == 1234

    def test_self_in_the_top_100_has_no_estimate_for_opponents_out_of_it(self):
        assert opponent_score(TOP_SCORES, 150, self_rank=73, self_score=1217) is None

    def test_self_at_rank_100_has_no_estimate_for_opponents_out_of_it(self):
        assert opponent_score(TOP_SCORES, 150, self_rank=100, self_score=1212) is None

    def test_no_ranking_read_has_no_estimate(self):
        assert opponent_score({}, 150, self_rank=250, self_score=1141) is None

    def test_own_score_unread_has_no_estimate(self):
        assert opponent_score({100: 1200}, 150, self_rank=250, self_score=0) is None

    def test_own_rank_unread_has_no_estimate(self):
        assert opponent_score({100: 1200}, 150, self_rank=0, self_score=1141) is None

    def test_an_opponent_rank_unread_has_no_score(self):
        assert opponent_score({100: 1200}, 0, self_rank=250, self_score=1141) is None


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
    """Readings from JP screenshots of the ranking page, 2026-12-18 US Eastern."""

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


def screen(rank):
    """3 rows from rank on, as ranking_rows() reads them"""
    return [(rank + index, 2000 - rank - index) for index in range(3)]


# The list dragged from its top to rank 100, 3 rows a drag
SCREENS = [screen(rank) for rank in range(4, 98, 3)] + [screen(98)]


class Device:
    def __init__(self):
        self.click_record_clears = 0

    def click_record_clear(self):
        self.click_record_clears += 1


class TestRankingReadList:
    """
    The game drops a drag whose touch goes down while it waits on a server reply,
    which leaves the list where it was (JP, 2026-12-20).
    """

    @staticmethod
    def read(monkeypatch, screens):
        """
        Args:
            screens (list[list[tuple[int, int]]]): Rows after each drag

        Returns:
            dict[int, int], list[tuple[int, int]], Device: Scores read, drag vectors, the device
        """
        ranking = ExerciseRanking.__new__(ExerciseRanking)
        ranking.device = Device()
        drags = []
        remain = iter(screens)

        def drag(vector):
            drags.append(vector)
            return next(remain)

        monkeypatch.setattr(ranking, '_ranking_wait_rows', lambda top=False: [(1, 2000), (2, 1999), (3, 1998)])
        monkeypatch.setattr(ranking, '_ranking_drag', drag)
        return ranking._ranking_read_list(), drags, ranking.device

    def test_the_list_dragged_to_rank_100_reads_the_top_100(self, monkeypatch):
        top_scores, drags, _ = self.read(monkeypatch, SCREENS)
        assert sorted(top_scores) == list(range(1, 101))

    def test_a_dropped_drag_is_dragged_again(self, monkeypatch):
        screens = SCREENS[:10] + [SCREENS[9]] + SCREENS[10:]
        top_scores, drags, _ = self.read(monkeypatch, screens)
        assert sorted(top_scores) == list(range(1, 101))
        assert drags == [RANKING_DRAG] * len(screens)

    def test_4_dropped_drags_in_a_row_still_read_the_top_100(self, monkeypatch):
        screens = SCREENS[:10] + [SCREENS[9]] * 4 + SCREENS[10:]
        top_scores, drags, device = self.read(monkeypatch, screens)
        assert sorted(top_scores) == list(range(1, 101))
        # Each drag reads a new rank or is dragged again, and drags count as clicks
        assert device.click_record_clears == len(drags)

    def test_a_drag_that_moves_resets_the_count(self, monkeypatch):
        screens = SCREENS[:10] + [SCREENS[9]] * 4 + SCREENS[10:20] + [SCREENS[19]] * 4 + SCREENS[20:]
        top_scores, drags, _ = self.read(monkeypatch, screens)
        assert sorted(top_scores) == list(range(1, 101))

    def test_5_dropped_drags_in_a_row_stop_the_reading(self, monkeypatch, caplog):
        screens = SCREENS[:10] + [SCREENS[9]] * 5 + SCREENS[10:]
        top_scores, drags, _ = self.read(monkeypatch, screens)
        assert max(top_scores) == SCREENS[9][-1][0]
        assert len(drags) == 15
        assert 'Ranking list not moved by 5 drags after rank 33' in caplog.text


class TestRankingThumb:
    def test_the_thumb_is_found_by_its_yellow(self):
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        image[:, :] = (50, 53, 74)
        image[141:187, 1206:1212] = (248, 207, 66)
        assert ranking_thumb(image) == (141, 186)

    def test_no_yellow_is_no_thumb(self):
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        image[:, :] = (50, 53, 74)
        assert ranking_thumb(image) is None

    @pytest.mark.parametrize('top, position', [
        # Thumb top and first row after 10 drags on JP, 2026-12-21
        (141, 1), (177, 11), (225, 23), (277, 37), (328, 50), (429, 76), (501, 95), (514, 98),
    ])
    def test_the_thumb_tells_the_position_within_1(self, top, position):
        assert abs(ranking_thumb_position(top) - position) <= 1

    def test_thumb_top_and_position_agree(self):
        for position in range(1, 99):
            assert ranking_thumb_position(ranking_thumb_top(position)) == position


class TestRankingTarget:
    def test_a_rank_is_read_on_the_second_row(self):
        assert ranking_target(50) == 49

    def test_medals_are_read_at_the_top(self):
        assert ranking_target(3) == 1

    def test_the_last_ranks_are_read_at_the_end_of_the_list(self):
        assert ranking_target(100) == 98
        assert ranking_target(99) == 98

    def test_the_position_is_the_rank_of_the_first_row(self):
        assert ranking_position([(0, 1300), (4, 1290), (5, 1289)]) == 3
        assert ranking_position([(0, 1300), (0, 1299), (0, 1290)]) is None


class TestRankingFillMedals:
    def test_a_medal_above_rank_4_is_rank_3(self):
        # Seen on JP, 2026-12-30: rank 4 was looked for 5 times on this screen
        assert ranking_fill_medals([(0, 678), (4, 678), (5, 677)]) == [(3, 678), (4, 678), (5, 677)]

    def test_two_medals_above_rank_4_are_ranks_2_and_3(self):
        assert ranking_fill_medals([(0, 1239), (0, 1236), (4, 1234)]) == [(2, 1239), (3, 1236), (4, 1234)]

    def test_a_rank_misread_below_the_medals_stays_unread(self):
        assert ranking_fill_medals([(0, 1221), (49, 1221), (50, 1221)]) == [(0, 1221), (49, 1221), (50, 1221)]
        assert ranking_fill_medals([(0, 1239), (0, 1236), (0, 1234)]) == [(0, 1239), (0, 1236), (0, 1234)]


class FakeList:
    """
    The ranking list: 3 rows from a position, medals unread unless read at the top,
    each thumb drag landing off by an error, or dropped.
    """

    def __init__(self, errors=()):
        self.position = 1
        self.errors = list(errors)
        self.drags = []

    def rows(self, top=False):
        out = []
        for index, rank in enumerate(range(self.position, min(self.position + 3, 101))):
            if rank <= 3:
                rank = index + 1 if top and self.position == 1 else 0
            out.append((rank, 2000 - rank if rank else 2000 - self.position - index))
        return out

    def thumb(self):
        top = ranking_thumb_top(self.position)
        return top, top + 45

    def move(self, kind, position):
        error = self.errors.pop(0) if self.errors else 0
        self.drags.append(kind)
        if error == 'drop':
            return
        self.position = min(max(position + error, 1), 98)


class TestRankingFind:
    @staticmethod
    def find(monkeypatch, rank, errors=(), position=1):
        fake = FakeList(errors)
        fake.position = position
        ranking = ExerciseRanking.__new__(ExerciseRanking)
        ranking.device = Device()
        ranking.device.image = None
        monkeypatch.setattr(ranking_module, 'ranking_thumb', lambda image: fake.thumb())
        monkeypatch.setattr(ranking_module, 'ranking_rows', lambda image, top=False: fake.rows(top))
        monkeypatch.setattr(ranking, '_ranking_thumb_drag', lambda thumb, target: fake.move('thumb', target))
        monkeypatch.setattr(
            ranking, '_ranking_drag', lambda vector: fake.move('row', fake.position - vector[1] // RANKING_ROW))
        top_scores = {}
        found = ranking._ranking_find(rank, top_scores)
        return found, top_scores, fake.drags

    def test_rank_100_takes_one_thumb_drag(self, monkeypatch):
        found, top_scores, drags = self.find(monkeypatch, 100)
        assert found
        assert top_scores[100] == 1900
        assert drags == ['thumb']

    def test_a_medal_at_the_top_takes_no_drag(self, monkeypatch):
        found, top_scores, drags = self.find(monkeypatch, 2)
        assert found
        assert top_scores == {1: 1999, 2: 1998, 3: 1997}
        assert drags == []

    @pytest.mark.parametrize('rank', [4, 5])
    def test_a_rank_shown_with_medals_takes_one_drag(self, monkeypatch, rank):
        found, top_scores, drags = self.find(monkeypatch, rank)
        assert found
        assert top_scores[rank] == 2000 - rank
        assert len(drags) == 1

    def test_a_thumb_drag_off_by_a_few_rows_is_corrected_by_dragging_the_list(self, monkeypatch):
        found, top_scores, drags = self.find(monkeypatch, 50, errors=[3])
        assert found
        assert drags == ['thumb', 'row']

    def test_a_dropped_drag_is_dragged_again(self, monkeypatch):
        found, top_scores, drags = self.find(monkeypatch, 50, errors=['drop'])
        assert found
        assert drags == ['thumb', 'thumb']

    def test_the_drags_are_bounded(self, monkeypatch):
        found, top_scores, drags = self.find(monkeypatch, 50, errors=['drop'] * 10)
        assert not found
        assert len(drags) == RANKING_FIND_MAX

    def test_the_way_back_to_the_top_reads_the_medals(self, monkeypatch):
        found, top_scores, drags = self.find(monkeypatch, 1, position=60)
        assert found
        assert top_scores[1] == 1999
        assert drags == ['thumb']


class TestRankingRead:
    @staticmethod
    def read(monkeypatch, ranks, found=True):
        ranking = ExerciseRanking.__new__(ExerciseRanking)
        ranking.device = Device()
        calls = []

        def find(rank, top_scores):
            calls.append(rank)
            if found:
                top_scores[rank] = 2000 - rank
                top_scores[rank + 1] = 1999 - rank
            return found

        monkeypatch.setattr(ranking, '_ranking_open', lambda: calls.append('open'))
        monkeypatch.setattr(ranking, 'ui_back', lambda check_button: calls.append('back'))
        monkeypatch.setattr(ranking, '_ranking_find', find)
        monkeypatch.setattr(ranking, '_ranking_read_list', lambda: {rank: 2000 - rank for rank in range(1, 101)})
        return ranking.ranking_read(ranks), calls

    def test_ranks_are_read_in_order_once(self, monkeypatch):
        top_scores, calls = self.read(monkeypatch, [100, 37, 0, 218, 37])
        assert calls == ['open', 37, 100, 'back']
        assert top_scores[37] == 1963
        assert top_scores[100] == 1900

    def test_a_rank_shown_on_the_way_is_not_looked_for(self, monkeypatch):
        top_scores, calls = self.read(monkeypatch, [37, 38])
        assert calls == ['open', 37, 'back']

    def test_no_rank_in_the_top_100_opens_nothing(self, monkeypatch):
        top_scores, calls = self.read(monkeypatch, [0, 218])
        assert top_scores == {}
        assert calls == []

    def test_a_rank_not_found_falls_back_to_the_whole_top_100(self, monkeypatch):
        top_scores, calls = self.read(monkeypatch, [37, 100], found=False)
        assert calls == ['open', 37, 'back', 'open', 'back']
        assert sorted(top_scores) == list(range(1, 101))
