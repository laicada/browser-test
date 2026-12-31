"""Measures how much memory a built browser takes, process by process."""

import collections
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil
import websocket

CHROME, FOLDER, KIND, OPTIONS = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4:]
PORT = 9333
sys.stdout.reconfigure(encoding='utf-8')
MB = 1 << 20

# The same in every run: many elements, some script data, a picture on a canvas.
PAGE = '''<!doctype html><meta charset="utf-8"><title>Page %s</title>
<style>.card{border:1px solid #ccc;padding:8px;margin:4px;display:inline-block;width:180px}</style>
<h1>Page %s</h1><div id="all"></div><script>
const all = document.getElementById('all'); window.kept = [];
for (let i = 0; i < 3000; i++) { const card = document.createElement('div');
  card.className = 'card item-' + i % 200 + ' block' + i; card.innerHTML =
  `<h3 class="title-${i}">Name ${i}</h3><p>Some text of the card</p><a href="/${i}">More</a>`;
  all.append(card); kept.push({i, text: 'value ' + i, list: [i, i + 1, i + 2]}); }
</script>'''

SITES = ['https://www.youtube.com/', 'https://github.com/chromium/chromium', 'https://www.independent.co.uk/',
         'https://edition.cnn.com/', 'https://www.theguardian.com/', 'https://en.wikipedia.org/wiki/Web_browser',
         'https://www.twitch.tv/', 'https://www.bbc.com/', 'https://sinoptik.ua/', 'https://www.speedtest.net/']


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.headers['Host'].split('.')[0]
        body = (PAGE % (name, name)).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def start(*pages):
    subprocess.Popen([str(CHROME), f'--user-data-dir={FOLDER / "profile"}', '--no-first-run',
                      '--no-default-browser-check', '--window-size=1280,900', '--remote-allow-origins=*',
                      f'--remote-debugging-port={PORT}', *OPTIONS, *pages],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop():
    subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F', '/T'], capture_output=True)
    time.sleep(3)
    # After a crash the browser only offers the tabs of the last time and keeps
    # no new ones until it is answered, so this has to look like a proper end.
    path = FOLDER / 'profile' / 'Default' / 'Preferences'
    if path.exists():
        saved = json.loads(path.read_text(encoding='utf-8'))
        saved.setdefault('profile', {})['exit_type'] = 'Normal'
        path.write_text(json.dumps(saved), encoding='utf-8')


def measure(name):
    kinds = collections.defaultdict(list)
    for process in psutil.process_iter(['name']):
        if process.info['name'] != 'chrome.exe':
            continue
        try:
            line = ' '.join(process.cmdline())
            info = process.memory_full_info()
        except psutil.Error:
            continue
        kind = re.search(r'--type=([\w-]+)', line)
        kind = kind[1] if kind else 'browser'
        part = re.search(r'--utility-sub-type=([\w.]+)', line)
        if part:
            kind += ' ' + part[1].split('.')[-1]
        if '--extension-process' in line:
            kind += ' extension'
        kinds[kind].append((info.uss / MB, info.private / MB))
    total = [sum(p[i] for ps in kinds.values() for p in ps) for i in (0, 1)]
    print(f'MEMORY {KIND} | {name} | all: {sum(map(len, kinds.values()))} processes, '
          f'{total[0]:.0f} MB in use, {total[1]:.0f} MB private', flush=True)
    for kind, processes in sorted(kinds.items(), key=lambda item: -sum(p[0] for p in item[1])):
        print(f'   {kind}: {len(processes)} = {sum(p[0] for p in processes):.0f} MB in use, '
              f'{sum(p[1] for p in processes):.0f} private  [' +
              ' '.join(f'{p[0]:.0f}' for p in sorted(processes, reverse=True)) + ']', flush=True)


def targets():
    with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json') as answer:
        return [t for t in json.load(answer) if t['type'] == 'page']


def in_settings(link, code):
    """Runs a line in the settings page and returns what it gives."""
    link.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate',
                          'params': {'expression': code, 'returnByValue': True}}))
    while True:
        message = json.loads(link.recv())
        if message.get('id') == 1:
            return message.get('result', {}).get('result', {}).get('value', message)


