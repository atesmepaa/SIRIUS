#!/usr/bin/env python3
"""
Sirius — siyah French Bulldog pixel-art spritesheet üretici.

Çıktı:
  spritesheet.png  -> her satır bir animasyon, her kare 40x32 piksel (sağa bakan)
  sprites.json     -> animasyon adları, satır, kare sayısı, fps
  preview.png      -> 6x büyütülmüş önizleme

Kendi çizimini yapmak istersen spritesheet.png'yi Aseprite/LibreSprite ile
açıp düzenleyebilirsin; sprites.json'daki düzeni korudukça pet.py çalışır.
"""
import json
from pathlib import Path
from PIL import Image

FW, FH = 40, 32          # kare boyutu
OX = 3                   # köpeği karede biraz sağa kaydır (efektlere yer)
GROUND = 31              # ayakların bastığı satır

PAL = {
    'K': (16, 16, 22, 255),     # dış hat
    'B': (40, 40, 50, 255),     # siyah tüy
    'D': (27, 27, 35, 255),     # uzak taraf (bacak/kulak)
    'H': (70, 70, 86, 255),     # parlaklık
    'P': (150, 118, 108, 255),  # kulak içi (bej)
    'b': (84, 50, 30, 255),     # kahverengi göz
    'W': (236, 236, 242, 255),  # göğüsteki beyaz leke
    'E': (4, 4, 6, 255),        # göz
    'e': (250, 250, 255, 255),  # göz parlaması
    'N': (10, 10, 12, 255),     # burun
    'U': (46, 98, 220, 255),    # tasma mavi
    'u': (128, 170, 255, 255),  # tasma açık mavi
    'G': (200, 200, 210, 255),  # toka
    'T': (236, 106, 140, 255),  # dil
    'Z': (110, 150, 255, 255),  # efekt (zzz, havlama)
    'R': (214, 40, 52, 255),    # Noel şapkası kırmızı
    'r': (150, 22, 36, 255),
    'F': (255, 150, 200, 255),  # çiçek
    'Y': (255, 212, 60, 255),
    'g': (90, 180, 80, 255),
    'O': (236, 124, 32, 255),   # sonbahar yaprağı
    'o': (160, 70, 20, 255),
}
FUR = ('B', 'H', 'D')


