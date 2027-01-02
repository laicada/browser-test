"""Uses the built browser like a person would and saves pictures of its window."""

import base64
import ctypes
import faulthandler
import glob
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ctypes.windll.shcore.SetProcessDpiAwareness(2)

import pyautogui  # noqa: E402
from PIL import Image, ImageGrab  # noqa: E402

pyautogui.FAILSAFE = False
CHROME, FOLDER = Path(sys.argv[1]), Path(sys.argv[2])
INSTALLER = CHROME.parent.parent / 'mini_installer.exe'
# Middle of the ring in the window, see zentrix_style.h.
RING = (26, 22)
# What the middle of its menu shows begins there, from the ring.
SUMMARY = (30, 66)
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


FILM = b'''<!doctype html><title>Film</title>
<body style="background:#fff"><canvas id=c width=640 height=360></canvas><video id=v loop controls></video>
<script>
const p = c.getContext('2d'); let n = 0;
setInterval(() => { p.fillStyle = '#134'; p.fillRect(0, 0, 640, 360); p.fillStyle = '#fc6';
  p.beginPath(); p.arc(320 + 200 * Math.cos(n / 20), 180, 60, 0, 7); p.fill(); n++; }, 40);
onclick = () => {
  onclick = null;
  const audio = new AudioContext(), tone = audio.createOscillator(), out = audio.createMediaStreamDestination();
  tone.connect(out); tone.start();
  const film = new MediaRecorder(new MediaStream([...c.captureStream(25).getTracks(), ...out.stream.getTracks()]));
  const parts = [];
  film.ondataavailable = e => parts.push(e.data);
  film.onstop = () => { c.remove(); v.src = URL.createObjectURL(new Blob(parts, {type: film.mimeType})); v.play(); };
  film.start(); setTimeout(() => film.stop(), 6000);
};
</script>'''


# Blocks to remove, and a link to look at.
PARTS = '''<!doctype html><html lang="ru"><meta charset="utf-8"><title>Parts</title>
<style>body{font:20px Segoe UI,sans-serif;margin:0;background:#f4f1ea;color:#222}
h1,p{margin:20px 60px}.shorts,.promo{margin:20px 60px;padding:30px;height:160px;color:#fff;background:#a33}.promo{background:#373}
a{font-size:30px}</style><h1>Blocks</h1><p><a href="/1">A link to another page</a></p>
<section class="shorts" id="shorts"><h2>Shorts</h2></section>
<section class="promo" id="promo"><h2>Our app</h2></section><p>The end of the page</p></html>'''


MEDIA = Path(__file__).parent / 'media'

# Plays a picture with a tone of 1000 Hz in several formats and tells what came
# out. The WebM has always worked and shows that the page itself is right.
CODECS = """<!doctype html><meta charset=utf-8><title>Codecs</title>
<body style="background:#123;color:#fff;font:15px monospace"><pre id=out style="white-space:pre-wrap;overflow-wrap:anywhere"></pre><script>
const pieces = 'video/mp4; codecs="avc1.64000c, mp4a.40.2"';
const say = text => out.textContent += text + '\\n';
const wait = ms => new Promise(done => setTimeout(done, ms));
const context = new AudioContext();
async function listen(name, setUp, from = 0) {
  const video = document.createElement('video');
  video.width = 240; document.body.append(video);
  const ear = new AnalyserNode(context, {fftSize: 8192, smoothingTimeConstant: 0});
  try {
    await setUp(video);
    video.currentTime = from;
    context.createMediaElementSource(video).connect(ear).connect(context.destination);
    await Promise.race([video.play(), wait(5000).then(() => { throw Error('does not start') })]);
    await wait(1500);
    const bins = new Float32Array(ear.frequencyBinCount); ear.getFloatFrequencyData(bins);
    const top = bins.indexOf(Math.max(...bins)), tone = Math.round(top * context.sampleRate / ear.fftSize);
    const wave = new Float32Array(ear.fftSize); ear.getFloatTimeDomainData(wave);
    const loud = Math.max(...wave), frames = video.getVideoPlaybackQuality().totalVideoFrames;
    const good = Math.abs(tone - 1000) < 15 && loud > .02 && video.currentTime > from + 1;
    say(`${good ? 'GOOD' : 'BAD '} ${name}: at ${video.currentTime.toFixed(2)} s, ${frames} frames, tone ${tone} Hz, loud ${loud.toFixed(3)}`);
    await Promise.race([new Promise(done => video.onended = done), wait(6000)]);
    say(`     ended ${video.ended} at ${video.currentTime.toFixed(2)} of ${video.duration.toFixed(2)} s`);
  } catch (error) {
    say(`BAD  ${name}: ${error.message} ${video.error ? video.error.message : ''}`);
  }
  video.pause();
}
const file = name => async video => { video.src = '/media/' + name; };
const source = async video => {
  const media = new MediaSource();
  video.src = URL.createObjectURL(media);
  await new Promise(done => media.onsourceopen = done);
  const buffer = media.addSourceBuffer(pieces);
  buffer.appendBuffer(await (await fetch('/media/pieces.mp4')).arrayBuffer());
  await new Promise(done => buffer.onupdateend = done);
  media.endOfStream();
};
(async () => {
  await context.resume();
  say('H.264 + AAC: ' + MediaSource.isTypeSupported(pieces));
  await listen('WebM', file('plain.webm'));
  await listen('MP4', file('plain.mp4'));
  await listen('MP4 from 2 s', file('plain.mp4'), 2);
  await listen('MP4 in pieces', source);
  await listen('AAC alone', file('sound.aac'));
  await listen('HE-AAC', file('he.m4a'));
  await listen('HE-AAC v2', file('he2.m4a'));
  await listen('HE-AAC alone', file('he.aac'));
  await listen('HE-AAC not named', file('he-hidden.m4a'));
  await listen('MP4, sound 5.1', file('six.mp4'));
  await listen('MP4, sound 96 kHz', file('fast.mp4'));
  say('DONE');
})();
</script>"""


