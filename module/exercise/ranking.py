import cv2
import numpy as np

from module.base.utils import area_offset, crop, random_rectangle_vector_opted, rgb2luma
from module.exercise.assets import EXERCISE_RANKING, RANKING_CHECK, RANKING_LIST, TEMPLATE_RANKING_STAR
from module.logger import logger
from module.ocr.ocr import Digit
from module.ui.page import page_exercise
from module.ui.ui import UI

# The ranking page lists the top 100 on the same ranks as page_exercise:
# own rank 155 and an opponent's rank 6 read the same on both (JP, 2026-12-18)
RANKING_TOP = 100
# Ranks 1 to 3 are medals, not digits, and are the first 3 rows of the list at its top
RANKING_MEDALS = 3
# Rank and score of a row, relative to the top left of its star.
# Rank digits are 63px high and 3 digits about 110px wide, centred at x=437.
RANKING_RANK_AREA = (-623, -12, -498, 60)
RANKING_SCORE_AREA = (92, 2, 162, 36)
# Rows are 142px high and at least 2 of them fully visible, so the list may move up to 283px a drag.
# A drag of 250px moves it 183 to 260px, measured on JP.
RANKING_DRAG = (0, -250)
# About 1 row back, so the row skipped comes into view while the last row read stays
RANKING_DRAG_BACK = (0, 150)
RANKING_DRAG_MAX = 100
# The game drops a touch that goes down while it waits on a server reply, such as its heartbeat,
# sent about every 60s and answered 0.1s later: the drag leaves the list where it was.
# On JP (2026-12-20), the 7 drags of 282 that went down 0.015 to 0.059s after the heartbeat moved nothing,
# and all others moved, so a list that stays below rank 100 is dragged again.
RANKING_DRAG_DROPPED_MAX = 5


class RankingRankOcr(Digit):
    def __init__(self, buttons, name=None):
        # Rank digits are white on grey, (223, 225, 232) on (61, 65, 75), and 63px high.
        # On 41 ranks from 4 to 155, azur_lane_jp read 4 wrong, such as 6 as 0 and 16 as 15, cnocr read all right.
        super().__init__(buttons, lang='cnocr', letter=(255, 255, 255), threshold=128, name=name)

    def pre_process(self, image):
        image = super().pre_process(image)
        # Digits cut tight at the edges are misread, and these are big.
        # With no margin, cnocr read 12 and 21 as 1, and 22 as 0.
        image = np.pad(image, ((8, 8), (8, 8)), mode='constant', constant_values=255)
        return image.astype(np.uint8)


class RankingScoreOcr(Digit):
    def pre_process(self, image):
        # Scores are thin digits, lighter than their row: (236, 205, 89) on (106, 90, 67) for rank 1,
        # (136, 160, 224) on (66, 73, 86) for rank 2, about (150, 150, 160) on (39, 44, 49) from rank 4.
        # One letter colour can't fit them all, so threshold each by its own luma.
        image = rgb2luma(image)
        _, image = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        # The azur_lane_jp model misreads digits cut tight at the edges
        image = np.pad(image, ((2, 2), (2, 2)), mode='constant', constant_values=255)
        return image.astype(np.uint8)


def ranking_row_stars(image):
    """
    Args:
        image: Screenshot of the ranking page

    Returns:
        list[tuple[int, int]]: Top left of the star of each fully visible row, top to bottom
    """
    area = RANKING_LIST.area
    stars = TEMPLATE_RANKING_STAR.match_multi(rgb2luma(crop(image, area, copy=False)), similarity=0.85, threshold=5)
    stars = sorted([(star.area[0] + area[0], star.area[1] + area[1]) for star in stars], key=lambda p: p[1])
    out = []
    for x, y in stars:
        # Rank digits of a row cut by the list edges are not read
        if y + RANKING_RANK_AREA[1] >= area[1] and y + RANKING_RANK_AREA[3] <= area[3]:
            out.append((x, y))
    return out


def ranking_rows(image, top=False):
    """
    Args:
        image: Screenshot of the ranking page
        top (bool): True if the list is at its top, so the first 3 rows are ranks 1 to 3

    Returns:
        list[tuple[int, int]]: Rank and score of each fully visible row, top to bottom. 0 if unread.
    """
    stars = ranking_row_stars(image)
    if not stars:
        return []
    rank_areas = [area_offset(RANKING_RANK_AREA, star) for star in stars]
    score_areas = [area_offset(RANKING_SCORE_AREA, star) for star in stars]
    ranks = RankingRankOcr(rank_areas, name='RANKING_RANK').ocr(image)
    scores = RankingScoreOcr(score_areas, name='RANKING_SCORE').ocr(image)
    if not isinstance(ranks, list):
        ranks = [ranks]
        scores = [scores]
    if top:
        for index in range(min(RANKING_MEDALS, len(ranks))):
            ranks[index] = index + 1
    return list(zip(ranks, scores))


