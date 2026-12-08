#!/usr/bin/env python3
"""
Build a short vertical Reel (1080x1920 MP4) for one product review.

  python3 scripts/make_reel.py <product_id> [out.mp4]

Draws five slides with Pillow (hook, what's inside, who it suits, score, call to action)
and joins them with crossfades using ffmpeg. Needs: Pillow, ffmpeg, node.
All text comes from src/data/products.ts, so the Reel says only what the review says.
"""
import json, os, subprocess, sys, tempfile, textwrap
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
PAPER, INK, INK_SOFT, ACCENT, ACCENT_SOFT, GOOD, LINE = '#fdfaf6', '#221d19', '#5c534b', '#a8562f', '#f6ebe1', '#23703a', '#ebe2d6'
SLIDE_SECONDS, FADE = 3.0, 0.4

# (path, ttc index). DejaVu (Linux CI) has every glyph we use; on macOS, Helvetica Neue
# covers text and ₹, and Arial Unicode fills in ★ ✓ ✗ →.
FONT_PATHS = {
    'bold': [('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 0), ('/System/Library/Fonts/HelveticaNeue.ttc', 1),
             ('/System/Library/Fonts/Supplemental/Arial Unicode.ttf', 0)],
    'regular': [('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 0), ('/System/Library/Fonts/HelveticaNeue.ttc', 0),
                ('/System/Library/Fonts/Supplemental/Arial Unicode.ttf', 0)],
}

class FontSet:
    """A primary font plus fallbacks, chosen per character."""
    def __init__(self, fonts, size):
        self.fonts, self.size = fonts, size
        self._missing = [f.getmask('\U000F0000').getbbox() for f in fonts]
        self._cache = {}

    def pick(self, ch):
        if ch not in self._cache:
            self._cache[ch] = self.fonts[0]
            if not ch.isspace():
                for f, nd in zip(self.fonts, self._missing):
                    if f.getmask(ch).getbbox() not in (nd, None):
                        self._cache[ch] = f
                        break
        return self._cache[ch]

    def runs(self, text):
        out = []
        for ch in text:
            f = self.pick(ch)
            if out and out[-1][1] is f:
                out[-1][0] += ch
            else:
                out.append([ch, f])
        return out

def font(kind, size):
    fonts = [ImageFont.truetype(p, size, index=i) for p, i in FONT_PATHS[kind] if os.path.exists(p)]
    return FontSet(fonts or [ImageFont.load_default(size)], size)

def tlen(draw, text, fs):
    return sum(draw.textlength(t, font=f) for t, f in fs.runs(text))

def draw_text(draw, xy, text, fs, fill):
    x, y = xy
    for t, f in fs.runs(text):
        draw.text((x, y), t, font=f, fill=fill)
        x += draw.textlength(t, font=f)

def load_product(pid):
    js = """
const fs=require('fs');const s=fs.readFileSync('src/data/products.ts','utf8');
const a=s.indexOf('[',s.indexOf('export const PRODUCTS'));const e=s.indexOf('\\n];\\n',a);
const ps=Function('return '+s.slice(a,e+2))();console.log(JSON.stringify(ps.find(p=>p.id===process.argv[1])||null));
"""
    out = subprocess.run(['node', '-e', js, pid], capture_output=True, text=True, check=True).stdout
    p = json.loads(out)
    if not p:
        sys.exit(f'Product {pid} not found')
    return p

def wrap(draw, text, fnt, max_w):
    lines, words = [], text.split()
    cur = ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if tlen(draw, t, fnt) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

def text_block(draw, text, fnt, y, fill=INK, max_w=W - 160, align='center', gap=1.25, max_lines=None):
    lines = wrap(draw, text, fnt, max_w)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(',.;') + '…'
    lh = int(fnt.size * gap)
    for ln in lines:
        x = (W - tlen(draw, ln, fnt)) / 2 if align == 'center' else 80
        draw_text(draw, (x, y), ln, fnt, fill)
        y += lh
    return y

def base(label):
    img = Image.new('RGB', (W, H), PAPER)
    d = ImageDraw.Draw(img)
    f = font('bold', 38)
    tw = tlen(d, label, f)
    d.rounded_rectangle(((W - tw) / 2 - 36, 150, (W + tw) / 2 + 36, 230), 40, fill=ACCENT_SOFT)
    draw_text(d, ((W - tw) / 2, 168), label, f, ACCENT)
    fw = font('bold', 34)
    draw_text(d, ((W - tlen(d, 'oraeskin.in', fw)) / 2, H - 150), 'oraeskin.in', fw, INK_SOFT)
    return img, d

def paste_product(img, path, box_top, box_h):
    card_w = 760
    x0 = (W - card_w) // 2
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((x0, box_top, x0 + card_w, box_top + box_h), 48, fill='#ffffff', outline=LINE, width=3)
    try:
        ph = Image.open(path).convert('RGBA')
        ph.thumbnail((card_w - 120, box_h - 120))
        img.paste(ph, ((W - ph.width) // 2, box_top + (box_h - ph.height) // 2), ph)
    except Exception as e:
        print(f'⚠️ Could not load image {path}: {e}')

def slides_for(p):
    name = f"{p['brand']} {p['name']}" if not p['name'].lower().startswith(p['brand'].lower()) else p['name']
    out = []

    img, d = base('HONEST REVIEW')
    y = text_block(d, f'Is the {name} worth it?', font('bold', 76), 300, max_lines=4)
    paste_product(img, 'public' + p['image'], max(y + 80, 780), 900)
    out.append(img)

    img, d = base("WHAT'S INSIDE")
    y = 520
    for a in p.get('keyActives', [])[:4]:
        y = text_block(d, '• ' + a, font('bold', 68), y, max_lines=2) + 50
    if p.get('fragrance'):
        y = text_block(d, f"Fragrance: {p['fragrance']}", font('regular', 52), y + 40, fill=INK_SOFT, max_lines=2)
    # No prices or Amazon star ratings in Reels: they go stale on social media and are Amazon data.
    text_block(d, f"Size: {p.get('size', '')}", font('bold', 72), max(y + 100, 1350), fill=ACCENT)
    out.append(img)

    img, d = base('WHO IT SUITS')
    y = text_block(d, '✓ Good for', font('bold', 68), 480, fill=GOOD)
    y = text_block(d, p.get('bestFor', ''), font('regular', 60), y + 20, max_lines=5) + 110
    if p.get('avoidIf'):
        y = text_block(d, '✗ Skip it if', font('bold', 68), y, fill=ACCENT)
        text_block(d, p['avoidIf'], font('regular', 60), y + 20, max_lines=5)
    out.append(img)

    img, d = base('OUR VERDICT')
    y = text_block(d, f"{p['oraeSkinScore']}/10", font('bold', 240), 480, fill=ACCENT)
    y = text_block(d, p.get('verdict', ''), font('regular', 60), y + 100, max_lines=6) + 70
    text_block(d, 'Our own OraeSkin score, not an Amazon rating', font('regular', 48), y, fill=INK_SOFT)
    out.append(img)

    img, d = base('FULL REVIEW')
    y = text_block(d, 'Ingredients, pros & cons and today\'s price', font('bold', 76), 640, max_lines=4)
    y = text_block(d, '→ Link in bio', font('bold', 80), y + 120, fill=ACCENT)
    text_block(d, 'Follow for honest, ingredient-first reviews for Indian skin', font('regular', 50), y + 100, fill=INK_SOFT, max_lines=3)
    out.append(img)
    return out

def build(pid, out_path):
    p = load_product(pid)
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for i, im in enumerate(slides_for(p)):
            f = os.path.join(tmp, f's{i}.png')
            im.save(f)
            files.append(f)
        args = ['ffmpeg', '-y', '-loglevel', 'error']
        for f in files:
            args += ['-loop', '1', '-t', str(SLIDE_SECONDS), '-framerate', '30', '-i', f]
        args += ['-f', 'lavfi', '-t', str(len(files) * SLIDE_SECONDS), '-i', 'anullsrc=r=44100:cl=stereo']
        chain, prev, offset = [], '0:v', 0.0
        for i in range(1, len(files)):
            offset += SLIDE_SECONDS - FADE
            tag = f'v{i}'
            chain.append(f'[{prev}][{i}:v]xfade=transition=fade:duration={FADE}:offset={offset:.2f}[{tag}]')
            prev = tag
        chain.append(f'[{prev}]format=yuv420p[out]')
        args += ['-filter_complex', ';'.join(chain), '-map', '[out]', '-map', f'{len(files)}:a',
                 '-c:v', 'libx264', '-preset', 'medium', '-crf', '23', '-r', '30', '-c:a', 'aac', '-shortest',
                 '-movflags', '+faststart', out_path]
        subprocess.run(args, check=True)
    print(f'🎬 Reel saved: {out_path}')

if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    pid = sys.argv[1]
    build(pid, sys.argv[2] if len(sys.argv) > 2 else f'{pid}-reel.mp4')