class Site(BaseHTTPRequestHandler):
    ticks = []
    asked = []

    def do_GET(self):
        if self.path[1:].isdigit():
            self.asked.append(self.path)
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
        if self.path.startswith('/tick'):
            self.ticks.append(time.monotonic())
            self.answer('text/plain', b'ok')
            return
        if self.path.startswith('/wav'):
            # Forty seconds of a quiet tone.
            size = 40 * 8000
            head = (b'RIFF' + (36 + size).to_bytes(4, 'little') + b'WAVEfmt ' +
                    (16).to_bytes(4, 'little') + (1).to_bytes(2, 'little') * 2 +
                    (8000).to_bytes(4, 'little') * 2 + (1).to_bytes(2, 'little') +
                    (8).to_bytes(2, 'little') + b'data' + size.to_bytes(4, 'little'))
            body = head + bytes(128 + (8 if i % 20 < 10 else -8) for i in range(size))
            self.answer_in_parts('audio/wav', body)
            return
        if self.path.startswith('/media/'):
            file = MEDIA / Path(self.path).name
            kind = {'.mp4': 'video/mp4', '.webm': 'video/webm', '.aac': 'audio/aac', '.m4a': 'audio/mp4'}[file.suffix]
            self.answer_in_parts(kind, file.read_bytes())
            return
        if self.path.startswith('/parts'):
            self.answer('text/html; charset=utf-8', PARTS.encode())
            return
        if self.path.startswith('/codecs'):
            self.answer('text/html; charset=utf-8', CODECS.encode())
            return
        if self.path.startswith('/cover'):
            # Wider than high, so that the middle has to be cut out.
            picture = Image.linear_gradient('L').resize((480, 270))
            picture = Image.merge('RGB', (picture, picture.point(lambda v: v // 3),
                                          picture.point(lambda v: 160 - v // 2)))
            picture.paste((255, 220, 200), (260, 60, 320, 120))
            data = io.BytesIO()
            picture.save(data, 'PNG')
            self.answer('image/png', data.getvalue())
            return
        if self.path.startswith('/tune'):
            # A long name, no picture and no name at all, or no end.
            self.answer('text/html; charset=utf-8', """<!doctype html><meta charset=utf-8>
<title>Tune page</title><body style="background:#123;color:#fff;font:40px sans-serif">Click to play
<audio id=a src=/wav loop></audio><script>
const kind = location.search.slice(1), session = navigator.mediaSession;
onclick = async () => {
  await a.play();
  if (kind == 'live') session.setPositionState({duration: Infinity, playbackRate: 1, position: 0});
};
if (kind == 'long') session.metadata = new MediaMetadata({
  title: 'Симфония номер девять ре минор, часть четвёртая, запись с концерта', artist: 'Большой оркестр',
  artwork: [{src: '/cover.png', sizes: '480x270', type: 'image/png'}]});
if (kind == 'live') session.metadata = new MediaMetadata({title: 'Радио', artist: 'Прямой эфир'});
</script>""".encode())
            return
        if self.path.startswith('/whole'):
            # Takes the whole screen, as a player does.
            body = '''<!doctype html><meta charset=utf-8><title>Whole</title>
<body style="margin:0;height:100vh;box-sizing:border-box;border:12px solid #e33;background:#226;color:#fff;font:40px sans-serif">
All four red edges must be seen<script>
onclick = () => document.documentElement.requestFullscreen();
</script>'''
            self.answer('text/html', body.encode())
            return
        if self.path.startswith('/song'):
            body = """<!doctype html><meta charset=utf-8><title>Song</title>
<body style="background:#123;color:#fff;font:40px sans-serif">Click to play
<audio id=a src=/wav loop></audio><script>
onclick = () => a.play();
navigator.mediaSession.metadata = new MediaMetadata({title: 'Northern Light', artist: 'Test Band',
  artwork: [{src: '/cover.png', sizes: '480x270', type: 'image/png'}]});
navigator.mediaSession.setActionHandler('nexttrack', () => { a.currentTime = 0; });
</script>""".encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith('/film'):
            # Films six seconds of a moving circle with a tone, then plays that.
            self.answer('text/html; charset=utf-8', FILM)
            return
        if self.path.startswith('/busy'):
            self.answer('text/html', b'<title>Busy</title><script>setInterval(() => fetch("/tick?" + Math.random()), 500)</script>')
            return
        if self.path.startswith('/update.json'):
            data = INSTALLER.read_bytes()
            self.answer('application/json', json.dumps({
                'version': '999.0.0.0', 'size': len(data),
                'url': f'http://{self.headers["Host"]}/setup.exe',
                'sha256': hashlib.sha256(data).hexdigest()}).encode())
            return
        if self.path.startswith('/setup.exe'):
            print('The browser downloads its update', flush=True)
            self.answer('application/octet-stream', INSTALLER.read_bytes())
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

    def answer_in_parts(self, kind, body):
        # Only what can be asked for in parts can be wound.
        part = re.match(r'bytes=(\d+)-(\d*)', self.headers.get('Range', ''))
        if part:
            first, last = int(part[1]), min(int(part[2] or len(body)), len(body) - 1)
            self.send_response(206)
            self.send_header('Content-Range', f'bytes {first}-{last}/{len(body)}')
            body = body[first:last + 1]
        else:
            self.send_response(200)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass

    def answer(self, kind, body):
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class MemoryStatus(ctypes.Structure):
    _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong) for name in (
            'total', 'free', 'total_commit', 'free_commit', 'total_virtual',
            'free_virtual', 'extended')]


def free_memory():
    """Megabytes: of the machine, and of what may still be promised."""
    status = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status.free >> 20, status.free_commit >> 20


LAST_MARK = [time.monotonic(), 'start']


def mark(name):
    # Where it stands goes to the error output if the next one takes too long.
    faulthandler.dump_traceback_later(80, repeat=True)
    LAST_MARK[:] = time.monotonic(), name
    print(time.strftime('%H:%M:%S'), name, *free_memory(), flush=True)


def guard():
    """Ends it all with a report before the machine stops answering."""
    while True:
        time.sleep(2)
        free, commit = free_memory()
        quiet = time.monotonic() - LAST_MARK[0]
        # After a crash the next clicks would hit what lies under the browser,
        # such as the window of the program that runs this machine.
        crashed = [dump.name for dump in FOLDER.parent.glob('look-*/Crashpad/reports/*.dmp')]
        if free > 900 and commit > 2000 and quiet < 200 and not crashed:
            continue
        print(f'GUARD: {free} MB free, {commit} MB to promise, {quiet:.0f} s after {LAST_MARK[1]}',
              *crashed,
              flush=True)
        try:
            subprocess.run(['powershell', '-NoProfile', '-Command',
                            'Get-CimInstance Win32_Process | Sort-Object -Descending PrivatePageCount |'
                            ' Select-Object -First 12 | ForEach-Object { "{0} {1} MB {2} s {3}" -f $_.ProcessId,'
                            ' [int]($_.PrivatePageCount/1MB), [int]($_.UserModeTime/1e7),'
                            ' "$($_.CommandLine)".Substring(0, [Math]::Min(170, "$($_.CommandLine)".Length)) }'],
                           timeout=60)
        except subprocess.TimeoutExpired as error:
            print(error, flush=True)
        try:
            ImageGrab.grab().save(FOLDER / 'guard.png')
        except OSError as error:
            print(error)
        subprocess.run(['taskkill', '/F', '/IM', 'chrome.exe'], capture_output=True)
        try:
            print_pictures()
        finally:
            os._exit(1)


def shot(name, wait=1.2):
    time.sleep(wait)
    ImageGrab.grab().save(FOLDER / f'{name}.png')
    mark(name)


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
    mark(name)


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


def make_extensions(folder, profile):
    """Two extensions, both pinned: one with a window, one that only has a menu."""
    ids = []
    for name, popup in (('Magenta', True), ('Plain', False)):
        home = (folder / name).resolve()
        home.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (48, 48), 'magenta' if popup else 'orange').save(home / 'icon.png')
        action = {'default_icon': 'icon.png', 'default_title': name}
        if popup:
            action['default_popup'] = 'popup.html'
            (home / 'popup.html').write_text(
                '<body style="width:220px;font:16px sans-serif"><h3>Extension</h3>It works.')
        (home / 'manifest.json').write_text(json.dumps({
            'manifest_version': 3, 'name': name, 'version': '1',
            'icons': {'48': 'icon.png'}, 'action': action}))
        path = str(home)
        digest = hashlib.sha256((path[0].upper() + path[1:]).encode('utf-16-le')).hexdigest()[:32]
        ids.append(''.join(chr(ord('a') + int(c, 16)) for c in digest))
    (profile / 'Default').mkdir(parents=True, exist_ok=True)
    (profile / 'Default' / 'Preferences').write_text(
        json.dumps({'extensions': {'pinned_extensions': ids}}))
    return ','.join(str((folder / name).resolve()) for name in ('Magenta', 'Plain'))


def find_color(color, box):
    """The middle of what has this color in a part of the screen."""
    part = ImageGrab.grab(box).convert('RGB')
    spots = [(i % part.width, i // part.width) for i, pixel in enumerate(part.getdata())
             if all(abs(a - b) < 40 for a, b in zip(pixel, color))]
    if not spots:
        print('No such color', color, flush=True)
        return None
    return (box[0] + sum(x for x, _ in spots) // len(spots),
            box[1] + sum(y for _, y in spots) // len(spots))


def play():
    """A program that fills the screen, like a game."""
    code = ('import tkinter as t; w = t.Tk(); w.attributes("-fullscreen", True);'
            'w.configure(bg="navy"); w.after(300, w.focus_force); w.after(26000, w.destroy); w.mainloop()')
    Site.ticks.clear()
    time.sleep(6)
    before = len(Site.ticks)
    game = subprocess.Popen([sys.executable, '-c', code])
    time.sleep(2)
    pyautogui.click(500, 400)
    # It is noticed within five seconds.
    time.sleep(10)
    Site.ticks.clear()
    time.sleep(8)
    during = len(Site.ticks)
    ImageGrab.grab().save(FOLDER / '31-game.png')
    game.wait()
    Site.ticks.clear()
    time.sleep(6)
    print(f'Gaming mode: the page asked {before} times in 6 s before the game, {during} in 8 s '
          f'during it, {len(Site.ticks)} in 6 s after it', flush=True)


def wait_for(what, condition, seconds):
    started = time.monotonic()
    while time.monotonic() - started < seconds:
        if condition():
            print(f'{what}: {time.monotonic() - started:.0f} s', flush=True)
            return True
        time.sleep(.5)
    print(f'{what}: NOT in {seconds} s', flush=True)
    return False


def is_running(name):
    return name in subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {name}'],
                                  capture_output=True, text=True).stdout


def install(site, installer=INSTALLER):
    """The installer, the first launch and an update, like on a person's computer."""
    home = Path(os.environ['LOCALAPPDATA']) / 'Zentrix'
    installed = home / 'Application' / 'chrome.exe'
    work = pyautogui.size()
    # The window stands in the middle above the task bar and is 380 x 420.
    left, top = (work[0] - 380) // 2, (work[1] - 48 - 420) // 2
    # The first builds kept their data in the folder of Chromium.
    old = home.parent / 'Chromium' / 'User Data'
    for name in ('Zentrix Lists', 'Default'):
        (old / name).mkdir(parents=True, exist_ok=True)
    (old / 'Default' / 'kept.txt').write_text('kept')
    if installer != INSTALLER:
        marks = [{'type': 'url', 'id': str(10 + n), 'name': f'Mark {n}', 'url': f'https://example.com/{n}'}
                 for n in range(8)]
        folders = {name: {'type': 'folder', 'id': str(n + 1), 'name': name, 'children': []}
                   for n, name in enumerate(('bookmark_bar', 'other', 'synced'))}
        folders['bookmark_bar']['children'] = marks
        (old / 'Default' / 'Bookmarks').write_text(json.dumps({'version': 1, 'roots': folders}))
    setup = subprocess.Popen([str(installer), '--verbose-logging'])
    wait_for('The installer opens', lambda: is_running('setup.exe'), 60)
    shot('40-installer', 3)
    pyautogui.click(left + 190, top + 366)
    shot('40a-installer-settings', 1.5)
    pyautogui.click(left + 190, top + 366)
    time.sleep(1)
    pyautogui.click(left + 190, top + 311)
    shot('40b-installing', 1)
    shot('40c-installing', 4)
    for number in range(40):
        if setup.poll() is not None or is_running('chrome.exe'):
            break
        shot(f'40d-installing-{number:02}', .4)
    wait_for('The installer ends', lambda: setup.poll() is not None, 120)
    print('The installer returned', setup.poll(), 'installed:', installed.exists(), flush=True)
    log = Path(os.environ['TEMP']) / 'chromium_installer.log'
    if log.exists():
        print('INSTALLER LOG', log.read_text(errors='replace')[-5000:], flush=True)
    print('Old data moved:', (home / 'User Data' / 'Default' / 'kept.txt').exists(), flush=True)
    shot('41-first-launch', 4)
    for number in range(4):
        pyautogui.press('tab')
        pyautogui.press('enter')
        shot(f'41{"abcd"[number]}-first-launch', 2.5)
    # Closed as a person does it, or the next start offers to bring pages back.
    pyautogui.hotkey('ctrl', 'shift', 'w')
    time.sleep(4)
    subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)
    if not installed.exists():
        return
    time.sleep(2)
    subprocess.Popen([str(installed), '--lang=ru', '--force-prefers-no-reduced-motion',
                      f'--zentrix-update-from={site}/update.json', 'chrome://zentrix'])
    time.sleep(4)
    pyautogui.moveTo(500, 500)
    pyautogui.scroll(-2600)
    shot('42-updating', 1)
    new = installed.with_name('new_chrome.exe')
    print('Before:', sorted(p.name for p in installed.parent.glob('1*')), flush=True)
    wait_for('The update is there', new.exists, 180)
    shot('42a-updated', 4)
    print(sorted(p.name for p in installed.parent.iterdir()), flush=True)
    pyautogui.hotkey('ctrl', 'shift', 'w')
    wait_for('The new version replaces the old one', lambda: not new.exists(), 30)
    subprocess.Popen([str(installed), '--lang=ru'])
    pyautogui.sleep(4)
    pyautogui.hotkey('ctrl', 'l')
    pyautogui.write('chrome://version', interval=.03)
    pyautogui.hotkey('enter')
    shot('42b-after-the-update', 5)
    if installer != INSTALLER:
        pyautogui.hotkey('ctrl', 't')
        time.sleep(2)
        pyautogui.click(work[0] // 2, 44 + round((work[1] - 48 - 44) * .4))
        shot('42c-the-shortcuts-are-there', 2)
        pyautogui.hotkey('ctrl', 'shift', 'w')
        wait_for('The updated browser ends', lambda: not is_running('chrome.exe'), 20)
        data = home / 'User Data'
        marks = json.loads((data / 'Default' / 'Bookmarks').read_text(encoding='utf-8'))
        state = json.loads((data / 'Default' / 'Preferences').read_text(encoding='utf-8'))
        print('UPDATE: bookmarks', [m['name'] for m in marks['roots']['bookmark_bar']['children']],
              'kept file', (data / 'Default' / 'kept.txt').exists(),
              'exit', state.get('profile', {}).get('exit_type'),
              'crashes', [p.name for p in data.glob('Crashpad/reports/*.dmp')],
              'version', [p.name for p in installed.parent.glob('1*')], flush=True)
    subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)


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
    added = make_extensions(FOLDER.parent / 'look-extensions', profile)
    start(f'--load-extension={added}',
          '--disable-features=DisableLoadExtensionCommandLineSwitch',
          '--enable-features=CPUMeasurementInFreezingPolicy:freezing_visible_protection_time/2s',
          '--window-position=0,0', '--window-size=1000,700', f'http://{site}/0')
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
    key('ctrl', 'a')
    pyautogui.write('20% of 500', interval=.05)
    shot('18ca-sum', 2)
    key('ctrl', 'a')
    pyautogui.write('settin', interval=.05)
    shot('18cb-page-of-browser', 2)
    key('esc')
    shot('18d-new-tab-escape')
    burst('18e-new-tab-menu', lambda: pyautogui.click(*middle, button='right'))
    shot('18f-new-tab-menu')
    # The rooms are right below the ring.
    pyautogui.click(middle[0] + 55, middle[1] + 178)
    shot('18fa-new-tab-rooms', 2.5)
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
    pyautogui.click(26 + 387, 22 + 20)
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
    pyautogui.click(26 + 197, 22 + 334)
    shot('26-profile-from-menu', 2.5)
    key('esc')
    ring('right')
    time.sleep(1.2)
    pyautogui.click(26 + 94, 22 + 376)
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
    # The picture of the whole page: the fifth row of the menu.
    pyautogui.rightClick(600, 250)
    time.sleep(1)
    pyautogui.click(660, 413)
    shot('27aa-page-shot-taken', 4)
    for file in glob.glob(os.path.expanduser('~/Downloads/*.png')):
        print('Page shot', ascii(os.path.basename(file)), os.path.getsize(file), flush=True)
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
    # Extensions right of the tabs.
    strip = (500, 0, 1000, 44)
    shot('30-extensions')
    spot = find_color((255, 0, 255), strip)
    if spot:
        pyautogui.click(*spot)
        shot('30a-extension-window', 2)
        key('esc')
        pyautogui.rightClick(*spot)
        shot('30b-extension-menu')
        key('esc')
    start(f'http://{site}/busy')
    time.sleep(2)
    key('ctrl', '1')
    play()
    key('ctrl', 'l')
    pyautogui.write('bus', interval=.1)
    shot('32-open-tab-found', 2)
    key('esc')
    # A second room with two pages, and back. The line folds first.
    time.sleep(1)
    ring('right')
    shot('35-menu-with-rooms')
    # The items lie on a circle around the ring.
    pyautogui.click(RING[0] + 275, RING[1] + 274)
    shot('35a-rooms')
    key('esc')
    key('esc')
    time.sleep(1)
    ring('right')
    time.sleep(1)
    for step in range(4):
        key('down')
    key('enter')
    time.sleep(.6)
    shot('35c-rooms-from-keyboard', .4)
    key('down')
    key('enter')
    time.sleep(.5)
    pyautogui.write('Games', interval=.05)
    shot('35d-room-name', .4)
    key('enter')
    shot('35e-new-room', 2)
    pyautogui.write(f'{site}/3', interval=.02)
    key('enter')
    time.sleep(2)
    key('ctrl', 't')
    pyautogui.write(f'{site}/2', interval=.02)
    key('enter')
    shot('35f-room-with-tabs', 2)
    pyautogui.click(180, 22, button='right')
    shot('35g-move-to-room')
    key('esc')
    burst('35h-switch', lambda: key('ctrl', 'shift', '1'))
    shot('35i-first-room', 2)
    key('ctrl', 'shift', '2')
    shot('35j-second-room', 2)
    # Music goes on in the other room, the menu has its buttons.
    key('ctrl', 't')
    pyautogui.write(f'{site}/song', interval=.02)
    key('enter')
    time.sleep(2)
    pyautogui.click(600, 500)
    time.sleep(1)
    key('ctrl', 'shift', '1')
    time.sleep(2)
    ring('right')
    shot('36-player', 2.5)
    # A quarter of the way round its ring.
    pyautogui.click(RING[0] + 111 + 59, RING[1] + 120)
    shot('36b-player-wound', 1.5)
    key('esc')
    key('ctrl', 't')
    time.sleep(2)
    pyautogui.click(*middle, button='right')
    shot('36c-player-on-new-tab', 2.5)
    key('esc')
    key('ctrl', 'w')
    key('ctrl', '1')
    time.sleep(1)
    ring('middle')
    time.sleep(1)
    ring('right')
    shot('36a-player-paused', 1.5)
    key('esc')
    time.sleep(1)
    # A video with sound goes on in a small window when its tab is left.
    key('ctrl', 't')
    pyautogui.write(f'{site}/film', interval=.02)
    key('enter')
    time.sleep(2)
    pyautogui.click(600, 600)
    shot('37-film', 10)
    key('ctrl', '1')
    shot('37a-film-in-small-window', 3)
    key('ctrl', '9')
    shot('37b-film-back', 3)
    key('ctrl', 'w')
    time.sleep(1)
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
    # A new tab keeps its ring in full screen.
    key('f11')
    shot('23-full-screen-new-tab', 2)
    key('ctrl', '2')
    pyautogui.moveTo(700, 500)
    shot('23a-full-screen-page', 2)
    pyautogui.moveTo(700, 0)
    shot('23b-full-screen-with-tabs', 1)
    pyautogui.moveTo(700, 500)
    shot('23c-full-screen-tabs-left', 1)
    key('ctrl', 'l')
    shot('23d-full-screen-line', 1)
    key('esc')
    shot('23e-full-screen-line-closed', 1)
    # A page takes the screen while the tabs are out: they have to go.
    key('ctrl', 'l')
    pyautogui.write(f'{site}/whole', interval=.02)
    key('enter')
    time.sleep(2)
    pyautogui.moveTo(700, 0)
    time.sleep(1)
    pyautogui.click(700, 60)
    pyautogui.moveTo(700, 0)
    shot('23ea-page-has-the-screen', 5)
    key('esc')
    shot('23eb-back-in-full-screen', 2)
    # The middle one of the three window buttons leads out.
    pyautogui.moveTo(700, 0)
    time.sleep(1)
    pyautogui.click(pyautogui.size().width - 70, 14)
    shot('23f-after-full-screen', 2)
    # Closing the window has to end the browser, and both rooms come back.
    key('ctrl', 'shift', 'w')
    time.sleep(6)
    running = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq chrome.exe'],
                             capture_output=True, text=True).stdout
    print('Ended after closing:', 'chrome.exe' not in running, flush=True)
    subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)
    start()
    shot('35k-rooms-after-restart', 8)
    key('ctrl', 'shift', '2')
    shot('35l-second-room-after-restart', 3)
    running = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq chrome.exe'],
                             capture_output=True, text=True).stdout
    print('Still running:', 'chrome.exe' in running, flush=True)
    subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)
    # A screen with larger letters, and a private window.
    subprocess.Popen([str(CHROME), f'--user-data-dir={FOLDER.parent / "look-large"}',
                      '--no-first-run', '--no-default-browser-check', '--lang=ru',
                      '--force-prefers-no-reduced-motion', '--force-device-scale-factor=1.5',
                      '--start-maximized', f'http://{site}/1', *sys.argv[3:]],
                     stdout=log, stderr=log)
    shot('33-large', 8)
    key('ctrl', 'l')
    shot('33a-large-line')
    key('esc')
    pyautogui.click(39, 33, button='right')
    shot('33b-large-menu')
    key('esc')
    key('ctrl', 't')
    shot('33c-large-new-tab', 2)
    key('ctrl', 'shift', 'n')
    shot('34-private', 3)
    pyautogui.write(f'{site}/2', interval=.02)
    key('enter')
    time.sleep(2)
    key('ctrl', 'l')
    shot('34a-private-line')
    subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)
    if INSTALLER.exists():
        try:
            install(f'http://{site}')
        except Exception as error:  # The other pictures are worth keeping.
            print('The installer scenes failed:', repr(error), flush=True)
    if 'chrome.exe' not in running:
        raise SystemExit('The browser crashed')


