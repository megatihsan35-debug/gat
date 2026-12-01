"""v4 Cycles renders (bpy venv): /home/claude/bpyenv/.venv/bin/python v4/render4b.py VIEW [pct] [spp]
uses v3/render_blender.py (materials, sky, context ground + trees) on out/model/titik-temu-v4-render.glb"""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'v3'))
import render_blender as RB
GLB = os.path.join(HERE, 'out', 'model', 'titik-temu-v4-render.glb')
RB.IMG = os.path.join(HERE, 'out', 'render'); os.makedirs(RB.IMG, exist_ok=True)
_setup = RB.setup_scene
RB.setup_scene = lambda glb=None, context=True: _setup(GLB, context)
P = RB.P
RB.VIEWS = {
    'laman':  dict(cam=P(47, 150, 2.4), tgt=P(20, 146, 8.6), lens=22, sun=(105, 38), res=(1920, 1280), ev=0.25),
    'hero':   dict(cam=P(82, 168, 15), tgt=P(4, 158, 9.0), lens=30, sun=(100, 34), res=(1920, 1280), ev=0.15),
    'aerial': dict(cam=P(105, 128, 70), tgt=P(2, 150, 2), lens=32, sun=(100, 40), res=(1920, 1280), ev=0.1),
    'under':  dict(cam=P(17.5, 141, 4.9), tgt=P(48, 152, 6.2), lens=18, sun=(100, 40), res=(1920, 1280), ev=0.35, interior=True),
    'deck':   dict(cam=P(24.5, 150, 9.4), tgt=P(70, 160, 4.0), lens=20, sun=(110, 32), res=(1920, 1280), ev=0.3),
    'dusk':   dict(cam=P(60, 140, 5.0), tgt=P(10, 148, 9.5), lens=26, sun=(285, 2.5), res=(1920, 1280), ev=0.9, dusk=True),
}
if __name__ == '__main__':
    view = sys.argv[1]; pct = int(sys.argv[2]) if len(sys.argv) > 2 else 100; spp = int(sys.argv[3]) if len(sys.argv) > 3 else 96
    for v in (RB.VIEWS if view == 'all' else view.split(',')): RB.render(v, pct, spp)
