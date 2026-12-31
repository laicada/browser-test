"""Starts look.py so that it outlives the step that starts it."""
import subprocess
import sys

BREAKAWAY, NEW_GROUP, NO_WINDOW = 0x01000000, 0x200, 0x08000000
command = [sys.executable, '-u', 'scripts/look.py', *sys.argv[1:]]
with open('D:/out.txt', 'wb') as out, open('D:/err.txt', 'wb') as err:
    for flags in (BREAKAWAY | NEW_GROUP | NO_WINDOW, NEW_GROUP | NO_WINDOW):
        try:
            started = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out,
                                       stderr=err, creationflags=flags)
            print('started', started.pid, hex(flags))
            break
        except OSError as error:
            print(error)
