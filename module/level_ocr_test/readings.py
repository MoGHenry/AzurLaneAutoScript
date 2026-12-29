"""
Three ways to read the fleet sidebar levels, run side by side on one screenshot.

They are copies, so the tool compares the same code whatever LevelOcr on the branch does:
    master:   LevelOcr of upstream master, which finds 'L' to strip 'LV.'
    whole:    the JP LevelOcr PR, which reads the whole 'LV.125' and strips it in after_process,
              here on every server
    two_pass: 'whole', then the slots whose result fails a check are read again,
              cropped right of the '.' located on the image
"""
import re
import time

import module.config.server as server
from module.base.utils import *
from module.logger import logger
from module.ocr.ocr import Digit

COLOR_WHITE = (255, 255, 255)
COLOR_MASKED = (107, 105, 107)
MAX_LEVEL = 125

READINGS = ('master', 'whole', 'two_pass')
# Threshold of extract_letters() for SinglePassLevelOcr, #71: with the JP model every slot of the small data set
# is read right at 160, 176, 192, 208, 224, 240 and 255, and 100 of 1027 are wrong at 128. The middle of those.
SINGLE_PASS_THRESHOLD = 208


class Record:
    def __init__(self, slot, reading, raw, value, expected, cost):
        """
        Args:
            slot (int): 0 to 5, from top to bottom of the sidebar.
            reading (str): One of READINGS.
            raw (str): Model output. 'two_pass' joins its two passes with ' > ',
                and writes '?' as the second when no '.' is found.
            value (int): Level after after_process.
            expected (int | None): Correct level, 0 for an empty slot,
                None if not known, like a dock card, then correct is None too.
            cost (float): Seconds spent on this slot, pre_process and model, one model call per slot.
        """
        self.slot = slot
        self.reading = reading
        self.raw = raw
        self.value = value
        self.expected = expected
        if expected is None:
            self.correct = None
        else:
            self.correct = value == expected
        self.cost = cost

    def __repr__(self):
        return 'Record(slot=%s, reading=%s, raw=%r, value=%s, expected=%s, cost=%.4f)' % (
            self.slot, self.reading, self.raw, self.value, self.expected, self.cost)


def is_level(level):
    """
    Args:
        level (int):

    Returns:
        bool: True if a ship can have this level.
    """
    return 1 <= level <= MAX_LEVEL


def revise(result):
    """
    Letters Digit's alphabet allows, turned into the digits they look like.

    Args:
        result (str):

    Returns:
        str:
    """
    result = result.replace('I', '1').replace('D', '0').replace('S', '5')
    result = result.replace('B', '8')
    return result


