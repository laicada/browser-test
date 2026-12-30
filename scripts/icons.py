"""Draws the icon of the browser: a glowing white ring inside a black circle.

Usage: python icons.py <Chromium source folder>. Needs Pillow and numpy.
"""
import io
import struct
import sys
from pathlib import Path

import numpy
from PIL import Image, ImageDraw, ImageFont

RING = .54  # Radius of the ring as a part of the circle's.


def ring(size, background=True, color=(1, 1, 1)):
    """At small sizes the line is thicker and there is no light round it."""
    scale = 4 if size > 128 else 8
    side = size * scale
    axis = (numpy.arange(side) + .5) / side * 2 - 1
    distance = numpy.hypot(*numpy.meshgrid(axis, axis))
    edge = .985 if size > 32 else 1.0
    radius = RING * edge
    width = {16: .19, 22: .17, 24: .15, 32: .125, 48: .085}.get(size, .062)
    pixel = 2 / side
    line = numpy.clip((width / 2 - abs(distance - radius)) / pixel + .5, 0, 1)
    light = 0
    if size > 32:
        away = numpy.maximum(abs(distance - radius) - width / 2, 0)
        light = .5 * numpy.exp(-away / .045) + .22 * numpy.exp(-away / .16)
    circle = numpy.clip((edge - distance) / pixel + .5, 0, 1)
    tint = (.80, .89, 1.0)
    if background:
        layers = [numpy.clip(line * c + light * t * (1 - line), 0, 1) for c, t in zip(color, tint)]
        layers.append(circle)
    else:
        layers = [numpy.full_like(line, c) for c in color] + [line]
    premultiplied = numpy.stack([layer * layers[3] for layer in layers[:3]] + [layers[3]], -1)
    small = premultiplied.reshape(size, scale, size, scale, 4).mean((1, 3))
    small[..., :3] /= numpy.maximum(small[..., 3:], 1e-6)
    return Image.fromarray((numpy.clip(small, 0, 1) * 255 + .5).astype('uint8'), 'RGBA')


