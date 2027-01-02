"""Counts how often the browser draws while nobody does anything. It must not, at any refresh rate.

python scripts/rest.py D:/dist/Chrome-bin/chrome.exe D:/rest
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import websocket

PORT = 9334
SECONDS = 5
# The caret of the address line blinks twice a second.
MOST = 3
PAGE = 'data:text/html,<title>Page</title><h1>A page</h1>'
DRAWN = 'Display::DrawAndSwap'


def count_frames(port=PORT, seconds=SECONDS):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/json/version', timeout=20) as answer:
        socket = websocket.create_connection(json.load(answer)['webSocketDebuggerUrl'], timeout=60,
                                             suppress_origin=True)
    socket.send(json.dumps({'id': 1, 'method': 'Tracing.start', 'params': {
        'traceConfig': {'includedCategories': ['viz'], 'excludedCategories': ['*']}}}))
    while json.loads(socket.recv()).get('id') != 1:
        pass
    time.sleep(seconds)
    socket.send(json.dumps({'id': 2, 'method': 'Tracing.end'}))
    drawn = 0
    while True:
        message = json.loads(socket.recv())
        if message.get('method') == 'Tracing.dataCollected':
            drawn += sum(e.get('name') == DRAWN and e.get('ph') in 'XB' for e in message['params']['value'])
        elif message.get('method') == 'Tracing.tracingComplete':
            break
    socket.close()
    return drawn / seconds


def main():
    import pyautogui
    from PIL import ImageGrab
    pyautogui.FAILSAFE = False
    chrome, folder = Path(sys.argv[1]), Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    key = pyautogui.hotkey
    bad = []

    def check(name, moves=False):
        frames = count_frames()
        if not moves and frames > MOST:
            # Once more: the system itself may have drawn something.
            time.sleep(3)
            frames = count_frames()
        ImageGrab.grab().save(folder / f'rest-{name.replace(" ", "-")}.png')
        fine = frames > MOST if moves else frames <= MOST
        print(f'REST {"good" if fine else "BAD"} | {name}: {frames:.1f} frames a second', flush=True)
        if not fine:
            bad.append(name)

    subprocess.Popen([str(chrome), f'--user-data-dir={folder / "profile"}', '--no-first-run',
                      '--no-default-browser-check', '--lang=ru', '--start-maximized',
                      '--force-prefers-no-reduced-motion', f'--remote-debugging-port={PORT}', PAGE])
    time.sleep(15)
    pyautogui.moveTo(700, 600)
    check('a page')
    key('ctrl', 't')
    time.sleep(1.5)
    # If this counts nothing, the counter is broken.
    check('a new tab that breathes', moves=True)
    time.sleep(8)
    check('a new tab')
    key('shift', 'esc')
    time.sleep(12)
    check('a new tab behind the task manager')
    key('alt', 'f4')
    time.sleep(13)
    key('ctrl', 't')
    time.sleep(1)
    pyautogui.write('chrome://zentrix/', interval=.02)
    key('enter')
    time.sleep(5)
    check('the settings')
    key('shift', 'esc')
    time.sleep(8)
    check('the settings behind the task manager')
    key('alt', 'f4')
    time.sleep(1)
    subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F', '/T'], capture_output=True)
    if bad:
        raise SystemExit('The browser draws while it rests: ' + ', '.join(bad))


if __name__ == '__main__':
    main()