SITES = ('https://www.independent.co.uk/', 'https://www.dailymail.com/ushome/index.html',
         'https://www.dailymail.co.uk/', 'https://www.dailymail.com/ushome/index.html',
         'http://cnn.com/', 'https://www.theguardian.com/', 'https://www.mirror.co.uk/',
         'https://www.gismeteo.ru/', 'https://sinoptik.ua/')


def look_at_sites():
    """Real sites with ads, and every address that they still load."""
    for number, address in enumerate(SITES):
        name = address.split('/')[2]
        net = FOLDER.parent / f'net-{number}.json'
        subprocess.Popen([str(CHROME), f'--user-data-dir={FOLDER.parent / "look-sites"}',
                          '--no-first-run', '--no-default-browser-check', '--lang=ru',
                          '--start-maximized', f'--log-net-log={net}', address],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shot(f'50-site-{number}-{name}', 14 if number else 25)
        pyautogui.moveTo(500, 400)
        for _ in range(3):
            pyautogui.scroll(-900)
            time.sleep(1.5)
        shot(f'50-site-{number}-{name}-lower', 3)
        subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)
        time.sleep(1.5)
        found = dict.fromkeys(re.findall(r'"url":"(https?://[^"]{1,170})',
                                         net.read_text(errors='replace')))
        hosts = {}
        for url in found:
            hosts.setdefault(url.split('/')[2], []).append(url)
        print('SITE', name, len(found), flush=True)
        for host, urls in sorted(hosts.items()):
            print('  HOST', host, len(urls), *urls[:6 if name.split('.')[-3 if name.endswith('.uk') else -2] in host else 2], flush=True)


