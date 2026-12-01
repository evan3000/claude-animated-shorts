"""render_ricks.py  -  "Rick's Clips" style renderer (extra style, does NOT replace short2/short3).

Characters: big round white heads, dot eyes + thick brows, thick black outlines, thin white
stick bodies with coloured clothing pieces, composited over painted 3D-film background plates.
Rig / pose / motion system is the human rig from short2/render.py (BASE/P/mix/walk/run/leg_pts/
ground_offset), copied unchanged so the old renderers stay untouched; only drawing is new.

Usage (run inside /workspace/work/short4):
  python render_ricks.py png 1.6 4.6 7.5          # still frames  -> ricks_<t>.png
  python render_ricks.py vid demo 0 270           # frames f0..f1 -> rseg_demo.mp4 (silent)
  python render_ricks.py vid demo 0 270 audio.wav # same, muxed with an audio track
"""
import cairocffi as cairo, math, random, sys, os, subprocess, shutil
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
PI = math.pi
FONT = "Fredoka"

# make sure the caption font from short3 is visible to cairo/fontconfig
def _ensure_font():
    src = os.path.join(HERE, 'Fredoka.ttf')
    dst_dir = os.path.expanduser('~/.local/share/fonts'); dst = os.path.join(dst_dir, 'Fredoka.ttf')
    if os.path.exists(src) and not os.path.exists(dst):
        os.makedirs(dst_dir, exist_ok=True); shutil.copy(src, dst)
        subprocess.run(['fc-cache', '-f', dst_dir], capture_output=True)
_ensure_font()

# ------------------------------------------------------------------ utils
def hexc(h):
    h = h.lstrip('#'); return tuple(int(h[i:i+2], 16) / 255 for i in (0, 2, 4))
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def lerp(a, b, k): return a + (b - a) * k
def ease(k): k = clamp(k); return k * k * (3 - 2 * k)
def eout(k): k = clamp(k); return 1 - (1 - k) ** 3
def eback(k):
    k = clamp(k); c = 1.7; return 1 + (c + 1) * (k - 1) ** 3 + c * (k - 1) ** 2
def seg(t, a, b): return clamp((t - a) / (b - a))
def dark(c, f=0.78): return tuple(x * f for x in c)
def setc(ctx, c, a=1.0): ctx.set_source_rgba(c[0], c[1], c[2], a)
def circle(ctx, x, y, r): ctx.new_sub_path(); ctx.arc(x, y, r, 0, 2 * PI)
def ellipse(ctx, x, y, rx, ry, rot_=0.0):
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot_); ctx.scale(max(rx, .01), max(ry, .01))
    ctx.new_sub_path(); ctx.arc(0, 0, 1, 0, 2 * PI); ctx.restore()
def rrect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2); ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -PI / 2, 0); ctx.arc(x + w - r, y + h - r, r, 0, PI / 2)
    ctx.arc(x + r, y + h - r, r, PI / 2, PI); ctx.arc(x + r, y + r, r, PI, 1.5 * PI); ctx.close_path()
def dirv(a): return (math.sin(a), math.cos(a))
def add(p, a, L):
    d = dirv(a); return (p[0] + d[0] * L, p[1] + d[1] * L)
def rot(p, a):
    c, s = math.cos(a), math.sin(a); return (p[0] * c - p[1] * s, p[0] * s + p[1] * c)

# ------------------------------------------------------------------ Rick's-style ink
INK = (0.04, 0.035, 0.04)
OWL = 9            # limb outline each side (thick, Rick's look)
LWS = 14           # shape outline stroke
WHITE = (1, 1, 1); WHITE_S = hexc('#e6e1dc')   # head shade colour (very subtle)

def limb(ctx, pts, w, col, ow=OWL):
    ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    for ww, cc in ((w + 2 * ow, INK), (w, col)):
        ctx.move_to(*pts[0])
        for p in pts[1:]: ctx.line_to(*p)
        ctx.set_line_width(ww); setc(ctx, cc); ctx.stroke()

def fill_out(ctx, col, lw=LWS, a=1.0):
    if isinstance(col, cairo.Pattern): ctx.set_source(col)
    else: setc(ctx, col, a)
    ctx.fill_preserve(); ctx.set_line_width(lw); ctx.set_line_join(cairo.LINE_JOIN_ROUND); setc(ctx, INK, a); ctx.stroke()

def ink_line(ctx, w):
    ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_width(w); setc(ctx, INK); ctx.stroke()

# ------------------------------------------------------------------ poses (from short2, unchanged)
BASE = dict(x=0.0, ground=1500.0, air=0.0, face=1, scale=1.0, lean=0.0, head=0.0,
            ua_f=0.15, el_f=0.3, ua_b=-0.1, el_b=0.3,
            th_f=0.06, kn_f=0.08, ft_f=0.0, th_b=-0.06, kn_b=0.08, ft_b=0.0,
            sq=1.0, look=0.4, lookv=0.0, expr='happy', blink=0.0, mouth=0.0,
            glow=0.0, dim=0.0, jx=0.0, jy=0.0, sweat=0.0)
