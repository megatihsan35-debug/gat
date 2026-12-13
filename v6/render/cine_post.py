"""Post for the TITIK TEMU film (cine_u.py): teal monotone grade, graphic shots, titles, subtitles, pins, score, mix.

    python3 v6/render/cine_post.py music <work>
    python3 v6/render/cine_post.py post  <work> <out.mp4> [shot ...]      # shot list = a quick test of only those shots
    python3 v6/render/cine_post.py still <work> <shot> <t 0..1> <out.png>  # one graded frame, for checking

The grade keeps the real light of the Cycles frames (a continuous ramp paper -> pale -> teal -> deep ink) and lays the
user's board halftone over it, so the shapes and shadows read true and the film stays in the board's monotone.
"""
import sys, os, math, json, glob, subprocess, shutil
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import cine_u as CU
import style

W, H = 1920, 1080
IH = int(round(W / CU.ASPECT / 2)) * 2          # 804: picture height inside the bars
TOP = (H - IH) // 2
FPS = CU.FPS
SR = 44100
FD = '/usr/share/fonts/opentype/inter/'
PAPER = np.array((247, 245, 239), np.float32)
INK = (20, 48, 51)
DEEP = style.DEEP; TEAL = style.TEAL
RAMP = [(0.00, (0x12, 0x2C, 0x2F)), (0.16, (0x2A, 0x5C, 0x62)), (0.36, (0x55, 0x93, 0x9A)), (0.56, (0x8C, 0xBD, 0xC2)),
        (0.76, (0xC4, 0xDF, 0xDE)), (0.92, (0xEA, 0xF2, 0xEF)), (1.00, (0xF7, 0xF5, 0xEF))]
_lut = None


def font(name, size): return ImageFont.truetype(FD + name + '.otf', int(size))


def lut():
    global _lut
    if _lut is None:
        xs = np.array([p for p, _ in RAMP]); cs = np.array([c for _, c in RAMP], np.float32)
        t = np.linspace(0, 1, 1024); _lut = np.stack([np.interp(t, xs, cs[:, k]) for k in range(3)], 1).astype(np.float32)
    return _lut


def smooth(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)


# ---------------------------------------------------------------------------------------------------------------------
# the grade
def to_rgb(im):
    if im.mode == 'RGBA':
        bg = Image.new('RGBA', im.size, (255, 255, 255, 255)); bg.alpha_composite(im); im = bg
    return im.convert('RGB')


CURVE = {'gate', 'arcade', 'court', 'pool', 'bridge'}             # shots graded with their own tone curve


def shot_levels(paths, curve=False):
    """fixed levels for a shot (no flicker): percentiles over a few frames"""
    Ls = []
    for p in paths:
        a = np.asarray(to_rgb(Image.open(p)).resize((320, 134)), np.float32) / 255
        Ls.append((0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]).ravel())
    L = np.concatenate(Ls); lo, hi = float(np.percentile(L, 1.0)), float(np.percentile(L, 99.6))
    if not curve: return lo, hi
    # bright interiors pile up near white: a fixed tone curve from this shot's own percentiles (walls keep their shading)
    Ln = []
    for p in paths:
        a = np.asarray(to_rgb(Image.open(p)).resize((320, 134)), np.float32) / 255
        sky = (a[..., 2] > a[..., 0] + 0.05) & (a.mean(2) > 0.5)
        Ln.append((0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2])[~sky])
    Ln = np.concatenate(Ln); q = [0.5, 5, 25, 50, 75, 92, 99.5]
    xs = np.maximum.accumulate(np.percentile(Ln, q) + np.arange(7) * 1e-4)
    ys = np.array([0.0, 0.10, 0.36, 0.58, 0.76, 0.90, 1.0])
    return lo, hi, xs.tolist(), ys.tolist()


_scr = {}
_screen0 = style.screen


def _screen(h, w, cell, angle=45.0):                                 # the dot screen is the same every frame: cache it
    k = (h, w, cell, angle)
    if k not in _scr: _scr[k] = _screen0(h, w, cell, angle)
    return _scr[k]


style.screen = _screen
_vig = {}


def vignette(h, w):
    if (h, w) not in _vig:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        rr = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 1.25)) ** 2
        _vig[(h, w)] = (1 - 0.13 * np.clip(rr - 0.25, 0, 1.5))[..., None]
    return _vig[(h, w)]


