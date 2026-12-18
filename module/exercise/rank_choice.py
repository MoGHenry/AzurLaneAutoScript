import numpy as np

from module.base.button import ButtonGrid
from module.exercise.assets import OCR_SELF_RANK, OCR_SELF_SCORE
from module.exercise.opponent import POWER
from module.ocr.ocr import Digit, Ocr

# The big grey rank number at the bottom right of each opponent card, such as `526`
RANK = ButtonGrid(origin=(215, 325), delta=(244, 0), button_shape=(103, 57), grid_shape=(4, 1), name='RANK')
# The white title under the emblem of each opponent card, such as `中尉`
TITLE = ButtonGrid(origin=(238, 199), delta=(244, 0), button_shape=(38, 15), grid_shape=(4, 1), name='TITLE')


class PaddedOcr(Ocr):
    def pre_process(self, image):
        image = super().pre_process(image)
        # The azur_lane_jp model misreads digits cut tight at the edges
        image = np.pad(image, ((2, 2), (2, 2)), mode='constant', constant_values=255)
        return image.astype(np.uint8)


class PaddedDigit(PaddedOcr, Digit):
    pass


def read_exercise_page(image):
    """
    Args:
        image: Screenshot in page_exercise.

    Returns:
        int: Own rank score, such as 359.
        int: Own rank, such as 615.
        list[int]: Rank of each opponent, from left to right, such as [526, 657, 671, 801].
        list[int]: Main fleet power of each opponent, such as [6145, 16513, 7719, 5954].
    """
    # Build OCR here, they take the OCR model of current server.
    # Own score and rank are white. On JP, letter=(200, 205, 215) with threshold=96 reads 359 as 3859.
    ocr = PaddedDigit([OCR_SELF_SCORE, OCR_SELF_RANK], name='SELF_SCORE_RANK', letter=(255, 255, 255), threshold=128)
    self_score, self_rank = ocr.ocr(image)
    # Opponent ranks are grey, about (198, 199, 206), white letter reads nothing.
    ocr = PaddedDigit(RANK.buttons, name='OPPONENT_RANK', letter=(200, 205, 215), threshold=128)
    ranks = ocr.ocr(image)
    ocr = PaddedDigit([POWER[index, 0] for index in range(4)], name='MAIN_POWER', letter=(255, 223, 57), threshold=128)
    powers = ocr.ocr(image)
    return self_score, self_rank, ranks, powers


def read_opponent_titles(image):
    """
    Args:
        image: Screenshot in page_exercise.

    Returns:
        list[str]: Title of each opponent, from left to right, such as ['大尉', '大尉', '大尉', '中尉'].
            '' if unreadable.
    """
    # Titles are kanji. On JP, model `jp` reads 中尉 as 中刷, `cnocr` reads 中尉 and 大尉 right.
    # Read by OCR not templates, the titles above 大尉 are not seen yet.
    ocr = PaddedOcr(TITLE.buttons, lang='cnocr', name='OPPONENT_TITLE', letter=(255, 255, 255), threshold=128)
    return ocr.ocr(image)


def is_valid_rank(rank):
    """
    Args:
        rank: Rank from OCR. Digit gives 0 when it reads nothing.

    Returns:
        bool:
    """
    return rank > 0


def rank_choice_order(self_rank, ranks, powers):
    """
    Order the 4 opponents on page_exercise by rank choice.

    First the opponents ranked above self, lowest main power first,
    then the rest, highest rank first. Ties go to the leftmost.

    Args:
        self_rank (int): Own rank, such as 612.
        ranks (list[int]): Rank of each opponent, from left to right.
        powers (list[int]): Main fleet power of each opponent, from left to right.

    Returns:
        list[int]: Opponent index, such as [1, 2, 0, 3]. Attack one by one.
            None if self rank or any opponent rank is unreadable.
    """
    if not is_valid_rank(self_rank):
        return None
    for rank in ranks:
        if not is_valid_rank(rank):
            return None

    above = []
    rest = []
    for index, rank in enumerate(ranks):
        if rank < self_rank:
            above.append((powers[index], index))
        else:
            rest.append((rank, index))

    rest = [index for _, index in sorted(rest)]
    if above:
        order = [index for _, index in sorted(above)] + rest
    else:
        # No one above self, such as self in top 100.
        # Attack the lower main power of the 2 highest ranked.
        top = sorted([(powers[index], index) for index in rest[:2]])
        order = [index for _, index in top] + rest[2:]
    return order


def score_choice_order(self_score, scores, powers):
    """
    Order the opponents scored above self by main power, lowest first, as a win over them takes a bonus.

    Args:
        self_score (int): Own score, 0 if unread
        scores (list[int, None]): Score of each opponent, see opponent_score(). None if unknown.
        powers (list[int]): Main fleet power of each opponent, from left to right.

    Returns:
        list[int]: Opponent index, such as [2, 0]. Empty if no one is scored above self.
            None if own score is unread.
    """
    if self_score <= 0:
        return None

    above = []
    for index, score in enumerate(scores):
        if score is None:
            continue
        if score > self_score:
            above.append((powers[index], index))
    return [index for _, index in sorted(above)]
