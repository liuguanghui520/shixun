"""Offline pinhole check for Flow F. Reads no platform state. Run with python -I -S -B."""
from math import atan, cos, degrees, pi, radians, sin, sqrt, tan
from itertools import product
import json


def add(a, b): return tuple(x + y for x, y in zip(a, b))
def sub(a, b): return tuple(x - y for x, y in zip(a, b))
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def unit(a): return tuple(x / sqrt(dot(a, a)) for x in a)
def cross(a, b):
    x, y, z = a
    i, j, k = b
    return y*k-z*j, z*i-x*k, x*j-y*i


def projection(eye, focus, vfov, aspect):
    forward = unit(sub(focus, eye))
    right = unit(cross((0, 1, 0), forward))
    up = cross(forward, right)
    stretch = min(3.2, max(1, 1.46 / aspect))
    angle = min(110, 2 * degrees(atan(tan(radians(vfov / 2)) * stretch)))
    half = tan(radians(angle / 2))
    def project(point):
        v = sub(point, eye)
        depth = dot(v, forward)
        assert depth > .11
        return .5 + dot(v, right) / (2 * depth * half * aspect), .5 - dot(v, up) / (2 * depth * half)
    return project


def plate(x, level=False):
    # 6 x 5 m nominal aperture, with an additional 5 cm edge allowance.
    y, z = (1., 0.) if level else (.68, -.73321206)
    face = (x, 3.5 + .35*y, -340.65 + .35*z)
    return [face] + [add(face, (u, -z*v, y*v)) for u,v in product((-3.05, 3.05), (-2.55, 2.55))]


def body(x,z,yaw,cy,cz,width,height,length):
    a = radians(yaw)
    for i,j,k in product((-1,1), repeat=3):
        dx, dz = i*width/2, cz + k*length/2
        yield x + cos(a)*dx + sin(a)*dz, cy + j*height/2, z - sin(a)*dx + cos(a)*dz


def check(aspect):
    result = {}
    def record(name, project, points, anchor=False):
        for point in points:
            x, y = project(point)
            if anchor:
                assert .025 < x < .975 and .04 < y < .96, (name, x, y)
            row=result.setdefault(name,[1,1,0,0])
            row[:] = [min(row[0],x),min(row[1],y),max(row[2],x),max(row[3],y)]
    for x,name in [(28., 'east'),(16., 'west')]:
        panel=plate(x)
        for i in range(121):
            t=i/120
            s=sin(pi*t)**2
            lens=projection((x-3.71+.77*s,4.65,-356.8+.34*s),(x,1.65,-347.15),58-2*s,aspect)
            record('scan_panel',lens,panel)
            record('scan_robot',lens,body(x,-350,0,.55,.04,.8,1.14,1.14))
            # Both outbound legs start with an in-place 90 degree turn.
            yaw=-90*t**3*(10-15*t+6*t*t)
            lens=projection((x-3.71,4.65,-356.8),(x,1.65,-347.15),58,aspect)
            record(name+'_new_tag',lens,panel[:1],True)
            record('leaving_robot',lens,body(x,-350,yaw,.55,.04,.8,1.14,1.14))
    start=6.5/175.4
    wash=list(body(175.4*sin(start)+6.4,-175.4*cos(start)-174,-90-degrees(start),2,.45,2.8,4.1,7.2))
    pickup=list(body(26.58,-342.55,-90,.96,0,2.4,2.02,5.46))
    for i in range(121):
        s=i/120
        f=(19.75,1.76,-344.87)
        lens=projection(add(f,(-.55+1.6*s,16.2+1.51*s,-19.55-.65*s)),f,48,aspect)
        for x,name in [(28.,'east'),(16.,'west')]:
            panel=plate(x,x==28.)
            record(name+'_final_tag',lens,panel[:1],True)
            record('final_both_panels',lens,panel)
        record('final_crews',lens,wash+pickup)
    return {k:[round(n,6) for n in v] for k,v in result.items()}


if __name__=='__main__':
    rows={key:check(a) for key,a in [('16x9',16/9),('4x3',4/3),('9x16',9/16)]}
    print(json.dumps(dict(post_tag_seconds_at_fixed_position=1.875*90/80, xyxy=rows),indent=2))
    assert all(0 < edge < 1 for groups in rows.values() for bounds in groups.values() for edge in bounds)