def grade(im, lv=None, accent=False, dusk=False, ink=True, seed=0, ht_mix=0.38, size=(W, IH)):
    """im: PIL RGB/RGBA render -> graded PIL RGB at size"""
    im = to_rgb(im)
    if im.size != size: im = im.resize(size, Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255; h, w, _ = a.shape
    L0 = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    if lv and len(lv) > 2:                                            # per-shot tone curve (bright interiors)
        L = np.interp(L0, lv[2], lv[3]); L = 0.8 * L + 0.2 * smooth(L)
    else:
        lo, hi = lv if lv else (np.percentile(L0, 1), np.percentile(L0, 99.6))
        L = np.clip((L0 - lo) / max(1e-3, hi - lo), 0, 1)
        L = L ** 1.12; L = 0.55 * L + 0.45 * smooth(L)                 # an S: depth in the shadows, air in the lights
    veg = (a[..., 1] > a[..., 0] + 0.025) & (a[..., 1] > a[..., 2] + 0.025)
    L = np.where(veg, L + 0.14 * (1 - L), L)                          # the site reads paler than the building (board tone)
    sky = (a[..., 2] > a[..., 0] + 0.05) & (L0 > 0.5) & ~veg
    sky = np.asarray(Image.fromarray((sky * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255
    sky *= (np.arange(h)[:, None] < h * 0.75)                          # sky only in the upper part (not the water)
    L = L * (1 - sky) + sky
    cont = lut()[np.clip((L * 1023).astype(int), 0, 1023)]
    # the board halftone over it (posterised teal bands + dot screen at the band edges)
    tone = Image.fromarray((np.clip(L, 0, 1) * 255).astype(np.uint8)).convert('RGB')
    ht = np.asarray(style.halftone(tone, None, max(3, w // 400), sky_white=False, veg_lift=0, norm=False, gamma=1.0), np.float32)
    out = cont * (1 - ht_mix) + ht * ht_mix
    out = out * (1 - sky[..., None]) + PAPER * sky[..., None]
    if ink:                                                           # ink where the shading jumps (not in the leaves)
        g = np.asarray(Image.fromarray((L0 * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)), np.float32)
        e = np.abs(np.diff(g, axis=1, prepend=g[:, :1])) + np.abs(np.diff(g, axis=0, prepend=g[:1]))
        e = np.clip((e - 22) / 30, 0, 1) * (1 - veg) * (1 - sky)
        out = out * (1 - 0.62 * e[..., None]) + np.array(INK, np.float32) * 0.62 * e[..., None]
    if accent:                                                        # the arcade: the shops keep their own colours
        mx = a.max(2); mn = a.min(2); sat = (mx - mn) / (mx + 1e-3)
        m = smooth((sat - 0.20) / 0.22) * smooth((mx - 0.15) / 0.2) * (1 - sky)
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), np.float32)[..., None] / 255
        col = np.clip(a * 255 * 1.08, 0, 255)
        out = out * (1 - m) + col * m
    if dusk:                                                          # the lit glass stays warm, with bloom
        r_, b_ = a[..., 0], a[..., 2]
        m = np.clip((r_ - b_ - 0.05) * 6, 0, 1) * np.clip((L0 - 0.2) * 3.5, 0, 1) * (1 - sky) * (1 - veg)
        t = np.clip((L0 - 0.25) / 0.6, 0, 1)[..., None]
        amber = (1 - t) * np.array(style.AMBER_LO, np.float32) + t * np.array(style.AMBER_HI, np.float32)
        out = out * (1 - m[..., None]) + amber * m[..., None]
        bl = np.asarray(Image.fromarray((m * L0 * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(w / 110)), np.float32) / 255
        bl = np.clip(bl * 2.2, 0, 1)[..., None]
        out = 255 - (255 - out) * (1 - bl * np.array([0.0, 0.2, 0.6], np.float32))
    # lens: vignette + grain
    out *= vignette(h, w)
    rng = np.random.default_rng(seed); out += rng.normal(0, 2.6, (h, w, 1)).astype(np.float32)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------------------------------------------------------------
# type
def spaced(d, xy, text, f, fill, track=0.0, anchor='l'):
    """letter-spaced text; anchor l | m | r"""
    ws = [d.textlength(c, font=f) + track * f.size for c in text]; tw = sum(ws) - (track * f.size if text else 0)
    x, y = xy; x = x - tw / 2 if anchor == 'm' else (x - tw if anchor == 'r' else x)
    for c, cw in zip(text, ws): d.text((x, y), c, font=f, fill=fill); x += cw
    return tw


def wrap(d, text, f, maxw, track=0.0):
    words = text.split(); lines = ['']
    for wd in words:
        t = (lines[-1] + ' ' + wd).strip()
        if d.textlength(t, font=f) + track * f.size * len(t) <= maxw: lines[-1] = t
        else: lines.append(wd)
    return lines


def subtitles(fr, e, t):
    """the narration line in the lower bar"""
    d = ImageDraw.Draw(fr, 'RGBA'); f = font('Inter-Light', 25)
    for l in e['lines']:
        t0, t1 = l['at'] - 0.12, l['at'] + l['dur'] + 0.35
        if not (t0 <= t <= t1): continue
        al = min(1, (t - t0) / 0.2, (t1 - t) / 0.25)
        lines = wrap(d, l['text'].upper(), f, 1500, 0.06)
        y = TOP + IH + (H - TOP - IH) / 2 - len(lines) * 19 + 2
        for ln in lines:
            spaced(d, (W / 2, y), ln, f, (236, 233, 226, int(255 * al)), 0.06, 'm'); y += 38


def chapter(fr, s, t):
    if not s.get('chapter') or t > 4.6: return
    al = smooth((t - 0.5) / 0.6) * smooth((4.6 - t) / 0.6)
    if al <= 0: return
    d = ImageDraw.Draw(fr, 'RGBA'); x, y = 70, TOP + 46; A = int(255 * al)
    t1, t2 = s['chapter']
    d.ellipse([x, y + 8, x + 26, y + 34], outline=INK + (A,), width=2)
    tw = spaced(d, (x + 42, y), t1, font('InterDisplay-SemiBold', 40), INK + (A,), 0.04)
    d.line([x + 42, y + 54, x + 42 + max(tw, 330) * smooth((t - 0.5) / 1.2), y + 54], fill=INK + (A,), width=2)
    spaced(d, (x + 42, y + 62), t2, font('Inter-Regular', 16), DEEP + (A,), 0.12)


def pin(d, x, y, label, al, up=70, side=1):
    """a board label on a point: dot, leader, text over a rule"""
    A = int(255 * al); f = font('Inter-SemiBold', 19)
    d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 255, 255, A), outline=INK + (A,), width=2)
    yt = y - up * smooth(al * 1.4)
    d.line([x, y - 5, x, yt], fill=INK + (A,), width=2)
    tw = d.textlength(label, font=f) + 0.1 * f.size * len(label)
    x2 = x + side * (tw + 18)
    xa = min(x, x2); d.rectangle([xa + 2, yt - 31, xa + tw + 16, yt - 3], fill=(247, 245, 239, int(A * 0.82)))   # paper behind the words
    d.line([x, yt, x2, yt], fill=INK + (A,), width=2)
    spaced(d, (x + 9 if side > 0 else x2 + 9, yt - 27), label, f, INK + (A,), 0.1)


# ---------------------------------------------------------------------------------------------------------------------
# 3D shots: interpolate the raw 12 fps frames to 24 fps (motion compensated) before the grade
def interp(work, sid):
    src = os.path.join(work, 'frames', sid); dst = os.path.join(work, 'i24', sid)
    n_src = len(glob.glob(os.path.join(src, 'f*.png')))
    if os.path.isdir(dst) and len(glob.glob(os.path.join(dst, 'f*.png'))) >= 2 * n_src - 2: return dst
    os.makedirs(dst, exist_ok=True)
    tmp = os.path.join(work, 'i24', sid + '_rgb'); os.makedirs(tmp, exist_ok=True)
    for p in sorted(glob.glob(os.path.join(src, 'f*.png'))):          # transparent dusk sky -> paper before the motion search
        q = os.path.join(tmp, os.path.basename(p))
        if not os.path.exists(q): to_rgb(Image.open(p)).save(q)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(CU.FPS_R), '-i', os.path.join(tmp, 'f%04d.png'),
                    '-vf', f'minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1', '-start_number', '0',
                    os.path.join(dst, 'f%04d.png')], check=True)
    shutil.rmtree(tmp)
    return dst


def shot3d(work, s, e, cache):
    sid = s['id']; n = int(round(e['secs'] * FPS))
    src = interp(work, sid); fs = sorted(glob.glob(os.path.join(src, 'f*.png')))
    lv = shot_levels([fs[0], fs[len(fs) // 2], fs[-1]], curve=sid in CURVE)
    pj = os.path.join(work, 'pins', sid + '.json')
    P = json.load(open(pj))['pins'] if os.path.exists(pj) else {}
    P = {int(k): v for k, v in P.items()}; pal = {}
    kib_t = (e['lines'][1]['at'] - e['t0']) if s.get('kiblat') and len(e['lines']) > 1 else None
    for i in range(n):
        t = i / FPS; fi = min(len(fs) - 1, i)
        fr = grade(Image.open(fs[fi]), lv, accent=bool(s.get('accent')), dusk=bool(s.get('dusk')), seed=i)
        d = ImageDraw.Draw(fr, 'RGBA')
        # pins: the 12 fps projections, interpolated to this frame
        u = i / 2; k0 = int(u); k1 = min(k0 + 1, max(P) if P else 0); f_ = u - k0
        if P and k0 in P:
            p0, p1 = P[k0], P.get(k1, P[k0])
            if kib_t is not None and t > kib_t - 0.3:                 # the kiblat line draws itself from the centre
                c0 = np.array(p0['_C'][:2]) * (1 - f_) + np.array(p1['_C'][:2]) * f_
                k_ = np.array(p0['_K'][:2]) * (1 - f_) + np.array(p1['_K'][:2]) * f_
                g = smooth((t - kib_t + 0.3) / 1.6); A = int(255 * min(1, g * 3))
                pa = (c0[0] * W, c0[1] * IH); pb = (pa[0] + (k_[0] * W - pa[0]) * g, pa[1] + (k_[1] * IH - pa[1]) * g)
                for kk in range(26):                                   # dashed
                    q0 = kk / 26; q1 = q0 + 0.6 / 26
                    d.line([pa[0] + (pb[0] - pa[0]) * q0, pa[1] + (pb[1] - pa[1]) * q0, pa[0] + (pb[0] - pa[0]) * q1, pa[1] + (pb[1] - pa[1]) * q1],
                           fill=(178, 60, 46, A), width=4)
                d.ellipse([pa[0] - 7, pa[1] - 7, pa[0] + 7, pa[1] + 7], fill=(178, 60, 46, A))
            for lab in p0:
                if lab.startswith('_'): continue
                if lab.startswith('KIBLAT') and (kib_t is None or t < kib_t + 1.2): continue
                v0, v1 = p0[lab], p1.get(lab, p0[lab]); x = (v0[0] * (1 - f_) + v1[0] * f_) * W; y = (v0[1] * (1 - f_) + v1[1] * f_) * IH
                start = 1.2 if not s.get('kiblat') else 0.8
                tgt = 1.0 if (v0[2] and t > start) else 0.0
                pal[lab] = pal.get(lab, 0) + (tgt - pal.get(lab, 0)) * 0.12
                if pal[lab] > 0.02: pin(d, x, y, lab, pal[lab], side=1 if x < W * 0.78 else -1)
        chapter(fr, s, t)
        yield fr


# ---------------------------------------------------------------------------------------------------------------------
# graphic shots
def canvas(): return Image.new('RGB', (W, IH), tuple(int(c) for c in PAPER))


def push(img, t, z0, z1, cx0, cy0, cx1, cy1, fit='cover'):
    """view of img (cover / contain the frame, then zoom z) centred at (cx, cy) in 0..1 of img; t eased by the caller"""
    z = z0 + (z1 - z0) * t; cx = cx0 + (cx1 - cx0) * t; cy = cy0 + (cy1 - cy0) * t
    iw, ih = img.size; s = (max if fit == 'cover' else min)(W / iw, IH / ih) * z
    vw, vh = W / s, IH / s
    x0 = min(max(cx * iw - vw / 2, 0), iw - vw) if vw <= iw else (iw - vw) / 2
    y0 = min(max(cy * ih - vh / 2, 0), ih - vh) if vh <= ih else (ih - vh) / 2
    return img.transform((W, IH), Image.EXTENT, (x0, y0, x0 + vw, y0 + vh), Image.BICUBIC, fillcolor=(255, 255, 255)), (x0, y0, s)


def shot_map(work, s, e, cache):
    import figs_u as FG
    if 'map' not in cache:
        mp = os.path.join(work, 'map_full.png'); m0 = os.path.join(work, 'map_bare.png')
        if not os.path.exists(mp): FG.peninsula_map(9.0).save(mp); FG.peninsula_map(9.0, threads=False).save(m0)
        A = np.asarray(Image.open(mp).convert('RGB'), np.float32); B0 = np.asarray(Image.open(m0).convert('RGB'), np.float32)
        th = (np.abs(A - B0).sum(2) > 40)
        th = np.asarray(Image.fromarray((th * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)), np.float32) / 255
        ih, iw = th.shape; tx = (46.3 + 500) / 920 * iw; ty = (360 + 61.3) / 695 * ih
        yy, xx = np.mgrid[0:ih, 0:iw]; dist = np.hypot(xx - tx, yy - ty)
        cache['map'] = (A, B0, th, dist, (tx / iw, ty / ih))
    A, B0, th, dist, (tu, tv) = cache['map']; n = int(round(e['secs'] * FPS)); dmax = dist[th > 0.5].max()
    for i in range(n):
        t = i / max(1, n - 1)
        g = smooth((t - 0.12) / 0.62)                                  # the threads run from each state to Temerloh
        m = th * (dist >= (1 - g) * dmax)
        img = B0 * (1 - m[..., None]) + A * m[..., None]
        fr, _ = push(Image.fromarray(img.astype(np.uint8)), CU.ease(t), 0.93, 1.45, 0.5, 0.5, tu + 0.03, tv, fit='contain')
        fr = grade_paper(fr, i)
        yield fr


def grade_paper(fr, seed):
    a = np.asarray(fr, np.float32)
    a = a * (PAPER / 255.0)                                            # white -> warm paper
    rng = np.random.default_rng(seed); a += rng.normal(0, 2.2, a.shape[:2] + (1,)).astype(np.float32)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def step_imgs(cache):
    if 'steps' not in cache:
        R2 = os.path.join(HERE, 'out', 'r2'); ims = []
        for k in range(1, 5):
            c = Image.open(os.path.join(R2, f'tt6_step{k}.png')); ln = Image.open(os.path.join(R2, f'tt6_step{k}_lines.png')).convert('RGBA')
            g = grade(c, None, ink=False, size=c.size, ht_mix=0.42).convert('RGBA')
            al = np.asarray(c.convert('RGBA'))[..., 3]
            ga = np.asarray(g).copy(); ga[..., :3] = np.where(al[..., None] < 8, PAPER, ga[..., :3]); g = Image.fromarray(ga)
            if ln.size != g.size: ln = ln.resize(g.size, Image.LANCZOS)
            g.alpha_composite(ln); g = g.convert('RGB')
            fe = Image.new('L', g.size, 0); ImageDraw.Draw(fe).rectangle([70, 70, g.width - 70, g.height - 70], fill=255)
            fe = fe.filter(ImageFilter.GaussianBlur(45))                # feathered edge: the drawing sits in the paper
            ims.append(Image.composite(g, Image.new('RGB', g.size, tuple(int(c) for c in PAPER)), fe))
        cache['steps'] = ims
    return cache['steps']


def shot_form(work, s, e, cache):
    ims = step_imgs(cache); n = int(round(e['secs'] * FPS))
    ats = [l['at'] - e['t0'] for l in e['lines']] or [0.8 + k * 2.5 for k in range(4)]
    ih = int(IH * 0.98); iw = int(ims[0].width * ih / ims[0].height)
    for i in range(n):
        t = i / FPS; fr = canvas()
        k = max([j for j, a in enumerate(ats) if t >= a - 0.4] or [0]); f_ = smooth((t - (ats[k] - 0.4)) / 0.8) if k else 1.0
        z = 1.0 + 0.04 * i / n
        cur = ims[k].resize((int(iw * z), int(ih * z)), Image.LANCZOS)
        if k and f_ < 1:
            prv = ims[k - 1].resize(cur.size, Image.LANCZOS); cur = Image.blend(prv, cur, f_)
        fr.paste(cur, (int(W * 0.36 - cur.width / 2), int(IH / 2 - cur.height / 2)))
        d = ImageDraw.Draw(fr, 'RGBA'); x = int(W * 0.66)
        for j, name in enumerate(s['steps']):                          # the four steps, the current one strong
            al = smooth((t - (ats[j] - 0.4)) / 0.6) if j < len(ats) else 0
            if al <= 0: continue
            y = 190 + j * 118; on = (j == k)
            colr = INK + (int(255 * al * (1 if on else 0.35)),)
            spaced(d, (x, y), f'0{j + 1}', font('InterDisplay-Light', 54), (DEEP + (int(255 * al * (1 if on else 0.35)),)), 0.02)
            spaced(d, (x + 96, y + 14), name, font('InterDisplay-SemiBold', 30), colr, 0.06)
            d.line([x + 96, y + 58, x + 96 + 360 * al, y + 58], fill=colr, width=2 if on else 1)
        spaced(d, (x, 100), 'FORM', font('Inter-Regular', 17), DEEP + (int(255 * smooth(t / 0.8)),), 0.3)
        yield grade_paper(fr, i)


SEC_PATHS = [[(721, 243), (800, 279), (871, 326), (929, 369), (960, 389)],
             [(1250, 296), (1186, 326), (1114, 357), (1029, 379), (960, 389)]]
SEC_FALL = [(960, 389), (960, 636)]
SEC_LABELS = [('WAVE ROOF', (743, 236), -1, 0), ('OCULUS', (960, 389), 1, 1), ('RAIN VORTEX', (968, 520), 1, 1), ('POOL', (968, 630), 1, 2)]


def polyline_part(pts, g):
    seg = [math.dist(a, b) for a, b in zip(pts, pts[1:])]; L = sum(seg); want = L * g; out = [pts[0]]
    for (a, b), s_ in zip(zip(pts, pts[1:]), seg):
        if want >= s_: out.append(b); want -= s_
        else:
            f = want / s_; out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)); break
    return out


def along(pts, g):
    return polyline_part(pts, g)[-1]


def shot_section(work, s, e, cache):
    if 'sec' not in cache:
        R2 = os.path.join(HERE, 'out', 'r2'); c = Image.open(os.path.join(R2, 'tt6_section.png'))
        ln = Image.open(os.path.join(R2, 'tt6_section_lines.png')).convert('RGBA')
        g = grade(c, None, ink=False, size=c.size, ht_mix=0.42).convert('RGBA')
        al = np.asarray(c.convert('RGBA'))[..., 3]; ga = np.asarray(g).copy(); ga[..., :3] = np.where(al[..., None] < 8, PAPER, ga[..., :3])
        g = Image.fromarray(ga); g.alpha_composite(ln); cache['sec'] = g.convert('RGB')
    img = cache['sec']; n = int(round(e['secs'] * FPS)); iw, ih = img.size
    ats = [l['at'] - e['t0'] for l in e['lines']] + [99]
    rng = np.random.default_rng(5); drops = rng.uniform([600, -200], [1360, 300], (90, 2)); spd = rng.uniform(900, 1300, 90)
    for i in range(n):
        t = i / FPS; tt = CU.ease(i / max(1, n - 1))
        fr, (x0, y0, sc) = push(img, tt, 1.15, 1.75, 0.5, 0.45, 960 / iw, 455 / ih)
        P = lambda p: ((p[0] - x0) * sc, (p[1] - y0) * sc)
        d = ImageDraw.Draw(fr, 'RGBA')
        if ats[0] - 0.5 < t < ats[1] + 1.5:                            # rain on the roof
            al = smooth((t - ats[0] + 0.5) / 0.6) * smooth((ats[1] + 1.5 - t) / 1.0)
            for (dx, dy), v in zip(drops, spd):
                yy = (dy + v * t) % 520 - 220; xx = dx - 0.12 * yy
                top_roof = 230 + 0.0 * xx
                if yy > 300: continue
                a_, b_ = P((xx, yy)), P((xx - 6, yy + 34))
                d.line([a_, b_], fill=DEEP + (int(150 * al),), width=2)
        g1 = smooth((t - ats[1] + 0.2) / 2.2); g2 = smooth((t - ats[1] - 2.0) / 2.0)
        for pts in SEC_PATHS:                                          # it gathers and turns to the oculus
            if g1 > 0:
                q = [P(p) for p in polyline_part(pts, g1)]
                if len(q) > 1: d.line(q, fill=(255, 255, 255, 230), width=9, joint='curve'); d.line(q, fill=DEEP + (255,), width=5, joint='curve')
        if g2 > 0:                                                     # and pours into the pool
            q = [P(p) for p in polyline_part(SEC_FALL, g2)]
            d.line(q, fill=(255, 255, 255, 230), width=11); d.line(q, fill=DEEP + (255,), width=6)
            tip = q[-1]; d.polygon([(tip[0] - 12, tip[1] - 16), (tip[0] + 12, tip[1] - 16), (tip[0], tip[1] + 4)], fill=DEEP + (255,))
        if g1 >= 1:                                                    # water keeps moving along the path
            for pts in SEC_PATHS + [SEC_FALL]:
                for k in range(6):
                    u = ((t * 0.35 + k / 6) % 1.0); x, y = P(along(pts, u))
                    d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 255, 255, 255), outline=DEEP + (255,), width=2)
        for lab, p, side, stage in SEC_LABELS:
            tl_ = [ats[0] + 0.4, ats[1] + 1.4, ats[1] + 2.8][stage]
            al = smooth((t - tl_) / 0.6)
            if al > 0:
                x, y = P(p); pin(d, x, y, lab, al, up=55, side=side)
        yield grade_paper(fr, i)


def shot_card(work, s, e, cache, bg_frames=None):
    n = int(round(e['secs'] * FPS)); sid = s['id']
    for i in range(n):
        t = i / FPS; T = e['secs']
        if sid == 'name' and bg_frames:                               # the aerial held, darkened, the name over it
            b = bg_frames[-1]; z = 1.0 + 0.035 * i / n
            fr = b.resize((int(W * z), int(IH * z)), Image.LANCZOS).crop((int(W * (z - 1) / 2), int(IH * (z - 1) / 2), int(W * (z - 1) / 2) + W, int(IH * (z - 1) / 2) + IH))
            dk = 0.64 * smooth(t / 1.2)
            fr = Image.fromarray((np.asarray(fr, np.float32) * (1 - dk) + np.array((10, 28, 30), np.float32) * dk).astype(np.uint8))
            col = (247, 245, 239)
        else:
            fr = Image.new('RGB', (W, IH), (8, 14, 15)); col = (236, 233, 226)
        d = ImageDraw.Draw(fr, 'RGBA')
        al = smooth((t - 0.5) / 1.0) * smooth((T - 0.25 - t) / 0.8)
        A = int(255 * al)
        if sid == 'open':
            spaced(d, (W / 2, IH / 2 - 40), s['cap'], font('InterDisplay-Light', 46), col + (A,), 0.35, 'm')
            spaced(d, (W / 2, IH / 2 + 30), '3.45° N   102.42° E', font('Inter-Light', 20), (114, 174, 180, A), 0.3, 'm')
        else:
            y = IH / 2 - (70 if s.get('credits') else 55)
            if sid == 'end':                                           # the ring: twelve frames round the court
                cx, cy, r = W / 2, y - 95, 34; g = smooth((t - 0.3) / 1.6)
                d.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + 360 * g, fill=(114, 174, 180, A), width=3)
                for k in range(12):
                    if k / 12 <= g:
                        a_ = math.radians(k * 30 - 90 + 15); d.line([cx + 0.55 * r * math.cos(a_), cy + 0.55 * r * math.sin(a_), cx + r * math.cos(a_), cy + r * math.sin(a_)],
                                                                    fill=(114, 174, 180, A), width=2)
            spaced(d, (W / 2, y), s['cap'], font('InterDisplay-SemiBold', 88), col + (A,), 0.22, 'm')
            if s.get('sub'):
                a2 = int(255 * smooth((t - 1.2) / 1.0) * smooth((T - 0.25 - t) / 0.8))
                spaced(d, (W / 2, y + 122), s['sub'], font('Inter-Regular', 22), (186, 222, 224, a2), 0.32, 'm')
            if s.get('credits'):
                a3 = int(255 * smooth((t - 2.6) / 1.0) * smooth((T - 0.25 - t) / 0.8))
                for k, c in enumerate(s['credits']):
                    spaced(d, (W / 2, y + 230 + k * 34), c, font('Inter-Regular' if k else 'Inter-Light', 17), (200, 200, 196, a3), 0.25, 'm')
        yield fr


