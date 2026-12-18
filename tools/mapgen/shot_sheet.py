# Shared file of the UT AI toolkits: one copy serves several games. Change it in the toolkit core, then sync.
"""Contact sheet of a map's ForgeCam screenshots: python shot_sheet.py <shots dir> <out.png> [--cols 4] [--w 480]"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFile

ImageFile.LOAD_TRUNCATED_IMAGES = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('out')
    ap.add_argument('--cols', type=int, default=4)
    ap.add_argument('--w', type=int, default=480)
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    files = sorted(f for f in os.listdir(a.dir) if f.endswith('.png') and a.only in f)
    if not files:
        raise SystemExit(f'no screenshots in {a.dir}')
    h = a.w * 9 // 16
    rows = (len(files) + a.cols - 1) // a.cols
    sheet = Image.new('RGB', (a.cols * a.w, rows * h), (0, 0, 0))
    d = ImageDraw.Draw(sheet)
    for i, f in enumerate(files):
        im = Image.open(os.path.join(a.dir, f)).convert('RGB').resize((a.w, h))
        x, y = (i % a.cols) * a.w, (i // a.cols) * h
        sheet.paste(im, (x, y))
        d.text((x + 6, y + 4), f[:-4], fill=(255, 255, 0))
    sheet.save(a.out)


if __name__ == '__main__':
    main()