def first_launches():
    """How soon a brand-new profile shows its question and gets its ad rules."""
    for number in range(6):
        folder = FOLDER / f'new-{number}'
        begin = time.monotonic()
        subprocess.Popen([str(CHROME), f'--user-data-dir={folder}', '--remote-allow-origins=*',
                          f'--remote-debugging-port={PORT}'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        link, seen = None, {}
        while time.monotonic() - begin < 60 and len(seen) < 3:
            now = round(time.monotonic() - begin, 1)
            if 'rules' not in seen and any((folder / 'Subresource Filter').glob('**/Ruleset Data')):
                seen['rules'] = now
            try:
                if not link:
                    page = next(t for t in targets() if 'zentrix' in t['url'])
                    link = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=20)
                    seen['page'] = now
                if 'question' not in seen and in_settings(link, '!!document.querySelector(".step")') is True:
                    seen['question'] = now
                    print('FOCUS', in_settings(link, 'document.hasFocus()'))
            except (OSError, StopIteration):
                pass
            time.sleep(.1)
        print('FIRST', KIND, number, seen, flush=True)
        if link:
            link.close()
        subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F', '/T'], capture_output=True)
        time.sleep(3)


def put_to_sleep():
    """The memory part of the settings: what it says and what its button does."""
    # A new profile has no ad rules for the pages it starts with.
    start('about:blank')
    time.sleep(20)
    stop()
    start(*SITES)
    time.sleep(75)
    with urllib.request.urlopen(urllib.request.Request(
            f'http://127.0.0.1:{PORT}/json/new?chrome://zentrix', method='PUT')) as answer:
        page = json.load(answer)
    link = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=30)
    time.sleep(8)
    shown = 'memory.small.textContent + "\\n" + heavy.innerText'
    measure('10 real sites and the settings')
    print('SHOWN', in_settings(link, shown), flush=True)
    print('PRESS', in_settings(link, 'const off = rest.disabled; rest.click(); "disabled: " + off'), flush=True)
    for seconds in (10, 20):
        time.sleep(seconds)
        measure(f'put to sleep, {seconds} s later')
        print('SHOWN', in_settings(link, shown), flush=True)
    link.close()
    stop()


def dump(name):
    """What the memory is taken by inside each process."""
    with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json/version') as answer:
        address = json.load(answer)['webSocketDebuggerUrl']
    link = websocket.create_connection(address, timeout=60)
    events = []

    def ask(number, method, until=None, **params):
        link.send(json.dumps({'id': number, 'method': method, 'params': params}))
        while True:
            message = json.loads(link.recv())
            if message.get('method') == 'Tracing.dataCollected':
                events.extend(message['params']['value'])
            if message.get('method') == until if until else message.get('id') == number:
                return message

    ask(1, 'Tracing.start', traceConfig={
        'includedCategories': ['disabled-by-default-memory-infra'], 'excludedCategories': ['*'],
        'memoryDumpConfig': {'triggers': []}})
    print('DUMP', KIND, name, ask(2, 'Tracing.requestMemoryDump', levelOfDetail='detailed').get('result'))
    ask(3, 'Tracing.end', until='Tracing.tracingComplete')
    link.close()
    names, sizes = {}, collections.defaultdict(lambda: collections.defaultdict(float))
    for event in events:
        if event.get('name') == 'process_name':
            names[event['pid']] = event['args']['name']
        for path, info in event.get('args', {}).get('dumps', {}).get('allocators', {}).items():
            size = info.get('attrs', {}).get('size')
            # A few levels are enough, without the numbers of single objects.
            if size and path.count('/') <= 3:
                path = re.sub(r'0x[0-9a-fA-F]+|\d{2,}', 'N', path)
                sizes[event['pid']][path] += int(size['value'], 16) / MB
    grouped = collections.defaultdict(list)
    for pid, paths in sizes.items():
        grouped[names.get(pid, '?')].append(paths)
    for kind, processes in grouped.items():
        together = collections.Counter()
        for paths in processes:
            together.update(paths)
        print(f'  {kind} x{len(processes)}')
        for path, size in together.most_common(60 if len(processes) < 3 else 45):
            if size / len(processes) >= .7:
                print(f'    {size / len(processes):8.1f} MB each  {path}')
    sys.stdout.flush()