def ranking_merge(top_scores, rows):
    """
    Add rows read on one screen. Rows are consecutive ranks, a screen that is not is misread and left out.

    Args:
        top_scores (dict[int, int]): Score by rank, read so far
        rows (list[tuple[int, int]]): Rank and score of each row, top to bottom

    Returns:
        bool: True if added
    """
    for index, (rank, score) in enumerate(rows):
        if rank != rows[0][0] + index:
            logger.warning(f'Ranking rows not consecutive: {rows}')
            return False
    for rank, score in rows:
        if 1 <= rank <= RANKING_TOP and score > 0:
            top_scores[rank] = score
    return True


def ranking_score(top_scores, rank):
    """
    Args:
        top_scores (dict[int, int]): Score by rank, read on the ranking page. Empty if unread.
        rank (int): Rank of an opponent on page_exercise, 0 if unread

    Returns:
        int: Score of the rank, None if out of top 100 or unread
    """
    if rank < 1 or rank > RANKING_TOP:
        return None
    return top_scores.get(rank)


def opponent_score(top_scores, rank, self_rank, self_score):
    """
    Score of an opponent, from the ranking page in the top 100,
    else estimated linearly by rank between own rank and score and rank 100 and its score.

    Args:
        top_scores (dict[int, int]): Score by rank, read on the ranking page. Empty if unread.
        rank (int): Rank of the opponent on page_exercise, 0 if unread
        self_rank (int): Own rank, 0 if unread
        self_score (int): Own score, 0 if unread

    Returns:
        int: None if unread, or out of the top 100 while self is in it, as there is nothing to estimate between
    """
    score = ranking_score(top_scores, rank)
    if score is not None:
        return score
    if rank <= RANKING_TOP:
        return None
    top = top_scores.get(RANKING_TOP)
    if top is None or self_rank <= RANKING_TOP or self_score <= 0:
        return None
    return round(top + (self_score - top) * (rank - RANKING_TOP) / (self_rank - RANKING_TOP))


class ExerciseRanking(UI):
    def _ranking_wait_rows(self, top=False):
        """
        Take screenshots until the list stops moving, then read the rows.

        Returns:
            list[tuple[int, int]]: See ranking_rows()
        """
        last = None
        for _ in self.loop(skip_first=False, timeout=3):
            current = ranking_row_stars(self.device.image)
            if current and current == last:
                break
            last = current
        else:
            logger.warning('Ranking list is still moving')
        return ranking_rows(self.device.image, top=top)

    def _ranking_drag(self, vector):
        """
        Args:
            vector (tuple[int, int]): Negative y to see later rows

        Returns:
            list[tuple[int, int]]: Rows after the drag, see ranking_rows()
        """
        p1, p2 = random_rectangle_vector_opted(vector, box=RANKING_LIST.area, padding=0)
        # Hold before release, so the list doesn't slide on
        self.device.drag(p1, p2, hold_duration=0.1, name='RANKING_LIST_DRAG')
        return self._ranking_wait_rows()

    def _ranking_read_list(self):
        """
        Read rank and score of the top 100, dragging the list down from its top.

        Returns:
            dict[int, int]: Score by rank

        Pages:
            in: RANKING_CHECK, the list at its top
        """
        top_scores = {}
        rows = self._ranking_wait_rows(top=True)
        ranking_merge(top_scores, rows)
        last = rows
        dropped = 0
        for _ in range(RANKING_DRAG_MAX):
            read_to = max(top_scores, default=0)
            if read_to >= RANKING_TOP:
                break
            rows = self._ranking_drag(RANKING_DRAG)
            if rows == last:
                # The list lists the top 100, so below rank 100 it hasn't ended: the drag was dropped
                dropped += 1
                if dropped >= RANKING_DRAG_DROPPED_MAX:
                    logger.warning(f'Ranking list not moved by {dropped} drags after rank {read_to}')
                    break
                logger.info(f'Ranking drag dropped after rank {read_to}, drag again')
                self.device.click_record_clear()
                continue
            dropped = 0
            if rows and rows[0][0] > read_to + 1:
                # A drag moved 183 to 260px mostly, but the first one 460px, past rows not read yet
                logger.info(f'Ranking rows skipped after rank {read_to}, drag back')
                rows = self._ranking_drag(RANKING_DRAG_BACK)
            ranking_merge(top_scores, rows)
            if max(top_scores, default=0) > read_to:
                # Each drag is a click to Alas, and the list takes about 60 drags
                self.device.click_record_clear()
            last = rows
        else:
            logger.warning('Ranking list not read to the end')
        return top_scores

    def ranking_read_top(self):
        """
        Read rank and score of own title's top 100 on the ranking page.

        Returns:
            dict[int, int]: Score by rank, ranks unread left out

        Pages:
            in: page_exercise
            out: page_exercise
        """
        logger.hr('Exercise ranking', level=2)
        self.ui_click(EXERCISE_RANKING, check_button=RANKING_CHECK, appear_button=page_exercise.check_button,
                      skip_first_screenshot=True)
        top_scores = self._ranking_read_list()
        self.ui_back(check_button=page_exercise.check_button)

        missing = [rank for rank in range(1, RANKING_TOP + 1) if rank not in top_scores]
        logger.attr('Ranking_top_scores', dict(sorted(top_scores.items())))
        if missing:
            logger.warning(f'Ranking unread: {missing}')
        logger.attr('Ranking_100_score', top_scores.get(RANKING_TOP))
        return top_scores