NUMK = [k for k, v in BASE.items() if isinstance(v, float)]
def P(**kw):
    d = dict(BASE); d.update(kw); return d
def mix(a, b, k):
    out = dict(b if k > 0.5 else a)
    for key in NUMK: out[key] = lerp(a[key], b[key], k)
    return out
def walk(p, **kw):
    s, c = math.sin(p), math.cos(p)
    d = P(th_f=0.42 * s, th_b=-0.42 * s, kn_f=0.1 + 0.85 * max(0, c), kn_b=0.1 + 0.85 * max(0, -c),
          ft_f=-0.3 * max(0, c), ft_b=-0.3 * max(0, -c),
          ua_f=-0.38 * s, ua_b=0.38 * s, el_f=0.35 + 0.15 * max(0, -s), el_b=0.35 + 0.15 * max(0, s),
          lean=0.07, head=0.035 * math.sin(2 * p))
    d.update(kw); return d
def run(p, **kw):
    s, c = math.sin(p), math.cos(p)
    d = P(th_f=0.18 + 0.85 * s, th_b=0.18 - 0.85 * s,
          kn_f=0.22 + 1.65 * ((1 + c) / 2) ** 1.5, kn_b=0.22 + 1.65 * ((1 - c) / 2) ** 1.5,
          ft_f=-0.45 * ((1 + c) / 2), ft_b=-0.45 * ((1 - c) / 2),
          ua_f=-1.0 * s, ua_b=1.0 * s, el_f=1.45, el_b=1.45,
          lean=0.32 + 0.03 * math.sin(2 * p), head=-0.18 + 0.05 * math.sin(2 * p + 0.6),
          air=22 * abs(s), jy=0.0)
    d.update(kw); return d
def leg_pts(hip, th, kn, ft, L1, L2, LF):
    knee = add(hip, th, L1); sh = th - kn; ank = add(knee, sh, L2)
    toe = add(ank, sh + math.pi / 2 + ft, LF); heel = add(ank, sh - math.pi / 2 + ft, LF * 0.25)
    return knee, ank, toe, heel
def ground_offset(P_, L1, L2, LF, hips, sole):
    low = -1e9
    for (hx, th, kn, ft) in ((hips[0], P_['th_b'], P_['kn_b'], P_['ft_b']), (hips[1], P_['th_f'], P_['kn_f'], P_['ft_f'])):
        k, a, t_, h_ = leg_pts((hx, 0), th, kn, ft, L1, L2, LF)
        low = max(low, a[1] + sole, t_[1] + sole * 0.6, h_[1] + sole * 0.6)
    return low

# ------------------------------------------------------------------ Rick's-style character
# proportions: head radius ~ torso length -> head dominates (about 40% of height)
R_TH, R_SH, R_FT, R_TO, R_UA, R_FA, R_HR = 92, 88, 36, 150, 80, 74, 142
LEGW, ARMW = 16, 14

OUTFITS = {
    'ze':    dict(shirt='plaid', shirt_c=hexc('#c9363a'), plaid_c=hexc('#7a1420'), plaid_l=hexc('#f2c94c'),
                  pants=hexc('#3d5a8a'), shoes=hexc('#4a2e1c'), hat='straw', stache=True, vest=None),
    'rival': dict(shirt='plain', shirt_c=WHITE, pants=hexc('#5a3b2a'), shoes=INK, hat='bowler',
                  stache=False, vest=hexc('#ffc928'), tie=hexc('#d0312d')),
}

def shoe(ctx, heel, toe, ank, col):
    mx, my = (heel[0] + toe[0]) / 2, (heel[1] + toe[1]) / 2
    ang = math.atan2(toe[1] - heel[1], toe[0] - heel[0])
    L = math.hypot(toe[0] - heel[0], toe[1] - heel[1])
    ellipse(ctx, mx + 6 * math.cos(ang), my + 6 * math.sin(ang) - 4, L * 0.72 + 8, 15, ang); fill_out(ctx, col, 10)

def r_leg(ctx, P_, th, kn, ft, back, o):
    hip = (0, 0)
    knee, ank, toe, heel = leg_pts(hip, th, kn, ft, R_TH, R_SH, R_FT)
    limb(ctx, [hip, knee, ank], LEGW + 10, dark(o['pants'], 0.82) if back else o['pants'])
    shoe(ctx, heel, toe, ank, dark(o['shoes'], 0.85) if back else o['shoes'])

def r_arm(ctx, sho, ua, el, back, o, hand_open=False):
    elb = add(sho, ua, R_UA); hand = add(elb, ua + el, R_FA)
    sc = o['shirt_c']; sc = dark(sc, 0.86) if back else sc
    limb(ctx, [sho, elb, hand], ARMW, WHITE_S if back else WHITE)
    limb(ctx, [sho, add(sho, ua, R_UA * 0.55)], ARMW + 14, sc)          # short sleeve
    circle(ctx, hand[0], hand[1], 17); fill_out(ctx, WHITE_S if back else WHITE, 10)
    return hand

