"""The user's board look: white paper, black linework, shadows in their teals, a dot screen in the mid-tones.

    python3 v6/render/style.py <color.png> <lines.png|-> <out.png> [cell_px]

Palette sampled from the user's Crit 2 sheets (FF plan / site plan / elevations):
  PALE #C0DEDE   MID #9CC0C6   TEAL #72AEB4   + a deeper ink teal #3F7A80 for the darkest shadows.
"""
import sys
import numpy as np
from PIL import Image, ImageFilter

PALE, MID, TEAL, DEEP = (0xC0, 0xDE, 0xDE), (0x9C, 0xC0, 0xC6), (0x72, 0xAE, 0xB4), (0x3F, 0x7A, 0x80)
WHITE = (255, 255, 255)
AMBER_LO, AMBER_HI = (0xD9, 0x7E, 0x26), (0xFF, 0xD0, 0x70)   # warm interior light (dusk only)


def screen(h, w, cell, angle=45.0):
    """AM halftone threshold field in 0..1 (0 at the dot centre), rotated grid"""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.radians(angle); u = (xx * np.cos(a) + yy * np.sin(a)) / cell; v = (-xx * np.sin(a) + yy * np.cos(a)) / cell
    du = u - np.round(u); dv = v - np.round(v)
    return np.sqrt(du * du + dv * dv) / 0.7071          # 0 centre .. 1 cell corner


def halftone(color, lines=None, cell=7, sky_white=True, keep=None, gamma=0.9, veg_lift=0.35, norm=True, despeckle=0, glow=0.0):
    if color.mode == 'RGBA':                           # transparent film = paper
        bg = Image.new('RGBA', color.size, (255, 255, 255, 255)); bg.alpha_composite(color); color = bg
    im = np.asarray(color.convert('RGB'), np.float32) / 255.0
    h, w, _ = im.shape
    L = 0.2126 * im[..., 0] + 0.7152 * im[..., 1] + 0.0722 * im[..., 2]
    if norm:                                           # renders: stretch; diagrams (norm=False): grey level = tone exactly
        lo, hi = np.percentile(L, 2), np.percentile(L, 99.5)
        L = np.clip((L - lo) / max(1e-3, hi - lo), 0, 1) ** gamma
    if veg_lift:                                       # vegetation reads lighter than the building (the user's pale site tone)
        g = (im[..., 1] > im[..., 0] + 0.03) & (im[..., 1] > im[..., 2] + 0.03)
        L = np.where(g, L + veg_lift * (1 - L), L)
    dark = 1 - L
    sky = np.zeros_like(L, bool)
    if sky_white:                                      # blue-ish bright = sky -> paper
        sky = (im[..., 2] > im[..., 0] + 0.06) & (L > 0.45)
        sky = np.asarray(Image.fromarray((sky * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3))) > 0
    out = np.empty((h, w, 3), np.float32); out[:] = WHITE
    T = lambda c: np.array(c, np.float32)
    # tone bands (posterised like the user's flat teal shadows) ...
    out[dark > 0.22] = T(PALE)
    out[dark > 0.45] = T(MID)
    out[dark > 0.68] = T(TEAL)
    out[dark > 0.86] = T(DEEP)
    # ... with a dot screen across each band edge so the tones melt into each other (the user's dotted shading)
    scr = screen(h, w, cell)
    for d0, d1, c_dot in ((0.10, 0.22, PALE), (0.32, 0.45, MID), (0.55, 0.68, TEAL), (0.78, 0.86, DEEP)):
        m = (dark > d0) & (dark <= d1)
        frac = (dark - d0) / (d1 - d0)                  # coverage grows to the next band
        dots = m & (scr < np.sqrt(np.clip(frac, 0, 1)) * 0.95)
        out[dots] = T(c_dot)
    out[sky] = T(WHITE)
    if keep is not None:                               # keep some colour (e.g. the lit windows at dusk)
        out = np.where(keep[..., None], im * 255, out)
    res = Image.fromarray(out.clip(0, 255).astype(np.uint8))
    if despeckle:                                      # stray leaf cards floating in the sky: small islands on paper
        from scipy.ndimage import label, binary_dilation
        ink = (np.asarray(res).min(axis=2) < 250)
        lab, n = label(binary_dilation(ink, iterations=2))
        sizes = np.bincount(lab.ravel()); small = sizes < despeckle * (w * h) / 4e6
        small[0] = False; res = np.asarray(res).copy(); res[small[lab] & ink] = 255; res = Image.fromarray(res)
    if glow:                                           # dusk: the lit glass stays warm, with a soft bloom, the rest stays teal
        r_, b_ = im[..., 0], im[..., 2]; L0 = 0.2126 * r_ + 0.7152 * im[..., 1] + 0.0722 * b_
        veg = (im[..., 1] > im[..., 0] + 0.02) & (im[..., 1] > b_ + 0.02)
        m = np.clip((r_ - b_ - 0.05) * 6, 0, 1) * np.clip((L0 - 0.2) * 3.5, 0, 1) * (1 - sky) * (1 - veg)
        t = np.clip((L0 - 0.25) / 0.6, 0, 1)[..., None]
        amber = (1 - t) * np.array(AMBER_LO, np.float32) + t * np.array(AMBER_HI, np.float32)
        base = np.asarray(res, np.float32)
        out2 = base * (1 - m[..., None]) + amber * m[..., None]
        bl = np.asarray(Image.fromarray((m * L0 * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(max(2, w / 160))), np.float32) / 255
        bl = np.clip(bl * glow * 1.6, 0, 1)[..., None]
        out2 = 255 - (255 - out2) * (1 - bl * np.array([0.0, 0.18, 0.55], np.float32))   # screen in a warm light
        res = Image.fromarray(out2.clip(0, 255).astype(np.uint8))
    if lines is not None:
        ln = lines.convert('RGBA')
        if ln.size != res.size: ln = ln.resize(res.size, Image.LANCZOS)
        res = res.convert('RGBA'); res.alpha_composite(ln); res = res.convert('RGB')
    return res


if __name__ == '__main__':
    c = Image.open(sys.argv[1]); l = None if sys.argv[2] == '-' else Image.open(sys.argv[2])
    cell = int(sys.argv[4]) if len(sys.argv) > 4 else 7
    halftone(c, l, cell).save(sys.argv[3])