def look_into_site(address):
    """What asks for ads on a site: the frames and scripts, through DevTools."""
    import urllib.request
    import websocket
    subprocess.Popen([str(CHROME), f'--user-data-dir={FOLDER.parent / "look-into"}',
                      '--no-first-run', '--no-default-browser-check', '--start-maximized',
                      '--remote-debugging-port=9333', '--remote-allow-origins=*', 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # The lists of a new profile need some seconds.
    time.sleep(25)
    pages = json.load(urllib.request.urlopen('http://127.0.0.1:9333/json'))
    page = next(p for p in pages if p['type'] == 'page')
    link = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=1)
    count = 0

    def send(method, session=None, **params):
        nonlocal count
        count += 1
        message = {'id': count, 'method': method, 'params': params}
        if session:
            message['sessionId'] = session
        link.send(json.dumps(message))
        return count

    def enable(session=None):
        for method in ('Network.enable', 'Page.enable', 'Runtime.enable'):
            send(method, session)
        send('Target.setAutoAttach', session, autoAttach=True, waitForDebuggerOnStart=False, flatten=True)

    enable()
    send('Page.navigate', url=address)
    frames, kinds, shown, asked = {}, {}, {}, None
    end = time.monotonic() + 45
    while time.monotonic() < end:
        if not asked and time.monotonic() > end - 20:
            asked = send('Runtime.evaluate', awaitPromise=True, returnByValue=True, expression="""
(async () => {
  const load = (doc) => new Promise(done => { const s = doc.createElement('script');
    s.src = 'https://securepubads.g.doubleclick.net/tag/js/gpt.js?' + Math.random();
    s.onload = () => done('LOADED'); s.onerror = () => done('blocked'); doc.head.append(s); });
  const frame = (set) => { const f = document.createElement('iframe'); set(f); document.body.append(f); return f; };
  const plain = frame(() => {});
  const out = {url: location.href, main: await load(document), blank: await load(plain.contentDocument)};
  const list = [...document.querySelectorAll('iframe')].slice(0, 40).map(f =>
    [f.src.slice(0, 90), !!f.srcdoc, f.sandbox.value.slice(0, 40), f.id].join(' | '));
  return JSON.stringify({...out, list}, null, 1);
})()""")
        try:
            event = json.loads(link.recv())
        except websocket.WebSocketTimeoutException:
            continue
        if event.get('id') == asked and asked:
            print('ASKED', json.dumps(event.get('result', event), ensure_ascii=False).replace('\\n', '\n'), flush=True)
        method, params, session = event.get('method'), event.get('params', {}), event.get('sessionId')
        if method == 'Target.attachedToTarget':
            kinds[params['sessionId']] = params['targetInfo']['type']
            enable(params['sessionId'])
        elif method == 'Page.frameNavigated':
            frame = params['frame']
            frames[frame['id']] = f"{frame['url'][:100]} origin {frame.get('securityOrigin', '')[:50]} parent {frame.get('parentId', '')[:6]}"
        elif method == 'Page.frameAttached':
            frames.setdefault(params['frameId'], f"NEW parent {params['parentFrameId'][:6]}")
        elif method == 'Network.requestWillBeSent':
            url = params['request']['url']
            host = url.split('/')[2] if '//' in url else url[:40]
            if re.search('doubleclick|pubmatic|amazon-ads|criteo|syndication|adnxs|rubicon|html-load|permutive', host):
                calls = params['initiator'].get('stack', {}).get('callFrames', [])
                shown[(params.get('frameId'), host)] = shown.get((params.get('frameId'), host), 0) + 1
                if shown[(params.get('frameId'), host)] == 1:
                    print('REQUEST', params.get('type'), url[:120], '\n    kind', kinds.get(session, 'page'),
                          'document', params['documentURL'][:90], '\n    frame', (params.get('frameId') or '')[:6],
                          frames.get(params.get('frameId')), '\n    from', params['initiator']['type'],
                          [c['url'][:110] for c in calls[:2]], flush=True)
    for key, value in frames.items():
        print('FRAME', key[:6], value, flush=True)
    link.close()
    shot('51-into-site', 1)


def look_at_keys():
    """Where the line goes in full screen, and who has the keyboard on the page of the first launch."""
    page = FOLDER / 'keys.html'
    page.write_text("""<!doctype html><title>Keys</title><body style="font:20px sans-serif"><script>
onkeydown = e => document.body.append(`${e.key} ${e.code} ctrl ${e.ctrlKey} in ${innerHeight}`,
                                      document.createElement('br'));
onblur = () => document.body.append('blur', document.createElement('br'));
onfocus = () => document.body.append('focus', document.createElement('br'));
</script>""", encoding='utf-8')
    key = pyautogui.hotkey
    subprocess.Popen([str(CHROME), f'--user-data-dir={FOLDER.parent / "look-keys"}', '--no-first-run',
                      '--no-default-browser-check', '--lang=ru', '--start-maximized', page.as_uri()])
    time.sleep(12)
    pyautogui.click(600, 600)
    key('f11')
    shot('70-full-screen', 3)
    burst('70a-ctrl-l', lambda: key('ctrl', 'l'), 10)
    shot('70b-ctrl-l', 1)
    pyautogui.write('abc', interval=.05)
    shot('70c-typed', 1)
    key('esc')
    key('esc')
    shot('70d-escaped', 1)
    key('alt', 'd')
    shot('70e-alt-d', 1)
    key('esc')
    time.sleep(1)
    pyautogui.moveTo(700, 0)
    time.sleep(1.5)
    key('ctrl', 'l')
    shot('70f-ctrl-l-with-tabs', 1)
    key('esc')
    pyautogui.moveTo(700, 600)
    key('f11')
    time.sleep(2)
    key('ctrl', 't')
    time.sleep(1)
    pyautogui.write('chrome://zentrix/start', interval=.02)
    key('enter')
    shot('71-first-launch', 5)
    pyautogui.press('tab')
    shot('71a-tab', 1)
    pyautogui.write('q', interval=.05)
    shot('71b-typed', 1)
    key('ctrl', 't')
    time.sleep(1)
    pyautogui.write('chrome://histograms/Browser.Shortcuts.TriggeredCommandId', interval=.02)
    key('enter')
    shot('72-commands', 4)
    subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)