def torso_path(ctx):
    T = R_TO
    ctx.move_to(-34, 8); ctx.curve_to(-40, -T * 0.5, -42, -T + 26, -24, -T + 4)
    ctx.curve_to(-10, -T - 6, 14, -T - 6, 28, -T + 4)
    ctx.curve_to(44, -T + 26, 44, -T * 0.5, 38, 8); ctx.close_path()

def draw_torso(ctx, o):
    torso_path(ctx)
    if o['shirt'] == 'plaid':
        setc(ctx, o['shirt_c']); ctx.fill_preserve()
        ctx.save(); ctx.clip()
        for x in range(-80, 80, 34):
            ctx.rectangle(x, -R_TO - 20, 13, R_TO + 40); setc(ctx, o['plaid_c'], 0.55); ctx.fill()
        for y in range(-R_TO - 10, 20, 34):
            ctx.rectangle(-80, y, 160, 13); setc(ctx, o['plaid_c'], 0.55); ctx.fill()
        for x in range(-63, 80, 34):
            ctx.move_to(x, -R_TO - 20); ctx.line_to(x, 20); ctx.set_line_width(3); setc(ctx, o['plaid_l'], 0.8); ctx.stroke()
        for y in range(-R_TO + 7, 20, 34):
            ctx.move_to(-80, y); ctx.line_to(80, y); ctx.set_line_width(3); setc(ctx, o['plaid_l'], 0.8); ctx.stroke()
        # button placket
        ctx.move_to(14, -R_TO + 6); ctx.line_to(14, 6); ctx.set_line_width(4); setc(ctx, INK, 0.6); ctx.stroke()
        ctx.restore()
        torso_path(ctx); ctx.set_line_width(LWS); setc(ctx, INK); ctx.stroke()
    else:
        fill_out(ctx, o['shirt_c'])
    if o.get('tie'):
        ctx.move_to(22, -R_TO + 4); ctx.line_to(32, -R_TO + 14); ctx.line_to(26, -R_TO + 80); ctx.line_to(18, -R_TO + 90)
        ctx.line_to(14, -R_TO + 80); ctx.line_to(16, -R_TO + 14); ctx.close_path(); fill_out(ctx, o['tie'], 7)
    if o.get('vest'):
        T = R_TO
        ctx.move_to(-36, 6); ctx.curve_to(-40, -T * 0.5, -40, -T + 30, -22, -T + 6)
        ctx.line_to(4, -T + 6); ctx.line_to(14, -T * 0.45); ctx.line_to(12, 6); ctx.close_path()
        fill_out(ctx, o['vest'], 11)
        ctx.move_to(32, -T + 8); ctx.curve_to(44, -T + 30, 44, -T * 0.5, 40, 6); ctx.line_to(30, 6); ctx.line_to(22, -T * 0.42)
        ctx.close_path(); fill_out(ctx, o['vest'], 11)
        for by in (-T * 0.35, -T * 0.2):
            circle(ctx, 10, by, 4.5); setc(ctx, INK); ctx.fill()

def straw_hat(ctx, R):
    STRAW = hexc('#efce78'); STRAW_D = hexc('#c99a3e')
    by = -R * 0.80
    # back half of brim
    ellipse(ctx, R * 0.05, by, R * 1.42, R * 0.30); fill_out(ctx, linear_pat(0, by - R * .3, 0, by + R * .3, STRAW, STRAW_D), 12)
    # crown
    ctx.move_to(-R * 0.62, by); ctx.curve_to(-R * 0.66, by - R * 0.55, -R * 0.40, by - R * 0.66, R * 0.05, by - R * 0.64)
    ctx.curve_to(R * 0.50, by - R * 0.66, R * 0.72, by - R * 0.55, R * 0.70, by)
    ctx.curve_to(R * 0.3, by + R * 0.10, -R * 0.25, by + R * 0.10, -R * 0.62, by); ctx.close_path()
    fill_out(ctx, linear_pat(-R * .6, 0, R * .7, 0, STRAW, STRAW_D), 12)
    # weave texture
    ctx.save(); ctx.move_to(-R * 0.62, by); ctx.curve_to(-R * 0.66, by - R * 0.55, -R * 0.40, by - R * 0.66, R * 0.05, by - R * 0.64)
    ctx.curve_to(R * 0.50, by - R * 0.66, R * 0.72, by - R * 0.55, R * 0.70, by); ctx.close_path(); ctx.clip()
    for i in range(-12, 12):
        ctx.move_to(i * 14, by + 20); ctx.line_to(i * 14 + 40, by - R * 0.7); ctx.set_line_width(2.5); setc(ctx, STRAW_D, 0.55); ctx.stroke()
    ctx.restore()
    # band
    ctx.move_to(-R * 0.64, by - R * 0.10); ctx.curve_to(-R * 0.2, by - R * 0.02, R * 0.3, by - R * 0.02, R * 0.71, by - R * 0.10)
    ctx.line_to(R * 0.70, by - R * 0.22); ctx.curve_to(R * 0.3, by - R * 0.15, -R * 0.2, by - R * 0.15, -R * 0.65, by - R * 0.22)
    ctx.close_path(); fill_out(ctx, hexc('#8a2f22'), 8)
    # front lip of brim
    ctx.move_to(-R * 1.37, by + R * 0.02); ctx.curve_to(-R * 0.8, by + R * 0.36, R * 0.9, by + R * 0.36, R * 1.47, by + R * 0.02)
    ctx.curve_to(R * 0.9, by + R * 0.22, -R * 0.8, by + R * 0.22, -R * 1.37, by + R * 0.02); ctx.close_path()
    fill_out(ctx, STRAW_D, 9)

