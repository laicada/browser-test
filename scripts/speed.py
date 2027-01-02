"""Measures how fast two built browsers are, turn by turn on the same machine.

Lines that start with RESULT hold one number each: part, browser, what, value."""

import ctypes
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil
import websocket

PART, MACHINE = sys.argv[1], int(sys.argv[2])
BROWSERS = {name: Path(f'D:/{name}/Chrome-bin/chrome.exe') for name in ('chromium', 'zentrix')}
if PART.startswith('compare'):  # Two builds of Zentrix.
    BROWSERS = {name: Path(f'D:/{name}/Chrome-bin/chrome.exe') for name in ('old', 'zentrix')}
if MACHINE % 2 == 0:  # Whoever goes first should not always be the same one.
    BROWSERS = dict(reversed(BROWSERS.items()))
FOLDER = Path('D:/speed')
PORT = 9333
sys.stdout.reconfigure(encoding='utf-8')
user32 = ctypes.windll.user32

SITES = ['https://www.youtube.com/', 'https://github.com/chromium/chromium', 'https://www.independent.co.uk/',
         'https://edition.cnn.com/', 'https://www.theguardian.com/', 'https://en.wikipedia.org/wiki/Web_browser',
         'https://www.twitch.tv/', 'https://www.bbc.com/', 'https://sinoptik.ua/', 'https://www.speedtest.net/']

PAGE = '''<!doctype html><meta charset="utf-8"><title>Page %s</title>
<style>.card{border:1px solid #ccc;padding:8px;margin:4px;display:inline-block;width:180px}</style>
<h1>Page</h1><div id="all"></div><script>
for (let i = 0; i < 300; i++) { const card = document.createElement('div'); card.className = 'card';
  card.innerHTML = `<h3>Name ${i}</h3><p>Some text of the card</p><a href="/${i}">More</a>`; all.append(card); }
requestAnimationFrame(() => requestAnimationFrame(() => fetch('/painted')));
</script>'''
VIDEO = '''<!doctype html><title>Video</title><style>body{margin:0;background:#000}video{width:100%%}</style>
<video src="/%s" loop></video>'''
painted = []
EXTRA = []  # More switches for every start.
SECOND = 1  # Cycles in a second, counted in main().
results = {}