def look_at_codecs():
    """Whether ordinary videos play."""
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    subprocess.Popen([str(CHROME), f'--user-data-dir={FOLDER.parent / "look-codecs"}', '--no-first-run',
                      '--no-default-browser-check', '--lang=ru', '--start-maximized',
                      '--autoplay-policy=no-user-gesture-required',
                      f'http://127.0.0.1:{server.server_port}/codecs'])
    shot('90-codecs', 92)


def look_at_store():
    """Taking an extension from Chrome's store."""
    subprocess.Popen([str(CHROME), f'--user-data-dir={FOLDER.parent / "look-store"}', '--no-first-run',
                      '--no-default-browser-check', '--lang=ru', '--start-maximized',
                      'https://chromewebstore.google.com/detail/jplgfhpmjnbigmhklmmbgecoobifkmpa'])
    shot('95-store', 20)
    width = pyautogui.size()[0]
    # The store offers Chrome first, over its own button.
    pyautogui.click(width - 315, 272)
    shot('95a-no-chrome', 2)
    button = find_color((11, 87, 208), (width - 160, 300, width - 20, 350))
    if button:
        pyautogui.click(*button)
        shot('96-asked', 10)
        pyautogui.hotkey('shift', 'tab')
        shot('96a-chosen', .5)
        pyautogui.hotkey('enter')
        shot('97-added', 20)


def look_at_players():
    """The player in the menu with real sites, and with the awkward cases."""
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f'127.0.0.1:{server.server_port}'
    profile = FOLDER.parent / 'look-players'
    pages = {
        '70-long-title': f'http://{site}/tune?long', '71-no-cover': f'http://{site}/tune?bare',
        '72-live': f'http://{site}/tune?live',
        '73-youtube': 'https://www.youtube.com/watch?v=aqz-KE-bpKQ',
        '74-soundcloud': 'https://soundcloud.com/forss/flickermood',
        '75-bandcamp': 'https://c418.bandcamp.com/album/minecraft-volume-alpha',
        '76-archive': 'https://archive.org/details/testmp3testfile',
    }
    subprocess.Popen([str(CHROME), f'--user-data-dir={profile}', '--no-first-run',
                      '--no-default-browser-check', '--lang=ru', '--start-maximized', 'about:blank'])
    time.sleep(8)
    for name, address in pages.items():
        pyautogui.hotkey('ctrl', 't')
        time.sleep(1)
        pyautogui.write(address, interval=.02)
        pyautogui.hotkey('enter')
        time.sleep(9 if 'https' in address else 3)
        shot(f'{name}-page', 0)
        # The first press plays on most of them, YouTube has a key.
        pyautogui.click(*((500, 330) if 'https' not in address or 'youtube' in address
                          else (120, 300)))
        time.sleep(6)
        pyautogui.click(*RING, button='right')
        shot(f'{name}-player', 3)
        pyautogui.hotkey('esc')
        time.sleep(1)
        pyautogui.hotkey('ctrl', 'w')
        time.sleep(1)


