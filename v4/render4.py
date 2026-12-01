"""check renders of the v4 DXFs (ezdxf drawing add-on, matplotlib).
python3 render4.py file.dxf [layout] [dpi]  -> same name .png;  model space crops: --crop x0,y0,x1,y1 (metres)"""
import sys, os
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
import ezdxf
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from ezdxf.addons.drawing.config import Configuration, LineweightPolicy, BackgroundPolicy, ColorPolicy

def render(path, layout=None, dpi=100, crop=None, out=None, color=False):
    doc = ezdxf.readfile(path)
    lay = doc.layouts.get(layout) if layout else doc.modelspace()
    cfg = Configuration(lineweight_policy=LineweightPolicy.ABSOLUTE, background_policy=BackgroundPolicy.WHITE,
                        color_policy=ColorPolicy.COLOR if color else ColorPolicy.BLACK, lineweight_scaling=1.0,
                        min_lineweight=0.12)
    if layout:
        W, H = lay.dxf.get('paper_width', 841), lay.dxf.get('paper_height', 594)
        if W < H: W, H = H, W
        fig = plt.figure(figsize=(W / 25.4, H / 25.4))
    else:
        fig = plt.figure(figsize=(14, 10))
    ax = fig.add_axes([0, 0, 1, 1])
    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(lay, finalize=True)
    if layout:
        ax.set_xlim(0, W); ax.set_ylim(0, H); ax.set_aspect('equal'); fig.set_size_inches(W / 25.4, H / 25.4)
    if crop:
        x0, y0, x1, y1 = [v * 1000 for v in crop]
        ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
        fig.set_size_inches(14, 14 * (y1 - y0) / (x1 - x0))
    out = out or os.path.splitext(path)[0] + (f'_{layout}' if layout else '') + '.png'
    fig.savefig(out, dpi=dpi, facecolor='white'); plt.close(fig)
    return out

if __name__ == '__main__':
    a = sys.argv[1:]
    crop = None
    if '--crop' in a:
        i = a.index('--crop'); crop = [float(v) for v in a[i + 1].split(',')]; a = a[:i] + a[i + 2:]
    print(render(a[0], a[1] if len(a) > 1 and a[1] != '-' else None, int(a[2]) if len(a) > 2 else 100, crop))
