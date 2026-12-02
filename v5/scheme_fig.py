"""quick v5 scheme check: GF / L1 / L2 plans + section strip (PNG)"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plan5 as M
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MP
M.build()
COL = dict(shop='#f3d9a8', store='#e6e0d0', handwash='#cfe4ef', janitor='#dfe8ec', plant='#d6d6d6', wc_m='#bcd8ea', wc_f='#bcd8ea',
           parents='#e9d1e6', servery='#f6c79a', kitchen='#f2b37c', dining='#f8dcb6', security='#d4d9ef', firstaid='#d4d9ef',
           staff_m='#c9dccd', staff_f='#c9dccd', freezer='#dfe8ec', loading='#d6d6d6', gallery='#efc7c0', hall='#e8a99e',
           office='#d0e3c4', reception='#d0e3c4', manager='#d0e3c4', meeting='#d0e3c4', pantry='#e2ecd2', wc_oku='#bcd8ea',
           rest='#e2ecd2', terrace='#f4f1e8', surau='#b9d6c8', wudhu_f='#cfe4ef', wudhu_m='#cfe4ef', family='#f3e3b5', landing='#f4f1e8')
def poly(ax, pg, fc, ec='#333', lw=0.6, z=1, alpha=1):
    for q in (pg.geoms if hasattr(pg, 'geoms') else [pg]):
        if q.is_empty: continue
        ax.add_patch(MP(list(q.exterior.coords), closed=True, fc=fc, ec=ec, lw=lw, zorder=z, alpha=alpha))
        for h in q.interiors: ax.add_patch(MP(list(h.coords), closed=True, fc='white', ec=ec, lw=lw, zorder=z))
fig, axs = plt.subplots(1, 3, figsize=(30, 10.5))
for ax, fl in zip(axs, ('GF', 'L1', 'L2')):
    outer = dict(GF=M.R_GFE, L1=M.R_L1E, L2=M.R_L2E)[fl]
    if fl == 'GF':
        poly(ax, M.disc(M.R_GFE), '#eeeeea', z=0)
        poly(ax, M.disc(M.R_SLOT1).difference(M.disc(M.R_POOL)), '#f7f5ee', z=0.5)
        poly(ax, M.disc(M.R_POOL), '#8ec5de', z=0.6)
    else:
        poly(ax, M.disc(M.R_GFE), '#f4f1e8', ec='#999', z=0)
        if fl == 'L2': poly(ax, M.disc(M.R_L1R), '#eaf0e0', ec='#999', z=0.1)
        base = M.ann(M.R_VOID, M.R_BR1)
        poly(ax, base, '#f7f5ee', z=0.5)
        if fl == 'L1':
            poly(ax, M.ann(M.R_SLOT1, M.R_L1E), '#f7f5ee', z=0.4)
            poly(ax, M.hall_poly(), '#f7f5ee', z=0.4)
            for b in M.PIERS: poly(ax, M.sector(b - math.degrees(1.5 / 11.6), b + math.degrees(1.5 / 11.6), M.R_BR1, M.R_SLOT1), '#f7f5ee', z=0.6)
        if fl == 'L2':
            poly(ax, M.sector(M.g(13), M.g(7) + 360, M.R_BR1, M.R_L2E), '#f7f5ee', z=0.4)
    for c in M.CORE.values(): poly(ax, c['poly'], '#8a8a8a', z=2)
    for r in [q for q in M.ROOMS if q['fl'] == fl]:
        poly(ax, r['poly'], COL.get(r['kind'], '#eee'), z=3)
        cc = r['poly'].representative_point()
        ax.text(cc.x, cc.y, r['key'], ha='center', va='center', fontsize=6.5, zorder=5)
    for rk, b, x, y, dia in M.columns(fl):
        ax.add_patch(plt.Circle((x, y), dia / 2, fc='k', zorder=6))
    if fl in ('L1', 'L2'):
        ax.add_patch(plt.Circle(M.C, M.R_VOID, fill=False, ls='--', ec='#1b6fa8', lw=1.2, zorder=7))
        if fl == 'L1':
            for rr in (M.R_BR1, M.R_SLOT1): ax.add_patch(plt.Circle(M.C, rr, fill=False, ls=':', ec='#1b6fa8', lw=1, zorder=7))
    ax.add_patch(plt.Circle(M.C, M.R_OC, fill=False, ec='#1b6fa8', lw=1.5, zorder=7))
    ax.set_title(f'{fl}  FFL +{M.FFL[fl]:.3f}', fontsize=16)
    ax.set_aspect('equal'); ax.set_xlim(M.C[0] - 26, M.C[0] + 26); ax.set_ylim(M.C[1] - 26, M.C[1] + 26); ax.axis('off')
plt.tight_layout(); fig.savefig(sys.argv[1] if len(sys.argv) > 1 else 'scheme.png', dpi=80)
