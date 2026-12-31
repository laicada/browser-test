"""A picture of the screen into the log, taken by a program of its own."""
import base64
import io

from PIL import ImageGrab

data = io.BytesIO()
ImageGrab.grab().convert('RGB').save(data, 'WEBP', quality=60)
print('PROBE', base64.b64encode(data.getvalue()).decode(), flush=True)