# ---------------------------------------------------------------------------------------------------------------------
FADES = {'map': (1.0, 0.4), 'aerial': (0.5, 0.0), 'form': (0.4, 0.3), 'plan': (0.3, 0.0), 'section': (0.4, 0.3),
         'senja': (1.2, 1.0), 'court': (0.0, 0.0)}


def film_frames(work, only=None):
    tl = CU.timeline(work); cache = {}; last_aerial = []
    for s, e in zip(CU.SHOTS, tl):
        if only and s['id'] not in only: continue
        k = s['kind']
        if k == '3d': gen = shot3d(work, s, e, cache)
        elif k == 'map': gen = shot_map(work, s, e, cache)
        elif k == 'form': gen = shot_form(work, s, e, cache)
        elif k == 'section': gen = shot_section(work, s, e, cache)
        else: gen = shot_card(work, s, e, cache, last_aerial)
        fin, fout = FADES.get(s['id'], (0.0, 0.0))                     # hard cuts, except where a breath helps
        for i, pic in enumerate(gen):
            t = i / FPS; T = e['secs']
            fade = min(1.0, smooth(t / fin) if fin else 1.0, smooth((T - t) / fout) if fout else 1.0)
            if s['id'] == 'aerial': last_aerial[:] = [pic]
            if fade < 1: pic = Image.fromarray((np.asarray(pic, np.float32) * fade).astype(np.uint8))
            fr = Image.new('RGB', (W, H), (0, 0, 0)); fr.paste(pic, (0, TOP))
            subtitles(fr, e, t)
            yield fr
        print('shot', s['id'], 'done', flush=True)