class Site(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/painted':
            painted.append(time.perf_counter())
            return self.give(b'', 'text/plain')
        if path == '/endless':  # A page that goes on loading.
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            try:
                self.wfile.write(b'<!doctype html><title>Endless</title><h1>Loading</h1>' + b' ' * 2048)
                self.wfile.flush()
                time.sleep(120)
            except OSError:
                pass
            self.close_connection = True
            return None
        if path.startswith('/video-'):
            return self.give((VIDEO % path.removeprefix('/video-')).encode(), 'text/html')
        if path.startswith('/film.'):
            return self.film(FOLDER / path[1:])
        return self.give((PAGE % path[1:]).encode(), 'text/html')

    def film(self, file):
        data, size = file.read_bytes(), file.stat().st_size
        first, last = 0, size - 1
        asked = self.headers.get('Range')
        if asked:
            a, b = asked.removeprefix('bytes=').split('-')
            first, last = int(a), int(b) if b else last
        self.send_response(206 if asked else 200)
        self.send_header('Content-Type', 'video/' + file.suffix[1:])
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Range', f'bytes {first}-{last}/{size}')
        self.send_header('Content-Length', str(last - first + 1))
        self.end_headers()
        try:
            self.wfile.write(data[first:last + 1])
        except OSError:
            self.close_connection = True

    def give(self, body, kind):
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def note(browser, what, value):
    results.setdefault((what, browser), []).append(value)
    print(f'RESULT {PART} {MACHINE} | {browser} | {what} | {value:.2f}', flush=True)


def profile(browser):
    return FOLDER / f'profile-{browser}'


def start(browser, *pages, port=True):
    options = [f'--remote-debugging-port={PORT}', '--remote-allow-origins=*'] if port else []
    return subprocess.Popen([str(BROWSERS[browser]), f'--user-data-dir={profile(browser)}', '--no-first-run',
                             '--no-default-browser-check', '--lang=en-US', '--force-prefers-no-reduced-motion',
                             '--window-position=0,0', '--window-size=1280,900', *EXTRA, *options, *pages],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def chromes():
    return [p for p in psutil.process_iter(['name']) if p.info['name'] == 'chrome.exe']


def stop(browser):
    for window in windows():
        user32.PostMessageW(window, 0x10, 0, 0)  # WM_CLOSE
    limit = time.monotonic() + 8
    while chromes() and time.monotonic() < limit:
        time.sleep(.2)
    if chromes():
        subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F', '/T'], capture_output=True)
        time.sleep(2)
    path = profile(browser) / 'Default' / 'Preferences'
    if path.exists():
        saved = json.loads(path.read_text(encoding='utf-8'))
        saved.setdefault('profile', {})['exit_type'] = 'Normal'
        path.write_text(json.dumps(saved), encoding='utf-8')
    time.sleep(1)


def windows():
    """The visible windows of the browser."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(window, _):
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(window, name, 64)
        if name.value == 'Chrome_WidgetWin_1' and user32.IsWindowVisible(window):
            box = wintypes.RECT()
            user32.GetWindowRect(window, ctypes.byref(box))
            if box.right - box.left > 400 and box.bottom - box.top > 300:
                found.append(window)
        return True

    user32.EnumWindows(each, 0)
    return found


def to_front():
    window = windows()[0]
    user32.keybd_event(0x12, 0, 0, 0)  # Windows lets a program to the front after a key.
    user32.SetForegroundWindow(window)
    user32.keybd_event(0x12, 0, 2, 0)
    time.sleep(.5)
    print('   in front:', user32.GetForegroundWindow() == window, flush=True)


def forget_files():
    """Empties the memory in which Windows keeps files, as after switching the computer on."""
    advapi32, kernel32 = ctypes.windll.advapi32, ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]

    class Privilege(ctypes.Structure):
        _pack_ = 4
        _fields_ = [('count', wintypes.DWORD), ('luid', ctypes.c_int64), ('attributes', wintypes.DWORD)]

    token = wintypes.HANDLE()
    advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x28, ctypes.byref(token))
    luid = ctypes.c_int64()
    advapi32.LookupPrivilegeValueW(None, 'SeProfileSingleProcessPrivilege', ctypes.byref(luid))
    wanted = Privilege(1, luid.value, 2)
    advapi32.AdjustTokenPrivileges(token, False, ctypes.byref(wanted), 0, None, None)
    for command in (3, 4):  # Write changed pages, then drop the standby list.
        value = ctypes.c_int(command)
        status = ctypes.windll.ntdll.NtSetSystemInformation(80, ctypes.byref(value), 4)
        if status:
            print('   could not empty the file memory:', hex(status & 0xffffffff), flush=True)


def targets():
    with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=20) as answer:
        return [t for t in json.load(answer) if t['type'] == 'page']


class Link:
    """A tab, spoken to over DevTools."""

    def __init__(self, target):
        self.target, self.number, self.events = target, 0, []
        self.socket = websocket.create_connection(target['webSocketDebuggerUrl'], timeout=60)

    def ask(self, method, **params):
        self.number += 1
        self.socket.send(json.dumps({'id': self.number, 'method': method, 'params': params}))
        while True:
            message = json.loads(self.socket.recv())
            if message.get('id') == self.number:
                return message.get('result', message)
            self.events.append((time.perf_counter(), message))

    def listen(self, seconds):
        end = time.perf_counter() + seconds
        while (left := end - time.perf_counter()) > 0:
            self.socket.settimeout(left)
            try:
                self.events.append((time.perf_counter(), json.loads(self.socket.recv())))
            except websocket.WebSocketTimeoutException:
                break
        self.socket.settimeout(60)

    def run(self, code):
        return self.ask('Runtime.evaluate', expression=code, returnByValue=True, awaitPromise=True,
                        userGesture=True).get('result', {}).get('value')

    def close(self):
        self.socket.close()


def open_tab(address='about:blank'):
    with urllib.request.urlopen(urllib.request.Request(
            f'http://127.0.0.1:{PORT}/json/new?{address}', method='PUT'), timeout=20) as answer:
        return json.load(answer)


def cycles(pid):
    """Short bursts of work slip through the ordinary clock of processes, not through this one."""
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle, count = wintypes.HANDLE(kernel32.OpenProcess(0x1000, False, pid)), ctypes.c_uint64()
    kernel32.QueryProcessCycleTime(handle, ctypes.byref(count))
    kernel32.CloseHandle(handle)
    return count.value


def cycles_in_second():
    """What a core that is busy all the time counts."""
    best = 0
    for _ in range(5):
        first, began = cycles(os.getpid()), time.perf_counter()
        while time.perf_counter() - began < .3:
            pass
        best = max(best, (cycles(os.getpid()) - first) / (time.perf_counter() - began))
    return best


def work():
    """Seconds of processor time, the number of switches and cycles, by process."""
    found = {}
    for process in psutil.process_iter(['name']):
        if process.info['name'] in ('chrome.exe', 'dwm.exe'):
            try:
                times, switches = process.cpu_times(), process.num_ctx_switches()
                line = ' '.join(process.cmdline()) if process.info['name'] == 'chrome.exe' else 'dwm'
            except psutil.Error:
                continue
            kind = 'dwm' if line == 'dwm' else next(
                (k for k in ('gpu-process', 'renderer', 'utility', 'crashpad') if '--type=' + k in line), 'browser')
            found[process.pid] = (kind, times.user + times.system, switches.voluntary + switches.involuntary,
                                  cycles(process.pid))
    return found


def busy(browser, what, seconds, action=None):
    """How much of one processor core the browser takes for a while."""
    before, began = work(), time.perf_counter()
    if action:
        action()
    left = seconds - (time.perf_counter() - began)
    if left > 0:
        time.sleep(left)
    after, took = work(), time.perf_counter() - began
    share, switches, clock = {}, 0, 0
    for pid, (kind, used, count, spent) in after.items():
        old = before.get(pid, (kind, 0, 0, 0))
        share[kind] = share.get(kind, 0) + 100 * (spent - old[3]) / took / SECOND
        clock += 100 * (used - old[1]) / took if kind != 'dwm' else 0
        if kind != 'dwm':
            switches += (count - old[2]) / took
    dwm = share.pop('dwm', 0)
    note(browser, what + ', % of a core', sum(share.values()))
    note(browser, what + ', wakes a second', switches)
    for kind in ('browser', 'gpu-process'):
        if kind in share:
            note(browser, f'{what}, {kind} alone, %', share[kind])
    print(f'    by the ordinary clock {clock:.2f}%', end='')
    print('   ', ', '.join(f'{k} {v:.2f}%' for k, v in sorted(share.items())), f'; dwm {dwm:.2f}%', flush=True)


def warm_up():
    """A new profile gets its ad rules and other parts in the first minute."""
    for browser in BROWSERS:
        start(browser, 'about:blank')
        time.sleep(70)
        stop(browser)


def launch(browser, what, *pages, cold=False, page=True):
    if cold:
        forget_files()
    time.sleep(2)
    painted.clear()
    began = time.perf_counter()
    start(browser, *pages, port=False)
    window = None
    while time.perf_counter() - began < 60:
        if not window and windows():
            window = time.perf_counter() - began
        if window and (painted or not page):
            break
        time.sleep(.005)
    if window:
        note(browser, what + ': window, ms', window * 1000)
    if page and painted:
        note(browser, what + ': page drawn, ms', (painted[0] - began) * 1000)
    time.sleep(3)
    stop(browser)


def part_start(site):
    for number in range(5):
        for browser in BROWSERS:
            launch(browser, 'cold start', site + 'start', cold=True)
    for number in range(8):
        for browser in BROWSERS:
            launch(browser, 'warm start', site + 'start')
    for number in range(5):
        for browser in BROWSERS:
            launch(browser, 'warm start, new tab', page=False)
    for browser in BROWSERS:
        start(browser, *(f'{site}tab{n}' for n in range(10)))
        time.sleep(15)
        stop(browser)
    for number in range(4):
        for browser in BROWSERS:
            launch(browser, 'start with 10 old tabs', '--restore-last-session')


WATCH = '''window.__lcp = 0; new PerformanceObserver(list => { for (const e of list.getEntries())
  window.__lcp = e.startTime; }).observe({type: 'largest-contentful-paint', buffered: true});'''
TIMES = '''(() => { const n = performance.getEntriesByType('navigation')[0] || {};
  const f = performance.getEntriesByName('first-contentful-paint')[0];
  return {title: document.title, first: f && f.startTime, ready: n.domContentLoadedEventEnd,
          load: n.loadEventEnd, largest: window.__lcp}; })()'''


def visit(browser, address):
    name = address.split('/')[2].removeprefix('www.')
    tab = Link(open_tab())
    for domain in ('Page', 'Network'):
        tab.ask(domain + '.enable')
    tab.ask('Network.clearBrowserCache')
    tab.ask('Page.addScriptToEvaluateOnNewDocument', source=WATCH)
    time.sleep(1)
    tab.events.clear()
    before = work()
    tab.ask('Page.navigate', url=address)
    tab.listen(20)
    after = work()
    used = sum(v[1] - before.get(pid, (0, 0, 0, 0))[1] for pid, v in after.items() if v[0] != 'dwm')
    size = sum(m['params']['encodedDataLength'] for _, m in tab.events if m.get('method') == 'Network.loadingFinished')
    count = sum(m.get('method') == 'Network.responseReceived' for _, m in tab.events)
    times = tab.run(TIMES) or {}
    print('   ', name, repr(times.get('title')), flush=True)
    for what, key in (('first content', 'first'), ('main content', 'largest'), ('page ready', 'ready'),
                      ('everything loaded', 'load')):
        if times.get(key):
            note(browser, f'{name}: {what}, ms', times[key])
    note(browser, f'{name}: work in 20 s, s', used)
    note(browser, f'{name}: MB', size / 1e6)
    note(browser, f'{name}: answers', count)
    tab.close()
    urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json/close/{tab.target["id"]}').close()


def part_pages(site):
    for number in range(3):
        for browser in BROWSERS:
            start(browser, 'about:blank')
            time.sleep(8)
            for address in SITES:
                attempt(visit, browser, address)
            stop(browser)


def switch_tabs():
    tabs = targets()
    for number in range(40):
        urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json/activate/{tabs[number % len(tabs)]["id"]}').close()
        time.sleep(.5)


def set_motion(on):
    path = profile('zentrix') / 'Local State'
    saved = json.loads(path.read_text(encoding='utf-8'))
    saved.setdefault('zentrix', {})['motion'] = on
    path.write_text(json.dumps(saved), encoding='utf-8')


def quiet(browser, label, site, sites=True):
    start(browser)
    time.sleep(25)
    to_front()
    busy(browser, 'new tab' + label, 40)
    user32.ShowWindow(windows()[0], 6)
    time.sleep(3)
    busy(browser, 'new tab, minimised' + label, 20)
    stop(browser)
    start(browser, site + 'one')
    time.sleep(20)
    to_front()
    busy(browser, 'one simple page' + label, 40)
    stop(browser)
    start(browser, site + 'endless')
    time.sleep(15)
    to_front()
    busy(browser, 'page that goes on loading' + label, 30)
    stop(browser)
    start(browser, *(f'{site}tab{n}' for n in range(8)))
    time.sleep(20)
    to_front()
    busy(browser, '40 tab switches in 20 s' + label, 21, switch_tabs)
    stop(browser)
    if sites:
        start(browser, *SITES[1:], SITES[0])
        time.sleep(90)
        to_front()
        busy(browser, '10 real sites after 1.5 min' + label, 60)
        stop(browser)


def part_idle(site):
    for number in range(2):
        for browser in BROWSERS:
            attempt(quiet, browser, '', site)
            stop(browser)
        if number == 0:
            set_motion(False)
            attempt(quiet, 'zentrix', ' (motion off)', site, False)
            stop('zentrix')
            set_motion(True)


def press(*keys):
    import pyautogui
    pyautogui.FAILSAFE = False
    pyautogui.hotkey(*keys)


def picture(name):
    """Goes into the log, to see what was measured."""
    import base64
    import io
    import pyautogui
    image = pyautogui.screenshot().convert('RGB')
    image.thumbnail((800, 800))
    data = io.BytesIO()
    image.save(data, 'JPEG', quality=60)
    print(f'PICTURE {name.replace(" ", "-")} {base64.b64encode(data.getvalue()).decode()}', flush=True)


def scenes(browser, label, site, number):
    import pyautogui
    pyautogui.FAILSAFE = False

    def fresh(*pages):
        stop(browser)
        start(browser, *pages)
        time.sleep(15)
        to_front()
        press('win', 'up')
        pyautogui.moveTo(900, 700)
        time.sleep(2)
        press('esc')
        time.sleep(1)

    def scene(name):
        if number == 0:
            picture(f'{browser} {name}{label}')
        busy(browser, name + label, 25)

    width, height = pyautogui.size()
    ring = (width // 2, 44 + round((height - 48 - 44) * .4))
    fresh()
    scene('new tab, whole screen')
    if browser == 'zentrix':
        pyautogui.click(*ring, button='right')
        pyautogui.moveTo(900, 700)
        time.sleep(2)
        scene('new tab, ring menu')
        press('esc')
        time.sleep(1)
        pyautogui.click(*ring)
        pyautogui.moveTo(900, 700)
        time.sleep(2)
        scene('new tab, line unfolded')
        press('esc')
        time.sleep(1)
        fresh()
    press('shift', 'esc')
    time.sleep(4)
    scene('new tab, task manager')
    fresh(site + 'one')
    scene('simple page, whole screen')
    if browser == 'zentrix':
        pyautogui.click(26, 22, button='right')
        pyautogui.moveTo(900, 700)
        time.sleep(2)
        scene('simple page, ring menu')
        press('esc')
    press('shift', 'esc')
    time.sleep(4)
    scene('simple page, task manager')
    stop(browser)


def part_scenes(site):
    for number in range(2):
        for browser in BROWSERS:
            attempt(scenes, browser, '', site, number)
            stop(browser)
    set_motion(False)
    attempt(scenes, 'zentrix', ' (motion off)', site, 1)
    stop('zentrix')


def origin(args):
    """Where in the code a task was asked for."""
    if isinstance(args, dict):
        for key in ('function_name', 'src_func'):
            if key in args:
                return f"{args.get('file_name', args.get('src_file', '?'))}: {args[key]}"
        for value in args.values():
            if found := origin(value):
                return found
    return None


def trace(name, seconds=10):
    """What the processes do while nobody does anything."""
    with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json/version') as answer:
        link = Link(json.load(answer))
    link.ask('Tracing.start', traceConfig={'includedCategories': [
        'toplevel', 'cc', 'viz', 'gpu', 'views', 'ui', 'browser', 'base'], 'excludedCategories': ['*']})
    time.sleep(seconds)
    link.ask('Tracing.end')
    while not any(m.get('method') == 'Tracing.tracingComplete' for _, m in link.events[-5:]):
        link.events.append((0, json.loads(link.socket.recv())))
    events = [e for _, m in link.events if m.get('method') == 'Tracing.dataCollected' for e in m['params']['value']]
    link.close()
    processes, threads = {}, {}
    for event in events:
        if event.get('name') == 'process_name':
            processes[event['pid']] = event['args']['name']
        if event.get('name') == 'thread_name':
            threads[event['pid'], event['tid']] = event['args']['name']
    tasks, names = {}, {}
    for event in events:
        kind = processes.get(event.get('pid'), '?')
        if event.get('ph') not in ('X', 'B', 'I', 'i') or kind not in ('Browser', 'GPU Process', 'Renderer'):
            continue
        thread = threads.get((event['pid'], event['tid']), '?')
        for where, key in ((names, (kind, event['name'])), (tasks, (kind, thread, origin(event.get('args'))))):
            if where is tasks and not key[2]:
                continue
            row = where.setdefault(key, [0, 0])
            row[0] += 1
            row[1] += event.get('dur', 0) / 1000
    for title, rows in (('TASKS', tasks), ('EVENTS', names)):
        print(f'{title} {name}: times a second, ms of work a second', flush=True)
        for key, (count, spent) in sorted(rows.items(), key=lambda r: -r[1][1])[:28]:
            print(f'    {count / seconds:7.1f} {spent / seconds:8.2f}  {" | ".join(key)}')
    for rows in (tasks, names):
        for key, (count, spent) in rows.items():
            if 'zentrix' in key[-1] or key[-1] in ('View::Paint', 'Widget::OnPaintLayer', 'LayerTreeHost::DoUpdateLayers',
                                                   'DirectRenderer::DrawFrame', 'Display::DrawAndSwap'):
                print(f'COUNT {name} | {count / seconds:.1f} a second, {spent / seconds:.2f} ms | {" | ".join(key)}')
    sys.stdout.flush()


def sizes(browser, what):
    total = 0
    for process in chromes():
        try:
            line, info = ' '.join(process.cmdline()), process.memory_full_info()
        except psutil.Error:
            continue
        kind = line.split('--type=')[1].split()[0] if '--type=' in line else 'browser'
        if '--utility-sub-type=' in line:
            kind += ' ' + line.split('--utility-sub-type=')[1].split()[0]
        total += info.uss
        print(f'    SIZE {browser} {what} | {kind} | {info.uss / 2**20:.0f} MB')
    note(browser, what + ', MB', total / 2**20)


def rest(browser, site, number):
    """YouTube and the settings are open, nothing plays: as the owner had it."""
    import pyautogui
    pyautogui.FAILSAFE = False
    settings = 'chrome://zentrix' if browser == 'zentrix' else 'chrome://settings'

    def scene(name, traced=True):
        if number == 0:
            picture(f'{browser} {name}')
        busy(browser, name, 25)
        sizes(browser, name)
        if number == 0 and traced:
            attempt(trace, f'{browser} {name}')

    start(browser, 'https://www.youtube.com/')
    time.sleep(20)
    to_front()
    press('win', 'up')
    pyautogui.moveTo(900, 700)
    time.sleep(10)
    scene('YouTube in front')
    Link(targets()[0]).ask('Page.navigate', url='https://www.youtube.com/watch?v=aqz-KE-bpKQ')
    time.sleep(20)
    tab = Link(targets()[0])
    print('    film:', tab.run('(() => { const v = document.querySelector("video"); if (!v) return "no video";'
                              ' const t = [v.currentTime, v.paused, v.readyState]; v.pause(); return String(t); })()'))
    tab.close()
    time.sleep(8)
    scene('YouTube film on pause')
    open_tab(settings)
    time.sleep(12)
    to_front()
    scene('YouTube and settings')
    press('shift', 'esc')
    time.sleep(5)
    scene('YouTube, settings, task manager')
    stop(browser)
    start(browser, site + 'video-film.webm')
    time.sleep(10)
    tab = Link(targets()[0])
    tab.run('document.querySelector("video").play().then(() => 1)')
    time.sleep(4)
    tab.run('document.querySelector("video").pause()')
    tab.close()
    to_front()
    press('win', 'up')
    pyautogui.moveTo(900, 700)
    time.sleep(8)
    scene('our film on pause')


def part_rest(site):
    make_films()
    for number in range(2):
        for browser in BROWSERS:
            attempt(rest, browser, site, number)
            stop(browser)


def gpu_dump(name):
    """What the memory of the GPU process is taken by."""
    with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json/version') as answer:
        link = Link(json.load(answer))
    link.ask('Tracing.start', traceConfig={
        'includedCategories': ['disabled-by-default-memory-infra'], 'excludedCategories': ['*'],
        'memoryDumpConfig': {'triggers': []}})
    link.ask('Tracing.requestMemoryDump', levelOfDetail='detailed')
    link.ask('Tracing.end')
    while not any(m.get('method') == 'Tracing.tracingComplete' for _, m in link.events[-5:]):
        link.events.append((0, json.loads(link.socket.recv())))
    events = [e for _, m in link.events if m.get('method') == 'Tracing.dataCollected' for e in m['params']['value']]
    link.close()
    processes = {e['pid']: e['args']['name'] for e in events if e.get('name') == 'process_name'}
    for kind in ('GPU Process', 'Browser'):
        rows = {}
        for event in events:
            if processes.get(event.get('pid')) != kind:
                continue
            for path, info in event.get('args', {}).get('dumps', {}).get('allocators', {}).items():
                size = info.get('attrs', {}).get('size')
                if size and path.count('/') <= 2:
                    path = re.sub(r'0x[0-9a-fA-F]+|[0-9A-F]{8,}|\d+', 'N', path)
                    row = rows.setdefault(path, [0, 0])
                    row[0] += 1
                    row[1] += int(size['value'], 16) / 2**20
        print(f'INSIDE {name}, {kind}', flush=True)
        for path, (count, size) in sorted(rows.items(), key=lambda r: -r[1][1])[:22]:
            print(f'    {size:8.1f} MB {count:5} x {path}')
    sys.stdout.flush()


def owner(browser, label, traced):
    """A new tab in front of YouTube, a mailbox and Steam, for some minutes."""
    import pyautogui
    pyautogui.FAILSAFE = False
    start(browser, 'https://www.youtube.com/', 'https://mail.google.com/', 'https://steamcommunity.com/')
    time.sleep(25)
    to_front()
    press('win', 'up')
    press('ctrl', 't')
    pyautogui.moveTo(900, 700)
    time.sleep(15)
    picture(f'{browser}{label}')
    for turn in range(6):
        busy(browser, f'new tab and 3 sites{label}, minute {turn / 2:.1f}', 27)
        for process in chromes():
            line = ' '.join(process.cmdline())
            if '--type=' not in line or '--type=gpu-process' in line:
                info = process.memory_full_info()
                kind = 'GPU' if '--type=' in line else 'browser'
                note(browser, f'{kind} memory{label}, minute {turn / 2:.1f}, MB', info.private / 2**20)
        if turn in (0, 5):
            attempt(gpu_dump, f'{browser}{label} minute {turn / 2}')
    sizes(browser, 'new tab and 3 sites' + label)
    if traced:
        attempt(trace, f'{browser} new tab and 3 sites{label}')
    stop(browser)


def part_owner(site):
    for browser in BROWSERS:
        attempt(owner, browser, '', True)
        stop(browser)
    set_motion(False)
    attempt(owner, 'zentrix', ' (motion off)', True)
    stop('zentrix')


def part_ownergpu(site):
    """The same, drawn the way a video card does it, by the one that Windows imitates."""
    EXTRA.extend(['--use-angle=d3d11-warp', '--ignore-gpu-blocklist', '--enable-gpu-rasterization'])
    part_owner(site)


def front(browser, label, *switches):
    """Which window is in front and what goes on moving in the other one."""
    import pyautogui
    pyautogui.FAILSAFE = False

    def title():
        name = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(user32.GetForegroundWindow(), name, 200)
        return name.value

    def scene(name):
        picture(f'{browser} {name}{label}')
        print('    in front:', title())
        busy(browser, name + label, 12)
        attempt(trace, f'{browser} {name}{label}', 6)
        print('    still in front:', title())

    EXTRA[:] = switches
    start(browser, 'chrome://zentrix' if browser == 'zentrix' else 'chrome://settings')
    time.sleep(10)
    to_front()
    press('win', 'up')
    press('ctrl', 't')
    pyautogui.moveTo(900, 720)
    time.sleep(12)
    scene('1 new tab in front')
    press('shift', 'esc')
    time.sleep(5)
    scene('2 task manager in front')
    main = next(w for w in windows() if w != user32.GetForegroundWindow())
    press('alt', 'tab')
    time.sleep(5)
    scene('3 back to the new tab by Alt+Tab')
    press('alt', 'tab')
    time.sleep(5)
    scene('4 task manager again')
    user32.ShowWindow(main, 9)  # Not the whole screen any more, both can be seen.
    user32.SetWindowPos(main, 0, 0, 0, 620, 720, 0x14)
    time.sleep(3)
    scene('5 task manager beside a smaller window')
    pyautogui.press('tab')
    press('ctrl', 'shift', 'esc')  # The task manager of Windows: another program in front.
    time.sleep(5)
    scene('6 another program in front')
    subprocess.run(['taskkill', '/IM', 'Taskmgr.exe', '/F'], capture_output=True)
    stop(browser)
    EXTRA.clear()


def part_front(site):
    gpu = ['--use-angle=d3d11-warp', '--ignore-gpu-blocklist', '--enable-gpu-rasterization']
    attempt(front, 'zentrix', '', *gpu)
    stop('zentrix')
    attempt(front, 'zentrix', ' (125%)', *gpu, '--force-device-scale-factor=1.25')
    stop('zentrix')
    attempt(front, 'chromium', '', *gpu)
    stop('chromium')


def flip(browser, label, *pages):
    """Goes from tab to tab once a second, then leaves the browser alone."""
    import pyautogui
    pyautogui.FAILSAFE = False
    count, going = len(pages) + 1, threading.Event()

    def turn():
        number = 0
        while going.is_set():
            pyautogui.hotkey('ctrl', str(number % count + 1))
            number += 1
            time.sleep(1)

    def memory(when):
        for process in chromes():
            if '--type=gpu-process' in ' '.join(process.cmdline()):
                note(browser, f'GPU memory{label}, {when}, MB', process.memory_full_info().private / 2**20)

    start(browser, *pages)
    time.sleep(20)
    to_front()
    press('win', 'up')
    press('ctrl', 't')
    pyautogui.moveTo(900, 720)
    time.sleep(15)
    memory('before')
    going.set()
    thread = threading.Thread(target=turn, daemon=True)
    thread.start()
    for number in range(4):
        busy(browser, f'a switch every second{label}', 30)
        memory(f'after {number * 30 + 30} s of switching')
    attempt(trace, f'{browser} switching{label}', 6)
    attempt(gpu_dump, f'{browser} switching{label}')
    going.clear()
    thread.join()
    picture(f'{browser} switching{label}')
    time.sleep(12)
    busy(browser, f'after the switching{label}', 15)
    memory('30 s later')
    time.sleep(30)
    memory('60 s later')
    attempt(gpu_dump, f'{browser} after the switching{label}')
    stop(browser)


def flips(*pages, switches=()):
    EXTRA[:] = ['--use-angle=d3d11-warp', '--ignore-gpu-blocklist', '--enable-gpu-rasterization', *switches]
    settings = {'zentrix': 'chrome://zentrix', 'chromium': 'chrome://settings'}
    for browser in BROWSERS:
        attempt(flip, browser, '', *(pages or [settings[browser]]))
        stop(browser)
    set_motion(False)
    attempt(flip, 'zentrix', ' (motion off)', *(pages or [settings['zentrix']]))
    stop('zentrix')


def part_flip(site):
    flips()


def part_fliplarge(site):
    flips(switches=['--force-device-scale-factor=1.25'])


def part_flipsites(site):
    flips('https://www.youtube.com/', 'https://mail.google.com/', 'https://steamcommunity.com/')


def compare(browser, site, label):
    """What moves in Zentrix, and the rest after it."""
    import pyautogui
    pyautogui.FAILSAFE = False

    def scene(name, seconds, action=None):
        busy(browser, name + label, seconds, action)

    def turns(count, pause, times):
        for number in range(times):
            pyautogui.hotkey('ctrl', str(number % count + 1))
            time.sleep(pause)

    def ready():
        time.sleep(15)
        to_front()
        press('win', 'up')
        pyautogui.moveTo(900, 720)
        time.sleep(4)

    start(browser, 'chrome://zentrix')
    ready()
    scene('first 10 s of a new tab', 10, lambda: press('ctrl', 't'))
    time.sleep(8)
    scene('new tab at rest', 20)
    attempt(trace, f'{browser} new tab at rest{label}', 5)
    scene('settings and new tab, a switch every second', 30, lambda: turns(2, 1, 28))
    time.sleep(14)
    scene('rest after the switches', 15)
    attempt(trace, f'{browser} rest after the switches{label}', 5)
    stop(browser)
    start(browser, *(f'{site}tab{n}' for n in range(8)))
    ready()
    scene('40 switches of ordinary tabs in 20 s', 21, lambda: turns(8, .5, 40))
    stop(browser)


def compares(site, label, *switches):
    EXTRA[:] = ['--use-angle=d3d11-warp', '--ignore-gpu-blocklist', '--enable-gpu-rasterization', *switches]
    for number in range(2):
        for browser in BROWSERS:
            attempt(compare, browser, site, label)
            stop(browser)


def part_compare(site):
    compares(site, '')


def part_comparelarge(site):
    compares(site, ' (125%)', '--force-device-scale-factor=1.25')


def make_films():
    import imageio_ffmpeg
    make = [imageio_ffmpeg.get_ffmpeg_exe(), '-loglevel', 'error', '-y',
            '-f', 'lavfi', '-i', 'mandelbrot=size=1920x1080:rate=30', '-f', 'lavfi', '-i', 'sine=300',
            '-t', '30', '-pix_fmt', 'yuv420p', '-b:v', '5M']
    subprocess.run([*make, '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '7', '-row-mt', '1',
                    '-c:a', 'libopus', str(FOLDER / 'film.webm')], check=True)
    subprocess.run([*make, '-c:v', 'libx264', '-preset', 'veryfast', '-c:a', 'aac', '-movflags', 'faststart',
                    str(FOLDER / 'film.mp4')], check=True)


def part_video(site):
    make_films()
    for number in range(3):
        for browser in BROWSERS:
            for film in ('film.webm', 'film.mp4'):
                attempt(play, browser, film, site)
                stop(browser)


def play(browser, film, site):
    start(browser, site + 'video-' + film)
    time.sleep(10)
    tab = Link(next(t for t in targets() if 'video-' in t['url']))
    print('   ', film, 'plays:', tab.run('document.querySelector("video").play().then(() => "yes", e => String(e))'))
    to_front()
    time.sleep(5)
    frames = '(() => { const q = document.querySelector("video").getVideoPlaybackQuality();' \
             ' return [q.totalVideoFrames, q.droppedVideoFrames]; })()'
    first = tab.run(frames)
    if not first or not first[0]:
        print('   ', browser, 'cannot play', film, flush=True)
        return
    busy(browser, film, 40)
    last = tab.run(frames)
    note(browser, film + ', frames', last[0] - first[0])
    note(browser, film + ', dropped frames', last[1] - first[1])
    tab.close()


def part_script(site):
    for number in range(2):
        for browser in BROWSERS:
            start(browser, 'https://browserbench.org/Speedometer3.1/?startAutomatically=true')
            time.sleep(5)
            to_front()
            tab = Link(next(t for t in targets() if 'browserbench' in t['url']))
            limit, value = time.monotonic() + 720, None
            while time.monotonic() < limit and not value:
                time.sleep(5)
                value = tab.run('(document.querySelector("#result-number") || {}).textContent')
            print('   Speedometer:', repr(value), flush=True)
            if value:
                note(browser, 'Speedometer 3.1, points', float(value))
            tab.close()
            stop(browser)


def attempt(action, *arguments):
    try:
        action(*arguments)
    except Exception:  # The other numbers are worth keeping.
        print('Failed:', action.__name__, arguments, flush=True)
        traceback.print_exc()


def main():
    global SECOND
    SECOND = cycles_in_second()
    FOLDER.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print('Machine', psutil.virtual_memory().total >> 20, 'MB,', os.cpu_count(), 'cores', flush=True)
    print(f'A core counts {SECOND / 1e9:.2f} billion a second', flush=True)
    warm_up()
    globals()['part_' + PART](f'http://127.0.0.1:{server.server_port}/')
    print('SUMMARY (median, lowest, highest)')
    for what in dict.fromkeys(what for what, _ in results):
        for browser in ('chromium', 'old', 'zentrix'):
            values = results.get((what, browser))
            if values:
                print(f'SUMMARY {what} | {browser} | {statistics.median(values):.1f} | '
                      f'{min(values):.1f} | {max(values):.1f} | {len(values)}', flush=True)


main()