class MasterLevelOcr(Digit):
    """
    LevelOcr of upstream master, with the server passed in instead of read from module.config.server.
    """

    def __init__(self, server_name, alphabet='0123456789IDSB'):
        super().__init__([], alphabet=alphabet, name=self.__class__.__name__)
        self.server_name = server_name
        if server_name == 'jp':
            self.lang = 'azur_lane_jp'
        else:
            self.lang = 'azur_lane'

    def to_grey(self, image):
        """
        Colour handling of LevelOcr.pre_process, the same in all three readings.

        Args:
            image (np.ndarray): RGB crop of one slot.

        Returns:
            np.ndarray: Black text on white, uint8.
        """
        max_red = image[:8, :, 0].max()
        if max_red <= COLOR_MASKED[0]:
            scalar = np.mean(COLOR_WHITE) / np.mean(COLOR_MASKED)
            image = cv2.addWeighted(image, scalar, image, 0, 0)
        bg = (70, 102, 152)
        luma_trans = (0.299, 0.587, 0.114)
        luma_bg = np.dot(bg, luma_trans)
        image = cv2.subtract(image, (*bg, 0)).dot(luma_trans).round().astype(np.uint8)
        image = cv2.subtract(255, cv2.multiply(image, 255 / (255 - luma_bg)))
        return image

    def pad(self, image):
        """
        The azur_lane_jp model misreads text cut tight at the edges, so JP gets a white margin.

        Args:
            image (np.ndarray): Black text on white, uint8.

        Returns:
            np.ndarray:
        """
        if self.server_name == 'jp':
            image = cv2.copyMakeBorder(image, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        return image

    def pre_process(self, image):
        image = self.to_grey(image)
        if self.server_name != 'jp':
            letter_l = np.nonzero(image[9:15, :].max(axis=0) < 127)[0]
            if len(letter_l):
                first_digit = letter_l[0] + 17
                if first_digit + 3 < 46:
                    return image[:, first_digit:]
        else:
            letter_l = np.nonzero(image[5:11, :].max(axis=0) < 63)[0]
            if len(letter_l):
                first_digit = letter_l[0] + 23
                if first_digit + 3 < 70:
                    return self.pad(image[:, first_digit:])
        return np.array([[255]], dtype=np.uint8)

    def after_process(self, result):
        result = revise(result)
        result = int(result) if result else 0
        return result

    def read_raw(self, image):
        """
        Args:
            image (np.ndarray): Output of pre_process.

        Returns:
            str: Model output.
        """
        result = self.cnocr.atomic_ocr_for_single_lines([image], self.alphabet)[0]
        return ''.join(result)

    def read(self, image):
        """
        Args:
            image (np.ndarray): RGB crop of one slot.

        Returns:
            tuple[str, int]: Model output, level.
        """
        raw = self.read_raw(self.pre_process(image))
        return raw, self.after_process(raw)


class WholeLevelOcr(MasterLevelOcr):
    """
    The JP LevelOcr PR: read the whole 'LV.125', '.' as '-', and strip it in after_process.
    The PR does this on JP only; here it runs on every server, as the fix will.
    """

    def __init__(self, server_name):
        super().__init__(server_name, alphabet='0123456789IDSB-')

    def pre_process(self, image):
        return self.pad(self.to_grey(image))

    def after_process(self, result):
        # Keep what's after the last '-', or the whole result if '.' is skipped
        result = result.rsplit('-', 1)[-1]
        result = super().after_process(result)
        if is_level(result):
            return result
        else:
            return 0


class TwoPassLevelOcr(WholeLevelOcr):
    """
    Candidate fix: 'whole' first, and a slot whose result fails is_valid() is read again
    from the digits right of the '.', located on the image.
    """

    def __init__(self, server_name):
        super().__init__(server_name)
        self.digit_alphabet = '0123456789'

    @staticmethod
    def is_valid(raw):
        """
        Args:
            raw (str): Model output of the first pass.

        Returns:
            bool: True for 'LV.' read with '.' as '-' and a level in 1 to 125 after it,
                or an empty result of an empty slot.
        """
        # An occupied slot read as '' passes too, and keeps 0: nothing tells it from an empty slot
        if raw == '':
            return True
        match = re.search(r'-([0-9IDSB]{1,3})$', raw)
        if match:
            return is_level(int(revise(match.group(1))))
        else:
            return False

    @staticmethod
    def locate_dot(grey):
        """
        Find the '.' of 'LV.': columns dark in the bottom rows and blank above them.

        Args:
            grey (np.ndarray): Output of to_grey(), black text on white.

        Returns:
            int: First column right of the '.', or None if not found.
        """
        height = grey.shape[0]
        # On the 19 px high JP grid, '.' sits at rows 14-15 and is blank above.
        # 'V' and the digits reach rows 0-1, the darkest column of each averages 64-144 in rows 1-11,
        # so 'top' is what tells them from '.'.
        # Rows and thresholds swept on 25 JP screenshots: 148 of 150 slots read right
        # when every slot takes this second pass. Other servers are not measured.
        bottom = cv2.reduce(grey[height - 5:height - 3, :], 0, cv2.REDUCE_AVG).flatten()
        top = cv2.reduce(grey[1:height - 7, :], 0, cv2.REDUCE_AVG).flatten()
        is_dot = (bottom < 96) & (top > 192)
        columns = np.nonzero(is_dot)[0]
        if len(columns):
            # The rightmost matching column, since dark portraits on the left may look alike
            return columns[-1] + 1
        else:
            return None

    def read_digits(self, image):
        """
        Args:
            image (np.ndarray): RGB crop of one slot.

        Returns:
            tuple[str, int]: Model output, or '?' if no '.' is found, and level, 0 if invalid.
        """
        grey = self.to_grey(image)
        first_digit = self.locate_dot(grey)
        if first_digit is None or first_digit >= grey.shape[1]:
            return '?', 0
        grey = self.pad(grey[:, first_digit:])
        raw = ''.join(self.cnocr.atomic_ocr_for_single_lines([grey], self.digit_alphabet)[0])
        level = int(raw) if raw else 0
        if is_level(level):
            return raw, level
        else:
            return raw, 0

    def read(self, image):
        raw, level = super().read(image)
        if self.is_valid(raw):
            return raw, level
        raw_digits, level = self.read_digits(image)
        return '%s > %s' % (raw, raw_digits), level


class SinglePassLevelOcr(Digit):
    """
    Candidate of #71: read the whole 'LV.125' once, as 'whole' does, with the stock pre_process of Ocr
    in place of the grey of LevelOcr, and strip 'LV.' in after_process. No second pass, no templates.
    """

    def __init__(self, lang='azur_lane_jp', threshold=SINGLE_PASS_THRESHOLD):
        """
        Args:
            lang (str): Model to read with, taken as it is: Ocr turns 'azur_lane' into 'azur_lane_jp' on JP,
                which would hide the model of the other servers.
            threshold (int): Of extract_letters(), 0 to 255. Pixels this far from white or farther turn white.
        """
        super().__init__([], letter=(255, 255, 255), threshold=threshold, alphabet='0123456789IDSB-',
                         name=self.__class__.__name__)
        self.lang = lang

    def pre_process(self, image):
        # The mask on low hp ships, as LevelOcr of upstream master handles it
        max_red = image[:8, :, 0].max()
        if max_red <= COLOR_MASKED[0]:
            scalar = np.mean(COLOR_WHITE) / np.mean(COLOR_MASKED)
            image = cv2.addWeighted(image, scalar, image, 0, 0)
        image = super().pre_process(image)
        image = cv2.copyMakeBorder(image, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        return image

    def after_process(self, result):
        raw = result
        result = super().after_process(result.rsplit('-', 1)[-1])
        if result > MAX_LEVEL:
            logger.warning(f'Unexpected ship level: {raw}')
            result = 0
        return result


def read_or_error(reader, cell):
    """
    The error is recorded, not raised: the readings are copies of code under test,
    and a reading that raises on a slot is itself a result to report.

    Args:
        reader (MasterLevelOcr | WholeLevelOcr | TwoPassLevelOcr): One of the readers in compare_readings().
        cell (np.ndarray): Crop of one slot.

    Returns:
        tuple[str, int]: Raw and value. If the reading raises, like master on a 62 px dock card in JP
            that crops to an empty image, raw is 'error: ' and the message, value is 0,
            so one slot doesn't end the run.
    """
    try:
        return reader.read(cell)
    except cv2.error as e:
        message = str(e).strip().splitlines()[-1]
        logger.warning(f'{type(reader).__name__} raised: {message}')
        return f'error: {message}', 0


def compare_readings(image, grid, expected, server_name=None):
    """
    Read each slot of a level grid with every reading, the fleet sidebar or the dock cards.

    Args:
        image (np.ndarray): Screenshot, RGB.
        grid (ButtonGrid): Level grid of the server, Level._lv_grid() or CARD_LEVEL_GRIDS.
        expected (list[int | None]): Correct level of each slot from top to bottom, 0 for an empty slot,
            None if not known, like a dock card.
        server_name (str): Server of the screenshot, module.config.server.server if None.

    Returns:
        list[Record]: One per slot and reading, slot by slot, readings in the order of READINGS.
    """
    if server_name is None:
        server_name = server.server
    readers = {
        'master': MasterLevelOcr(server_name),
        'whole': WholeLevelOcr(server_name),
        'two_pass': TwoPassLevelOcr(server_name),
    }
    cells = [crop(image, button.area) for button in grid.buttons]
    records = {}
    for reading in READINGS:
        reader = readers[reading]
        # The first model call of a reader is several times slower, keep it out of the timing.
        read_or_error(reader, cells[0])
        # One reading over all slots before the next: switching readers changes the image width
        # the model sees, which slows the next call. Each slot is still its own model call,
        # where LevelOcr reads the whole grid in one.
        for slot, cell in enumerate(cells):
            start = time.perf_counter()
            raw, value = read_or_error(reader, cell)
            cost = time.perf_counter() - start
            records[slot, reading] = Record(slot, reading, raw, value, expected[slot], cost)
    return [records[slot, reading] for slot in range(len(cells)) for reading in READINGS]
