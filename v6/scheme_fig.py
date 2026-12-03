"""quick v6 scheme check: site, GF, L1 coloured plans + a radial section strip (PNG)"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import plan6 as M, site6 as ST
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MP
M.build()
COL = dict(shop='#f3d9a8', store='#e6e0d0', handwash='#cfe4ef', janitor='#dfe8ec', plant='#d6d6d6', wc_m='#bcd8ea', wc_f='#bcd8ea',
           parents='#e9d1e6', servery='#f6c79a', kitchen='#f2b37c', dining='#f8dcb6', security='#d4d9ef', firstaid='#d4d9ef',
           staff_m='#c9dccd', staff_f='#c9dccd', freezer='#dfe8ec', loading='#d6d6d6', gallery='#efc7c0', hall='#e8a99e',
           office='#d0e3c4', reception='#d0e3c4', manager='#d0e3c4', meeting='#d0e3c4', pantry='#e2ecd2', wc_oku='#bcd8ea',
           rest='#e2ecd2', surau='#b9d6c8', wudhu_f='#cfe4ef', wudhu_m='#cfe4ef', family='#f3e3b5', passage='#f4f1e8', workshop='#efd9d3')
def poly(ax, pg, fc, ec='#333', lw=0.6, z=1, alpha=1, ls='-'):
    for q in (pg.geoms if hasattr(pg, 'geoms') else [pg]):
        if q.is_empty or q.geom_type != 'Polygon': continue
        ax.add_patch(MP(list(q.exterior.coords), closed=True, fc=fc, ec=ec, lw=lw, zorder=z, alpha=alpha, ls=ls))
        for h in q.interiors: ax.add_patch(MP(list(h.coords), closed=True, fc='white', ec=ec, lw=lw, zorder=z))
fig = plt.figure(figsize=(30, 22))
axs = [fig.add_axes([0.0, 0.33, 0.33, 0.66]), fig.add_axes([0.34, 0.33, 0.33, 0.66]), fig.add_axes([0.67, 0.33, 0.33, 0.66]), fig.add_axes([0.03, 0.02, 0.94, 0.28])]
# site
ax = axs[0]
xs, ys, Z = ST.dem()
ax.contour(xs, ys, Z, levels=np.arange(0, 14, 1.0), colors='#9a8f7a', linewidths=0.5)
for gm in ST.ROADS.geoms: poly(ax, gm, '#c9c9c9', ec='#888', z=1)
poly(ax, M.SITE, 'none', ec='#c0392b', lw=2, z=5, ls='--')
for b in ST.BLDGS: poly(ax, b['poly'], '#bbb', z=2)
poly(ax, M.disc(M.R_EDGE), '#e9e4d8', z=3); poly(ax, M.disc(M.R_GF), '#d8cfbd', z=3)
poly(ax, M.drive_line().buffer(M.DRIVE_W / 2, cap_style=2).intersection(M.SITE.buffer(4)), '#9a9a9a', z=3)
poly(ax, M.YARD, '#9a9a9a', z=3); poly(ax, M.LAYBY, '#b0b0b0', z=3)
for k, p in M.PARK: poly(ax, p, '#2f6db5' if k == 'OKU' else '#dddddd', z=4)
poly(ax, M.MOTO, '#ddd', z=4); poly(ax, M.BIKE, '#ddd', z=4)
fan = M.sector(M.PLAZA_B[0], M.PLAZA_B[1], M.R_EDGE, 46).intersection(M.SITE)
poly(ax, fan, '#efe3c6', z=3)
for rr in M.TERR_R[1:]: poly(ax, M.sector(M.PLAZA_B[0], M.PLAZA_B[1], rr - 0.02, rr + 0.02).intersection(M.SITE), 'none', ec='#a08a5a', z=3.5)
for t in ST.trees(): ax.add_patch(plt.Circle((t['x'], t['y']), 2.2 * t['s'], fc='#7fa36b', ec='none', alpha=0.6, zorder=2.5))
for gk, k in M.GATES.items():
    p = M.P(29, M.bc(k)); ax.text(*p, gk, ha='center', fontsize=9, zorder=8, weight='bold')
ax.set_aspect('equal'); ax.set_xlim(-25, 115); ax.set_ylim(-30, 85); ax.set_title('SITE (user site model, contours 1 m)', fontsize=15)
for ax, fl in zip(axs[1:3], ('GF', 'L1')):
    poly(ax, M.disc(M.R_EDGE), '#eeeeea' if fl == 'GF' else '#f4f1e8', z=0)
    if fl == 'GF':
        poly(ax, M.disc(M.R_SLOT1).difference(M.disc(M.R_POOL)), '#f7f5ee', z=0.5); poly(ax, M.disc(M.R_POOL), '#8ec5de', z=0.6)
    else:
        poly(ax, M.ann(M.R_BR0, M.R_BR1), '#f7f5ee', z=0.5)
        poly(ax, M.disc(M.R_BR0), '#dbeefa', ec='#1b6fa8', z=0.4); poly(ax, M.ann(M.R_BR1, M.R_SLOT1), '#dbeefa', ec='#1b6fa8', z=0.4)
        for r in [q for q in M.ROOMS if q['fl'] == 'L1' and q['link'] is not None]:
            b = r['link']; w = math.degrees(M.LINK_W / 2 / M.R_BR1)
            poly(ax, M.sector(b - w, b + w, M.R_BR1, M.R_SLOT1), '#f7f5ee', z=0.6)
        poly(ax, M.ann(M.R_GF, M.R_EDGE), '#efeae0', z=0.3)
        ax.add_patch(plt.Circle(M.C, M.R_OC, fill=False, ec='#1b6fa8', lw=1.5, zorder=7))
    for c in M.CORE.values(): poly(ax, c['poly'], '#8a8a8a', z=2)
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        poly(ax, r['poly'], COL.get(r['kind'], '#eee'), z=3)
        cc = r['poly'].representative_point(); ax.text(cc.x, cc.y, r['key'], ha='center', va='center', fontsize=7, zorder=5)
    for rk, b, x, y, dia in M.columns(fl): ax.add_patch(plt.Circle((x, y), dia / 2, fc='k', zorder=6))
    for b in M.FRAMES:
        a, e = M.P(M.RING['A'], b), M.P(M.RING['B'], b); ax.plot([a[0], e[0]], [a[1], e[1]], color='#c0392b', lw=0.4, ls='-.', zorder=6)
    ax.set_title(f'{fl}  FFL +{M.FFL[fl]:.3f}', fontsize=16); ax.set_aspect('equal')
    ax.set_xlim(M.C[0] - 26, M.C[0] + 26); ax.set_ylim(M.C[1] - 26, M.C[1] + 26); ax.axis('off')
# section strip along bearing 182.7 (Selatan) both sides
ax = axs[3]
b = M.bc(12); rs = np.linspace(-34, 34, 400)
gz = [ST.ground_z(*(M.C + M.d(b) * r)) for r in rs]
ax.plot(rs, gz, color='#8c7a5e', lw=1.5)
for sgn in (-1, 1):
    bb = b if sgn > 0 else b + 180
    def X(r): return sgn * r
    ax.fill_between([X(0), X(M.R_EDGE)], M.FFL['GF'] - 0.25, M.FFL['GF'], color='#999')
    ax.fill_between([X(M.R_BR0), X(M.R_BR1)], M.soffit('L1'), M.FFL['L1'], color='#999')
    ax.fill_between([X(M.R_SLOT1), X(M.R_EDGE)], M.soffit('L1'), M.FFL['L1'], color='#999')
    for rr in (M.RING['A'], M.RING['B']): ax.fill_between([X(rr) - 0.3, X(rr) + 0.3], M.FFL['GF'], [M.roof_under(*(M.C + M.d(bb) * rr))] * 2, color='#555')
    rr = np.linspace(M.R_OC, M.T_OUT[1], 200)
    ax.plot([X(r) for r in rr], [M.fun_top(r, bb) if r <= M.R_FUN else np.nan for r in rr], color='k')
    ax.plot([X(r) for r in rr], [M.mid_top(bb) if M.T_MID[0] <= r <= M.T_MID[1] else np.nan for r in rr], color='k')
    ax.plot([X(r) for r in rr], [M.out_top(bb) if M.T_OUT[0] <= r <= M.T_OUT[1] else np.nan for r in rr], color='k')
    ax.plot([X(M.R_GF)] * 2, [M.FFL['GF'], M.roof_under(*(M.C + M.d(bb) * M.R_GF))], color='#1b6fa8')
ax.plot([0, 0], [M.FFL['GF'], M.Z_OC], color='#7fb8d6', lw=3)
ax.set_aspect('equal'); ax.set_xlim(-36, 36); ax.set_ylim(0, 28); ax.grid(lw=0.3); ax.set_title('SECTION ON THE SELATAN AXIS (N <- -> S)')
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else 'scheme.png', dpi=60)
