"""
Recognition on the mail storage page, from JP screenshots of #44.

The task is built with object.__new__ and a device that only holds the screenshot,
so no config or emulator is needed.
"""
import os
from types import SimpleNamespace

import pytest

import module.config.server as server
from module.base.utils import load_image
from module.mail_storage.mail_storage import MailStorage
from module.ui_white.assets import POPUP_CONFIRM_WHITE

FOLDER = os.path.join(os.path.dirname(__file__), 'screenshots')


@pytest.fixture(autouse=True)
def server_jp():
    # Importing module.ui names POPUP_CONFIRM_WHITE, which caches its file of the server at that time.
    # Alas sets the server before it imports a task, a test has to release the button instead.
    previous = server.server
    server.server = 'jp'
    POPUP_CONFIRM_WHITE.resource_release()
    yield
    server.server = previous
    POPUP_CONFIRM_WHITE.resource_release()


def on_screenshot(file):
    task = object.__new__(MailStorage)
    task.device = SimpleNamespace(
        image=load_image(os.path.join(FOLDER, file)),
        stuck_record_add=lambda button: None,
    )
    task.interval_timer = {}
    return task


@pytest.mark.parametrize('file, expected', [
    pytest.param('04_storage.png', True, id='storage'),
    pytest.param('11_set_1_1.png', True, id='storage_with_input'),
    pytest.param('03_mail.png', False, id='mail'),
    pytest.param('12_after_confirm_1s.png', False, id='info_popup'),
])
def test_is_in_storage(file, expected):
    assert on_screenshot(file).is_in_storage() is expected


@pytest.mark.parametrize('file, enabled, disabled', [
    pytest.param('11_set_1_1.png', True, False, id='blue'),
    pytest.param('04_storage.png', False, True, id='grey'),
    pytest.param('12_after_confirm_1s.png', False, False, id='under_popup'),
    pytest.param('03_mail.png', False, False, id='mail'),
])
def test_withdraw_button(file, enabled, disabled):
    task = on_screenshot(file)
    assert task.is_withdraw_enabled() is enabled
    assert task.is_withdraw_disabled() is disabled


@pytest.mark.parametrize('file, expected', [
    pytest.param('12_after_confirm_1s.png', True, id='info_popup'),
    pytest.param('11_set_1_1.png', False, id='storage'),
    pytest.param('03_mail.png', False, id='mail'),
])
def test_is_info_popup(file, expected):
    assert on_screenshot(file).is_info_popup() is expected


@pytest.mark.parametrize('file', ['04_storage.png', '11_set_1_1.png'])
def test_read_header(file):
    assert on_screenshot(file).read_header() == {'Oil': 2742, 'Coin': 44704}