def bowler_hat(ctx, R):
    BH = hexc('#1d1b22')
    by = -R * 0.70
    ellipse(ctx, R * 0.08, by + 4, R * 0.98, R * 0.17); fill_out(ctx, BH, 11)
    ctx.move_to(-R * 0.62, by); ctx.curve_to(-R * 0.66, by - R * 0.72, R * 0.80, by - R * 0.72, R * 0.76, by)
    ctx.curve_to(R * 0.4, by + R * 0.07, -R * 0.3, by + R * 0.07, -R * 0.62, by); ctx.close_path(); fill_out(ctx, BH, 11)
    ctx.move_to(-R * 0.40, by - R * 0.30); ctx.curve_to(-R * 0.30, by - R * 0.52, R * 0.0, by - R * 0.55, R * 0.12, by - R * 0.52)
    ctx.set_line_width(9); ctx.set_line_cap(cairo.LINE_CAP_ROUND); setc(ctx, (1, 1, 1), 0.28); ctx.stroke()
    ctx.move_to(-R * 0.62, by - R * 0.08); ctx.curve_to(-R * 0.3, by - R * 0.01, R * 0.4, by - R * 0.01, R * 0.76, by - R * 0.08)
    ctx.set_line_width(14); setc(ctx, hexc('#6b2a7a')); ctx.stroke()

def linear_pat(x0, y0, x1, y1, c0, c1):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    g.add_color_stop_rgb(0, *c0); g.add_color_stop_rgb(1, *c1); return g

