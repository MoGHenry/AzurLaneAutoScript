import cv2
import numpy as np

from module.base.utils import area_offset, crop, random_rectangle_vector_opted, rgb2luma
from module.exercise.assets import EXERCISE_RANKING, RANKING_CHECK, RANKING_LIST, RANKING_SCROLL, TEMPLATE_RANKING_STAR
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
# Rows read on a screen: the first fully visible row is the list position, 2 or 3 rows are visible,
# so a rank shows from position RANKING_TOP - 2 at the end of the list.
RANKING_POSITION_MAX = RANKING_TOP - 2
# The scrollbar thumb is yellow, about (248, 207, 66), on a track darker than (75, 75, 100), and 46px high.
# Dragging it scrolls the list at once: its top goes from y=141 at position 1 to y=514 at position 98,
# and positions between were linear in it within 1 (JP, 2026-12-21, 10 drags).
RANKING_THUMB_TOP = (141, 514)
# A rank is found in at most this many drags, a dropped one counted too
RANKING_FIND_MAX = RANKING_DRAG_DROPPED_MAX
# Positions up to this far are reached by dragging the list a row each, more by the thumb.
# A row is 142px, 3 rows fill the list; a position is 3.8px of the thumb, shorter than a drag may need.
RANKING_ROW = 142
RANKING_ROW_DRAG_MAX = 3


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


def ranking_position(rows):
    """
    Args:
        rows (list[tuple[int, int]]): See ranking_rows()

    Returns:
        int: Rank of the first row, from the first rank read. None if no rank read.
    """
    for index, (rank, _) in enumerate(rows):
        if rank > 0:
            return rank - index
    return None


def ranking_fill_medals(rows):
    """
    Ranks 1 to 3 are medals and read as 0. Next to a rank of digits, their place tells them,
    such as rank 3 above rank 4.

    Args:
        rows (list[tuple[int, int]]): See ranking_rows()

    Returns:
        list[tuple[int, int]]: Rows with medals filled, other ranks unread stay 0
    """
    position = ranking_position(rows)
    if position is None:
        return rows
    out = []
    for index, (rank, score) in enumerate(rows):
        if rank == 0 and 1 <= position + index <= RANKING_MEDALS:
            rank = position + index
        out.append((rank, score))
    return out


def ranking_thumb(image):
    """
    Args:
        image: Screenshot of the ranking page

    Returns:
        tuple[int, int]: Top and bottom y of the scrollbar thumb, None if not found
    """
    area = RANKING_SCROLL.area
    # Average each row of the track, as its edges blend into the background
    rows = cv2.reduce(crop(image, area, copy=False).astype(np.float32), 1, cv2.REDUCE_AVG)[:, 0]
    yellow = np.where(rows[:, 0] - rows[:, 2] > 80)[0]
    if not len(yellow):
        return None
    return int(yellow[0] + area[1]), int(yellow[-1] + area[1])


def ranking_thumb_position(top):
    """
    Args:
        top (int): Top y of the thumb

    Returns:
        int: List position the thumb shows, see RANKING_THUMB_TOP
    """
    low, high = RANKING_THUMB_TOP
    position = 1 + (top - low) * (RANKING_POSITION_MAX - 1) / (high - low)
    return int(min(max(round(position), 1), RANKING_POSITION_MAX))


def ranking_thumb_top(position):
    """
    Args:
        position (int): List position

    Returns:
        int: Top y of the thumb at the position, see RANKING_THUMB_TOP
    """
    low, high = RANKING_THUMB_TOP
    return int(round(low + (position - 1) * (high - low) / (RANKING_POSITION_MAX - 1)))


