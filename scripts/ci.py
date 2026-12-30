"""Builds Chromium for Windows in stages that each fit into one GitHub job."""

import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# Absolute paths are part of the build state, so they must not change between stages.
ROOT = Path('D:/cr')
SRC = ROOT / 'src'
OUT = SRC / 'out' / 'Default'
DEPOT_TOOLS = ROOT / 'depot_tools'
PACK = Path('D:/pack')
DIST = Path('D:/dist')
PATCH = REPO / 'patches' / 'zentrix.patch'
VERSION = 'chrome/VERSION'
# Lives in the build folder, so it travels with the checkpoint.
PATCH_TIMES = OUT / 'zentrix_times.json'

GOOGLESOURCE = 'https://chromium.googlesource.com'
TARGETS = ['chrome', 'mini_installer']
STOP_GRACE_SECONDS = 10 * 60
MIN_RETRY_SECONDS = 10 * 60
MAX_ATTEMPTS = 3
GIB = 2**30


def log(message):
    print(f'[{time.strftime("%H:%M:%S")}] {message}', flush=True)


def run(command, **kwargs):
    command = [str(part) for part in command]
    log('+ ' + ' '.join(command))
    return subprocess.run(command, check=kwargs.pop('check', True), **kwargs)


def set_output(name, value):
    log(f'{name}={value}')
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as file:
        file.write(f'{name}={value}\n')


def summary(text):
    log(text)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as file:
        file.write(f'- {text}\n')


def build_environment():
    env = os.environ.copy()
    env.update({
        # Chromium's own Python comes first for "python3"; ours is started by full path.
        'PATH': str(DEPOT_TOOLS) + os.pathsep + env['PATH'],
        'DEPOT_TOOLS_UPDATE': '0',
        'DEPOT_TOOLS_WIN_TOOLCHAIN': '0',
        'DEPOT_TOOLS_METRICS': '0',
        'PYTHONUTF8': '1',
        'PYTHONDONTWRITEBYTECODE': '1',
    })
    return env


# --- Preparing the sources ---------------------------------------------------


def checkout(url, revision, target, env):
    if not (target / '.git').exists():
        run(['git', 'init', '-q', target])
        run(['git', '-C', target, 'remote', 'add', 'origin', url])
    # Depth 2: the lastchange hook looks at the parent commit.
    retry(['git', '-C', target, 'fetch', '-q', '--depth=2', 'origin', revision], env=env)
    run(['git', '-C', target, 'checkout', '-q', '--detach', '--force', 'FETCH_HEAD'], env=env)


def retry(command, attempts=4, **kwargs):
    for attempt in range(1, attempts + 1):
        if run(command, check=False, **kwargs).returncode == 0:
            return
        if attempt < attempts:
            log(f'Attempt {attempt} failed, trying again')
            time.sleep(20 * attempt)
    raise RuntimeError(f'Failed {attempts} times: {command[0]}')


def depot_tools_revision(deps):
    match = re.search(r"depot_tools\.git'\s*\+\s*'@'\s*\+\s*'([0-9a-f]{40})'", deps)
    if not match:
        raise RuntimeError('DEPS does not name a depot_tools revision')
    return match.group(1)


def gclient_config():
    config = {
        'solutions': [{
            'name': 'src',
            'url': f'{GOOGLESOURCE}/chromium/src.git',
            'managed': False,
            'custom_deps': {},
            'custom_vars': {
                'checkout_configuration': 'small',
                'checkout_pgo_profiles': True,
            },
        }],
        'target_os': ['win'],
        'target_os_only': True,
        'target_cpu': ['x64'],
        'target_cpu_only': True,
    }
    return ''.join(f'{key} = {value!r}\n' for key, value in config.items())