def r_head(ctx, P_, o):
    R = R_HR
    expr = P_['expr']; look = P_['look']; lv = P_['lookv']
    # skull: pure white, very soft form shading so it reads 'round' over a 3D plate
    circle(ctx, 0, 0, R)
    g = cairo.RadialGradient(-R * 0.35, -R * 0.45, R * 0.2, 0, 0, R * 1.05)
    g.add_color_stop_rgb(0, 1, 1, 1); g.add_color_stop_rgb(0.72, 1, 1, 1); g.add_color_stop_rgb(1, *WHITE_S)
    fill_out(ctx, g, 16)
    fx = R * 0.30                  # face shifted toward facing side (3/4 view)
    ex = (fx - R * 0.20, fx + R * 0.30); ey = -R * 0.05 + lv * 10
    # ---- eyes
    if expr == 'laugh':
        for x in ex:
            ctx.move_to(x - 18, ey + 6); ctx.curve_to(x - 9, ey - 14, x + 9, ey - 14, x + 18, ey + 6); ink_line(ctx, 10)
    elif expr == 'shock':
        for i, x in enumerate(ex):
            ellipse(ctx, x, ey - 4, 25, 31); fill_out(ctx, WHITE, 8)
            circle(ctx, x + look * 7, ey - 2, 8); setc(ctx, INK); ctx.fill()
    elif expr == 'squint':
        for x in ex:
            ctx.move_to(x - 16, ey); ctx.line_to(x + 16, ey - 2); ink_line(ctx, 10)
    else:
        for x in ex:
            ellipse(ctx, x + look * 6, ey + lv * 4, 11, 15 * (1 - P_['blink']) + 2); setc(ctx, INK); ctx.fill()
    # ---- brows
    by = ey - 46
    if expr == 'laugh':
        ctx.move_to(ex[0] - 16, by - 18); ctx.line_to(ex[0] + 14, by - 8); ink_line(ctx, 11)
        ctx.move_to(ex[1] - 14, by - 8); ctx.line_to(ex[1] + 16, by - 18); ink_line(ctx, 11)
    elif expr == 'shock':
        for x in ex:
            ctx.move_to(x - 18, by - 12); ctx.curve_to(x - 6, by - 22, x + 6, by - 22, x + 18, by - 12); ink_line(ctx, 11)
    elif expr in ('focus', 'squint', 'angry'):
        ctx.move_to(ex[0] - 20, by - 6); ctx.line_to(ex[0] + 16, by + 8); ink_line(ctx, 12)
        ctx.move_to(ex[1] - 14, by + 8); ctx.line_to(ex[1] + 20, by - 8); ink_line(ctx, 12)
    else:
        for x in ex:
            ctx.move_to(x - 18, by); ctx.line_to(x + 18, by - 3); ink_line(ctx, 11)
    # ---- nose (tiny hook, Rick's style keeps it minimal)
    nx = fx + R * 0.52
    ctx.move_to(nx - 2, ey + 16); ctx.curve_to(nx + 10, ey + 20, nx + 10, ey + 32, nx - 4, ey + 34); ink_line(ctx, 6)
    # ---- mouth
    my = R * 0.42; mx = fx + R * 0.10
    mo = P_['mouth']
    if expr == 'laugh' or mo > 0.3:
        hgt = 46 + 22 * mo
        ctx.move_to(mx - 52, my - 14); ctx.curve_to(mx - 40, my + hgt, mx + 46, my + hgt, mx + 58, my - 18)
        ctx.curve_to(mx + 20, my - 8, mx - 20, my - 6, mx - 52, my - 14); ctx.close_path()
        fill_out(ctx, hexc('#5b1219'), 10)
        ctx.save(); ctx.move_to(mx - 52, my - 14); ctx.curve_to(mx - 40, my + hgt, mx + 46, my + hgt, mx + 58, my - 18)
        ctx.curve_to(mx + 20, my - 8, mx - 20, my - 6, mx - 52, my - 14); ctx.close_path(); ctx.clip()
        ellipse(ctx, mx + 4, my + hgt * 0.78, 30, 18); setc(ctx, hexc('#e8606a')); ctx.fill()
        ctx.rectangle(mx - 60, my - 30, 130, 22); setc(ctx, WHITE); ctx.fill()   # top teeth
        ctx.restore()
        ctx.move_to(mx - 52, my - 14); ctx.curve_to(mx - 20, my - 6, mx + 20, my - 8, mx + 58, my - 18); ink_line(ctx, 9)
    elif expr == 'shock':
        ellipse(ctx, mx + 6, my + 6, 15, 20); fill_out(ctx, hexc('#5b1219'), 9)
    elif expr == 'focus':
        ctx.move_to(mx - 30, my); ctx.curve_to(mx - 10, my - 6, mx + 14, my - 4, mx + 30, my + 4); ink_line(ctx, 9)
        # tongue poking out of the corner
        ctx.move_to(mx + 18, my + 2); ctx.curve_to(mx + 24, my + 26, mx + 44, my + 26, mx + 40, my - 2)
        fill_out(ctx, hexc('#e8606a'), 7)
    elif expr == 'smirk':
        ctx.move_to(mx - 30, my + 6); ctx.curve_to(mx, my + 12, mx + 26, my + 4, mx + 38, my - 12); ink_line(ctx, 9)
    elif expr == 'angry':
        ctx.move_to(mx - 30, my + 10); ctx.curve_to(mx - 10, my - 4, mx + 12, my - 4, mx + 32, my + 10); ink_line(ctx, 10)
    else:
        ctx.move_to(mx - 30, my); ctx.curve_to(mx - 8, my + 20, mx + 18, my + 20, mx + 36, my - 4); ink_line(ctx, 9)
    # ---- mustache
    if o.get('stache'):
        sx = fx + R * 0.15; sy = my - 24
        ctx.move_to(sx - 44, sy + 8); ctx.curve_to(sx - 30, sy - 14, sx - 4, sy - 12, sx + 6, sy - 2)
        ctx.curve_to(sx + 16, sy - 12, sx + 44, sy - 14, sx + 56, sy + 6)
        ctx.curve_to(sx + 40, sy + 2, sx + 22, sy + 12, sx + 6, sy + 6)
        ctx.curve_to(sx - 10, sy + 12, sx - 30, sy + 4, sx - 44, sy + 8); ctx.close_path()
        setc(ctx, hexc('#2a1d17')); ctx.fill()
    # ---- extras
    if expr == 'laugh':                         # tears of laughter
        for x, s in ((ex[0] - 26, -1), (ex[1] + 26, 1)):
            ctx.move_to(x, ey + 4); ctx.curve_to(x + s * 22, ey + 10, x + s * 22, ey + 34, x + s * 8, ey + 38)
            ctx.curve_to(x - s * 6, ey + 34, x - s * 4, ey + 14, x, ey + 4); fill_out(ctx, hexc('#8fd8ff'), 6)
    if P_['sweat'] > 0:
        a = P_['sweat']
        for (sx, sy) in ((-R * 0.62, -R * 0.12), (R * 0.95, -R * 0.30)):
            ctx.move_to(sx, sy - 24); ctx.curve_to(sx + 15, sy, sx + 11, sy + 15, sx, sy + 15)
            ctx.curve_to(sx - 11, sy + 15, sx - 15, sy, sx, sy - 24); fill_out(ctx, hexc('#8fd8ff'), 6, a)
    if o['hat'] == 'straw': straw_hat(ctx, R)
    elif o['hat'] == 'bowler': bowler_hat(ctx, R)