def watch_start(name, *pages):
    """The first minute after a start, second by second."""
    start(*pages)
    began, row = time.monotonic(), []
    while time.monotonic() < began + 75:
        sizes = {}
        for process in psutil.process_iter(['name']):
            if process.info['name'] == 'chrome.exe':
                try:
                    first = not any(p.startswith('--type=') for p in process.cmdline())
                    sizes[process.pid] = (first, process.memory_full_info().uss / MB)
                except psutil.Error:
                    pass
        row.append((time.monotonic() - began, len(sizes), sum(v for f, v in sizes.values() if f),
                    sum(v for _, v in sizes.values())))
        time.sleep(1 if len(row) < 30 else 4)
    print(f'START {KIND} | {name} | highest {max(r[3] for r in row):.0f} MB, at the end {row[-1][3]:.0f} MB, '
          f'main process highest {max(r[2] for r in row):.0f} MB, at the end {row[-1][2]:.0f} MB', flush=True)
    print('   seconds:processes:main:all ' + ' '.join(f'{t:.0f}:{n}:{m:.0f}:{a:.0f}' for t, n, m, a in row), flush=True)
    measure(name)
    print('   open:', [t['url'][:40] for t in targets()], flush=True)
    stop()


def attempt(action, *arguments):
    try:
        action(*arguments)
    except Exception as error:  # The other numbers are worth keeping.
        print('Failed:', action.__name__, repr(error), flush=True)


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print('Machine', psutil.virtual_memory().total // MB, 'MB,', os.cpu_count(), 'cores', flush=True)
    profile = FOLDER / 'profile' / 'Default'
    profile.mkdir(parents=True, exist_ok=True)
    if KIND.endswith('no-ads-rules'):
        (profile / 'Preferences').write_text(json.dumps(
            {'profile': {'default_content_setting_values': {'ads': 1}}}))
    if KIND.endswith('-start'):
        watch_start('first start', 'about:blank')
        watch_start('second start', 'about:blank')
        watch_start('third start', 'about:blank')
        watch_start('start with 4 real sites', *SITES[:4])
        return
    if KIND.endswith('-sites'):
        watch_start('first start', 'about:blank')
        start(*SITES)
        for seconds in (45, 45, 60, 120):
            time.sleep(seconds)
            measure(f'10 real sites, {seconds} s later')
        stop()
        return
    if KIND.endswith('-first'):
        first_launches()
        return
    if KIND.endswith('-sleep'):
        put_to_sleep()
        return
    if KIND.endswith('-restart'):
        # The tabs of the last time come back.
        watch_start('first start', 'about:blank')
        start(*SITES)
        time.sleep(60)
        measure('10 real sites')
        # Closed through DevTools, the browser would forget its tabs.
        stop()
        watch_start('start with the 10 tabs of the last time', '--restore-last-session')
        return
    # A new profile gets its lists and other parts in the first minute.
    start('about:blank')
    time.sleep(60)
    stop()
    start('about:blank')
    time.sleep(40)
    measure('one empty tab')
    attempt(dump, 'one empty tab')
    stop()
    start(*(f'http://site{n}.localhost:{server.server_port}/' for n in range(10)))
    time.sleep(50)
    measure('10 equal pages')
    attempt(dump, '10 equal pages')
    stop()
    start(*SITES)
    time.sleep(100)
    measure('10 real sites')
    attempt(dump, '10 real sites')
    time.sleep(120)
    measure('10 real sites, 2 minutes later')
    for target in targets()[1:]:
        urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json/close/{target["id"]}').close()
    time.sleep(40)
    measure('all but one closed')
    stop()


main()
