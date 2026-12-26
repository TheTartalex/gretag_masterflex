# -*- coding: utf-8 -*-
"""Disegna l'icona di Masterflex.exe e dell'installer (masterflex.ico).

    python icona.py         (serve Pillow)

Una striscia di pellicola arancione, coi fori di trascinamento, su un
quadrato scuro: si riconosce anche a 16 pixel nella barra delle applicazioni.
"""
from PIL import Image, ImageDraw

def disegna(n):
    s = 4 * n                                   # si disegna grande e si riduce: bordi puliti
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = s // 6
    d.rounded_rectangle((0, 0, s - 1, s - 1), r, fill=(32, 36, 43, 255))
    y0, y1 = int(s * 0.24), int(s * 0.76)
    d.rectangle((0, y0, s, y1), fill=(214, 120, 40, 255))           # base arancione
    foro_h = max(4, int(s * 0.07))
    passo = s / 6.0
    for k in range(6):
        x = int(k * passo + passo * 0.25)
        w = int(passo * 0.5)
        for yy in (y0 + int(s * 0.04), y1 - int(s * 0.04) - foro_h):
            d.rectangle((x, yy, x + w, yy + foro_h), fill=(32, 36, 43, 255))
    fx0, fx1 = int(s * 0.22), int(s * 0.78)
    fy0, fy1 = y0 + int(s * 0.14), y1 - int(s * 0.14)
    d.rectangle((fx0, fy0, fx1, fy1), fill=(244, 222, 190, 255))     # il fotogramma
    return im.resize((n, n), Image.LANCZOS)

if __name__ == "__main__":
    # in BMP, non PNG: Windows 7 legge con sicurezza il PNG solo a 256 px
    lati = [48, 32, 16]
    immagini = [disegna(n) for n in lati]
    immagini[0].save("masterflex.ico", sizes=[(n, n) for n in lati],
                     append_images=immagini[1:], bitmap_format="bmp")
    print("masterflex.ico")