def draw_person(ctx, P_, o, hold=None):
    """hold(ctx, hand_xy) optional prop drawn after the front hand."""
    low = ground_offset(P_, R_TH, R_SH, R_FT, (0, 0), 14)
    ctx.save()
    ctx.translate(P_['x'] + P_['jx'], P_['ground'])
    s = P_['scale']; ctx.scale(s * P_['face'], s)
    sq = P_['sq']; ctx.scale(1 / math.sqrt(sq), sq)
    ctx.translate(0, -P_['air'] / s + P_['jy'] - low)
    lean = P_['lean']
    sho = rot((4, -R_TO + 22), lean)
    neck = rot((4, -R_TO + 2), lean)
    ha = lean + P_['head']
    hc = (neck[0] + math.sin(ha) * (R_HR - 10), neck[1] - math.cos(ha) * (R_HR - 10))
    r_arm(ctx, sho, P_['ua_b'], P_['el_b'], True, o)
    r_leg(ctx, P_, P_['th_b'], P_['kn_b'], P_['ft_b'], True, o)
    ctx.save(); ctx.rotate(lean); rrect(ctx, -38, -24, 80, 40, 16); fill_out(ctx, o['pants']); ctx.restore()
    r_leg(ctx, P_, P_['th_f'], P_['kn_f'], P_['ft_f'], False, o)
    ctx.save(); ctx.rotate(lean); draw_torso(ctx, o); ctx.restore()
    limb(ctx, [neck, hc], 16, WHITE)
    ctx.save(); ctx.translate(*hc); ctx.rotate(ha); r_head(ctx, P_, o); ctx.restore()
    hand = r_arm(ctx, sho, P_['ua_f'], P_['el_f'], False, o)
    if hold: hold(ctx, hand)
    ctx.restore()

# ------------------------------------------------------------------ props / fx
def ball(ctx, x, y, r, spin=0.0):
    circle(ctx, x, y, r)
    g = cairo.RadialGradient(x - r * .4, y - r * .4, r * .1, x, y, r)
    g.add_color_stop_rgb(0, 1, 1, 1); g.add_color_stop_rgb(1, .8, .8, .82)
    fill_out(ctx, g, max(6, r * 0.16))
    ctx.save(); circle(ctx, x, y, r); ctx.clip()
    for i in range(5):
        a = spin + i * 2 * PI / 5
        px, py = x + math.cos(a) * r * 0.78, y + math.sin(a) * r * 0.78
        circle(ctx, px, py, r * 0.26); setc(ctx, INK); ctx.fill()
    pent = [(x + math.cos(spin + PI / 5 + i * 2 * PI / 5) * r * .34, y + math.sin(spin + PI / 5 + i * 2 * PI / 5) * r * .34) for i in range(5)]
    ctx.move_to(*pent[0]); [ctx.line_to(*p) for p in pent[1:]]; ctx.close_path(); setc(ctx, INK); ctx.fill()
    ctx.restore()

def contact_shadow(ctx, x, y, rx, ry, a=0.42):
    """soft multi-ring ground shadow so characters sit on the painted plate"""
    for i in range(10):
        k = i / 9
        ellipse(ctx, x, y, rx * (1.25 - 0.55 * k), ry * (1.25 - 0.55 * k))
        setc(ctx, hexc('#2a1a10'), a * 0.13)
        ctx.fill()

def motion_arcs(ctx, x, y, r, a0, a1, n=3, col=(1, 1, 1), alpha=0.85):
    for i in range(n):
        rr = r + i * 22
        ctx.new_path(); ctx.arc(x, y, rr, a0, a1); ctx.set_line_width(9 - i * 2)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND); setc(ctx, col, alpha * (1 - i * 0.25)); ctx.stroke()

def laugh_marks(ctx, x, y, t, size=70):
    for i, (dx, dy, rr) in enumerate(((-1.2, -0.5, -0.25), (1.1, -0.9, 0.2), (1.5, 0.2, 0.3))):
        wob = math.sin(t * 18 + i * 2) * 6
        ctx.save(); ctx.translate(x + dx * size * 2 + wob, y + dy * size * 2); ctx.rotate(rr)
        outline_text(ctx, 'HA', -size * 0.6, size * 0.35, size, hexc('#ffffff'), ow=0.22, drop=0.06)
        ctx.restore()

