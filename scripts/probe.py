"""Says whether this machine lets pictures of its screen be taken."""
import time

from PIL import ImageGrab, __version__

print('Pillow', __version__, flush=True)
for number in range(3):
    started = time.monotonic()
    print('size', ImageGrab.grab().size, f'{time.monotonic() - started:.2f}', flush=True)
