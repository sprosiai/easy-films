"""Общие функции для генерации послойных SVG (1920x1080)."""
import os, random

W, H = 1920, 1080
FONT = 'Inter, Arial, sans-serif'


def doc(body, defs=''):
    d = f'<defs>{defs}</defs>\n' if defs else ''
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
            f'viewBox="0 0 {W} {H}">\n{d}{body}\n</svg>\n')


class Scene:
    """Набор слоёв. Каждый слой: (имя, defs, body). preview = все слои вместе."""
    def __init__(self, root, name):
        self.dir = os.path.join(root, name)
        self.layers = []

    def layer(self, name, body, defs='', preview=True):
        """preview=False – слой стартового состояния: сохраняется, но не входит в preview.svg."""
        self.layers.append((name, defs, body, preview))

    def save(self):
        os.makedirs(os.path.join(self.dir, 'layers'), exist_ok=True)
        for name, defs, body, _ in self.layers:
            with open(os.path.join(self.dir, 'layers', name + '.svg'), 'w') as f:
                f.write(doc(body, defs))
        vis = [l for l in self.layers if l[3]]
        alld = ''.join(d for _, d, _, _ in vis)
        allb = '\n'.join(f'<!-- {n} -->\n{b}' for n, _, b, _ in vis)
        with open(os.path.join(self.dir, 'preview.svg'), 'w') as f:
            f.write(doc(allb, alld))


def text(x, y, s, size=48, fill='#ffffff', weight=700, anchor='middle', extra=''):
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{extra}>{s}</text>')


def lingrad(id_, stops, x1=0, y1=0, x2=0, y2=1):
    s = ''.join(f'<stop offset="{o}" stop-color="{c}"' + (f' stop-opacity="{a}"' if a is not None else '') + '/>'
                for o, c, a in [(st + (None,))[:3] for st in stops])
    return f'<linearGradient id="{id_}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">{s}</linearGradient>'


def radgrad(id_, stops, cx=0.5, cy=0.5, r=0.5):
    s = ''.join(f'<stop offset="{o}" stop-color="{c}"' + (f' stop-opacity="{a}"' if a is not None else '') + '/>'
                for o, c, a in [(st + (None,))[:3] for st in stops])
    return f'<radialGradient id="{id_}" cx="{cx}" cy="{cy}" r="{r}">{s}</radialGradient>'


def snow(id_, n, seed, box=(0, 0, W, H), rmax=2.6, opacity=0.5, color='#cfe8ff'):
    rnd = random.Random(seed)
    x0, y0, x1, y1 = box
    dots = ''.join(
        f'<circle cx="{rnd.uniform(x0, x1):.0f}" cy="{rnd.uniform(y0, y1):.0f}" r="{rnd.uniform(0.8, rmax):.1f}" '
        f'opacity="{rnd.uniform(0.25, 1):.2f}"/>' for _ in range(n))
    return f'<g id="{id_}" fill="{color}" opacity="{opacity}">{dots}</g>'


def _place(gid, x, y, scale, rot, inner, flip=False):
    sx = -scale if flip else scale
    return (f'<g id="{gid}"><g transform="translate({x},{y}) rotate({rot}) scale({sx},{scale})">'
            f'{inner}</g></g>')


def human(gid, x, y, height_px, color='#e8edf1'):
    k = height_px / 1000.0
    inner = (f'<g fill="{color}"><circle cx="0" cy="-905" r="88"/>'
             '<path d="M-120,-790 L120,-790 C150,-790 165,-770 165,-740 L165,-420 L110,-420 L110,-700 L95,-700 L95,0 L15,0 L15,-420 L-15,-420 L-15,0 L-95,0 L-95,-700 L-110,-700 L-110,-420 L-165,-420 L-165,-740 C-165,-770 -150,-790 -120,-790 Z"/></g>')
    return _place(gid, x, y, k, 0, inner)


def bg(id_, stops):
    return (f'<rect id="{id_}" width="{W}" height="{H}" fill="url(#{id_}-g)"/>', lingrad(id_ + '-g', stops))


def vignette(id_='vignette', strength=0.85):
    return (f'<rect id="{id_}" width="{W}" height="{H}" fill="url(#{id_}-g)"/>',
            radgrad(id_ + '-g', [(0, '#000', 0), (0.55, '#000', 0), (1, '#000', strength)], r=0.75))


def rays(id_, xs, top=-20, length=900, color='#bfe6ff', op=0.18):
    polys = ''.join(f'<polygon id="{id_}-{i+1}" points="{x-w},{top} {x+w},{top} {x+tilt+w*3},{top+length} {x+tilt-w*3},{top+length}" '
                    f'fill="url(#{id_}-g)"/>' for i, (x, w, tilt) in enumerate(xs))
    return (f'<g id="{id_}" opacity="{op}">{polys}</g>', lingrad(id_ + '-g', [(0, color, 1), (1, color, 0)]))


def ruler(id_, x0, y, px_per_unit, n, step_label, unit, color='#9fc3dc', minor=1):
    t = f'<line x1="{x0}" y1="{y}" x2="{x0+n*px_per_unit:.1f}" y2="{y}" stroke="{color}" stroke-width="3"/>'
    for i in range(0, n + 1, minor):
        x = x0 + i * px_per_unit; big = i % step_label == 0
        t += f'<line x1="{x:.1f}" y1="{y}" x2="{x:.1f}" y2="{y + (26 if big else 14)}" stroke="{color}" stroke-width="{3 if big else 2}"/>'
        if big:
            t += text(f'{x:.1f}', y + 62, f'{i} {unit}', 30, color, 600)
    return f'<g id="{id_}">{t}</g>'


def car(gid, x, y, scale=1.0, color='#5fa8e0'):
    inner = (f'<path d="M20,-120 L180,-130 L320,-250 L700,-250 L840,-140 L980,-120 C1000,-118 1000,-90 1000,-60 L1000,-40 L0,-40 L0,-100 Z" fill="{color}"/>'
             '<path d="M350,-230 L500,-230 L500,-140 L250,-140 Z M530,-230 L680,-230 L790,-140 L530,-140 Z" fill="#cfe8f7"/>'
             '<circle cx="220" cy="-40" r="80" fill="#1a1a1a"/><circle cx="220" cy="-40" r="34" fill="#9aa0a6"/>'
             '<circle cx="800" cy="-40" r="80" fill="#1a1a1a"/><circle cx="800" cy="-40" r="34" fill="#9aa0a6"/>')
    return _place(gid, x, y, scale, 0, inner)


def building(gid, x, y, floors, px_per_m, w=160, color='#c7d3dc'):
    fh = 3 * px_per_m
    inner = f'<rect x="0" y="{-floors*fh:.0f}" width="{w}" height="{floors*fh:.0f}" fill="{color}"/>'
    for f in range(floors):
        yy = -(f + 1) * fh + fh * 0.25
        inner += ''.join(f'<rect x="{14+i*(w-28)/3:.0f}" y="{yy:.0f}" width="{(w-28)/3-12:.0f}" height="{fh*0.45:.0f}" fill="#5d7a92"/>' for i in range(3))
    return f'<g id="{gid}"><g transform="translate({x},{y})">{inner}</g></g>'