# ------------------------------------------------------------------ background plates
BG_FILES = {'field': 'bg_field.png', 'street': 'bg_street.png', 'close': 'bg_closeup.png'}
_BGSRC = {}
def bg_draw(ctx, name, zoom=1.0, cx=0.5, cy=0.5, blur=0.0, dim=1.0):
    """cover-fit the plate into 1080x1920, then zoom around (cx,cy) in plate-relative coords"""
    if name not in _BGSRC:
        im = Image.open(os.path.join(HERE, 'backgrounds', BG_FILES[name])).convert('RGB')
        _BGSRC[name] = im
    im = _BGSRC[name]
    iw, ih = im.size
    base = max(W / iw, H / ih) * zoom
    cw, ch = W / base, H / base
    x0 = clamp(cx * iw - cw / 2, 0, iw - cw); y0 = clamp(cy * ih - ch / 2, 0, ih - ch)
    crop = im.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))
    crop = crop.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
    if blur > 0: crop = crop.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(crop, dtype=np.float32) * dim
    bgra = np.empty((H, W, 4), np.uint8)
    bgra[..., 0] = np.clip(a[..., 2], 0, 255); bgra[..., 1] = np.clip(a[..., 1], 0, 255)
    bgra[..., 2] = np.clip(a[..., 0], 0, 255); bgra[..., 3] = 255
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)          # owned buffer (create_for_data segfaulted)
    st = s.get_stride()
    np.ndarray((H, st // 4, 4), np.uint8, s.get_data())[:, :W] = bgra
    s.mark_dirty()
    ctx.save(); ctx.identity_matrix(); ctx.set_source_surface(s, 0, 0); ctx.paint(); ctx.restore()

def grade(ctx, warm=0.07):
    """light wrap: tiny warm wash + vignette so white heads sit inside the plate's lighting"""
    ctx.save(); ctx.identity_matrix()
    g = cairo.LinearGradient(0, 0, W, H)
    g.add_color_stop_rgba(0, 1.0, 0.85, 0.55, warm); g.add_color_stop_rgba(1, 0.2, 0.25, 0.45, warm * 0.8)
    ctx.set_source(g); ctx.rectangle(0, 0, W, H); ctx.fill()
    v = cairo.RadialGradient(W / 2, H * 0.48, H * 0.30, W / 2, H * 0.5, H * 0.78)
    v.add_color_stop_rgba(0, 0, 0, 0, 0); v.add_color_stop_rgba(1, 0, 0, 0, 0.38)
    ctx.set_source(v); ctx.rectangle(0, 0, W, H); ctx.fill(); ctx.restore()

# ------------------------------------------------------------------ caption (short3 cartoon style)
def text_extent(ctx, s, size):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); ctx.set_font_size(size)
    return ctx.text_extents(s)

def outline_text(ctx, s, x, y, size, col, ow=0.19, drop=0.075):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); ctx.set_font_size(size)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    if drop > 0:
        ctx.new_path(); ctx.move_to(x + size * drop * 0.35, y + size * drop); ctx.text_path(s)
        setc(ctx, INK); ctx.fill_preserve(); ctx.set_line_width(size * ow); ctx.stroke()
    ctx.new_path(); ctx.move_to(x, y); ctx.text_path(s)
    setc(ctx, INK); ctx.set_line_width(size * ow); ctx.stroke_preserve()
    setc(ctx, col); ctx.fill(); ctx.new_path()

YEL = hexc('#ffe11f')
def caption(ctx, text, y, lt, hi=(), size=118, maxw=960):
    """text: words; hi: words drawn yellow. Wraps into lines, pops in with eback over 0.16s."""
    space = text_extent(ctx, ' ', size)[4] * 1.5
    lines = []
    for part in text.upper().split('|'):          # '|' forces a line break
        cur, cw = [], 0
        for w_ in part.split():
            ww = text_extent(ctx, w_, size)[4]
            if cur and cw + space + ww > maxw: lines.append(cur); cur, cw = [], 0
            cur.append((w_, ww)); cw += (space if len(cur) > 1 else 0) + ww
        if cur: lines.append(cur)
    widest = max(sum(w for _, w in ln) + space * (len(ln) - 1) for ln in lines)
    if widest > maxw: size *= maxw / widest; return caption(ctx, text, y, lt, hi, size, maxw * 1.0001)
    sc = lerp(0.7, 1.0, eback(lt / 0.16))
    lh = size * 1.12
    ctx.save(); ctx.translate(W / 2, y); ctx.scale(sc, sc)
    y0 = -(len(lines) - 1) * lh / 2
    for li, ln in enumerate(lines):
        total = sum(w for _, w in ln) + space * (len(ln) - 1)
        x = -total / 2
        for w_, ww in ln:
            outline_text(ctx, w_, x, y0 + li * lh + size * 0.36, size, YEL if w_ in hi else WHITE)
            x += ww + space
    ctx.restore()

# ------------------------------------------------------------------ scenes (demo timeline)
ZE, RIV = OUTFITS['ze'], OUTFITS['rival']
SHOTS = [(0.0, 3.4, 'kick'), (3.4, 6.0, 'react'), (6.0, 9.0, 'wide')]
DUR = SHOTS[-1][1]; N = int(round(DUR * FPS))