def post(work, out_mp4, only=None):
    vid = out_mp4 if only else os.path.join(work, 'picture.mp4')
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                          '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p', vid], stdin=subprocess.PIPE)
    for fr in film_frames(work, only): p.stdin.write(fr.tobytes())
    p.stdin.close(); p.wait()
    if not only:
        mix = os.path.join(work, 'mix.wav')
        if not os.path.exists(mix): music(work)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', vid, '-i', mix, '-c:v', 'copy', '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11',
                        '-ar', str(SR), '-c:a', 'aac', '-b:a', '256k',
                        '-shortest', '-movflags', '+faststart', out_mp4], check=True)
    print('film', out_mp4)


def still(work, sid, tfrac, out):
    tl = {e['id']: e for e in CU.timeline(work)}; e = tl[sid]; s = CU.SHOT[sid]
    n = int(round(e['secs'] * FPS)); want = int(tfrac * (n - 1))
    for i, fr in enumerate(film_frames(work, [sid])):
        if i == want: fr.save(out); return


# ---------------------------------------------------------------------------------------------------------------------
# the score: an original piece synthesised to the cut (no samples), then the narration over it, ducked
def music(work):
    from scipy.signal import fftconvolve, resample_poly, butter, sosfilt
    import soundfile as sf
    tl = CU.timeline(work); T = tl[-1]['t0'] + tl[-1]['secs'] + 0.5; N = int(T * SR)
    at = {e['id']: e['t0'] for e in tl}
    L = np.zeros(N); Rr = np.zeros(N)
    nt = lambda name: 440.0 * 2 ** ((name - 69) / 12)                  # midi -> Hz
    tt = lambda t0, dur: np.arange(int(t0 * SR), min(N, int((t0 + dur) * SR)))

    def add(idx, sig, pan=0.0):
        if len(idx) == 0: return
        sig = sig[:len(idx)]; L[idx] += sig * math.cos((pan + 1) * math.pi / 4); Rr[idx] += sig * math.sin((pan + 1) * math.pi / 4)

    def pad(notes, t0, dur, amp, att=2.0, rel=2.5, bright=6.0):
        idx = tt(t0, dur + rel); x = (idx - idx[0]) / SR
        env = np.minimum(1, x / att) * np.clip((dur + rel - x) / rel, 0, 1) ** 1.5
        for j, m in enumerate(notes):
            f = nt(m)
            for det, pan in ((-0.004, -0.6), (0.0, 0.0), (0.0045, 0.6)):
                s = np.zeros_like(x)
                for k in range(1, 14):
                    if f * k > 7000: break
                    s += np.sin(2 * math.pi * f * (1 + det) * k * x + k * j + 0.3 * np.sin(2 * math.pi * 0.17 * x + j)) * math.exp(-k / bright) / k
                add(idx, s * env * amp / len(notes), pan)

    def piano(m, t0, amp, dur=4.0, pan=0.0):
        idx = tt(t0, dur); x = (idx - idx[0]) / SR; f = nt(m); s = np.zeros_like(x)
        for k in range(1, 9):
            fk = f * k * math.sqrt(1 + 0.0004 * k * k)
            s += np.sin(2 * math.pi * fk * x) * np.exp(-x * (0.9 + 0.55 * k)) / k ** 1.2
        s *= np.minimum(1, x / 0.004); add(idx, s * amp, pan)

    def boom(t0, amp):
        idx = tt(t0, 4.0); x = (idx - idx[0]) / SR
        f = 52 * np.exp(-x * 0.35) + 30; ph = 2 * math.pi * np.cumsum(f) / SR
        add(idx, np.sin(ph) * np.exp(-x * 1.1) * amp)
        nz = np.random.default_rng(1).normal(0, 1, len(idx)); sos = butter(2, 300, 'low', fs=SR, output='sos')
        add(idx, sosfilt(sos, nz) * np.exp(-x * 2.5) * amp * 0.5)

    def shimmer(notes, t0, dur, amp):
        idx = tt(t0, dur); x = (idx - idx[0]) / SR; env = np.sin(np.pi * np.clip(x / dur, 0, 1)) ** 2
        for j, m in enumerate(notes):
            add(idx, np.sin(2 * math.pi * nt(m) * x) * (0.6 + 0.4 * np.sin(2 * math.pi * (3 + j) * x)) * env * amp / len(notes), (-0.7, 0.7)[j % 2])

    def pulse(m, t0, dur, step, amp):
        t = t0
        while t < t0 + dur:
            idx = tt(t, 0.5); x = (idx - idx[0]) / SR
            add(idx, (np.sin(2 * math.pi * nt(m) * x) + 0.3 * np.sin(4 * math.pi * nt(m) * x)) * np.exp(-x * 9) * amp, 0.25)
            t += step

    # chords in D (Bm G D A ...), midi numbers
    Bm = [47, 54, 59, 62, 66]; G_ = [43, 50, 55, 59, 62]; D_ = [38, 50, 57, 62, 66]; A_ = [45, 52, 57, 61, 64]
    Em = [40, 52, 55, 59, 64]; D9 = [38, 50, 57, 64, 66, 69]
    prog = [Bm, G_, D_, A_]
    pad([26, 38], 0, at['map'] + 2, 0.10, att=3.5)                     # open: a low D, wind
    nz = np.random.default_rng(2).normal(0, 1, N); sos = butter(2, [180, 900], 'band', fs=SR, output='sos'); wind = sosfilt(sos, nz)
    wenv = np.interp(np.arange(N) / SR, [0, 2, at['map'] + 3, at['aerial'] + 3], [0, 0.05, 0.035, 0.0])
    L += wind * wenv; Rr += np.roll(wind, 2000) * wenv
    t = at['map']                                                     # map + aerial: the motif over Bm G D A
    motif = [(66, 0), (69, 0.75), (71, 1.5), (69, 2.6), (66, 3.4)]
    for c in range(6):
        ch = prog[c % 4]; pad(ch, t + c * 3.25, 3.25, 0.075 + 0.012 * c, att=1.6, rel=2.0)
        if c < 4:
            for m, dt in motif[:4 if c % 2 else 5]: piano(m + (0 if c < 2 else 12) - (2 if c == 3 else 0), t + c * 3.25 + dt, 0.11, pan=0.2)
    boom(at['name'], 0.55); pad(D9, at['name'], 5.5, 0.16, att=0.4, rel=4.0, bright=8)
    shimmer([74, 78, 81], at['name'] + 0.3, 5.5, 0.05)
    for c, ch in enumerate([G_, D_, A_, Bm, G_]):                       # form + plan: soft pulses, building up
        t0 = at['form'] + c * 3.0; pad(ch, t0, 3.0, 0.08, att=1.0, rel=1.5)
        pulse(ch[1] + 12, t0, 3.0, 0.375, 0.05 + 0.006 * c)
    for c, ch in enumerate([Em, A_, D_]):
        t0 = at['plan'] + c * 3.0; pad(ch, t0, 3.0, 0.085, att=1.0, rel=1.5); pulse(ch[1] + 12, t0, 3.0, 0.375, 0.07)
    boom(CU.timeline(work)[[e['id'] for e in tl].index('plan')]['lines'][-1]['at'] - 0.1, 0.25)   # "the kiblat"
    t = at['laman']; walk = [D_, Bm, G_, A_, D_, Bm, G_, A_, Em, A_]     # laman, gate, arcade: warm and moving
    mel = [(74, 0), (73, 1.0), (71, 1.5), (69, 2.5)]
    for c, ch in enumerate(walk):
        t0 = t + c * 3.15
        if t0 > at['court'] - 0.5: break
        pad(ch, t0, 3.15, 0.08, att=1.2, rel=1.8); pulse(ch[0] + 24, t0, 3.15, 0.7875, 0.035)
        if c % 2 == 0:
            for m, dt in mel: piano(m - (0 if c % 4 == 0 else 2), t0 + dt, 0.085, pan=-0.2)
    boom(at['court'] + 0.2, 0.35)                                     # the court: the light opens
    pad([43, 55, 59, 62, 67, 71], at['court'], 4.5, 0.15, att=0.8, rel=2.5, bright=9); shimmer([79, 83, 86], at['court'] + 0.5, 7.0, 0.06)
    pad([38, 50, 57, 62, 66, 69], at['court'] + 4.5, 4.5, 0.12, att=1.5, rel=3.0, bright=8)
    for c, ch in enumerate([Bm, G_, D_, A_, Bm, G_]):                   # section + pool: quiet, water
        t0 = at['section'] + c * 3.3; pad(ch, t0, 3.3, 0.055, att=2.0, rel=2.5, bright=4)
        piano(ch[-1] + 12, t0 + 0.4, 0.06, pan=0.4); piano(ch[-2] + 12, t0 + 1.9, 0.045, pan=-0.4)
    sos = butter(2, [400, 3000], 'band', fs=SR, output='sos'); water = sosfilt(sos, np.random.default_rng(3).normal(0, 1, N))
    water *= 1 + 0.5 * np.sin(2 * math.pi * 0.3 * np.arange(N) / SR)
    wenv = np.interp(np.arange(N) / SR, [at['court'] + 2, at['court'] + 5, at['bridge'] - 1, at['bridge'] + 1.5], [0, 0.03, 0.03, 0])
    L += water * wenv; Rr += np.roll(water, 3000) * wenv
    t = at['bridge']; rise = [G_, D_, A_, Bm, G_, D_, Em, A_]           # bridge + roof: rising
    for c, ch in enumerate(rise):
        t0 = t + c * 2.55
        if t0 > at['senja'] - 0.5: break
        pad(ch, t0, 2.55, 0.08 + 0.008 * c, att=0.9, rel=1.4, bright=5 + c * 0.4); pulse(ch[1] + 12, t0, 2.55, 0.32, 0.045 + 0.005 * c)
        if c % 2 == 1:
            for m, dt in motif[:3]: piano(m + 12, t0 + dt * 0.8, 0.07, pan=0.3)
    boom(at['senja'] + 0.4, 0.5)                                      # dusk: the full chord, slow
    for c, ch in enumerate([G_, D9, A_, Bm]):
        pad(ch + [ch[2] + 12], at['senja'] + c * 3.0, 3.0, 0.14, att=1.0, rel=2.8, bright=8)
    shimmer([78, 81, 85, 88], at['senja'] + 1.0, 10.0, 0.05)
    for m, dt in motif: piano(m + 12, at['senja'] + 2.0 + dt * 1.3, 0.09, dur=5.0)
    pad(D9, at['end'], 7.5, 0.13, att=1.5, rel=4.0, bright=7)          # end: resolve, the motif once more, low hit
    for m, dt in motif: piano(m, at['end'] + 1.4 + dt * 1.4, 0.1, dur=6.0, pan=0.1)
    piano(50, at['end'] + 7.4, 0.12, dur=6.0); piano(38, at['end'] + 7.4, 0.12, dur=6.0); boom(at['end'] + 7.4, 0.25)
    # hall reverb
    rl = int(3.2 * SR); x = np.arange(rl) / SR; rng = np.random.default_rng(9)
    ir = rng.normal(0, 1, (2, rl)) * np.exp(-x * 6.9 / 3.2); sos = butter(1, 5000, 'low', fs=SR, output='sos'); ir = sosfilt(sos, ir)
    ir[:, :int(0.012 * SR)] = 0; ir /= np.abs(ir).sum(1, keepdims=True) ** 0.5 * 30
    Lw = fftconvolve(L, ir[0])[:N]; Rw = fftconvolve(Rr, ir[1])[:N]
    rms = lambda v: float(np.sqrt(np.mean(v ** 2)) + 1e-12)
    Lw *= 0.7 * rms(L) / rms(Lw); Rw *= 0.7 * rms(Rr) / rms(Rw)          # wet a little under the dry
    mus = np.stack([L + Lw, Rr + Rw], 1)
    # narration: placed on the timeline, a little room, music ducked under it
    vo = np.zeros(N); duck = np.ones(N)
    for e in tl:
        for l in e['lines']:
            a, sr = sf.read(l['wav']); a = resample_poly(a, SR, sr) if sr != SR else a
            i0 = int(l['at'] * SR); i1 = min(N, i0 + len(a)); vo[i0:i1] += a[:i1 - i0]
            duck[max(0, i0 - int(0.25 * SR)):min(N, i1 + int(0.35 * SR))] = 0.42
    k = int(0.3 * SR); duck = np.convolve(duck, np.ones(k) / k, 'same')
    rl2 = int(0.7 * SR); x2 = np.arange(rl2) / SR; ir2 = rng.normal(0, 1, rl2) * np.exp(-x2 * 6.9 / 0.7); ir2[:int(0.008 * SR)] = 0
    w2 = fftconvolve(vo, ir2)[:N]; vow = vo + w2 * 0.16 * rms(vo) / rms(w2)
    vow = vow / (np.abs(vow).max() + 1e-9) * 0.62
    mus = mus / (np.abs(mus).max() + 1e-9) * 0.55
    mix = mus * duck[:, None] + vow[:, None]
    fade = np.interp(np.arange(N) / SR, [0, 0.5, T - 3.0, T], [0, 1, 1, 0]); mix *= fade[:, None]
    mix = np.tanh(mix * 1.15) / np.tanh(1.15); mix *= 0.93 / np.abs(mix).max()
    sf.write(os.path.join(work, 'mix.wav'), mix.astype(np.float32), SR)
    sf.write(os.path.join(work, 'music.wav'), (mus * fade[:, None]).astype(np.float32), SR)
    print('mix', round(T, 1), 's')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'music': music(a[1])
    elif a[0] == 'post': post(a[1], a[2], a[3:] or None)
    elif a[0] == 'still': still(a[1], a[2], float(a[3]), a[4])
