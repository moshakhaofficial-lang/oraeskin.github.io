#!/usr/bin/env python3
"""
Draw an OraeSkin product card for each product, in place of Amazon product photos.

  python3 scripts/make-product-cards.py              # every product in src/data/products.ts
  python3 scripts/make-product-cards.py <id> [...]   # only these products
  python3 scripts/make-product-cards.py --out <dir>  # write somewhere else (for previews)

Amazon's Associates rules only allow Amazon product photos through its Product Advertising
API, so until the site uses the API, each product gets a 1000x1000 card: a simple container
shape for its type, the brand, the product name and the category. The card is saved at the
product's `image` path, so pages, article covers, social posts and Reels pick it up as is.
"""
import json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

S = 1000
PAPER, INK, INK_SOFT, ACCENT, ACCENT_SOFT, LINE, WHITE = '#fdfaf6', '#221d19', '#5c534b', '#a8562f', '#f6ebe1', '#ebe2d6', '#ffffff'
CAP = '#3a322d'

FONTS = {
    'bold': [('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 0), ('/System/Library/Fonts/HelveticaNeue.ttc', 1)],
    'regular': [('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 0), ('/System/Library/Fonts/HelveticaNeue.ttc', 0)],
}

def font(kind, size):
    for p, i in FONTS[kind]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size, index=i)
    return ImageFont.load_default(size)

CATEGORY_LABEL = {
    'sunscreens': 'SUNSCREEN', 'cleansers': 'CLEANSER', 'serums': 'SERUM', 'moisturizers': 'MOISTURISER',
    'toners': 'TONER', 'eye-care': 'EYE CARE', 'lip-care': 'LIP CARE', 'body-care': 'BODY CARE',
    'spot-treatments': 'SPOT TREATMENT', 'anti-aging': 'ANTI-AGEING', 'tools': 'SKINCARE TOOL', 'hair-tools': 'HAIR TOOL',
}

def shape_for(p):
    c = p['category']
    t = f"{p.get('subcategory', '')} {p['name']}".lower()
    has = lambda *ws: any(w in t for w in ws)
    if c == 'hair-tools':
        return 'spray' if has('protectant', 'spray') else 'straightener' if has('straighten', 'curler', 'crimp') else 'dryer'
    if c == 'tools':
        return 'roller' if has('roller', 'gua sha') else 'pads' if has('pad', 'strip') else 'device'
    if c == 'lip-care':
        return 'jar' if has('mask', 'butter', 'scrub', 'exfoliant') else 'gloss' if has('oil', 'gloss') else 'stick'
    if c == 'spot-treatments':
        return 'pads' if has('patch') else 'tube'
    if c == 'body-care':
        if has('soap', 'bar'): return 'bar'
        if has('scrubber', 'loofah'): return 'device'
        if has('scrub'): return 'jar'
        if has('roll-on'): return 'stick'
        if has('hand cream', 'foot cream'): return 'tube'
        if has('oil'): return 'bottle'
        return 'pump'
    if c == 'eye-care':
        return 'jar' if has('patch') else 'dropper' if has('serum', 'roller') else 'tube'
    if c == 'toners':
        return 'jar' if has('pad') else 'spray' if has('spray', 'rose water', 'mist') else 'bottle'
    if c == 'serums' or c == 'anti-aging':
        return 'jar' if has('cream') else 'dropper'
    if c == 'moisturizers':
        return 'tube' if has('balm') else 'jar'
    if c == 'cleansers':
        if has('balm', 'pack'): return 'jar'
        if has('micellar'): return 'bottle'
        return 'tube'
    if c == 'sunscreens':
        return 'stick' if has('stick') else 'tube'
    return 'tube'

# --- container shapes, drawn around (cx, cy) inside a ~430px tall area -----------------

def label(d, box, brand):
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, 18, fill=ACCENT_SOFT)
    f = font('bold', 30)
    txt = brand.upper()
    while d.textlength(txt, font=f) > (x1 - x0) - 30 and f.size > 14:
        f = font('bold', f.size - 2)
    w = d.textlength(txt, font=f)
    d.text(((x0 + x1 - w) / 2, (y0 + y1) / 2 - f.size * 0.6), txt, font=f, fill=ACCENT)

def body(d, box, r=40):
    d.rounded_rectangle(box, r, fill=WHITE, outline=ACCENT, width=6)

def draw_shape(d, kind, cx, cy, brand):
    if kind == 'tube':
        d.polygon([(cx - 120, cy - 190), (cx + 120, cy - 190), (cx + 95, cy + 150), (cx - 95, cy + 150)], fill=WHITE, outline=ACCENT, width=6)
        d.rectangle((cx - 120, cy - 205, cx + 120, cy - 185), fill=ACCENT)
        d.rounded_rectangle((cx - 60, cy + 150, cx + 60, cy + 215), 14, fill=CAP)
        label(d, (cx - 95, cy - 70, cx + 95, cy + 10), brand)
    elif kind == 'dropper':
        body(d, (cx - 105, cy - 60, cx + 105, cy + 210), 46)
        d.rectangle((cx - 50, cy - 110, cx + 50, cy - 58), fill=CAP)
        d.rounded_rectangle((cx - 32, cy - 215, cx + 32, cy - 108), 30, fill=CAP)
        label(d, (cx - 85, cy + 40, cx + 85, cy + 120), brand)
    elif kind == 'jar':
        body(d, (cx - 175, cy - 20, cx + 175, cy + 180), 44)
        d.rounded_rectangle((cx - 185, cy - 110, cx + 185, cy - 15), 26, fill=CAP)
        label(d, (cx - 140, cy + 40, cx + 140, cy + 125), brand)
    elif kind == 'pump':
        body(d, (cx - 115, cy - 80, cx + 115, cy + 220), 40)
        d.rectangle((cx - 40, cy - 125, cx + 40, cy - 78), fill=CAP)
        d.rectangle((cx - 12, cy - 175, cx + 12, cy - 123), fill=CAP)
        d.rounded_rectangle((cx - 12, cy - 195, cx + 95, cy - 165), 12, fill=CAP)
        label(d, (cx - 95, cy + 20, cx + 95, cy + 105), brand)
    elif kind == 'bottle':
        body(d, (cx - 110, cy - 90, cx + 110, cy + 215), 36)
        d.rounded_rectangle((cx - 55, cy - 175, cx + 55, cy - 88), 14, fill=CAP)
        label(d, (cx - 90, cy + 10, cx + 90, cy + 95), brand)
    elif kind == 'spray':
        body(d, (cx - 100, cy - 70, cx + 100, cy + 215), 36)
        d.rectangle((cx - 45, cy - 120, cx + 45, cy - 68), fill=CAP)
        d.rounded_rectangle((cx - 60, cy - 175, cx + 35, cy - 118), 14, fill=CAP)
        d.rectangle((cx - 95, cy - 160, cx - 58, cy - 140), fill=CAP)
        label(d, (cx - 82, cy + 20, cx + 82, cy + 105), brand)
    elif kind == 'stick':
        body(d, (cx - 75, cy - 120, cx + 75, cy + 215), 30)
        d.rounded_rectangle((cx - 80, cy - 215, cx + 80, cy - 115), 30, fill=CAP)
        label(d, (cx - 62, cy - 20, cx + 62, cy + 60), brand)
    elif kind == 'gloss':
        body(d, (cx - 70, cy - 60, cx + 70, cy + 215), 30)
        d.rounded_rectangle((cx - 45, cy - 210, cx + 45, cy - 58), 22, fill=CAP)
        label(d, (cx - 58, cy + 30, cx + 58, cy + 110), brand)
    elif kind == 'bar':
        d.rounded_rectangle((cx - 230, cy - 90, cx + 230, cy + 150), 80, fill=WHITE, outline=ACCENT, width=6)
        label(d, (cx - 150, cy - 10, cx + 150, cy + 70), brand)
    elif kind == 'pads':
        for dx, dy in ((-120, -60), (110, -80), (-30, 90), (180, 110), (-200, 120)):
            d.ellipse((cx + dx - 90, cy + dy - 90, cx + dx + 90, cy + dy + 90), fill=WHITE, outline=ACCENT, width=6)
        label(d, (cx - 150, cy - 230, cx + 150, cy - 160), brand)
    elif kind == 'roller':
        d.rounded_rectangle((cx - 25, cy - 20, cx + 25, cy + 220), 20, fill=CAP)
        d.rounded_rectangle((cx - 150, cy - 140, cx + 150, cy - 20), 60, fill=WHITE, outline=ACCENT, width=6)
        label(d, (cx - 115, cy - 118, cx + 115, cy - 42), brand)
    elif kind == 'dryer':
        d.ellipse((cx - 160, cy - 200, cx + 160, cy + 60), fill=WHITE, outline=ACCENT, width=6)
        d.rounded_rectangle((cx + 120, cy - 120, cx + 260, cy - 20), 30, fill=CAP)
        d.rounded_rectangle((cx - 55, cy + 30, cx + 55, cy + 225), 30, fill=CAP)
        label(d, (cx - 120, cy - 110, cx + 120, cy - 35), brand)
    elif kind == 'straightener':
        d.rounded_rectangle((cx - 210, cy - 130, cx + 230, cy - 40), 40, fill=WHITE, outline=ACCENT, width=6)
        d.rounded_rectangle((cx - 210, cy + 40, cx + 230, cy + 130), 40, fill=WHITE, outline=ACCENT, width=6)
        d.rounded_rectangle((cx + 150, cy - 50, cx + 230, cy + 50), 20, fill=CAP)
        label(d, (cx - 180, cy - 125, cx + 140, cy - 45), brand)
    else:  # device
        body(d, (cx - 140, cy - 190, cx + 140, cy + 200), 110)
        d.ellipse((cx - 60, cy + 60, cx + 60, cy + 180), fill=ACCENT_SOFT, outline=ACCENT, width=5)
        label(d, (cx - 110, cy - 80, cx + 110, cy), brand)

def wrap(d, text, f, max_w):
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=f) <= max_w:
            cur = t
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    return lines

def card(p):
    img = Image.new('RGB', (S, S), PAPER)
    d = ImageDraw.Draw(img)
    d.ellipse((S / 2 - 300, 70, S / 2 + 300, 670), fill=ACCENT_SOFT)
    draw_shape(d, shape_for(p), S // 2, 360, p['brand'])

    # category pill
    f = font('bold', 26)
    lab = CATEGORY_LABEL.get(p['category'], 'SKINCARE')
    w = d.textlength(lab, font=f)
    d.rounded_rectangle((40, 40, 40 + w + 44, 92), 26, fill=WHITE, outline=LINE, width=2)
    d.text((62, 51), lab, font=f, fill=ACCENT)

    # brand + product name
    fb = font('bold', 34)
    brand = p['brand'].upper()
    d.text(((S - d.textlength(brand, font=fb)) / 2, 690), brand, font=fb, fill=ACCENT)
    name = p['name']
    size = 56
    while True:
        fn = font('bold', size)
        lines = wrap(d, name, fn, S - 140)
        if len(lines) <= 2 or size <= 38:
            break
        size -= 4
    if len(lines) > 3:
        lines = lines[:3]
        lines[-1] = lines[-1].rstrip(',.;&-') + '…'
    y = 745
    for ln in lines:
        d.text(((S - d.textlength(ln, font=fn)) / 2, y), ln, font=fn, fill=INK)
        y += int(fn.size * 1.2)

    fs = font('regular', 24)
    foot = 'Illustration · oraeskin.in'
    d.text(((S - d.textlength(foot, font=fs)) / 2, S - 52), foot, font=fs, fill=INK_SOFT)
    return img

def load_products():
    js = """
const fs=require('fs');const s=fs.readFileSync('src/data/products.ts','utf8');
const a=s.indexOf('[',s.indexOf('export const PRODUCTS'));const e=s.indexOf('\\n];\\n',a);
console.log(JSON.stringify(Function('return '+s.slice(a,e+2))()));
"""
    return json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout)

if __name__ == '__main__':
    args = sys.argv[1:]
    out_dir = None
    if '--out' in args:
        i = args.index('--out')
        out_dir = args[i + 1]
        del args[i:i + 2]
    products = load_products()
    if args:
        products = [p for p in products if p['id'] in args]
    for p in products:
        path = os.path.join(out_dir, p['id'] + '.jpg') if out_dir else 'public' + p['image']
        card(p).save(path, 'JPEG', quality=88, optimize=True)
    print(f'🖼️  Wrote {len(products)} product card(s)' + (f' to {out_dir}' if out_dir else ''))
