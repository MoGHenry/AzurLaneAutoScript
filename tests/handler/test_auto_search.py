from module.handler.fast_forward import AUTO_SEARCH, FastForwardHandler
from module.testing.screenshot import image


# [JP] The selectable rerun of event_20250227 has the HANDOVER (作戦委任) button on its map preparation, and its
# Auto Search title sits on a darker panel than on other maps.
@image('handler/auto_search/event_20250227_b1_prep_jp.png', server='jp')
def test_auto_search_on_is_read_on_the_rerun_map_preparation(main: FastForwardHandler):
    assert AUTO_SEARCH.get(main=main) == 'on'
