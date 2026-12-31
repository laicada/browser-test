"""Makes the browser crash at its end and prints where, with names once there is a map."""

import bisect
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

CHROME = Path('D:/dist/Chrome-bin/chrome.exe')
MAP = Path('D:/chrome.map')
CDB = Path('C:/Program Files (x86)/Windows Kits/10/Debuggers/x64/cdb.exe')
WORK = Path('D:/crash')


def is_running():
    return 'chrome.exe' in subprocess.run(['tasklist', '/FI', 'IMAGENAME eq chrome.exe'],
                                          capture_output=True, text=True).stdout


def close_once(name, keys, pages):
    import pyautogui
    profile = WORK / f'{name}-{int(time.time())}'
    subprocess.Popen([str(CHROME), f'--user-data-dir={profile}', '--no-first-run',
                      '--no-default-browser-check', '--lang=ru', '--start-maximized', *pages],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(12)
    pyautogui.hotkey(*keys)
    for _ in range(40):
        time.sleep(.5)
        if not is_running():
            break
    time.sleep(2)
    if is_running():
        print(f'{name}: STILL RUNNING', flush=True)
        subprocess.run(['taskkill', '/IM', 'chrome.exe', '/F'], capture_output=True)
        time.sleep(2)
    dumps = list(profile.glob('Crashpad/reports/*.dmp'))
    print(f'=== {name}: {len(dumps)} crash reports', flush=True)
    return dumps


def read_map():
    """The addresses of the functions, from the start of the library, and their names."""
    found = []
    base = 0x180000000
    if MAP.exists():
        with MAP.open(encoding='utf-8', errors='replace') as file:
            for line in file:
                match = re.match(r'\s*[0-9a-f]{4}:[0-9a-f]{8}\s+(\S+)\s+([0-9a-f]{16})\s', line)
                if match:
                    found.append((int(match[2], 16) - base, match[1]))
                elif 'Preferred load address' in line:
                    base = int(line.split()[-1], 16)
    found.sort()
    print(len(found), 'names in the map', flush=True)
    return found


def explain(dump, names):
    text = subprocess.run([str(CDB), '-z', str(dump), '-c',
                           '.symopt+0x40; lm m chrome; lm m chrome_elf; .ecxr; .exr -1; kn 90; '
                           'ub @rip L12; u @rip L6; q'],
                          capture_output=True, text=True, errors='replace').stdout
    print(text[text.find('lm m'):][:14000] if not names else '', flush=True)
    base = re.search(r'^([0-9a-f`]+) ([0-9a-f`]+)\s+chrome\s', text, re.M | re.I)
    if not base or not names:
        return
    first, last = (int(part.replace('`', ''), 16) for part in base.groups())
    keys = [address for address, _ in names]
    seen = []
    for word in re.findall(r'\b[0-9a-f]{8}`[0-9a-f]{8}\b', text[text.find('.exr'):]):
        address = int(word.replace('`', ''), 16)
        if first < address < last:
            index = bisect.bisect_right(keys, address - first) - 1
            line = f'{address - first:9x} +{address - first - keys[index]:<5x} {names[index][1][:220]}'
            if not seen or seen[-1] != line:
                seen.append(line)
    print('\n'.join(seen[:120]), flush=True)


def crash():
    names = read_map()
    for name, keys, pages in [('all-windows', ('ctrl', 'shift', 'w'), ['https://example.com']),
                              ('window', ('alt', 'f4'), []),
                              ('tab', ('ctrl', 'w'), ['https://example.com'])]:
        for dump in close_once(name, keys, pages)[:1]:
            explain(dump, names)
    # The player, a film and rooms: what the short look goes through.
    for path in Path('D:/').glob('look-again*'):
        shutil.rmtree(path, ignore_errors=True)
    look = subprocess.run([sys.executable, 'scripts/look.py', str(CHROME), 'D:/look', '--again'],
                          capture_output=True, text=True, errors='replace').stdout
    print('\n'.join(line for line in look.splitlines() if len(line) < 120)[-3000:], flush=True)
    dumps = list(Path('D:/').glob('look-again/Crashpad/reports/*.dmp'))
    print(f'=== the short look: {len(dumps)} crash reports', flush=True)
    for dump in dumps[:2]:
        explain(dump, names)


def link():
    from ci import OUT, SRC, build_environment
    changed = 0
    for file in OUT.glob('obj/chrome/*.ninja'):
        text = file.read_text(encoding='utf-8')
        if re.search(r'^build \S*chrome\.dll', text, re.M):
            new = re.sub(r'^(\s*ldflags = .*)$', rf'\1 /map:{MAP.as_posix().replace(":", "$:")}', text, flags=re.M)
            changed += new != text
            file.write_text(new, encoding='utf-8', newline='\n')
            print('changed', file, flush=True)
    if not changed:
        raise SystemExit('The library is not in the build files')
    subprocess.run([str(SRC / 'third_party/siso/cipd/siso.exe'), 'ninja', '--offline',
                    '-C', str(OUT), 'chrome.dll'], cwd=SRC, env=build_environment(), check=True)
    old = next(CHROME.parent.glob('*/chrome.dll'))
    print('The same size:', old.stat().st_size, (OUT / 'chrome.dll').stat().st_size, flush=True)
    shutil.copy2(OUT / 'chrome.dll', old)


if __name__ == '__main__':
    {'crash': crash, 'link': link}[sys.argv[1]]()
