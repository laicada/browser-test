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
# Says itself what of it was blocked.
ADS_PAGE = '''<!doctype html><html lang="ru"><meta charset="utf-8"><title>Реклама</title>
<style>body{font:17px/1.7 Segoe UI,sans-serif;margin:40px 90px;background:#f4f1ea;color:#222}
.cookie-banner,.late{background:#c33;color:#fff;padding:14px;margin:8px 0}video{display:block;background:#999}</style>
<h1>Проверка блокировки</h1><ol id="out"></ol>
<aside class="cookie-banner">Мы используем cookie</aside><div id="late"></div>
<video id="film" autoplay muted playsinline width="160" height="90"></video>
<p><button id="open" style="font-size:20px;padding:14px 30px">Открыть рекламное окно</button></p>
<script>
window.say = (name, good, text) => { const li = document.createElement('li');
  li.textContent = `${good ? 'OK' : 'ПЛОХО'}: ${name}: ${text}`; li.style.color = good ? '#165' : '#b00';
  document.getElementById('out').append(li); };
const load = (name, src, wanted) => { const s = document.createElement('script'); s.src = src;
  s.onload = () => say(name, wanted, 'загрузился'); s.onerror = () => say(name, !wanted, 'не загрузился');
  document.head.append(s); };
load('рекламный скрипт', 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js', false);
load('слежка', 'https://www.google-analytics.com/analytics.js', false);
load('слежка Яндекса', 'https://mc.yandex.ru/metrika/tag.js', false);
load('обычный скрипт', 'https://code.jquery.com/jquery-3.7.1.min.js', true);
load('свой скрипт', '/own.js', true);
const hidden = selector => getComputedStyle(document.querySelector(selector)).display === 'none';
say('окно про cookie', hidden('.cookie-banner'), hidden('.cookie-banner') ? 'скрыто' : 'видно');
setTimeout(() => {
  document.getElementById('late').innerHTML = '<div id="cookie-banner" class="late">Поздний баннер</div>';
  requestAnimationFrame(() => say('поздний баннер', hidden('#cookie-banner'), hidden('#cookie-banner') ? 'скрыт' : 'виден'));
  Notification.requestPermission().then(p => say('уведомления', p === 'denied', p));
}, 700);
const frame = document.createElement('iframe'); frame.width = 200; frame.height = 40;
frame.srcdoc = `<script src="/own.js" onload="parent.say('свой скрипт во вложенной странице', true, 'загрузился')" onerror="parent.say('свой скрипт во вложенной странице', false, 'не загрузился')"><\\/script>`;
document.body.append(frame);
(async () => {
  const canvas = document.createElement('canvas'); canvas.width = 160; canvas.height = 90;
  const c = canvas.getContext('2d'); let n = 0;
  const timer = setInterval(() => { c.fillStyle = `hsl(${n * 20} 60% 50%)`; c.fillRect(0, 0, 160, 90); n++; }, 40);
  const recorder = new MediaRecorder(canvas.captureStream(25), {mimeType: 'video/webm'}); const parts = [];
  recorder.ondataavailable = e => parts.push(e.data);
  recorder.onstop = () => { clearInterval(timer); film.src = URL.createObjectURL(new Blob(parts, {type: 'video/webm'})); film.loop = true;
    setTimeout(() => say('видео до клика', film.paused, film.paused ? 'ждёт' : 'играет'), 900); };
  recorder.start(); setTimeout(() => recorder.stop(), 1000);
})();
document.getElementById('open').onclick = () => {
  const w = window.open('POPUP'); say('рекламное окно', !w, w ? 'открылось' : 'не открылось');
  setTimeout(() => say('видео после клика', !film.paused, film.paused ? 'стоит' : 'играет'), 900); };
</script></html>'''.replace('POPUP', 'https://hiasor.com/')
PAGES = {'Поля': 'seagreen', 'Маяк': 'steelblue', 'Кофе': 'sienna', 'Лес': 'darkolivegreen'}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith('/file'):
            # A file that takes about six seconds.
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Disposition', 'attachment; filename="notes.txt"')
            self.send_header('Content-Length', str(60 * 65536))
            self.end_headers()
            try:
                for _ in range(60):
                    self.wfile.write(b'text ' * 13107 + b'\n')
                    time.sleep(.1)
            except OSError:
                pass
            return
        if self.path.startswith(('/ads', '/own.js')):
            body = ADS_PAGE if self.path.startswith('/ads') else '/* own */'
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8'
                             if self.path.startswith('/ads') else 'text/javascript')
            self.end_headers()
            self.wfile.write(body.encode())
            return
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


