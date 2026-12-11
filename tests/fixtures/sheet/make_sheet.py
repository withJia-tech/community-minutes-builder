"""Draw the synthetic attendance sheet used to test the sheet-reading stage.

Every name is invented. The sheet plants one of each case the reader must
handle: initials, a signature, a tick, a blank, a scribble, a stray pen mark that is not a tick, a mark that
straddles two rows, a struck-through row, and a name written in by hand.
The correct reading is sheet-read.gold.json beside this file.

    python tests/fixtures/sheet/make_sheet.py   # rewrites attendance-sheet.png
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
INK = (25, 40, 110)
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
HAND = '/usr/share/fonts/truetype/freefont/FreeSansOblique.ttf'

ROWS = [  # (section heading or None, number, name, designation)
    ('Members', 1, 'Alice Lim', 'Chairman'),
    (None, 2, 'Benjamin Tan', 'Vice-Chairman'),
    (None, 3, 'Chloe Ng', 'Member'),
    (None, 4, 'David Ong', 'Member'),
    (None, 5, 'Farah Ismail', 'Member'),
    (None, 6, 'Gopal Raj', 'Member'),
    (None, 7, 'Hannah Koh', 'Member'),
    (None, 8, 'Irfan Hassan', 'Member'),
    ('In Attendance', 9, 'Insp Ivan Seah', 'Example Police Division'),
    (None, 10, 'Ms Joyce Lee', 'Example Agency'),
]
X = [40, 110, 430, 700, 980]          # column edges: No | Name | Designation | Signature
ROW_H, TOP = 56, 170


def font(path, size):
    return ImageFont.truetype(path, size)


def squiggle(d, x, y, w, amp, turns, width=3):
    pts = [(x + w * i / 60, y + amp * math.sin(i / 60 * turns * 2 * math.pi) * (1 - i / 90))
           for i in range(61)]
    d.line(pts, fill=INK, width=width, joint='curve')


def main():
    img = Image.new('RGB', (1020, 900), 'white')
    d = ImageDraw.Draw(img)
    d.text((40, 30), 'SYNTHETIC EXAMPLE - invented names, not a real meeting', font=font(BOLD, 20), fill=(170, 0, 0))
    d.text((40, 70), 'Example Committee - Attendance Sheet', font=font(BOLD, 26), fill='black')
    d.text((40, 108), 'Meeting of 3 December 2026', font=font(FONT, 18), fill='black')
    head = TOP - 40
    for x, label in zip(X, ['No.', 'Name', 'Designation', 'Signature']):
        d.text((x + 8, head + 10), label, font=font(BOLD, 18), fill='black')
    y = TOP
    centres = {}
    for heading, n, name, role in ROWS:
        if heading:
            d.rectangle([X[0], y, X[-1], y + 34], fill=(235, 235, 235), outline='black')
            d.text((X[0] + 8, y + 6), heading, font=font(BOLD, 18), fill='black')
            y += 34
        d.rectangle([X[0], y, X[-1], y + ROW_H], outline='black')
        for x in X[1:-1]:
            d.line([x, y, x, y + ROW_H], fill='black')
        d.text((X[0] + 12, y + 16), str(n), font=font(FONT, 18), fill='black')
        d.text((X[1] + 10, y + 16), name, font=font(FONT, 18), fill='black')
        d.text((X[2] + 10, y + 16), role, font=font(FONT, 16), fill='black')
        centres[n] = y + ROW_H // 2
        y += ROW_H
    sx = X[3] + 30
    d.text((sx, centres[1] - 18), 'AL', font=font(HAND, 32), fill=INK)                 # 1 initials
    squiggle(d, sx, centres[2], 170, 14, 3.5)                                            # 2 signature
    d.text((sx + 110, centres[2] - 20), 'BTan', font=font(HAND, 24), fill=INK)
    d.line([(sx, centres[3]), (sx + 12, centres[3] + 14), (sx + 40, centres[3] - 18)],
           fill=INK, width=4)                                                            # 3 tick
    #                                                                                      4 blank
    for i in range(9):                                                                   # 5 scribble
        d.line([(sx + i * 9, centres[5] - 14 + (i % 2) * 6), (sx + i * 9 + 30, centres[5] + 12 - (i % 3) * 5)],
               fill=INK, width=3)
    border = (centres[6] + centres[7]) // 2
    d.text((sx + 20, border - 20), 'GR', font=font(HAND, 32), fill=INK)                  # 6/7 straddle
    d.line([(X[1] + 6, centres[8]), (X[2] - 20, centres[8] - 2)], fill=INK, width=3)     # 8 struck through
    d.text((sx, centres[9] - 18), 'IS', font=font(HAND, 32), fill=INK)                   # 9 initials
    d.line([(sx + 60, centres[10] + 8), (sx + 68, centres[10] + 6)], fill=INK, width=3)  # 10 stray mark
    hy = y + 30                                                                          # handwritten line
    d.text((X[1] + 10, hy), 'Kelvin Ng', font=font(HAND, 26), fill=INK)
    squiggle(d, sx, hy + 16, 120, 10, 2.5)
    img.save(HERE / 'attendance-sheet.png', optimize=True)


if __name__ == '__main__':
    main()