def look_at_shortcuts():
    """The row under the line of a new tab: adding, moving, changing, removing."""
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f'127.0.0.1:{server.server_port}'
    key = pyautogui.hotkey
    subprocess.Popen([str(CHROME), f'--user-data-dir={FOLDER.parent / "look-shortcuts"}', '--no-first-run',
                      '--no-default-browser-check', '--lang=ru', '--start-maximized',
                      '--force-prefers-no-reduced-motion', f'http://{site}/0'])
    time.sleep(10)
    key('ctrl', 't')
    time.sleep(2)
    width, height = pyautogui.size()
    middle = (width // 2, 44 + round((height - 48 - 44) * .4))

    def slot(index, count):
        """The middle of a place in the row: `count` of them, 6 in a row."""
        in_row = min(count, 6)
        return (middle[0] + round((index % 6 - (in_row - 1) / 2) * 88),
                middle[1] + 23 + 10 + 12 + 36 + index // 6 * 76)

    def add(count, address, name=''):
        pyautogui.click(*slot(count, count + 1))
        time.sleep(.6)
        pyautogui.write(address, interval=.02)
        if name:
            key('tab')
            pyautogui.write(name, interval=.02)
        key('enter')
        time.sleep(1)

    if '--build-9' in sys.argv:
        # Its list covers the row with a hint, but not more than three times.
        for _ in range(4):
            pyautogui.click(*middle)
            time.sleep(1.2)
            key('esc')
            time.sleep(1)
    pyautogui.click(*middle)
    shot('80-only-plus')
    pyautogui.click(*slot(0, 1))
    shot('80a-fields')
    pyautogui.write('not an address', interval=.02)
    key('enter')
    shot('80b-wrong')
    key('esc')
    shot('80c-cancelled')
    for count, (address, name) in enumerate([(f'{site}/0', 'One'), (f'{site}/1', 'Two'),
                                             ('youtube.com', ''), ('wikipedia.org', 'Wiki')]):
        add(count, address, name)
    shot('81-four')
    pyautogui.moveTo(*slot(0, 5))
    pyautogui.mouseDown()
    for step in range(1, 11):
        pyautogui.moveTo(slot(0, 5)[0] + step * 20, slot(0, 5)[1] - 8)
        time.sleep(.03)
    shot('82-dragging', .5)
    pyautogui.mouseUp()
    pyautogui.moveTo(middle[0], height - 120)
    shot('82a-dropped', 1)
    pyautogui.click(*slot(1, 5), button='right')
    shot('83-menu', 1)
    key('down')
    key('down')
    key('enter')
    shot('83a-change', 1)
    key('tab')
    pyautogui.write('Changed', interval=.02)
    key('enter')
    shot('83b-changed', 1)
    pyautogui.click(*slot(0, 5), button='right')
    time.sleep(1)
    key('up')
    key('enter')
    pyautogui.moveTo(middle[0], height - 120)
    shot('83c-removed', 1)
    # The offer to bring it back goes away by itself.
    time.sleep(12)
    for count in range(3, 11):
        add(count, f'{site}/{count % 4}?{count}', f'Number {count}')
    shot('84-two-rows')
    pyautogui.moveTo(*slot(9, 12))
    pyautogui.mouseDown()
    for step in range(1, 11):
        pyautogui.moveTo(slot(9, 12)[0] - step * 20, slot(9, 12)[1] - step * 8)
        time.sleep(.03)
    shot('84a-between-rows', .5)
    pyautogui.mouseUp()
    shot('84b-dropped', 1)
    pyautogui.click(100, height - 120)
    shot('84c-clicked-outside', 1)
    # Over a page the "+" offers that page.
    key('ctrl', '1')
    time.sleep(1)
    key('ctrl', 'l')
    shot('85-over-a-page', 1)
    pyautogui.click(12 + 7 * 88 + 42, 42 + 48)
    shot('85a-offered', 1)
    key('enter')
    shot('85b-added', 1)
    key('esc')
    shot('85c-closed', 1)
    key('ctrl', 'shift', 'w')
    time.sleep(4)
    print('crash reports', [d.name for d in FOLDER.parent.glob('look-*/Crashpad/reports/*.dmp')], flush=True)


def find_blue():
    """There is no blue in Zentrix. Looks for it in every picture of its own screens."""
    for path in sorted(FOLDER.glob('*.png')):
        picture = Image.open(path).convert('RGB').resize((480, 270), Image.NEAREST).convert('HSV')
        spots = [(i % 480 * 4, i // 480 * 4) for i, (h, s, v) in enumerate(picture.getdata())
                 if 135 < h < 190 and s > 90 and v > 60]
        if spots:
            print(f'BLUE in {path.name}: {len(spots)} points, the first at {spots[:3]}', flush=True)


def look_at_new():
    """The three dots of a shortcut, bringing back, "more"; removed blocks; a quick look."""
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f'127.0.0.1:{server.server_port}'
    key = pyautogui.hotkey
    profile = FOLDER.parent / 'look-new'
    width, height = pyautogui.size()
    middle = (width // 2, 44 + round((height - 48 - 44) * .4))

    def start(*pages):
        subprocess.Popen([str(CHROME), f'--user-data-dir={profile}', '--no-first-run',
                          '--no-default-browser-check', '--lang=ru', '--start-maximized',
                          '--force-prefers-no-reduced-motion', *pages])
        time.sleep(9)

    def leave():
        key('ctrl', 'shift', 'w')
        wait_for('the browser ends', lambda: not is_running('chrome.exe'), 20)
        subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)

    def slot(index, count):
        in_row = min(count, 6)
        return (middle[0] + round((index % 6 - (in_row - 1) / 2) * 88),
                middle[1] + 23 + 10 + 12 + 36 + index // 6 * 76)

    def marks():
        state = json.loads((profile / 'Default' / 'Bookmarks').read_text(encoding='utf-8'))
        return [m['name'] for m in state['roots']['bookmark_bar']['children']]

    # Fifteen shortcuts are there from the start.
    (profile / 'Default').mkdir(parents=True, exist_ok=True)
    folder = lambda name, number, children: {  # noqa: E731
        'children': children, 'date_added': '0', 'date_modified': '0', 'id': str(number),
        'name': name, 'type': 'folder'}
    (profile / 'Default' / 'Bookmarks').write_text(json.dumps({'version': 1, 'roots': {
        'bookmark_bar': folder('Bar', 1, [
            {'date_added': '0', 'id': str(10 + i), 'name': f'N{i}', 'type': 'url', 'url': f'http://{site}/{i % 4}?{i}'}
            for i in range(15)]),
        'other': folder('Other', 2, []), 'synced': folder('Synced', 3, [])}}))

    start('chrome://newtab')
    pyautogui.click(*middle)
    shot('100-more')
    # The new tab button, which was blue under the mouse.
    for x in range(200, 360, 20):
        pyautogui.moveTo(x, 22)
        time.sleep(.25)
        ImageGrab.grab((0, 0, 500, 60)).save(FOLDER / f'100a-strip-{x}.png')
    pyautogui.click(*middle)
    pyautogui.moveTo(*slot(1, 12))
    shot('101-dots', .8)
    x, y = slot(1, 12)
    pyautogui.moveTo(x + 84 // 2 - 13, y - 72 // 2 + 13)
    shot('101a-over-dots', .6)
    pyautogui.click()
    shot('101b-menu', .8)
    key('down')
    key('down')
    key('down')
    key('down')
    key('enter')
    shot('101c-moved-right', .8)
    pyautogui.click(*slot(0, 12), button='right')
    time.sleep(.8)
    key('up')
    key('enter')
    shot('102-removed', .8)
    pyautogui.click(*slot(0, 12))
    shot('102a-brought-back', .8)
    pyautogui.click(*slot(10, 12))
    shot('103-all', 1)
    pyautogui.click(*slot(15, 17))
    shot('103a-less', 1)
    leave()
    print('NEW shortcuts:', marks(), flush=True)

    start(f'http://{site}/parts')
    key('ctrl', 'l')
    shot('104-over-a-page', 1)
    pyautogui.click(12 + 6 * 88 + 42, 42 + 48)
    shot('104a-all-over-a-page', 1)
    key('esc')
    time.sleep(1)
    # A quick look.
    pyautogui.keyDown('shift')
    pyautogui.click(200, 155)
    pyautogui.keyUp('shift')
    shot('105-peek', 3)
    key('ctrl', 'l')
    shot('105a-line-over-peek', 1)
    key('esc')
    time.sleep(.6)
    key('esc')
    shot('105b-closed', 1)
    pyautogui.keyDown('shift')
    pyautogui.click(200, 155)
    pyautogui.keyUp('shift')
    time.sleep(2)
    pyautogui.click(20, 500)
    shot('105c-closed-by-a-press', 1)
    pyautogui.keyDown('shift')
    pyautogui.click(200, 155)
    pyautogui.keyUp('shift')
    time.sleep(2)
    key('ctrl', 't')
    shot('105d-other-tab', 1.5)
    key('ctrl', 'w')
    shot('105e-back', 1.5)
    print('The button that makes a tab of it', flush=True)
    panel = max(16, min(width // 12, 110))
    panel_width = min(1240, width - 2 * panel)
    right = (width + panel_width) // 2
    pyautogui.click(right - 10 - 30 - 8 - 60, 44 + 16 + 22)
    shot('105f-a-tab', 2)
    key('ctrl', 'w')
    time.sleep(1)
    # Removed blocks.
    pyautogui.click(600, 330, button='right')
    shot('106-page-menu', 1)
    for _ in range(3):
        key('up')
    key('enter')
    shot('106a-picker-or-not', 1.5)
    key('esc')
    time.sleep(.5)
    pyautogui.click(600, 330, button='right')
    time.sleep(1)
    for _ in range(3):
        key('up')
    key('enter')
    time.sleep(1.5)
    key('enter')
    shot('106c-removed', 1.5)
    key('esc')
    time.sleep(.5)
    key('f5')
    shot('106d-after-reload', 2)
    key('ctrl', 't')
    time.sleep(1)
    pyautogui.write('chrome://zentrix', interval=.02)
    key('enter')
    time.sleep(2)
    shot('107-settings', 1)
    key('tab')
    pyautogui.write('cookie', interval=.05)
    shot('107a-search', .8)
    for number, name in enumerate(('ring', 'ads', 'tabs', 'data', 'updates', 'keys')):
        key('ctrl', 't')
        time.sleep(.8)
        pyautogui.write(f'chrome://zentrix/#{name}', interval=.02)
        key('enter')
        shot(f'107b-{number}-{name}', 1.5)
        key('ctrl', 'w')
        time.sleep(.5)
    # The three dots, and that what has gone from them still has its keys.
    key('alt', 'f')
    shot('108-menu', 1)
    key('up')
    key('up')
    key('right')
    shot('108a-more', 1)
    key('esc')
    key('esc')
    key('esc')
    time.sleep(.5)
    key('ctrl', 'h')
    shot('108b-history', 2)
    key('ctrl', 'j')
    shot('108c-downloads', 2)
    # The list under the line and the shortcuts are never there together.
    key('ctrl', 't')
    shot('109-empty-line', 1.5)
    for number, letter in enumerate('127'):
        pyautogui.write(letter)
        shot(f'109a-typed-{number + 1}', .7)
    for number in range(3):
        key('backspace')
        shot(f'109b-erased-{number + 1}', .7)
    key('down')
    shot('109c-down', .8)
    key('esc')
    time.sleep(.5)
    pyautogui.write(f'{site}/parts', interval=.02)
    key('enter')
    time.sleep(2)
    key('ctrl', 'l')
    shot('110-line-over-a-page', 1)
    pyautogui.write('127', interval=.05)
    shot('110a-typed', .8)
    for _ in range(3):
        key('backspace')
    shot('110b-erased', .8)
    key('down')
    shot('110c-down', .8)
    key('esc')
    key('esc')
    time.sleep(1)
    # The numbers in the menu of the ring.
    pyautogui.click(*RING, button='right')
    shot('111-summary', 2)
    key('esc')
    time.sleep(.8)
    key('ctrl', 't')
    time.sleep(1.5)
    pyautogui.click(*middle, button='right')
    shot('111a-summary-new-tab', 2)
    key('esc')
    leave()
    for scale in ('1.25', '1.5'):
        start('chrome://zentrix/#tabs', f'--force-device-scale-factor={scale}')
        shot(f'112-settings-{scale}', 1)
        key('alt', 'f')
        shot(f'112a-menu-{scale}', 1)
        key('esc')
        leave()
    state = json.loads((profile / 'Default' / 'Preferences').read_text(encoding='utf-8'))
    print('NEW removed:', state.get('zentrix', {}).get('hidden_parts'), 'exit',
          state.get('profile', {}).get('exit_type'),
          'crashes', [p.name for p in profile.glob('Crashpad/reports/*.dmp')], flush=True)
    find_blue()


def look_at_batch():
    """Build 15: words with "!", engines, the middle of the menu, the strip's menu, rooms at start, private."""
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f'127.0.0.1:{server.server_port}'
    key = pyautogui.hotkey
    width, height = pyautogui.size()
    middle = (width // 2, 44 + round((height - 48 - 44) * .4))
    # The empty place at the right of what the middle of the menu shows.
    empty = (RING[0] + SUMMARY[0] + 226, RING[1] + SUMMARY[1] + 104)

    def start(profile, *pages):
        subprocess.Popen([str(CHROME), f'--user-data-dir={profile}', '--no-first-run',
                          '--no-default-browser-check', '--lang=ru', '--start-maximized',
                          '--force-prefers-no-reduced-motion', *pages])
        time.sleep(8)

    def leave(profile, name):
        key('ctrl', 'shift', 'w')
        wait_for(f'{name}: the browser ends', lambda: not is_running('chrome.exe'), 20)
        subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)
        reports = [p.name for p in profile.glob('Crashpad/reports/*.dmp')]
        print(f'BATCH {name}: {"BAD crashes " + str(reports) if reports else "no crashes"}', flush=True)

    def opened(name, shown=True):
        """Pages of the test site that were asked for since the last call."""
        print(f'BATCH {name}: asked for', sorted(set(Site.asked)), flush=True)
        Site.asked.clear()
        if shown:
            shot(name, .2)

    def closeup(name, box, times=5):
        picture = ImageGrab.grab(box)
        picture.resize((picture.width * times, picture.height * times), 0).save(FOLDER / f'{name}.png')

    profile = FOLDER.parent / 'look-batch'
    start(profile, f'http://{site}/0')
    key('ctrl', 't')
    time.sleep(1)
    pyautogui.moveTo(width // 2, height - 120)
    shot('120-hint', 1)
    pyautogui.write('!')
    shot('120a-words', 1)
    pyautogui.write('yt cats', interval=.05)
    shot('120b-word-for-youtube', 1)
    key('enter')
    time.sleep(3)
    key('ctrl', 'l')
    shot('120c-went-to-youtube', 1)
    key('esc')
    key('esc')
    key('ctrl', 't')
    time.sleep(1)
    pyautogui.click(*middle)
    time.sleep(.8)
    pyautogui.click(middle[0] - 300 + 26, middle[1])
    shot('121-engines', 1)
    key('down')
    key('down')
    key('enter')
    shot('121a-other-engine', 1)
    pyautogui.write('zentrix', interval=.05)
    shot('121b-typed', 1)
    key('esc')
    key('esc')
    # Hints and the menu of the strip.
    pyautogui.moveTo(130, 20, .3)
    shot('122-tooltip', 1.5)
    ImageGrab.grab((0, 0, 500, 120)).resize((2000, 480), 0).save(FOLDER / '122a-tooltip-close.png')
    pyautogui.click(width // 2 + 200, 20, button='right')
    shot('123-strip-menu', 1)
    key('esc')
    key('alt', 'space')
    shot('123a-from-the-keyboard', 1)
    key('esc')
    key('esc')
    pyautogui.click(width // 2 + 200, 20, button='right')
    time.sleep(.8)
    for _ in range(4):
        key('down')
    key('enter')
    shot('123b-restored', 1.5)
    key('win', 'up')
    time.sleep(1)
    # The middle of the menu of the ring.
    key('ctrl', 'w')
    time.sleep(.5)
    key('ctrl', 't')
    time.sleep(.5)
    pyautogui.write(f'{site}/3', interval=.02)
    key('enter')
    time.sleep(2)
    key('ctrl', 'w')
    time.sleep(.5)
    key('ctrl', '1')
    time.sleep(1)
    Site.asked.clear()
    pyautogui.click(*RING, button='right')
    shot('124-summary', 1.5)
    for name in ('time', 'closed', 'summary-again', 'time-again', 'closed-again'):
        pyautogui.click(*empty)
        shot(f'124a-{name}', .6)
    pyautogui.click(RING[0] + SUMMARY[0] + 60, RING[1] + SUMMARY[1] + 18)
    time.sleep(2.5)
    opened('124b-tab-brought-back')
    pyautogui.click(*RING, button='right')
    shot('124c-still-closed-tabs', 1.5)
    key('esc')
    time.sleep(1)
    # A private window.
    key('ctrl', 'shift', 'n')
    time.sleep(3)
    shot('125-private', 1)
    closeup('125a-private-big', (middle[0] - 80, middle[1] - 80, middle[0] + 80, middle[1] + 80))
    pyautogui.click(*middle)
    shot('125b-private-line', 1.5)
    pyautogui.write(f'{site}/1', interval=.02)
    key('enter')
    time.sleep(2)
    shot('125c-private-page', 1)
    closeup('125d-private-small', (0, 0, 120, 46), 8)
    pyautogui.click(*RING, button='right')
    shot('125e-private-menu', 1.5)
    key('esc')
    time.sleep(.6)
    key('ctrl', 'shift', 'w')
    time.sleep(1)
    leave(profile, 'small things')

    # Edges, large, at the usual scales of screens.
    for scale in (1, 1.25, 1.5):
        for theme in ('dark', 'light'):
            settings = profile / 'Default' / 'Preferences'
            state = json.loads(settings.read_text(encoding='utf-8'))
            state.setdefault('browser', {}).setdefault('theme', {})['color_scheme2'] = 2 if theme == 'dark' else 1
            settings.write_text(json.dumps(state), encoding='utf-8')
            start(profile, 'chrome://newtab', f'--force-device-scale-factor={scale}')
            name = f'126-{scale}-{theme}'
            shot(name, .5)
            x, y = width // 2, round(44 * scale) + round((height - 48 - 44 * scale) * .4)
            reach = round(70 * scale)
            closeup(f'{name}-ring', (x - reach, y - reach, x + reach, y + reach), 6)
            pyautogui.click(x, y)
            time.sleep(1.2)
            closeup(f'{name}-line', (x - round(310 * scale), y - round(34 * scale), x, y + round(110 * scale)), 4)
            key('esc')
            time.sleep(.6)
            closeup(f'{name}-strip', (0, 0, 260, round(46 * scale)), 6)
            pyautogui.click(x, y, button='right')
            time.sleep(1.5)
            closeup(f'{name}-menu', (x - round(260 * scale), y - round(260 * scale), x, y), 3)
            key('esc')
            leave(profile, name)

    # A new tab is only for searching, and nothing is painted while it rests.
    extensions = []
    for number in range(3):
        folder = FOLDER.parent / f'extension-{number}'
        folder.mkdir(exist_ok=True)
        (folder / 'manifest.json').write_text(json.dumps({
            'manifest_version': 3, 'name': f'Helper {number}', 'version': '1',
            'action': {'default_popup': 'popup.html'},
            **({'commands': {'_execute_action': {'suggested_key': {'default': 'Ctrl+Shift+Y'}}}}
               if number == 0 else {})}))
        (folder / 'popup.html').write_text('<body style="width:200px;height:90px">Popup of a helper')
        extensions.append(str(folder))
    for count in (1, 3):
        start(profile, '--load-extension=' + ','.join(extensions[:count]),
              '--disable-features=DisableLoadExtensionCommandLineSwitch', 'chrome://newtab')
        pyautogui.moveTo(width // 2, height - 90)
        time.sleep(.5)
        pyautogui.click(*middle)
        pyautogui.moveTo(width // 2, height - 90, .2)
        shot(f'128-{count}-line-at-rest', 1)
        pyautogui.moveTo(middle[0] + 100, middle[1], .2)
        shot(f'128a-{count}-under-the-mouse', .8)
        key('alt', 'f')
        shot(f'128b-{count}-menu-by-keys', 1)
        key('esc')
        key('esc')
        key('ctrl', 'shift', 'y')
        shot(f'128c-{count}-window-of-an-extension', 1.5)
        key('esc')
        key('esc')
        pyautogui.write(f'{site}/0', interval=.02)
        key('enter')
        time.sleep(2)
        key('ctrl', 'l')
        time.sleep(1)
        pyautogui.moveTo(RING[0] + 760, 24, .2)
        for x in range(560, 800, 30):
            pyautogui.moveTo(x, 24, .1)
            time.sleep(.3)
            ImageGrab.grab((400, 0, 900, 60)).save(FOLDER / f'128d-{count}-buttons-{x}.png')
        key('esc')
        leave(profile, f'{count} extensions')

    def busy(name, seconds=10):
        command = '(Get-Process chrome | Measure-Object CPU -Sum).Sum'
        spent = [float(subprocess.run(['powershell', '-NoProfile', '-Command', command],
                                      capture_output=True, text=True).stdout.replace(',', '.') or 0)]
        began = time.monotonic()
        time.sleep(seconds)
        spent.append(float(subprocess.run(['powershell', '-NoProfile', '-Command', command],
                                          capture_output=True, text=True).stdout.replace(',', '.') or 0))
        print(f'BATCH processor, {name}: {(spent[1] - spent[0]) / (time.monotonic() - began) * 100:.1f}% of one core',
              flush=True)
        mark(name)

    start(profile, 'chrome://newtab')
    key('ctrl', 't')
    busy('new tab, the ring breathes', 6)
    time.sleep(12)
    busy('new tab at rest')
    pyautogui.write(f'{site}/0', interval=.02)
    key('enter')
    time.sleep(4)
    busy('a page at rest')
    leave(profile, 'processor')

    # What the start brings, by the choice and by the number of rooms.
    for choice, value in (('new', 5), ('last', 1)):
        for rooms in (1, 2):
            name = f'127-{choice}-{rooms}'
            profile = FOLDER.parent / f'look-start-{choice}-{rooms}'
            (profile / 'Default').mkdir(parents=True, exist_ok=True)
            (profile / 'Default' / 'Preferences').write_text(json.dumps(
                {'session': {'restore_on_startup': value}}))
            start(profile, f'http://{site}/0', f'http://{site}/1')
            if rooms == 2:
                pyautogui.click(*RING, button='right')
                time.sleep(1.5)
                pyautogui.click(RING[0] + 275, RING[1] + 274)
                time.sleep(1.5)
                key('down')
                key('down')
                key('enter')
                time.sleep(1)
                pyautogui.write('Games', interval=.05)
                key('enter')
                time.sleep(2)
                for number in (2, 3):
                    key('ctrl', 't')
                    time.sleep(.8)
                    pyautogui.write(f'{site}/{number}', interval=.02)
                    key('enter')
                    time.sleep(1.5)
            shot(f'{name}-before', .5)
            leave(profile, f'{name} before')
            for again in ('first', 'second'):
                Site.asked.clear()
                start(profile)
                opened(f'{name}-{again}-start')
                if again == 'second':
                    if rooms == 2:
                        pyautogui.click(*RING, button='right')
                        time.sleep(1.5)
                        pyautogui.click(RING[0] + 275, RING[1] + 274)
                        shot(f'{name}-rooms', 1.5)
                        key('esc')
                        time.sleep(.5)
                        key('esc')
                        time.sleep(.5)
                        for room in '212':
                            key('ctrl', 'shift', room)
                            time.sleep(3)
                            opened(f'{name}-room-{room}-{"once more" if room == "2" else "x"}')
                leave(profile, f'{name} {again}')
    find_blue()


def look_rough():
    """The shortcuts in awkward moments: the window, the tab and the browser go away."""
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f'127.0.0.1:{server.server_port}'
    key = pyautogui.hotkey
    profile = FOLDER.parent / 'look-rough'
    width, height = pyautogui.size()
    middle = (width // 2, 44 + round((height - 48 - 44) * .4))

    def slot(index, count):
        return (middle[0] + round((index % 6 - (min(count, 6) - 1) / 2) * 88),
                middle[1] + 23 + 10 + 12 + 36 + index // 6 * 76)

    def start():
        subprocess.Popen([str(CHROME), f'--user-data-dir={profile}', '--no-first-run',
                          '--no-default-browser-check', '--lang=ru', '--start-maximized',
                          '--force-prefers-no-reduced-motion', f'http://{site}/0'])
        time.sleep(8)
        key('ctrl', 't')
        time.sleep(2)
        pyautogui.click(*middle)
        time.sleep(1)

    def add(count, name):
        pyautogui.click(*slot(count, count + 1))
        time.sleep(.6)
        pyautogui.write(f'{site}/{count % 4}?{count}', interval=.02)
        key('tab')
        pyautogui.write(name, interval=.02)
        key('enter')
        time.sleep(1)

    def hold(index, count):
        pyautogui.moveTo(*slot(index, count))
        pyautogui.mouseDown()
        for step in range(1, 11):
            pyautogui.moveTo(slot(index, count)[0] + step * 12, slot(index, count)[1] - 8)
            time.sleep(.03)

    def check(name):
        """After every scene: did it end by itself, without a crash, with all bookmarks."""
        wait_for(f'{name}: the browser ends', lambda: not is_running('chrome.exe'), 20)
        subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)
        state = json.loads((profile / 'Default' / 'Preferences').read_text(encoding='utf-8'))
        marks = json.loads((profile / 'Default' / 'Bookmarks').read_text(encoding='utf-8'))
        print(f'ROUGH {name}: exit', state.get('profile', {}).get('exit_type'),
              'crashes', [p.name for p in profile.glob('Crashpad/reports/*.dmp')],
              'bookmarks', [m['name'] for m in marks['roots']['bookmark_bar']['children']], flush=True)

    start()
    for count, name in enumerate('ABCD'):
        add(count, name)
    pyautogui.click(*slot(0, 5), button='right')
    time.sleep(.7)
    pyautogui.click(*slot(2, 5), button='right')
    time.sleep(.7)
    shot('70-second-menu', .3)
    key('esc')
    key('esc')
    pyautogui.click(*middle)
    time.sleep(1)
    key('ctrl', 'shift', 'w')
    check('two menus, usual end')

    start()
    shot('71-after-restart')
    pyautogui.click(*slot(4, 5))
    time.sleep(.6)
    pyautogui.write('half written', interval=.02)
    key('ctrl', 'tab')
    time.sleep(1)
    shot('72-other-tab-while-editing')
    key('ctrl', 'tab')
    time.sleep(1)
    shot('72a-back')
    key('ctrl', 'shift', 'w')
    check('tab changed while editing')

    start()
    pyautogui.click(*slot(4, 5))
    time.sleep(.6)
    pyautogui.write('half written', interval=.02)
    shot('73-before-closing-the-window', .3)
    key('alt', 'f4')
    check('window closed while editing')

    start()
    hold(0, 5)
    key('ctrl', 'tab')
    time.sleep(1)
    shot('74-other-tab-while-dragging')
    pyautogui.mouseUp()
    time.sleep(.5)
    key('ctrl', 'shift', 'w')
    check('tab changed while dragging')

    start()
    hold(1, 5)
    shot('75-before-closing-the-window', .3)
    key('alt', 'f4')
    time.sleep(2)
    pyautogui.mouseUp()
    check('window closed while dragging')

    start()
    for count in range(4, 11):
        add(count, 'ABCDEFGHIJK'[count])
    shot('76a-eleven')
    pyautogui.click(*middle)
    time.sleep(1)
    key('ctrl', 'shift', 'w')
    check('eleven in order')

    start()
    shot('76-last')
    hold(0, 12)
    pyautogui.mouseUp()
    time.sleep(1)
    key('ctrl', 'shift', 'w')
    check('dragged and closed')


def look_again():
    """What the long run could not show: rooms, the way out, a film in its small window."""
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f'127.0.0.1:{server.server_port}'
    profile = FOLDER.parent / 'look-again'
    log = (FOLDER / 'browser.log').open('wb')
    (FOLDER / 'film.html').write_bytes(FILM)
    key = pyautogui.hotkey

    def start(*pages):
        subprocess.Popen([str(CHROME), f'--user-data-dir={profile}', '--no-first-run',
                          '--no-default-browser-check', '--lang=ru', '--enable-logging=stderr',
                          '--force-prefers-no-reduced-motion', '--start-maximized', *pages],
                         stdout=log, stderr=log)

    def open_page(address):
        key('ctrl', 't')
        time.sleep(1)
        pyautogui.write(address, interval=.02)
        key('enter')
        time.sleep(2)

    def ring(button='right', wait=1.5):
        time.sleep(1)
        pyautogui.click(*RING, button=button)
        time.sleep(wait)

    def leave(name):
        key('ctrl', 'shift', 'w')
        wait_for(f'{name}: the browser ends', lambda: not is_running('chrome.exe'), 20)
        state = json.loads((profile / 'Default' / 'Preferences').read_text(encoding='utf-8'))
        print(f'{name}: exit type', state.get('profile', {}).get('exit_type'), 'crash reports',
              [p.name for p in profile.glob('Crashpad/reports/*')], flush=True)
        subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)

    start(f'http://{site}/0')
    time.sleep(12)
    open_page(f'{site}/1')
    leave('Without rooms')
    start(f'http://{site}/2')
    shot('60-second-start', 6)
    open_page(f'{site}/3')
    ring()
    shot('61-menu', 0)
    # Its fourth item.
    pyautogui.click(RING[0] + 275, RING[1] + 274)
    shot('61a-rooms', 1.5)
    key('down')
    key('down')
    key('enter')
    time.sleep(1)
    pyautogui.write('Games', interval=.05)
    shot('61b-name', .5)
    key('enter')
    shot('61c-new-room', 3)
    open_page(f'{site}/4')
    open_page(f'{site}/song')
    pyautogui.click(600, 500)
    shot('61d-second-room', 2)
    key('ctrl', 'shift', '1')
    shot('61e-first-room', 3)
    ring()
    shot('62-player', 0)
    key('esc')
    ring('middle')
    ring()
    shot('62a-player-paused', 0)
    pyautogui.click(RING[0] + 275, RING[1] + 274)
    shot('62b-rooms', 1.5)
    key('esc')
    time.sleep(1)
    pyautogui.click(180, 22, button='right')
    shot('62c-tab-menu', 1.5)
    key('esc')
    time.sleep(1)
    open_page((FOLDER / 'film.html').as_uri())
    pyautogui.click(600, 600)
    shot('63-film', 10)
    key('ctrl', '1')
    shot('63a-film-in-small-window', 4)
    key('ctrl', '9')
    shot('63b-film-back', 3)
    leave('With rooms')
    start()
    shot('64-after-restart', 8)
    key('ctrl', 'shift', '1')
    shot('64a-first-room', 3)
    key('ctrl', 'shift', '2')
    shot('64b-second-room', 3)
    leave('After restart')
    print((FOLDER / 'browser.log').read_text(errors='replace')[-6000:], flush=True)


faulthandler.dump_traceback_later(80, repeat=True)
threading.Thread(target=guard, daemon=True).start()
try:
    if '--again' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_again()
    elif '--shortcuts' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_at_shortcuts()
    elif '--rest' in sys.argv:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'websocket-client==1.8.0'])
        sys.exit(subprocess.run([sys.executable, str(Path(__file__).with_name('rest.py')), str(CHROME), str(FOLDER)]).returncode)
    elif '--batch' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_at_batch()
    elif '--new' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_at_new()
    elif '--from-released' in sys.argv:
        # The way everyone goes: the published browser takes this build.
        FOLDER.mkdir(parents=True, exist_ok=True)
        released = FOLDER.parent / 'released.exe'
        urllib.request.urlretrieve('https://github.com/laicada/browser-test/releases/latest/download/'
                                   'Zentrix-Setup.exe', released)
        server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        install(f'http://127.0.0.1:{server.server_port}', released)
    elif '--rough' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_rough()
        look_at_codecs()
    elif '--players' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_at_players()
    elif '--codecs' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_at_codecs()
    elif '--store' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_at_store()
    elif '--release' in sys.argv:
        # An older build takes the published one, from where everyone gets it.
        FOLDER.mkdir(parents=True, exist_ok=True)
        install('https://github.com/laicada/browser-test/releases/latest/download')
    elif '--keys' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_at_keys()
    elif '--into-site' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'websocket-client==1.8.0'])
        look_into_site('https://www.dailymail.com/ushome/index.html')
    elif '--sites-only' in sys.argv:
        FOLDER.mkdir(parents=True, exist_ok=True)
        look_at_sites()
    else:
        main()
finally:
    print_pictures()