def scene_kick(ctx, t, lt):
    z = 1.10 + 0.04 * ease(lt / 3.4)
    bg_draw(ctx, 'field', zoom=z, cx=0.52, cy=0.66)
    GY = 1660
    ph = lt * 2 * PI * 2.2                  # 2.2 kicks / second
    up = max(0.0, math.sin(ph))
    # Seu Zé: juggling, front leg kicks
    ze = P(x=810, ground=GY, face=-1, scale=1.30, expr='focus', look=0.3, lookv=0.9,
           th_f=0.15 + 1.15 * up, kn_f=0.25 + 0.6 * (1 - up), ft_f=-0.2,
           th_b=-0.08, kn_b=0.12, ua_f=-0.9, el_f=0.6, ua_b=0.9, el_b=0.6,
           lean=-0.06 - 0.05 * up, head=0.28, sq=1.0 - 0.03 * up, sweat=0.6)
    # Rival: doubled over laughing, pointing at Zé
    bob = abs(math.sin(lt * 22))
    rv = P(x=245, ground=GY - 40, face=1, scale=1.18, expr='laugh', mouth=0.6 + 0.4 * bob,
           lean=0.30 + 0.05 * bob, head=-0.45 + 0.08 * bob, th_f=0.18, kn_f=0.35, th_b=-0.15, kn_b=0.3,
           ua_f=1.75, el_f=0.15, ua_b=0.55, el_b=1.9, jy=-6 * bob)
    contact_shadow(ctx, 245, GY - 40, 125, 24, a=0.6)
    contact_shadow(ctx, 810, GY, 135, 26, a=0.6)
    draw_person(ctx, rv, RIV)
    # ball height above the kicking foot
    by = GY - 250 - 430 * (1 - up) ** 1.4
    contact_shadow(ctx, 650, GY, 46, 10, a=0.35)
    draw_person(ctx, ze, ZE)
    ball(ctx, 650, by, 46, spin=lt * 9)
    motion_arcs(ctx, 650, by + 10, 70, 0.3 * PI, 0.7 * PI, alpha=0.7)
    laugh_marks(ctx, 200, 860, t, size=60)
    grade(ctx)
    caption(ctx, 'ELE BATEU 327 | VEZES NA BOLA', 470, lt, hi=('327',))

def scene_react(ctx, t, lt):
    bg_draw(ctx, 'close', zoom=1.0, cx=0.45, cy=0.5)
    push = 1.0 + 0.05 * ease(lt / 2.6)
    ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(push, push); ctx.translate(-W / 2, -H / 2)
    sh = 6 * math.exp(-lt * 6) * math.sin(lt * 60)
    ze = P(x=540 + sh, ground=2060, face=1, scale=2.25, expr='angry', look=-0.6, lookv=-0.1,
           ua_f=0.42, el_f=0.15, ua_b=-0.3, el_b=0.2, lean=0.0, head=-0.06, sweat=1.0)
    draw_person(ctx, ze, ZE)
    ctx.restore()
    # off-screen laughter coming in from the left
    laugh_marks(ctx, 300, 330, t, size=74)
    grade(ctx, warm=0.05)
    caption(ctx, 'E O VIZINHO SÓ RINDO', 1640, lt, hi=('RINDO',))

def scene_wide(ctx, t, lt):
    bg_draw(ctx, 'street', zoom=1.0, cx=0.5, cy=0.5)
    GY = 1560
    ph = lt * 2 * PI * 1.6
    zx = 330 + 70 * lt
    ze = walk(ph, x=zx, ground=GY, face=1, scale=0.62, expr='smirk', look=0.5)
    ze['ua_f'] = 0.35; ze['el_f'] = 1.6     # ball carried at the hip
    rx = 760 + 15 * math.sin(lt * 3)
    rv = P(x=rx, ground=GY - 70, face=-1, scale=0.52, expr='shock', look=0.2, ua_f=0.5, el_f=1.6,
           ua_b=-0.3, el_b=0.5, sweat=0.7)
    contact_shadow(ctx, rx, GY - 70, 46, 9)
    draw_person(ctx, rv, RIV)
    contact_shadow(ctx, zx, GY, 56, 11)
    draw_person(ctx, ze, ZE, hold=lambda c, h: ball(c, h[0] + 10, h[1] + 14, 42))
    grade(ctx)
    caption(ctx, 'NO DIA SEGUINTE | A RUA TODA SABIA', 560, lt, hi=('RUA', 'TODA'), size=102)

SCENES = {'kick': scene_kick, 'react': scene_react, 'wide': scene_wide}

def frame(t):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    setc(ctx, (0, 0, 0)); ctx.paint()
    for a, b, name in SHOTS:
        if a <= t < b or (name == SHOTS[-1][2] and t >= b):
            SCENES[name](ctx, t, t - a)
            if t - a < 0.08 and a > 0:                    # cut flash, same as other styles
                setc(ctx, (1, 1, 0.92), 0.4 * (1 - (t - a) / 0.08)); ctx.rectangle(0, 0, W, H); ctx.fill()
            break
    surf.flush(); return surf

if __name__ == '__main__':
    if sys.argv[1] == 'png':
        for ts in sys.argv[2:]:
            frame(float(ts)).write_to_png(os.path.join(HERE, f'ricks_{float(ts):05.2f}.png'))
    else:
        name = sys.argv[2]; f0, f1 = int(sys.argv[3]), min(N, int(sys.argv[4]))
        out = os.path.join(HERE, f'rseg_{name}.mp4')
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-']
        if len(sys.argv) > 5: cmd += ['-i', sys.argv[5], '-c:a', 'aac', '-shortest']
        cmd += ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-g', '30', out]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for f in range(f0, f1):
            sf = frame(f / FPS)                     # keep a ref, or get_data() points at freed memory
            pr.stdin.write(bytes(sf.get_data()))
            if f % 30 == 0: print(f, N, flush=True)
        pr.stdin.close(); pr.wait(); print('done', out)