def sheet(size):
    """An icon of a document of the browser."""
    big = 512
    image = Image.new('RGBA', (big, big))
    draw = ImageDraw.Draw(image)
    left, top, right, bottom, fold = 72, 16, 440, 496, 112
    outline = [(left, top), (right - fold, top), (right, top + fold), (right, bottom), (left, bottom)]
    draw.polygon(outline, fill='#f5f7fa', outline='#9aa4b1', width=10)
    draw.polygon([(right - fold, top), (right - fold, top + fold), (right, top + fold)], fill='#cfd6df',
                 outline='#9aa4b1', width=10)
    image = image.resize((size, size), Image.LANCZOS)
    part = max(round(size * .56), 10)
    image.alpha_composite(ring(16 if part < 24 else 32 if part < 40 else 128).resize((part, part), Image.LANCZOS),
                          ((size - part) // 2, round(size * .6) - part // 2))
    return image


def save_icon(path, draw):
    """Small sizes are kept as bitmaps: some old parts of Windows can't read PNG."""
    pictures = []
    for size in (256, 48, 32, 24, 20, 16):
        image = draw(size)
        if size == 256:
            data = io.BytesIO()
            image.save(data, 'PNG', optimize=True)
            pictures.append((size, data.getvalue()))
            continue
        header = struct.pack('<IiiHHIIiiII', 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
        flipped = numpy.asarray(image)[::-1, :, [2, 1, 0, 3]].tobytes()
        mask = bytes(((size + 31) // 32) * 4 * size)
        pictures.append((size, header + flipped + mask))
    offset = 6 + 16 * len(pictures)
    table = struct.pack('<HHH', 0, 1, len(pictures))
    for size, data in pictures:
        table += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(table + b''.join(data for _, data in pictures))


def name(width, height, color, mark):
    """The ring with the name next to it, as wide as Chromium's own picture."""
    scale = 4
    image = Image.new('RGBA', (width * scale, height * scale))
    side = height * scale
    image.alpha_composite(ring(side) if mark else Image.new('RGBA', (side, side)))
    font = ImageFont.truetype('/usr/share/fonts/truetype/open-sans/OpenSans-Light.ttf', round(side * .72))
    ImageDraw.Draw(image).text((side * 1.3 if mark else 0, side * .5), 'Zentrix', font=font, fill=color, anchor='lm')
    return image.resize((width, height), Image.LANCZOS)


SVG = '''<svg viewBox="0 0 256 256" fill="none" xmlns="http://www.w3.org/2000/svg">\
<circle cx="128" cy="128" r="126" fill="#000"/>\
<circle cx="128" cy="128" r="68" stroke="#cce3ff" stroke-width="22" opacity=".16"/>\
<circle cx="128" cy="128" r="68" stroke="#cce3ff" stroke-width="14" opacity=".28"/>\
<circle cx="128" cy="128" r="68" stroke="#fff" stroke-width="8"/></svg>
'''


def circle(x, radius):
    k = radius * .5523
    def n(value):
        return f'{value:.3f}'.rstrip('0').rstrip('.') + 'f' if value % 1 else str(int(value))
    steps = [((x + radius, x + k), (x + k, x + radius), (x, x + radius)),
             ((x - k, x + radius), (x - radius, x + k), (x - radius, x)),
             ((x - radius, x - k), (x - k, x - radius), (x, x - radius)),
             ((x + k, x - radius), (x + radius, x - k), (x + radius, x))]
    lines = [f'MOVE_TO, {n(x + radius)}, {n(x)},']
    lines += ['CUBIC_TO, ' + ', '.join(n(v) for point in step for v in point) + ',' for step in steps]
    return '\n'.join(lines + ['CLOSE,'])


def vector(canvas):
    middle, outer = canvas / 2, canvas * .405
    text = (f'// Copyright 2026 The Zentrix Authors\n// Use of this source code is governed by a BSD-style license '
            f'that can be\n// found in the LICENSE file.\n\nCANVAS_DIMENSIONS, {canvas},\nFILL_RULE_NONZERO,\n')
    # The inner circle runs the other way round, so it is a hole.
    inner = circle(middle, outer * .8)
    flipped = []
    for line in inner.splitlines():
        parts = line.rstrip(',').split(', ')
        if len(parts) > 1:
            values = parts[1:]
            for i in range(1, len(values), 2):
                value = canvas - float(values[i].rstrip('f'))
                values[i] = f'{value:.3f}'.rstrip('0').rstrip('.') + ('f' if value % 1 else '')
            line = ', '.join([parts[0], *values]) + ','
        flipped.append(line)
    return text + circle(middle, outer) + '\n' + '\n'.join(flipped).rstrip(',') + '\n'


def main():
    source = Path(sys.argv[1])
    theme = source / 'chrome/app/theme'
    for size in (16, 24, 48, 64, 128, 256):
        ring(size).save(theme / f'chromium/product_logo_{size}.png', optimize=True)
    ring(22, background=False).save(theme / 'chromium/product_logo_22_mono.png')
    (theme / 'chromium/product_logo.svg').write_text(SVG)
    animation = theme / 'chromium/product_logo_animation.svg'
    if animation.exists():
        animation.write_text(SVG)
    for percent in (1, 2):
        folder = theme / f'default_{percent}00_percent/chromium'
        for size in (16, 32):
            ring(size * percent).save(folder / f'product_logo_{size}.png')
        name(97 * percent, 22 * percent, '#14171c', False).save(folder / 'product_logo_name_22.png')
        name(97 * percent, 22 * percent, '#fff', False).save(folder / 'product_logo_name_22_white.png')
        folder = source / f'components/resources/default_{percent}00_percent/chromium'
        ring(16 * percent).save(folder / 'favicon_product.png')
        name(171 * percent, 32 * percent, '#14171c', True).save(folder / 'product_logo.png')
        name(171 * percent, 32 * percent, '#fff', True).save(folder / 'product_logo_white.png')
    for path in (theme / 'chromium/win/chromium.ico', theme / 'chromium/win/app_list.ico',
                 source / 'chrome/installer/setup/setup.ico',
                 source / 'chrome/installer/mini_installer/mini_installer.ico'):
        save_icon(path, ring)
    save_icon(theme / 'chromium/win/chromium_doc.ico', sheet)
    save_icon(theme / 'chromium/win/chromium_pdf.ico', sheet)
    for file, size, part in (('Logo.png', 600, .5), ('SmallLogo.png', 176, .7)):
        tile = Image.new('RGBA', (size, size))
        side = round(size * part)
        tile.alpha_composite(ring(side), ((size - side) // 2, (size - side) // 2))
        tile.save(theme / 'chromium/win/tiles' / file, optimize=True)
    (source / 'components/vector_icons/chromium/product.icon').write_text(vector(24))
    (source / 'chrome/app/vector_icons/chrome_product.icon').write_text(vector(16))


if __name__ == '__main__':
    main()