class Canvas:
    def __init__(self):
        self.g = [[None] * FW for _ in range(FH)]
        self.p = [[None] * FW for _ in range(FH)]
        self.part = 'body'

    def get(self, x, y):
        return self.g[y][x] if 0 <= x < FW and 0 <= y < FH else None

    def set(self, x, y, c, only=None):
        x, y = int(x) + OX, int(y)
        if 0 <= x < FW and 0 <= y < FH:
            if only is None or self.g[y][x] in only:
                self.g[y][x] = c
                if only is None:
                    self.p[y][x] = self.part if c is not None else None

    def ell(self, cx, cy, rx, ry, c, only=None):
        for y in range(FH):
            for x in range(-OX, FW - OX):
                if ((x + .5 - cx) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2 <= 1:
                    self.set(x, y, c, only)

    def rect(self, x0, y0, x1, y1, c, only=None):
        for y in range(int(y0), int(y1) + 1):
            for x in range(int(x0), int(x1) + 1):
                self.set(x, y, c, only)

    INNER = (('head', ('body',)), ('ear', ('earf',)), ('thigh', ('body',)),
             ('earf', ('body',)), ('ear', ('body',)))

    def finish(self):
        g, p = self.g, self.p
        # Parçalar arası iç çizgiler (kafa/gövde, kulak/kulak, but/gövde)
        marks = []
        for y in range(FH):
            for x in range(FW):
                if g[y][x] not in FUR:
                    continue
                for a, others in self.INNER:
                    if p[y][x] != a:
                        continue
                    # but için sadece üst/ön yay, tam daire değil
                    dirs = ((1, 0), (0, -1)) if a == 'thigh' else ((1, 0), (-1, 0), (0, 1), (0, -1))
                    for dx, dy in dirs:
                        xx, yy = x + dx, y + dy
                        if 0 <= xx < FW and 0 <= yy < FH and p[yy][xx] in others:
                            marks.append((x, y))
                            break
        for x, y in marks:
            g[y][x] = 'K'
        # Üst kenarlara parlaklık (rim light)
        for y in range(1, FH):
            for x in range(FW):
                if g[y][x] == 'B' and g[y - 1][x] is None:
                    g[y][x] = 'H'
        # Dış hat
        out = []
        for y in range(FH):
            for x in range(FW):
                if g[y][x] is None:
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        n = self.get(x + dx, y + dy)
                        if n is not None and n != 'Z':
                            out.append((x, y))
                            break
        for x, y in out:
            g[y][x] = 'K'

    def glyph(self, x, y, rows, c='Z'):
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch != '.':
                    self.set(x + i, y + j, c)

    def image(self):
        im = Image.new('RGBA', (FW, FH), (0, 0, 0, 0))
        px = im.load()
        for y in range(FH):
            for x in range(FW):
                c = self.g[y][x]
                if c:
                    px[x, y] = PAL[c]
        return im


# ---------------------------------------------------------------- parçalar
def ear(c, cx, base, h, w, col, tilt=0.0, only=None):
    """Geniş tabanlı, yuvarlak uçlu, yukarı doğru incelen yarasa kulağı."""
    for y in range(FH):
        t = (base - (y + .5)) / h
        if not 0 <= t <= 1:
            continue
        mid = cx + tilt * t * h
        half = w * (1 - t ** 2.4) ** 0.55 * (1 - 0.15 * t)
        for x in range(-OX, FW - OX):
            if abs(x + .5 - mid) <= half:
                c.set(x, y, col, only)


def head(c, hx, hy, eyes='open', mouth='closed', ears='up'):
    """hx, hy: kafa merkezi. Sağa bakar. Kocaman kafa + büyük yarasa kulaklar."""
    E = {   # (cx, taban, yükseklik, genişlik, eğim)
        'up':   ((hx - 3.2, hy - 2.5, 6.1, 2.3, -0.12), (hx + 1.5, hy - 2.5, 7.0, 2.6, 0.06)),
        'back': ((hx - 3.8, hy - 2.5, 5.5, 2.2, -0.55), (hx - 0.4, hy - 2.5, 6.0, 2.4, -0.45)),
        'flop': ((hx - 3.6, hy - 2.0, 4.3, 2.3, -0.75), (hx - 0.8, hy - 2.5, 4.7, 2.4, -0.65)),
    }
    far, near = E.get(ears, E['flop'])
    c.part = 'earf'; ear(c, *far[:4], 'D', far[4])
    c.part = 'head'
    c.ell(hx, hy, 6.0, 5.3, 'B')
    c.rect(hx + 4, hy + 0.5, hx + 6.6, hy + 3.6, 'B')       # basık burun
    c.part = 'ear'; ear(c, *near[:4], 'B', near[4])
    if ears == 'up':
        ear(c, near[0] + 0.3, near[1] - 0.8, 4.9, 1.1, 'P', near[4], FUR)
    c.part = 'head'
    # burun
    c.set(hx + 6, hy + 0.5, 'N'); c.set(hx + 5, hy + 0.5, 'N')
    # göz (koyu tüyde görünsün diye parlak nokta + kaş parlaklığı)
    ex, ey = hx + 2, hy - 1.5
    c.rect(ex, ey - 1, ex + 1, ey - 1, 'H', FUR)
    if eyes == 'open':
        c.rect(ex, ey, ex + 1, ey + 1, 'E')
        c.set(ex, ey + 1, 'b')
        c.set(ex + 1, ey, 'e')
    else:
        c.rect(ex, ey + 1, ex + 1, ey + 1, 'K')
    # ağız
    my = hy + 2.5
    if mouth in ('closed', 'tongue'):
        c.set(hx + 4, my, 'K'); c.set(hx + 5, my, 'K')
    if mouth == 'tongue':
        c.set(hx + 4, my + 1.5, 'T'); c.set(hx + 5, my + 1.5, 'T')
        c.set(hx + 4, my + 2.5, 'T')
    elif mouth == 'open':
        c.set(hx + 6, my - 0.5, None); c.set(hx + 6, my, None)
        c.set(hx + 5, my, 'K'); c.set(hx + 4, my, 'K')
        c.set(hx + 5, my - 0.5, 'T')
    if ACC:
        accessory(c, hx, hy, ears, eyes)


HARNESS = False   # mavi göğüs tasması (True yaparsan geri gelir)


def straps(c, back_x, top, bottom, neck_x0, neck_y0, neck_y1, b=0):
    if not HARNESS:
        return
    c.part = 'body'
    for y in range(top, bottom + 1):
        c.set(back_x, y + b, 'U', FUR); c.set(back_x + 1, y + b, 'U', FUR)
    for i, y in enumerate(range(neck_y0, neck_y1 + 1)):
        x = neck_x0 + i // 3
        c.set(x, y + b, 'U', FUR); c.set(x + 1, y + b, 'U', FUR)
    for x in range(back_x, neck_x0 + 1):
        c.set(x, top + 1 + b, 'U', FUR)
    for x in range(back_x, neck_x0 + 2):
        c.set(x, top + b, 'u', ('U',))
    c.set(back_x + 2, top + 1 + b, 'G', ('U',)); c.set(back_x + 3, top + 1 + b, 'G', ('U',))


def leg(c, x, top, lift, col, bottom=GROUND):
    c.rect(x, top, x + 2, bottom - lift, col)


def stand(legs=((0, 0),) * 4, bob=0, hdx=0, hdy=0, tail=0, eyes='open',
          mouth='closed', ears='up', fx=None):
    """legs: (ön-yakın, ön-uzak, arka-yakın, arka-uzak) her biri (dx, kalkış)"""
    c = Canvas()
    (nf, nfl), (ff, ffl), (nb, nbl), (fb, fbl) = legs
    c.part = 'legf'
    leg(c, 17 + ff, 22 + bob, ffl, 'D')
    leg(c, 9 + fb, 22 + bob, fbl, 'D')
    c.part = 'body'
    c.ell(3.2, 18.0 + bob + tail, 1.5, 1.4, 'B')          # minik kuyruk
    c.ell(13, 20.5 + bob, 9.5, 5.3, 'B')                   # gövde
    c.ell(20.5, 19.8 + bob, 4.6, 5.6, 'B')                 # göğüs
    c.ell(7.5, 21.0 + bob, 4.4, 4.8, 'B')
    # boğazdan karna inen beyaz önlük
    c.ell(24.0, 18.6 + bob, 2.2, 1.8, 'W', FUR)
    c.ell(22.6, 22.2 + bob, 2.7, 4.3, 'W', FUR)
    c.ell(17.0, 25.2 + bob, 5.0, 1.3, 'W', FUR)
    leg(c, 20 + nf, 24 + bob, nfl, 'B')                    # yakın ön bacak
    straps(c, 15, 14, 27, 20, 13, 23, bob)
    c.part = 'thigh'
    c.ell(8.0, 22.6 + bob, 3.7, 4.0, 'B')                  # arka but
    leg(c, 6 + nb, 25 + bob, nbl, 'B')
    head(c, 24.5 + hdx, 13.0 + bob + hdy, eyes, mouth, ears)
    c.finish()
    if fx:
        fx(c)
    return c.image()


def sit(eyes='open', mouth='closed', ears='up', hdy=0):
    c = Canvas()
    c.part = 'legf'
    leg(c, 17, 20, 0, 'D')
    c.part = 'body'
    c.ell(11.5, 25.5, 6.8, 5.8, 'B')
    c.ell(15.5, 21.5, 5.2, 5.8, 'B')
    c.ell(19.5, 18.5, 4.8, 6.2, 'B')
    c.ell(22.3, 19.5, 2.4, 6.0, 'W', FUR)                 # beyaz önlük
    leg(c, 20, 22, 0, 'B')
    straps(c, 14, 12, 25, 19, 10, 21)
    c.part = 'thigh'
    c.ell(10.5, 26.5, 4.6, 4.4, 'B')
    c.rect(11, 29, 16, 31, 'B')                            # arka pati
    head(c, 23.5, 11.0 + hdy, eyes, mouth, ears)
    c.finish()
    return c.image()


def sleep(breath=0, z=0):
    c = Canvas()
    c.part = 'body'
    c.ell(13, 27.0 - breath * .5, 10.5, 4.6 + breath * .5, 'B')
    c.ell(5, 27.5, 4.5, 4.2, 'B')
    c.ell(21.0, 28.0, 2.6, 2.2, 'W', FUR)                   # göğüs
    c.rect(20, 29, 30, 31, 'B')                             # öne uzanmış patiler
    straps(c, 14, 23 - breath, 30, 14, 40, 39)              # sadece sırt kayışı
    c.part = 'thigh'
    c.ell(7.5, 28.0, 3.8, 3.4, 'B')
    head(c, 25.5, 25.0, eyes='closed', mouth='closed', ears='flop')
    c.finish()
    zs = [(29, 15), (31, 10), (33, 4)]
    for i in range(z + 1):
        x, y = zs[i]
        c.glyph(x, y, ['ZZZ', '..Z', '.Z.', 'ZZZ'] if i else ['ZZ', '.Z', 'ZZ'])
    return c.image()


def sploot(breath=0, z=0, eyes='closed'):
    """Yüzüstü yayılmış: ön patiler ileride, arka bacaklar kurbağa gibi geriye uzanmış."""
    c = Canvas()
    c.part = 'legf'
    c.rect(-1, 28, 7, 30, 'D')                      # uzak arka bacak (geriye)
    c.rect(20, 28, 28, 30, 'D')                     # uzak ön bacak
    c.part = 'body'
    c.ell(14, 27.6 - breath * .5, 9.5, 3.9 + breath * .5, 'B')
    c.ell(7.0, 28.2, 4.2, 3.4, 'B')
    c.ell(21.0, 27.0, 3.8, 4.2, 'B')                # göğüs
    c.ell(22.2, 27.6, 2.6, 2.8, 'W', FUR)           # beyaz önlük
    c.rect(21, 29, 30, 31, 'B')                     # yakın ön bacak
    c.part = 'thigh'
    c.rect(-2, 29, 7, 31, 'B')                      # yakın arka bacak (geriye)
    c.rect(-2, 28, -1, 28, 'B')                     # pati ucu
    head(c, 26.0, 23.5, eyes=eyes, mouth='closed', ears='up')
    c.finish()
    zs = [(31, 13), (33, 8), (35, 3)]
    for i in range(z + 1):
        x, y = zs[i]
        c.glyph(x, y, ['ZZZ', '..Z', '.Z.', 'ZZZ'] if i else ['ZZ', '.Z', 'ZZ'])
    return c.image()


def bark_fx(c):
    c.glyph(33, 10, ['.Z', 'Z.', '..', 'ZZ', '..', 'Z.', '.Z'])


# ---------------------------------------------------------------- mevsim aksesuarları
SEASONS = ('winter', 'summer')   # ilkbahar/sonbahar: aksesuarsız varsayılan hâl
ACC = None   # o an çizilen mevsim (build_anims ayarlar)


def put(c, x0, y0, rows):
    """rows içindeki her karakter doğrudan bir palet anahtarıdır ('.' boş)."""
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != '.':
                c.set(x0 + i, y0 + j, ch)


def accessory(c, hx, hy, ears, eyes):
    c.part = 'acc'
    hx, hy = int(round(hx)), int(round(hy))
    if ACC == 'winter':            # Noel Baba şapkası, ponponu arkaya sarkık
        put(c, hx - 8, hy - 10, [
            '.WW.......',
            'WWWRRRR...',
            '.W.RRRRRR.',
            '...RRRRRRr',
            '...WWWWWWWW',
            '...WWWWWWWW',
        ])
    elif ACC == 'summer':          # güneş gözlüğü
        put(c, hx - 3, hy - 3, [
            'RRRRRRRR',
            '....REuER',
            '....RuEER',
            '.....RRR.',
        ])
    c.part = 'head'


# ---------------------------------------------------------------- ek pozlar
def bow(eyes='open', mouth='closed'):
    """Gerinme (play bow): ön patiler ileride, popo havada."""
    c = Canvas()
    c.part = 'legf'
    leg(c, 10, 20, 0, 'D')
    c.rect(19, 29, 27, 30, 'D')
    c.part = 'body'
    c.ell(3.0, 14.5, 1.5, 1.5, 'B')                 # kuyruk havada
    c.ell(8.0, 19.0, 5.0, 5.5, 'B')
    c.ell(14.0, 22.0, 7.5, 5.0, 'B')
    c.ell(20.0, 25.0, 5.0, 4.5, 'B')
    c.rect(20, 29, 29, 31, 'B')                     # yakın ön bacak uzanmış
    c.ell(22.8, 26.0, 2.4, 2.4, 'W', FUR)
    straps(c, 14, 17, 27, 20, 19, 28)
    c.part = 'thigh'
    c.ell(7.5, 20.5, 3.8, 4.2, 'B')
    leg(c, 6, 22, 0, 'B')
    head(c, 26.0, 21.0, eyes, mouth, 'up')
    c.finish()
    return c.image()


def alert_fx(c):
    c.glyph(33, 1, ['Z', 'Z', 'Z', '.', 'Z'])


def door():
    """Mola hatırlatıcısı için kapı (24x32)."""
    im = Image.new('RGBA', (24, 32), (0, 0, 0, 0))
    rows = [
        '.KKKKKKKKKKKKKKKKKKKKKK.',
        '.KaaaaaaaaaaaaaaaaaaaaK.',
    ] + ['.KaAAAAAAAAAAAAAAAAAAaK.'] * 2 + [
        '.KaAaaaaaaaaaaaaaaaaAaK.',
    ] + ['.KaAaAAAAAAAAAAAAAAaAaK.'] * 7 + [
        '.KaAaaaaaaaaaaaaaaaaAaK.',
        '.KaAAAAAAAAAAAAAAAAAAaK.',
        '.KaAAAAAAAAAAAAAAYYAAaK.',
        '.KaAAAAAAAAAAAAAAYYAAaK.',
        '.KaAAAAAAAAAAAAAAAAAAaK.',
        '.KaAaaaaaaaaaaaaaaaaAaK.',
    ] + ['.KaAaAAAAAAAAAAAAAAaAaK.'] * 9 + [
        '.KaAaaaaaaaaaaaaaaaaAaK.',
        '.KaAAAAAAAAAAAAAAAAAAaK.',
        'KKKKKKKKKKKKKKKKKKKKKKKK',
    ]
    pal = dict(PAL, A=(168, 108, 58, 255), a=(112, 66, 32, 255))
    px = im.load()
    for y, row in enumerate(rows[:32]):
        for x, ch in enumerate(row):
            if ch != '.':
                px[x, y] = pal[ch]
    # kapının önünde küçük pati paspası
    for x in range(2, 22):
        px[x, 31] = (46, 98, 220, 255)
    return im


# ---------------------------------------------------------------- animasyonlar
def build_anims():
    A = {}
    A['idle'] = (4, [stand(tail=0), stand(tail=-1), stand(tail=0),
                     stand(tail=-1, eyes='closed')])
    A['walk'] = (8, [
        stand(((1, 0), (-1, 0), (-1, 0), (1, 0)), tail=0),
        stand(((0, 1), (0, 0), (0, 0), (0, 1)), bob=-1, tail=-1),
        stand(((-1, 0), (1, 0), (1, 0), (-1, 0)), tail=0),
        stand(((0, 0), (0, 1), (0, 1), (0, 0)), bob=-1, tail=-1),
    ])
    A['run'] = (12, [
        stand(((3, 1), (2, 2), (-2, 1), (-3, 2)), bob=-1, ears='back', mouth='tongue'),
        stand(((1, 0), (0, 1), (0, 0), (-1, 1)), bob=0, ears='back', mouth='tongue'),
        stand(((-2, 2), (-1, 1), (2, 2), (3, 1)), bob=-1, ears='back', mouth='tongue'),
        stand(((0, 1), (1, 0), (1, 1), (0, 0)), bob=0, ears='back', mouth='tongue'),
    ])
    A['sit'] = (3, [sit(), sit(), sit(hdy=1), sit(eyes='closed')])
    A['sleep'] = (2, [sleep(0, 0), sleep(1, 1), sleep(0, 2), sleep(1, 2)])
    A['sleep_sploot'] = (2, [sploot(0, 0), sploot(1, 1), sploot(0, 2), sploot(1, 2)])
    A['sniff'] = (6, [
        stand(hdx=1, hdy=5, ears='back'),
        stand(hdx=1, hdy=6, ears='back'),
        stand(hdx=2, hdy=5, ears='back', tail=-1),
        stand(hdx=1, hdy=6, ears='back', tail=-1),
    ])
    A['bark'] = (6, [
        stand(hdy=-1),
        stand(hdy=-2, mouth='open', fx=bark_fx, bob=-1),
        stand(hdy=-1),
        stand(hdy=-2, mouth='open', fx=bark_fx, bob=-1),
    ])
    A['jump'] = (8, [
        stand(((-1, 0), (-1, 0), (1, 0), (1, 0)), bob=1, mouth='tongue'),
        stand(((2, 3), (1, 3), (-2, 2), (-2, 2)), bob=-2, mouth='tongue', ears='back'),
    ])
    A['held'] = (5, [
        stand(bob=-2, ears='back'),
        stand(((1, 0), (-1, 0), (-1, 0), (1, 0)), bob=-2, ears='back', tail=-1),
    ])
    # gerinme + esneme (uyanınca)
    A['stretch'] = (3, [
        bow(), bow(eyes='closed', mouth='open'), bow(eyes='closed', mouth='open'),
        stand(tail=-1),
    ])
    # bildirim: kafayı kaldır, bir kere havla
    A['alert'] = (5, [
        stand(hdy=-1, fx=alert_fx), stand(hdy=-2, fx=alert_fx),
        stand(hdy=-2, mouth='open', fx=bark_fx, bob=-1), stand(hdy=-1), stand(),
    ])
    return A


def make_sheet(anims):
    rows = list(anims.items())
    maxf = max(len(fr) for _, (_, fr) in rows)
    sheet = Image.new('RGBA', (FW * maxf, FH * len(rows)), (0, 0, 0, 0))
    meta = {'frame_w': FW, 'frame_h': FH, 'facing': 'right', 'animations': {},
            'seasons': list(SEASONS)}
    for r, (name, (fps, frames)) in enumerate(rows):
        for i, im in enumerate(frames):
            sheet.paste(im, (i * FW, r * FH))
        meta['animations'][name] = {'row': r, 'frames': len(frames), 'fps': fps}
    return sheet, meta


def main():
    global ACC
    here = Path(__file__).resolve().parent
    sheets = {}
    for season in (None,) + SEASONS:
        ACC = season
        sheet, meta = make_sheet(build_anims())
        name = 'spritesheet.png' if season is None else f'spritesheet_{season}.png'
        sheet.save(here / name)
        sheets[season] = sheet
    ACC = None
    (here / 'sprites.json').write_text(json.dumps(meta, indent=2))
    door().save(here / 'door.png')

    s = 6
    base = sheets[None]
    bg = Image.new('RGBA', base.size, (225, 232, 240, 255))
    bg.alpha_composite(base)
    bg.resize((base.width * s, base.height * s), Image.NEAREST).save(here / 'preview.png')

    # mevsim önizlemesi: her mevsimin idle / sit / sleep kareleri + kapı
    pick = [('idle', 0), ('sit', 0), ('sleep', 1), ('sleep_sploot', 1), ('run', 0)]
    rows = (None,) + SEASONS
    pv = Image.new('RGBA', (FW * len(pick) + 28, FH * len(rows)), (225, 232, 240, 255))
    for r, season in enumerate(rows):
        for i, (anim, f) in enumerate(pick):
            row = meta['animations'][anim]['row']
            fr = sheets[season].crop((f * FW, row * FH, f * FW + FW, row * FH + FH))
            pv.alpha_composite(fr, (i * FW, r * FH))
    pv.alpha_composite(door(), (FW * len(pick) + 2, 0))
    pv.resize((pv.width * s, pv.height * s), Image.NEAREST).save(here / 'preview_seasons.png')
    print('spritesheet*.png, sprites.json, door.png, preview*.png yazıldı')


if __name__ == '__main__':
    main()
