import base64
import os
import threading

import cv2
import numpy as np

SCREEN_PEEK_TIMEOUT = 15
JPEG_QUALITY = 80

# Show a screen peek in scope `peek`, between the pending and the waiting tasks.
# The thumbnail leaves 10 seconds after it loaded, the enlarged image stays until it is clicked.
JS_SCREEN_PEEK_SHOW = """
(function (src) {
    var scope = $('#pywebio-scope-peek');
    var img = $('<img class="peek-thumbnail">');
    img.on('load', function () {
        clearTimeout(window.alasScreenPeekTimer);
        scope.empty().append(img).show();
        window.alasScreenPeekTimer = setTimeout(function () {
            scope.hide().empty();
        }, 10000);
    });
    img.on('click', function () {
        var overlay = $('<div class="peek-overlay"><img></div>');
        overlay.find('img').attr('src', src);
        overlay.on('click', function () {
            overlay.remove();
        });
        $('body').append(overlay);
    });
    img.attr('src', src);
})(src);
"""


class ScreenPeekError(Exception):
    pass


def decode_screencap(data):
    """
    Args:
        data (bytes): Output of `screencap -p`

    Returns:
        np.ndarray: Image in BGR

    Raises:
        ScreenPeekError:
    """
    from module.device.method.remove_warning import remove_screenshot_warning

    # Old Android versions replace line endings in shell output,
    # same fixes as Adb.screenshot_adb()
    for linesep in [None, b'\r\n', b'\r\r\n']:
        if linesep is None:
            png = data
        else:
            png = data.replace(linesep, b'\n')
        png = remove_screenshot_warning(png)
        if not png:
            continue
        image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        if image is not None:
            return image

    raise ScreenPeekError(f'Cannot load screencap, received {len(data)} bytes')


def encode_data_uri(image):
    """
    Args:
        image (np.ndarray): Image in BGR

    Returns:
        str: JPEG of the same resolution, as a data URI

    Raises:
        ScreenPeekError:
    """
    success, jpeg = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not success:
        raise ScreenPeekError('Cannot encode screencap to jpeg')
    return 'data:image/jpeg;base64,' + base64.b64encode(jpeg.tobytes()).decode('ascii')


def adb_screencap(serial):
    """
    Run `screencap` once on a device, through the adb server that Alas uses.
    It only opens one more shell on the device, a running Alas keeps its own connections.

    Args:
        serial (str):

    Returns:
        bytes:
    """
    from adbutils import AdbClient
    from module.device.method.utils import recv_all

    port = 5037
    env = os.environ.get('ANDROID_ADB_SERVER_PORT', None)
    if env is not None:
        try:
            port = int(env)
        except ValueError:
            pass
    client = AdbClient('127.0.0.1', port)
    if ':' in serial:
        # Network device, the adb server may not have it yet if scheduler never ran.
        # This is a no-op if already connected.
        # "connected to <serial>", "already connected to <serial>"
        message = client.connect(serial, timeout=10)
        if 'connected' not in message:
            raise ScreenPeekError(message)
    stream = client.device(serial).shell(['screencap', '-p'], stream=True, timeout=10)
    try:
        return recv_all(stream)
    finally:
        stream.close()


def screen_peek(serial, timeout=SCREEN_PEEK_TIMEOUT):
    """
    Take a picture of what the device shows now. Nothing is written to disk.

    Args:
        serial (str): `Emulator.Serial` of the instance
        timeout (int): Seconds to wait

    Returns:
        str: JPEG as a data URI

    Raises:
        ScreenPeekError: If failed or timeout
    """
    serial = str(serial).strip()
    if not serial or serial == 'auto':
        raise ScreenPeekError(f'No device to peek, serial="{serial}"')

    result = {}

    def run():
        try:
            image = decode_screencap(adb_screencap(serial))
            result['image'] = encode_data_uri(image)
        except Exception as e:
            result['error'] = e

    # adb calls have their own socket timeouts but a slow transfer may never hit them
    thread = threading.Thread(target=run, name='ScreenPeek', daemon=True)
    thread.start()
    thread.join(timeout)

    if 'image' in result:
        return result['image']
    elif 'error' in result:
        error = result['error']
        raise ScreenPeekError(f'{error.__class__.__name__}: {error}')
    else:
        raise ScreenPeekError(f'Timeout after {timeout}s')