def remove_git_data(root):
    """Drops git history; without it Chromium builds the same way as from a tarball."""

    def make_writable(function, path, _error):
        os.chmod(path, 0o700)
        function(path)

    removed = 0
    for folder, names, files in os.walk(root):
        if '.git' in names:
            names.remove('.git')
            shutil.rmtree(Path(folder, '.git'), onexc=make_writable)
            removed += 1
        if '.git' in files:
            Path(folder, '.git').unlink()
            removed += 1
    log(f'Removed git data of {removed} repositories')


def prepare(args):
    started = time.monotonic()
    ROOT.mkdir(parents=True)
    env = build_environment()
    checkout(f'{GOOGLESOURCE}/chromium/src.git', f'refs/tags/{args.version}', SRC, env)
    revision = depot_tools_revision((SRC / 'DEPS').read_text(encoding='utf-8'))
    checkout(f'{GOOGLESOURCE}/chromium/tools/depot_tools.git', revision, DEPOT_TOOLS, env)
    (ROOT / '.gclient').write_text(gclient_config(), encoding='utf-8')

    # The first gclient call would normally fetch depot_tools' own Python and git.
    run(['cmd.exe', '/d', '/c', DEPOT_TOOLS / 'bootstrap' / 'win_tools.bat'], cwd=ROOT, env=env)
    retry(['cmd.exe', '/d', '/c', DEPOT_TOOLS / 'gclient.bat', 'sync', '--no-history',
           '--force', '--jobs=8'], cwd=ROOT, env=env)
    remove_git_data(SRC)
    summary(f'Sources of Chromium {args.version} ready in {minutes(started)} min')

    OUT.mkdir(parents=True)
    shutil.copyfile(REPO / 'args.gn', OUT / 'args.gn')
    run([SRC / 'buildtools/win/gn.exe', 'gen', OUT, '--fail-on-unused-args'], cwd=SRC, env=env)

    pack(PACK / 'source' / 'source.zip', ['.'], ['-xr!.git', '-x!src/out', '-x!./src/out'])
    pack_checkpoint()
    disk_summary()


# --- Archives ----------------------------------------------------------------


def minutes(started):
    return round((time.monotonic() - started) / 60)


def pack(archive, inputs, options=()):
    """Packs paths inside ROOT. Zip made by 7-Zip keeps 100 ns timestamps, which siso needs."""
    started = time.monotonic()
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.unlink(missing_ok=True)
    result = run(['7z', 'a', '-tzip', '-mx=1', '-mmt=on', '-mtc=on', '-bso0', '-bsp0',
                  archive, *inputs, *options], cwd=ROOT, check=False)
    # 1 means that some files could not be read; the build makes missing outputs again.
    if result.returncode not in (0, 1):
        raise RuntimeError(f'7-Zip failed: {result.returncode}')
    if result.returncode:
        log('WARNING: 7-Zip skipped some files, see above')
    summary(f'{archive.name}: {archive.stat().st_size / GIB:.1f} GB, packed in {minutes(started)} min')


def pack_checkpoint():
    # siso.exe.* are links to its logs in the temporary folder.
    pack(PACK / 'checkpoint' / 'checkpoint.zip', ['src/out'], ['-xr!siso.exe.*'])


def restore(args):
    started = time.monotonic()
    ROOT.mkdir(parents=True, exist_ok=True)
    for name in ('source', 'checkpoint'):
        archive = PACK / name / f'{name}.zip'
        run(['7z', 'x', archive, f'-o{ROOT}', '-y', '-bso0', '-bsp0'])
        archive.unlink()
    apply_patch()
    wanted = (REPO / 'args.gn').read_bytes()
    if (OUT / 'args.gn').read_bytes() != wanted:
        # The build notices the new file and runs gn again by itself.
        (OUT / 'args.gn').write_bytes(wanted)
        summary('args.gn has changed')
    summary(f'Restored in {minutes(started)} min')
    disk_summary()


