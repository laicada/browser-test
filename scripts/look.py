"""Uses the built browser like a person would and saves pictures of its window."""

import base64
import ctypes
import io
import subprocess
import sys
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ctypes.windll.shcore.SetProcessDpiAwareness(2)

import pyautogui  # noqa: E402
from PIL import Image, ImageGrab  # noqa: E402

pyautogui.FAILSAFE = False
CHROME, FOLDER = Path(sys.argv[1]), Path(sys.argv[2])
# Middle of the ring in the window, see zentrix_style.h.
RING = (26, 22)
SLOW_SECONDS = 6

PAGE = '''<!doctype html><html lang="ru"><meta charset="utf-8"><title>{title}</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'>
<circle cx='8' cy='8' r='7' fill='{color}'/></svg>">
<style>body{{font:17px/1.6 Segoe UI,sans-serif;margin:0;background:#f4f1ea;color:#222}}
header{{background:{color};color:#fff;padding:60px 90px;font-size:42px}}main{{padding:30px 90px;max-width:700px}}</style>
<header>{title}</header><main><p>{text}</p><p>{text}</p><p>{text}</p></main></html>'''
PAGES = {'Поля': 'seagreen', 'Маяк': 'steelblue', 'Кофе': 'sienna', 'Лес': 'darkolivegreen'}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        number = int(self.path.strip('/')) if self.path.strip('/').isdigit() else 0
        if self.path.startswith('/slow'):
            time.sleep(SLOW_SECONDS)
        title = list(PAGES)[number % len(PAGES)]
        body = PAGE.format(title=title, color=PAGES[title],
                           text='Обычный текст страницы, чтобы было видно, как она выглядит. ' * 4)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        try:
            self.wfile.write(body.encode())
        except OSError:
            pass

    def log_message(self, *args):
        pass


def shot(name, wait=1.2):
    time.sleep(wait)
    ImageGrab.grab().save(FOLDER / f'{name}.png')
    print(name, flush=True)


def burst(name, action, count=16):
    """Pictures taken one right after another while something moves."""
    threading.Timer(.05, action).start()
    started = time.monotonic()
    frames = [(time.monotonic() - started, ImageGrab.grab()) for _ in range(count)]
    for moment, frame in frames:
        frame.crop((0, 0, 1100, 460)).save(FOLDER / f'{name}-{moment * 1000:04.0f}ms.png')
    print(name, flush=True)


def print_pictures():
    """Puts small copies into the log, for those who can read only that."""
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, 'w') as archive:
        for path in sorted(FOLDER.glob('*.png')):
            picture = io.BytesIO()
            Image.open(path).convert('RGB').save(picture, 'WEBP', quality=70)
            archive.writestr(f'{path.stem}.webp', picture.getvalue())
    text = base64.b64encode(packed.getvalue()).decode()
    print('PICTURES BEGIN')
    for start in range(0, len(text), 4000):
        print(text[start:start + 4000])
    print('PICTURES END', flush=True)


def main():
    FOLDER.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f'127.0.0.1:{server.server_port}'
    print('Screen', pyautogui.size(), flush=True)
    log = (FOLDER / 'browser.log').open('wb')

    def start(*options):
        subprocess.Popen([str(CHROME), f'--user-data-dir={FOLDER.parent / "look-profile"}',
                          '--no-first-run', '--no-default-browser-check', '--lang=ru',
                          '--enable-logging=stderr',
                          # These machines have animations turned off.
                          '--force-prefers-no-reduced-motion', *options], stdout=log, stderr=log)

    start('--window-position=0,0', '--window-size=1000,700', f'http://{site}/0')
    # The first page of a new profile may stay blank until it is reloaded.
    time.sleep(10)
    pyautogui.hotkey('f5')
    shot('01-site', 2)

    def key(*keys):
        pyautogui.hotkey(*keys)

    def ring(button='left'):
        # The frame of a window that is not maximized is a few points wide.
        pyautogui.click(RING[0], RING[1], button=button)

    key('win', 'up')
    pyautogui.moveTo(600, 500)
    shot('02-maximized')
    pyautogui.moveTo(*RING)
    shot('03-ring-hovered', .5)
    burst('04-unfolding', ring)
    shot('05-unfolded')
    pyautogui.write('127', interval=.08)
    shot('06-typing')
    key('esc')
    shot('07-folded-by-escape')
    key('ctrl', 'l')
    shot('08-unfolded-by-keys')
    pyautogui.click(600, 500)
    shot('09-folded-by-click')
    burst('10-menu', lambda: ring('right'))
    shot('11-menu')
    key('esc')
    shot('12-menu-closed')
    for number in range(1, 6):
        start(f'http://{site}/{number}')
        time.sleep(1.5)
    pyautogui.moveTo(600, 500)
    shot('13-tabs')
    burst('14-light-moves', lambda: key('ctrl', '1'))
    key('ctrl', 'l')
    pyautogui.write(f'{site}/slow\n', interval=.02)
    shot('15-loading', 1.5)
    shot('16-loading-later', .3)
    time.sleep(SLOW_SECONDS)
    key('ctrl', 'f')
    shot('17-find')
    key('esc')
    key('ctrl', 't')
    shot('18-new-tab', 2.5)
    key('ctrl', 'w')
    key('alt', 'f')
    shot('19-main-menu')
    key('esc')
    key('esc')
    pyautogui.click(600, 500)
    key('ctrl', 'd')
    shot('20-bookmark-bubble')
    key('esc')
    pyautogui.click(600, 500)
    ring('right')
    time.sleep(1.2)
    pyautogui.click(26 + 216, 22 + 11)
    shot('21-history-from-menu', 2.5)
    for number in range(30):
        key('ctrl', 't')
    shot('22-many-tabs', 3)
    key('f11')
    shot('23-full-screen', 2)
    key('f11')
    running = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq chrome.exe'],
                             capture_output=True, text=True).stdout
    print('Still running:', 'chrome.exe' in running, flush=True)
    subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)
    if 'chrome.exe' not in running:
        raise SystemExit('The browser crashed')


try:
    main()
finally:
    print_pictures()
