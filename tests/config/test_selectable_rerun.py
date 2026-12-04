import pytest

from module.config.config_updater import ConfigUpdater
from module.config.server import to_package

RERUN = 'event_20250227_cn'
LATEST = 'event_20261022_cn'


def updated_event(server, task, event):
    old = {
        'Alas': {'Emulator': {'PackageName': to_package(server)}},
        task: {'Campaign': {'Event': event}},
    }
    return ConfigUpdater().config_update(old)[task]['Campaign']['Event']


@pytest.mark.parametrize('task', ['EventA', 'EventD'])
def test_jp_keeps_the_selectable_rerun(task):
    assert updated_event('jp', task, RERUN) == RERUN


@pytest.mark.parametrize('task', ['EventA', 'EventD'])
def test_jp_moves_an_ended_event_to_the_selectable_rerun(task):
    assert updated_event('jp', task, 'event_20250724_cn') == RERUN


@pytest.mark.parametrize('server', ['cn', 'en', 'tw'])
def test_other_servers_keep_their_latest_event(server):
    assert updated_event(server, 'EventA', LATEST) == LATEST


@pytest.mark.parametrize('server', ['cn', 'en', 'tw'])
def test_other_servers_move_the_rerun_to_their_latest_event(server):
    assert updated_event(server, 'EventA', RERUN) == LATEST
