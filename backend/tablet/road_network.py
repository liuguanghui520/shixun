"""仅供全站二维演示。沿 5 道环路与 8 条放射路寻路，坐标均为米制东、北。"""
from __future__ import annotations

import heapq
import math


def point(angle, radius):
    return radius * math.sin(angle), radius * math.cos(angle)


class RoadNetwork:
    """节点为路口，边的代价取圆弧或放射路长度；停车点是镜心在路网上的最近投影。"""
    def __init__(self, site):
        items = {o["id"]: o for o in site["items"]}
        self.rings = {f"R{i:02}": items[f"R{i:02}"]["r"] for i in range(1, 6)}
        self.spokes = {}
        for n in range(1, 9):
            name = f"S{n:02}"
            a, b = items[name]["pts"]
            lo, hi = math.hypot(*a), math.hypot(*b)
            if lo > min(self.rings.values()) or hi < max(self.rings.values()):
                raise ValueError("放射路未接通环路")
            self.spokes[name] = (math.atan2(*b), lo, hi)
        # 直达边连接同一道路的任意两路口，允许跨过中间路口。
        self.nodes = {(r, s): {r: self.spokes[s][0], s: self.rings[r]}
                      for r in self.rings for s in self.spokes}
        self.mirrors = site["mirrors"]

    def xy(self, name, t):
        return point(t, self.rings[name]) if name in self.rings else point(self.spokes[name][0], t)

    def project(self, x, y):
        radius, angle = math.hypot(x, y), math.atan2(x, y)
        gap, road, t = min((abs(radius - r), name, angle) for name, r in self.rings.items())
        for name, (bearing, lo, hi) in self.spokes.items():
            ux, uy = point(bearing, 1)
            u = max(lo, min(x * ux + y * uy, hi))
            d = math.dist((x, y), self.xy(name, u))
            if d < gap:
                gap, road, t = d, name, u
        return road, t, gap

    def stop(self, mirror):
        return self.project(*self.mirrors[int(mirror[1:])][:2])

    def segment(self, road, start, end):
        if road in self.rings:
            delta = (end - start + math.pi) % math.tau - math.pi
            return abs(delta) * self.rings[road], delta
        return abs(end - start), end - start

    def plan(self, x, y, goal, home=None):
        entry, t, _ = self.project(x, y)
        stop, u, _ = goal
        start, end = ("", "start"), ("", "end")
        nodes = {start: {entry: t}, end: {stop: u}, **self.nodes}
        costs, parent, todo = {start: 0.0}, {}, [(0.0, start)]
        while todo:
            cost, a = heapq.heappop(todo)
            if a == end:
                break
            if cost > costs[a]:
                continue
            for b in nodes:
                if b == a:
                    continue
                for road in nodes[a].keys() & nodes[b].keys():
                    d, delta = self.segment(road, nodes[a][road], nodes[b][road])
                    if cost + d + 1e-7 < costs.get(b, math.inf):
                        costs[b] = cost + d
                        parent[b] = a, road, d, delta
                        heapq.heappush(todo, (cost + d, b))
        if end not in parent:
            raise RuntimeError("道路不连通")
        legs, node = [], end
        while node != start:
            node, name, d, delta = parent[node]
            legs.append((name, nodes[node][name], d, delta))
        vertices = [[x, y]]

        def append(p):
            if math.dist(vertices[-1], p) > 1e-7:
                vertices.append(list(p))

        def connector(dest):
            a = vertices[-1]
            n = max(1, math.ceil(math.dist(a, dest) / 3.8))
            for i in range(1, n + 1):
                append([a[j] + (dest[j] - a[j]) * i / n for j in range(2)])

        connector(self.xy(entry, t))
        for name, origin, d, delta in reversed(legs):
            # 与 Android 同步，最内环弦中点偏差小于 0.011 米。
            steps = max(1, math.ceil(d / 3.8))
            for i in range(1, steps + 1):
                append(self.xy(name, origin + delta * i / steps))
        exact = home if home is not None else self.xy(stop, u)
        connector(exact)
        if len(vertices) == 1:
            vertices.append(list(exact))
        vertices[-1] = list(exact)
        return vertices