def apply_patch():
    """Applies our changes to the original sources that every stage starts from.

    A file keeps its time for as long as its contents stay the same, so that later
    stages and runs only build again what has really changed.
    """
    run(['git', 'apply', '--whitespace=nowarn', PATCH], cwd=SRC)
    number_version()
    listing = run(['git', 'apply', '--numstat', '-z', PATCH], cwd=SRC,
                  capture_output=True, text=True, encoding='utf-8').stdout
    patched = {line.split('\t')[2] for line in listing.split('\0') if line}
    patched.add(VERSION)
    old = json.loads(PATCH_TIMES.read_text(encoding='utf-8')) if PATCH_TIMES.exists() else {}
    new = {}
    now = int(time.time())
    # Files that were patched before may be back to their original contents.
    for name in sorted(patched | set(old)):
        path = SRC / name
        if not path.exists():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        known = old.get(name)
        stamp = known['time'] if known and known['sha256'] == digest else now
        os.utime(path, (stamp, stamp))
        new[name] = {'sha256': digest, 'time': stamp}
    PATCH_TIMES.write_text(json.dumps(new, indent=1), encoding='utf-8')
    changed = sum(entry['time'] == now for entry in new.values())
    summary(f'Patched {len(patched)} files, {changed} of them changed since the last stage')


def number_version():
    """Puts the number of our build into the last part of the version.

    160.0.8195.45 becomes 160.0.8195.4507 in build 7. So every build is newer than
    the ones before it, also after a step to the next version of Chromium.
    """
    build = json.loads((REPO / 'trial.json').read_text(encoding='utf-8'))['build']
    if not 0 < build < 100:
        raise SystemExit('The build must be from 1 to 99, a new Chromium starts from 1 again')
    path = SRC / VERSION
    lines = path.read_text(encoding='utf-8').splitlines()
    lines = [f'PATCH={int(line[6:]) * 100 + build}' if line.startswith('PATCH=') else line
             for line in lines]
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    summary('Version ' + '.'.join(line.split('=')[1] for line in lines))


def disk_summary():
    usage = shutil.disk_usage('D:/')
    summary(f'Disk D: {usage.free / GIB:.0f} of {usage.total / GIB:.0f} GB free')


# --- Building ----------------------------------------------------------------