def click_shield():
    """The first icon right of the address in the unfolded line."""
    line = ImageGrab.grab((300, 14, 715, 31)).convert('L')
    lit = [x for x in range(line.width)
           if max(line.crop((x, 0, x + 1, line.height)).getdata()) > 90]
    end = next((b for b, c in zip(lit, lit[1:]) if c - b > 9), lit[-1])
    print('shield at', 300 + lit[0], 300 + end, flush=True)
    pyautogui.click(300 + (lit[0] + end) // 2, 22)


def burst(name, action, count=16):
    """Pictures taken one right after another while something moves."""
    threading.Timer(.05, action).start()
    started = time.monotonic()
    frames = [(time.monotonic() - started, ImageGrab.grab()) for _ in range(count)]
    for moment, frame in frames:
        frame.crop((0, 0, 1100, 620)).save(FOLDER / f'{name}-{moment * 1000:04.0f}ms.png')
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
                          '--force-prefers-no-reduced-motion',
                          *sys.argv[3:], *options], stdout=log, stderr=log)

    # Lets the page that puts tabs to sleep open.
    profile = FOLDER.parent / 'look-profile'
    profile.mkdir(parents=True, exist_ok=True)
    (profile / 'Local State').write_text('{"internal_only_uis_enabled": true}')
    start('--window-position=0,0', '--window-size=1000,700', f'http://{site}/0')
    # The first page of a new profile may stay blank until it is reloaded.
    time.sleep(10)
    pyautogui.hotkey('f5')
    shot('01-site', 2)

    def key(*keys):
        pyautogui.hotkey(*keys)

    def forward():
        # With Alt held, pyautogui's arrow is a digit of the number pad.
        extended, up = 1, 2
        press = ctypes.windll.user32.keybd_event
        for code, flags in ((0x12, 0), (0x27, extended), (0x27, extended | up), (0x12, up)):
            press(code, 0, flags, 0)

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
    # New tab: the big ring in the middle, 40% down the page.
    burst('18-ring-flies-home', lambda: key('ctrl', 't'))
    shot('18-new-tab', 1.5)
    width, height = pyautogui.size()
    middle = (width // 2, 44 + round((height - 48 - 44) * .4))
    pyautogui.click(*middle)
    shot('18a-new-tab-line')
    pyautogui.click(100, 600)
    shot('18b-new-tab-clicked-outside')
    pyautogui.write('ma', interval=.1)
    shot('18c-new-tab-typing', 2)
    key('esc')
    shot('18d-new-tab-escape')
    burst('18e-new-tab-menu', lambda: pyautogui.click(*middle, button='right'))
    shot('18f-new-tab-menu')
    # The profile is the third one, right below the ring.
    pyautogui.click(middle[0], middle[1] + 165)
    shot('18fa-new-tab-profile', 2.5)
    key('esc')
    pyautogui.click(*middle, button='right')
    time.sleep(1)
    key('esc')
    time.sleep(.5)
    pyautogui.write(f'{site}/2', interval=.02)
    burst('18g-ring-flies-to-strip', lambda: key('enter'))
    shot('18h-arrived', 2)
    key('alt', 'left')
    time.sleep(1.5)
    pyautogui.write('ab', interval=.1)
    shot('18i-back-and-typing')
    key('esc')
    forward()
    shot('18j-forward', 2)
    key('ctrl', 'w')
    key('alt', 'f')
    shot('19-main-menu')
    key('esc')
    key('esc')
    pyautogui.click(600, 500)
    key('ctrl', 'd')
    shot('20-bookmark-bubble')
    key('enter')
    key('ctrl', 'l')
    shot('20a-favorites-on-page')
    pyautogui.click(600, 500)
    time.sleep(.5)
    pyautogui.scroll(-600)
    shot('20b-page-has-the-mouse-again')
    ring('right')
    time.sleep(1.2)
    pyautogui.click(26 + 250, 22 + 9)
    shot('21-history-from-menu', 2.5)
    key('ctrl', 'w')
    key('ctrl', 'l')
    pyautogui.write(f'{site}/file', interval=.02)
    burst('24-downloads-ring-appears', lambda: key('enter'))
    shot('24a-downloading', 1.5)
    time.sleep(3)
    burst('24b-downloads-ring-leaves', lambda: None, count=70)
    shot('24c-downloaded', 2)
    key('ctrl', 'j')
    shot('24d-downloads-page', 2)
    # The settings, from the menu of the ring.
    key('ctrl', '1')
    pyautogui.click(600, 500)
    ring('right')
    time.sleep(1.2)
    pyautogui.click(26 + 140, 22 + 207)
    shot('26-profile-from-menu', 2.5)
    key('esc')
    ring('right')
    time.sleep(1.2)
    pyautogui.click(26 + 26, 22 + 249)
    shot('26a-settings', 3)
    pyautogui.click(80, 400)
    key('tab')
    key('right')
    shot('26b-settings-white', 2)
    key('left')
    key('tab')
    for _ in range(8):
        key('right')
    key('tab')
    key('space')
    shot('26c-settings-light', 1)
    pyautogui.scroll(-900)
    shot('26d-settings-end')
    key('ctrl', '1')
    shot('26e-light-of-the-site', 2)
    key('ctrl', 'l')
    shot('26f-line-of-the-site')
    pyautogui.click(600, 500)
    pyautogui.rightClick(600, 500)
    shot('27-page-menu')
    pyautogui.move(30, 60)
    shot('27a-page-menu-hovered', .5)
    key('esc')
    pyautogui.doubleClick(200, 400)
    pyautogui.rightClick(200, 400)
    shot('27b-selection-menu')
    key('esc')
    pyautogui.rightClick(110, 22)
    shot('27c-tab-menu')
    key('esc')
    # Ads. The lists have rules for sites with a name, not for bare addresses.
    named = f'zentrix.localhost:{server.server_port}'
    key('ctrl', 't')
    time.sleep(1)
    pyautogui.write(f'{named}/ads', interval=.02)
    key('enter')
    shot('28-ads-page', 5)
    pyautogui.press('tab')
    pyautogui.press('space')
    shot('28a-ads-page-clicked', 2)
    key('ctrl', 'l')
    shot('28b-shield')
    click_shield()
    shot('28c-allowed-on-this-site', 6)
    key('ctrl', 'l')
    shot('28d-shield-off')
    click_shield()
    time.sleep(3)
    for name, address in (('29-youtube', 'https://www.youtube.com/watch?v=aqz-KE-bpKQ'),
                          ('29a-search', 'https://www.google.com/search?q=buy+laptop&hl=en'),
                          ('29b-news', 'https://www.dailymail.co.uk/')):
        key('ctrl', 'l')
        pyautogui.write(address, interval=.01)
        key('enter')
        shot(name, 14)
    key('ctrl', 'w')
    # Puts three tabs to sleep.
    key('ctrl', 'l')
    pyautogui.write('chrome://discards', interval=.02)
    key('enter')
    time.sleep(3)
    # Finding the link scrolls the wide table to it.
    key('ctrl', 'f')
    pyautogui.write('[Proactive', interval=.02)
    time.sleep(1)
    key('esc')
    for row in range(1, 4):
        pyautogui.click(971, 215 + 75 * row)
        time.sleep(2)
    shot('25-sleeping-tabs', 2)
    key('ctrl', '2')
    shot('25a-tab-awake', 2)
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
