# In-game smoke test, run by scripts/smoke-ingame.sh inside the alas:py37 container, from a worktree's top.
# Writes config/smoke.json from the template, connects, times N screenshots, lists the known pages on screen
# (no taps), then, given a page name, goes there and back to page_main (taps). Last frame: log/smoke_last.png.
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.getcwd())

SERIAL, METHOD, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
GOTO = sys.argv[4] if len(sys.argv) > 4 else ''
PACKAGE = os.environ.get('PACKAGE', 'com.YoStarJP.AzurLane')

shutil.copy('config/template.json', 'config/smoke.json')
with open('config/smoke.json', encoding='utf-8') as f:
    data = json.load(f)
emu = data['Alas']['Emulator']
emu['Serial'] = SERIAL
emu['PackageName'] = PACKAGE
emu['ScreenshotMethod'] = METHOD
emu['ControlMethod'] = 'uiautomator2'
with open('config/smoke.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, indent=2, ensure_ascii=False)

from module.config.config import AzurLaneConfig
from module.device.device import Device
from module.ui import page as pages
from module.ui.page import Page
from module.ui.ui import UI

config = AzurLaneConfig('smoke', task='Alas')
device = Device(config)

times = []
for _ in range(N):
    t = time.time()
    device.screenshot()
    times.append(time.time() - t)
print('SCREENSHOT %s: %s' % (METHOD, ' '.join('%.2f' % x for x in times)))

ui = UI(config, device=device)
found = [p.name for p in Page.iter_pages() if p.check_button is not None and ui.ui_page_appear(p)]
print('PAGES %s' % (found or 'none of the known pages'))

if GOTO:
    for dest in (getattr(pages, GOTO), pages.page_main):
        t = time.time()
        ui.ui_goto(dest)
        print('GOTO %s in %.1fs' % (dest.name, time.time() - t))
device.image_save('log/smoke_last.png')
