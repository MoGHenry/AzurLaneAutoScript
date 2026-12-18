import base64
import time

import cv2
import numpy as np
import pytest

from module.webui import screen_peek as peek


def png_of(image):
    return cv2.imencode('.png', image)[1].tobytes()


@pytest.fixture
def image():
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    image[100:300, 200:900] = (40, 120, 250)
    return image


def test_peek_is_a_jpeg_of_the_same_resolution(image, monkeypatch):
    monkeypatch.setattr(peek, 'adb_screencap', lambda serial: png_of(image))
    uri = peek.screen_peek('127.0.0.1:5555')
    head, data = uri.split(',', 1)
    assert head == 'data:image/jpeg;base64'
    data = base64.b64decode(data)
    assert data[:2] == b'\xff\xd8'
    decoded = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    assert decoded.shape == image.shape


def test_decode_fixes_line_endings(image):
    png = png_of(image)
    assert peek.decode_screencap(png.replace(b'\n', b'\r\n')).shape == image.shape


def test_decode_rejects_garbage():
    with pytest.raises(peek.ScreenPeekError):
        peek.decode_screencap(b'error: device offline')


def test_adb_failure_is_a_peek_error(monkeypatch):
    def refuse(serial):
        raise ConnectionRefusedError('adb server')

    monkeypatch.setattr(peek, 'adb_screencap', refuse)
    with pytest.raises(peek.ScreenPeekError, match='ConnectionRefusedError'):
        peek.screen_peek('127.0.0.1:5555')


def test_timeout_is_a_peek_error(monkeypatch):
    monkeypatch.setattr(peek, 'adb_screencap', lambda serial: time.sleep(5))
    start = time.time()
    with pytest.raises(peek.ScreenPeekError, match='Timeout'):
        peek.screen_peek('127.0.0.1:5555', timeout=0.2)
    assert time.time() - start < 2


@pytest.mark.parametrize('serial', ['', 'auto'])
def test_no_serial_is_a_peek_error(serial):
    with pytest.raises(peek.ScreenPeekError):
        peek.screen_peek(serial)
