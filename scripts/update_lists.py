"""Fetches the filter lists that the browser carries and packs them into one file.

    python3 scripts/update_lists.py <chromium source>/chrome/browser/zentrix/filter_lists.gz
"""

import gzip
import sys
import time
import urllib.request

RAW = 'https://raw.githubusercontent.com/'
# In the order of kLists in chrome/browser/zentrix/filter_list_service.cc.
LISTS = [
    'uBlockOrigin/uAssetsCDN/main/thirdparties/easylist.txt',
    'easylist/easylist/gh-pages/easyprivacy.txt',
    'uBlockOrigin/uAssetsCDN/main/thirdparties/easylist-cookies.txt',
    'dimisa-RUAdList/RUAdListCDN/main/lists/ruadlist.ubo.min.txt',
    'uBlockOrigin/uAssets/master/filters/unbreak.txt',
    'uBlockOrigin/uAssetsCDN/main/filters/filters.min.txt',
    'uBlockOrigin/uAssetsCDN/main/filters/privacy.min.txt',
    'uBlockOrigin/uAssetsCDN/main/filters/quick-fixes.min.txt',
]
SEPARATOR = '\n!=== zentrix ===\n'

texts = []
for path in LISTS:
    with urllib.request.urlopen(RAW + path, timeout=60) as response:
        text = response.read().decode('utf-8')
    if len(text) < 20_000 or text[0] not in '[!':
        sys.exit(f'{path} is not a filter list')
    print(f'{len(text) / 1e6:.2f} MB  {path}')
    texts.append(text)
# The browser reads the date of the lists from the header of the archive.
data = gzip.compress(SEPARATOR.join(texts).encode('utf-8'), 9, mtime=int(time.time()))
with open(sys.argv[1], 'wb') as file:
    file.write(data)
print(f'{len(data) / 1e6:.2f} MB  packed')