def ranking_target(rank):
    """
    Args:
        rank (int): Rank to read, 1 to RANKING_TOP

    Returns:
        int: List position to read it at, with the rank on the second row.
            Medals are read at the top of the list only.
    """
    if rank <= RANKING_MEDALS:
        return 1
    return min(rank - 1, RANKING_POSITION_MAX)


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

    def _ranking_thumb_drag(self, thumb, position):
        """
        Drag the scrollbar thumb to show a list position.

        Args:
            thumb (tuple[int, int]): Top and bottom y of the thumb now
            position (int):

        Returns:
            list[tuple[int, int]]: Rows after the drag, see ranking_rows()
        """
        x = (RANKING_SCROLL.area[0] + RANKING_SCROLL.area[2]) // 2
        y = (thumb[0] + thumb[1]) // 2
        y2 = y + ranking_thumb_top(position) - thumb[0]
        # Past the ends of the track, so the list surely reaches its end
        if position <= 1:
            y2 -= 20
        if position >= RANKING_POSITION_MAX:
            y2 += 20
        p2 = (x, y2)
        # The thumb is 6px wide, so the drag starts at its middle, not at random in it
        self.device.drag((x, y), p2, point_random=(0, 0, 0, 0), hold_duration=0.1, name='RANKING_THUMB_DRAG')
        return self._ranking_wait_rows()

    def _ranking_find(self, rank, top_scores):
        """
        Show a rank by dragging the thumb, or the list for a few rows, and read the rows shown.

        Args:
            rank (int): 1 to RANKING_TOP
            top_scores (dict[int, int]): Score by rank, read so far, rows read here added

        Returns:
            bool: True if the rank is read

        Pages:
            in: RANKING_CHECK
        """
        target = ranking_target(rank)
        for drags in range(RANKING_FIND_MAX + 1):
            image = self.device.image
            thumb = ranking_thumb(image)
            if thumb is None:
                logger.warning('Ranking scrollbar thumb not found')
                return False
            rows = ranking_fill_medals(ranking_rows(image))
            position = ranking_position(rows)
            if rows and position is None and ranking_thumb_position(thumb[0]) <= 2:
                # Ranks 1 to 3 are medals, read by place at the top of the list, where no rank is digits.
                # Position 2 shows rank 4, so the thumb only has to be near the top.
                rows = ranking_rows(image, top=True)
                position = 1
            if position is not None and ranking_merge(top_scores, rows) and rank in top_scores:
                return True
            if drags >= RANKING_FIND_MAX:
                break
            if position is None:
                position = ranking_thumb_position(thumb[0])
            logger.info(f'Ranking rank {rank} not shown at position {position}, go to position {target}')
            if position != target and abs(target - position) <= RANKING_ROW_DRAG_MAX:
                self._ranking_drag((0, -RANKING_ROW * (target - position)))
            else:
                self._ranking_thumb_drag(thumb, target)
        logger.warning(f'Ranking rank {rank} not found in {RANKING_FIND_MAX} drags')
        return False

    def _ranking_open(self):
        self.ui_click(EXERCISE_RANKING, check_button=RANKING_CHECK, appear_button=page_exercise.check_button,
                      skip_first_screenshot=True)
        # The list opens at its top
        self._ranking_wait_rows(top=True)

    def ranking_read(self, ranks):
        """
        Read the scores of ranks in the top 100 on the ranking page.
        If one can't be found, read the whole top 100 as before.

        Args:
            ranks (list[int]): Ranks to read, those out of the top 100 left out

        Returns:
            dict[int, int]: Score by rank, ranks unread left out.
                Rows shown on the way are in too, and with the whole top 100 read, all of it.

        Pages:
            in: page_exercise
            out: page_exercise
        """
        ranks = sorted(set(rank for rank in ranks if 1 <= rank <= RANKING_TOP))
        if not ranks:
            return {}
        logger.hr('Exercise ranking', level=2)
        logger.attr('Ranking_read', ranks)
        self._ranking_open()
        top_scores = {}
        for rank in ranks:
            if rank in top_scores:
                continue
            found = self._ranking_find(rank, top_scores)
            # Each drag is a click to Alas
            self.device.click_record_clear()
            if not found:
                logger.warning(f'Ranking rank {rank} unread, read the top {RANKING_TOP}')
                # The full read starts from the top of the list, where the page opens
                self.ui_back(check_button=page_exercise.check_button)
                self._ranking_open()
                top_scores.update(self._ranking_read_list())
                break
        self.ui_back(check_button=page_exercise.check_button)

        logger.attr('Ranking_top_scores', dict(sorted(top_scores.items())))
        missing = [rank for rank in ranks if rank not in top_scores]
        if missing:
            logger.warning(f'Ranking unread: {missing}')
        return top_scores