class Monitor(threading.Thread):
    """Records how close the machine gets to running out of memory and disk."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stopped = threading.Event()
        self.peak_memory = self.peak_swap = self.peak_link = 0
        self.min_disk = shutil.disk_usage('D:/').free

    def run(self):
        import psutil
        last_report = 0
        while not self.stopped.wait(10):
            memory, swap = psutil.virtual_memory(), psutil.swap_memory()
            self.peak_memory = max(self.peak_memory, memory.used)
            self.peak_swap = max(self.peak_swap, swap.used)
            self.min_disk = min(self.min_disk, shutil.disk_usage('D:/').free)
            for process in psutil.process_iter(['name', 'memory_info']):
                if process.info['name'] == 'lld-link.exe' and process.info['memory_info']:
                    self.peak_link = max(self.peak_link, process.info['memory_info'].private)
            if time.monotonic() - last_report > 300:
                last_report = time.monotonic()
                log(f'memory {memory.used / GIB:.1f} GB, page file {swap.used / GIB:.1f} GB, '
                    f'disk free {self.min_disk / GIB:.0f} GB')

    def report(self):
        self.stopped.set()
        summary(f'Peak memory {self.peak_memory / GIB:.1f} GB, page file {self.peak_swap / GIB:.1f} GB, '
                f'largest link {self.peak_link / GIB:.1f} GB, '
                f'least free disk {self.min_disk / GIB:.0f} GB')


def compile_until(deadline, env):
    """Runs siso. Returns its exit code, or None if time ran out and it was stopped."""
    kernel32 = ctypes.windll.kernel32
    if not kernel32.GetConsoleWindow():
        # Ctrl+Break can only be sent through a console.
        kernel32.AllocConsole()
    # Started without depot_tools' Python wrapper: Ctrl+Break would end the wrapper
    # at once and leave siso running unattended.
    command = [str(SRC / 'third_party/siso/cipd/siso.exe'), 'ninja', '--offline',
               # Several errors at once save whole runs.
               '-k', '20', '-C', str(OUT), *TARGETS]
    log('+ ' + ' '.join(command))
    process = subprocess.Popen(command, cwd=SRC, env=env, stdout=sys.stdout, stderr=sys.stderr,
                               creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    try:
        return process.wait(max(1, deadline - time.time()))
    except subprocess.TimeoutExpired:
        pass
    log('Time is up, stopping the build')
    process.send_signal(signal.CTRL_BREAK_EVENT)
    try:
        process.wait(STOP_GRACE_SECONDS)
        log(f'Build stopped cleanly ({process.returncode})')
    except subprocess.TimeoutExpired:
        summary('WARNING: the build did not stop by itself and was killed')
        run(['taskkill', '/PID', process.pid, '/T', '/F'], check=False)
        process.wait()
    return None


def build(args):
    started = time.monotonic()
    env = build_environment()
    deadline = min(time.time() + args.minutes * 60,
                   int(os.environ['JOB_STARTED']) + args.job_minutes * 60)
    monitor = Monitor()
    monitor.start()
    state = 'failed'
    for attempt in range(1, MAX_ATTEMPTS + 1):
        code = compile_until(deadline, env)
        if code is None:
            state = 'continue'
            break
        if code == 0:
            state = 'finished'
            break
        summary(f'Build error {code}, attempt {attempt}')
        if deadline - time.time() < MIN_RETRY_SECONDS:
            break
        # Fewer programs at once, in case it was short of memory.
        env['SISO_LIMITS'] = 'local=2'
    monitor.report()
    summary(f'State: {state}, built for {minutes(started)} min')
    if state == 'finished':
        package()
    pack_checkpoint()
    set_output('state', state)


def package():
    DIST.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT / 'mini_installer.exe', DIST)
    run(['7z', 'x', OUT / 'chrome.7z', f'-o{DIST}', '-y', '-bso0', '-bsp0'])
    chrome = DIST / 'Chrome-bin' / 'chrome.exe'
    page = 'data:text/html,<title>t</title><script>document.write("sum="+(40+2))</script>'
    try:
        result = subprocess.run(
            [str(chrome), '--headless', '--no-first-run', '--disable-gpu',
             f'--user-data-dir={PACK / "profile"}', '--dump-dom', page],
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
        works = 'sum=42' in result.stdout
        if not works:
            log(result.stdout + result.stderr)
    except subprocess.TimeoutExpired:
        works = False
    size = (DIST / 'mini_installer.exe').stat().st_size / 2**20
    summary(f'Installer {size:.0f} MB. Browser starts and runs a page: {"yes" if works else "NO"}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    command = commands.add_parser('config')
    command.set_defaults(function=config)
    command = commands.add_parser('prepare')
    command.add_argument('--version', required=True)
    command.set_defaults(function=prepare)
    command = commands.add_parser('restore')
    command.set_defaults(function=restore)
    command = commands.add_parser('build')
    command.add_argument('--minutes', type=int, required=True)
    command.add_argument('--job-minutes', type=int, required=True,
                         help='stop this long after the job started, to leave time for saving')
    command.set_defaults(function=build)
    args = parser.parse_args()
    args.function(args)


def config(args):
    settings = json.loads((REPO / 'trial.json').read_text(encoding='utf-8'))
    if bool(settings['resume_run']) != bool(settings['resume_checkpoint']):
        raise SystemExit('Set both resume_run and resume_checkpoint, or neither')
    if settings['resume_run'] and not settings['source_run']:
        raise SystemExit('source_run is needed to resume')
    for name, value in settings.items():
        if not re.fullmatch(r'[\w.-]*', str(value)):
            raise SystemExit(f'Bad value of {name}')
        set_output(name, value)


if __name__ == '__main__':
    main()
