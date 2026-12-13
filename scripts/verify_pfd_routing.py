# -*- coding: utf-8 -*-
"""工艺流程图（P&ID）布管契约：规则资产自检 + 路由表合规检查。

两种用法：

    python scripts/verify_pfd_routing.py                      # 只算本库（规则资产 + 正例 + 14 个反例）
    python scripts/verify_pfd_routing.py --routes 项目/routes.json
                                                             # 检查一份真实路由表（先过它再渲染底图）

规则本体在 `assets/design/pfd-routing/pfd-routing-rules.json`，正例是同目录的
`example-ufnf-routes.json`（由已交付 A10-G 项目的 `tools/spec.py` + `tools/make_graphics.py`
逐点导出，不是手写示意）。每个规则必须有一个反例证明它会 fail-closed。

本脚本只读，不改任何文件。自检或路由表不合规均返回 1。
`native_acceptance: unverified` —— 通过只代表路由表自洽，不代表海为端接受或渲染正确。
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
RULE_DIR = SKILL / "assets" / "design" / "pfd-routing"
RULES_PATH = RULE_DIR / "pfd-routing-rules.json"
EXAMPLE_PATH = RULE_DIR / "example-ufnf-routes.json"
SCHEMA_RULES = "haiwell-pfd-routing-rules/1.0"
SCHEMA_PLAN = "haiwell-pfd-route-plan/1.0"
SEVERITY = {"fail", "warn"}
MEDIA = {"uf", "nf", "branch", "concentrate"}


class Reject(AssertionError):
    pass


def need(ok, message):
    if not ok:
        raise Reject(message)
    return True


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


# ---------------------------------------------------------------- 几何基元
def pt_seg(p, a, b):
    ax, ay = a
    bx, by = b
    vx, vy = bx - ax, by - ay
    length2 = vx * vx + vy * vy
    if length2 == 0:
        return ((p[0] - ax) ** 2 + (p[1] - ay) ** 2) ** 0.5
    t = ((p[0] - ax) * vx + (p[1] - ay) * vy) / length2
    t = max(0.0, min(1.0, t))
    return ((ax + t * vx - p[0]) ** 2 + (ay + t * vy - p[1]) ** 2) ** 0.5


def pts_polyline(p, points):
    return min(pt_seg(p, a, b) for a, b in zip(points, points[1:]))


def seg_rect(a, b, rect, tol=0.0):
    """轴对齐线段是否穿过矩形内部（矩形先按 tol 内缩）。"""
    x0, y0, x1, y1 = rect[0] + tol, rect[1] + tol, rect[2] - tol, rect[3] - tol
    if x1 <= x0 or y1 <= y0:
        return False
    if abs(a[1] - b[1]) < 0.5:
        y = a[1]
        lo, hi = sorted((a[0], b[0]))
        return y0 <= y <= y1 and hi > x0 and lo < x1
    if abs(a[0] - b[0]) < 0.5:
        x = a[0]
        lo, hi = sorted((a[1], b[1]))
        return x0 <= x <= x1 and hi > y0 and lo < y1
    return True


def rect_dist(a, b):
    dx = max(0.0, a[0] - b[2], b[0] - a[2])
    dy = max(0.0, a[1] - b[3], b[1] - a[3])
    return (dx * dx + dy * dy) ** 0.5


def rect_overlap(a, b, tol=0.0):
    return not (a[2] <= b[0] + tol or b[2] <= a[0] + tol
                or a[3] <= b[1] + tol or b[3] <= a[1] + tol)


def inside_canvas(rect, canvas, tol=0):
    return (rect[0] >= -tol and rect[1] >= -tol
            and rect[2] <= canvas[0] + tol and rect[3] <= canvas[1] + tol
            and rect[2] > rect[0] and rect[3] > rect[1])


def segments(route):
    return list(zip(route["points"], route["points"][1:]))


def label_box(label):
    """标签判据用文字墨迹带：命中框左右各多 ~10px padding，管走在 padding 里不算压字。"""
    return label.get("ink") or label["rect"]


def route_by_id(plan, rid):
    for route in plan["routes"]:
        if route["id"] == rid:
            return route
    raise KeyError(rid)


# ---------------------------------------------------------------- 14 条规则
def port_anchor(plan, rules):
    tol = rules["tokens"]["thresholds"]["port_tol"]
    out = []
    for dev in plan["devices"]:
        x0, y0, x1, y1 = dev["rect"]
        for key, point in dev["ports"].items():
            side, _, frac_s = key.partition("@")
            frac = float(frac_s)
            if side == "l":
                want = (x0, y0 + (y1 - y0) * frac)
            elif side == "r":
                want = (x1, y0 + (y1 - y0) * frac)
            elif side == "t":
                want = (x0 + (x1 - x0) * frac, y0)
            elif side == "b":
                want = (x0 + (x1 - x0) * frac, y1)
            else:
                out.append("%s 端口 %s 的 side 非法（只允许 l/r/t/b）" % (dev["id"], key))
                continue
            if abs(want[0] - point[0]) > tol or abs(want[1] - point[1]) > tol:
                out.append("%s %s 应为 (%d,%d)，实际 (%s,%s)"
                           % (dev["id"], key, round(want[0]), round(want[1]),
                              point[0], point[1]))
    return out


def _endpoint_index(plan):
    index = {}
    for dev in plan["devices"]:
        for key, point in dev["ports"].items():
            index[(round(point[0], 1), round(point[1], 1))] = "%s:%s" % (dev["id"], key)
    return index


def _panels(plan):
    return [lane["panel"] for lane in plan["lanes"].values()]


def route_endpoints(plan, rules):
    tol = rules["tokens"]["thresholds"]["endpoint_tol"]
    index = _endpoint_index(plan)
    left = min(p[0] for p in _panels(plan))
    right = max(p[2] for p in _panels(plan))
    out = []
    for route in plan["routes"]:
        points = route["points"]
        if len(points) < 2:
            out.append("%s 少于两个点" % route["id"])
            continue
        for field, point in (("from", points[0]), ("to", points[-1])):
            ref = route.get(field, "")
            if ref == "boundary":
                if not (point[0] <= left - 2 or point[0] >= right + 2):
                    out.append("%s.%s 声明 boundary，但端点 (%s,%s) 还在泳道内"
                               % (route["id"], field, point[0], point[1]))
                continue
            hit = None
            for key, name in index.items():
                if abs(key[0] - point[0]) <= tol and abs(key[1] - point[1]) <= tol:
                    hit = name
                    break
            if hit is None:
                out.append("%s.%s 端点 (%s,%s) 不在任何端口上（断口）"
                           % (route["id"], field, point[0], point[1]))
            elif hit != ref:
                out.append("%s.%s 声明 %s，实际落在 %s" % (route["id"], field, ref, hit))
        for a, b in segments(route):
            if abs(a[0] - b[0]) > 0.5 and abs(a[1] - b[1]) > 0.5:
                out.append("%s 有斜段 %s→%s" % (route["id"], a, b))
    return out


def no_body_cross(plan, rules):
    tol = rules["tokens"]["thresholds"]["body_tol"]
    out = []
    for route in plan["routes"]:
        for a, b in segments(route):
            for dev in plan["devices"]:
                if seg_rect(a, b, dev["ink"], tol):
                    out.append("%s 段 %s→%s 穿 %s 件图" % (route["id"], a, b, dev["id"]))
    return out


def no_label_cross(plan, rules):
    tol = rules["tokens"]["thresholds"]["label_tol"]
    out = []
    for route in plan["routes"]:
        for a, b in segments(route):
            for label in plan["labels"]:
                if seg_rect(a, b, label_box(label), tol):
                    out.append("%s 段 %s→%s 压标签 %s"
                               % (route["id"], a, b, label.get("tag") or label["device"]))
    return out


def lane_center(plan, rules):
    tol = rules["tokens"]["thresholds"]["lane_center_tol"]
    out = []
    for dev in plan["devices"]:
        lane = plan["lanes"].get(dev["lane"])
        if lane is None:
            out.append("%s 的 lane %r 不在 lanes 里" % (dev["id"], dev["lane"]))
            continue
        mid = (dev["rect"][1] + dev["rect"][3]) / 2.0
        if abs(mid - lane["cy"]) > tol:
            out.append("%s 中心线 %.1f，泳道 %s 为 %d（偏 %.1f）"
                       % (dev["id"], mid, dev["lane"], lane["cy"], mid - lane["cy"]))
    return out


def lane_even(plan, rules):
    tol = rules["tokens"]["thresholds"]["lane_gap_tol"]
    out = []
    for name in plan["lanes"]:
        devs = sorted((d for d in plan["devices"] if d["lane"] == name),
                      key=lambda d: d["rect"][0])
        gaps = [b["rect"][0] - a["rect"][2] for a, b in zip(devs, devs[1:])]
        if gaps and max(gaps) - min(gaps) > tol:
            out.append("泳道 %s 间距 %.1f~%.1f，超出 ±%.1f"
                       % (name, min(gaps), max(gaps), tol))
    return out


def pipe_token(plan, rules):
    token = rules["tokens"]["pipe"]
    out = []
    for route in plan["routes"]:
        medium = route.get("medium")
        if medium not in MEDIA:
            out.append("%s 介质 %r 非法" % (route["id"], medium))
            continue
        klass = token["medium_class"][medium]
        want = token["width"][klass]
        if abs(route.get("width", -1) - want) > 0.05:
            out.append("%s 介质 %s 应 %.1fpx，实际 %spx"
                       % (route["id"], medium, want, route.get("width")))
        if medium not in token["color"]:
            out.append("%s 介质 %s 缺颜色令牌" % (route["id"], medium))
    return out


def min_stub(plan, rules):
    hor = rules["tokens"]["thresholds"]["min_horizontal"]
    ver = rules["tokens"]["thresholds"]["min_vertical"]
    out = []
    for route in plan["routes"]:
        for a, b in segments(route):
            if abs(a[1] - b[1]) < 0.5:
                length = abs(b[0] - a[0])
                if 0 < length < hor:
                    out.append("%s 水平碎段 %spx（< %s）%s→%s"
                               % (route["id"], round(length, 1), hor, a, b))
            elif abs(a[0] - b[0]) < 0.5:
                length = abs(b[1] - a[1])
                if 0 < length < ver:
                    out.append("%s 竖直碎段 %spx（< %s）%s→%s"
                               % (route["id"], round(length, 1), ver, a, b))
    return out


def sleeve_on_exit(plan, rules):
    tol = rules["tokens"]["thresholds"]["sleeve_tol"]
    reach = rules["tokens"]["thresholds"]["sleeve_reach"]
    sleeves = [tuple(s) for s in plan["sleeves"]]
    out = []
    for route in plan["routes"]:
        for field in ("from", "to"):
            if route.get(field) != "boundary":
                continue
            point = route["points"][0] if field == "from" else route["points"][-1]
            near = [s for s in sleeves
                    if pts_polyline(s, route["points"]) <= tol
                    and ((s[0] - point[0]) ** 2 + (s[1] - point[1]) ** 2) ** 0.5 <= reach]
            if not near:
                out.append("%s.%s 出画面 (%s,%s) 没有穿墙套管"
                           % (route["id"], field, point[0], point[1]))
    return out


def inline_tap(plan, rules):
    tol = rules["tokens"]["thresholds"]["tap_tol"]
    out = []
    for dev in plan.get("inline_devices", []):
        tap = dev["tap"]
        best = min(pts_polyline(tap, r["points"]) for r in plan["routes"])
        if best > tol:
            out.append("%s 注入口 (%s,%s) 离最近管段 %.1fpx（> %.1f）"
                       % (dev["id"], tap[0], tap[1], best, tol))
    return out


def ports_declared(plan, rules):
    used = set()
    for route in plan["routes"]:
        for field in ("from", "to"):
            ref = route.get(field, "")
            if ref and ref != "boundary":
                used.add(ref)
    declared = set(plan.get("unused_ports", []))
    out = []
    for dev in plan["devices"]:
        for key in dev["ports"]:
            ref = "%s:%s" % (dev["id"], key)
            if ref not in used and ref not in declared:
                out.append("%s 未被任何路由使用（悬空管口）" % ref)
    for ref in sorted(declared - used):
        if ref not in {("%s:%s" % (d["id"], k)) for d in plan["devices"] for k in d["ports"]}:
            out.append("unused_ports 里的 %s 不是任何设备的端口" % ref)
    return out


def readout_pin(plan, rules):
    tol = rules["tokens"]["thresholds"]["pin_tol"]
    out = []
    for item in plan["readouts"]:
        best = min(pts_polyline(item["pin"], r["points"]) for r in plan["routes"])
        if best > tol:
            out.append("%s 取压点 (%s,%s) 离最近管段 %.1fpx（> %.1f）"
                       % (item["id"], item["pin"][0], item["pin"][1], best, tol))
    return out


def readout_near(plan, rules):
    near_px = rules["tokens"]["readout"]["near_px"]
    canvas = plan["canvas"]
    out = []
    for item in plan["readouts"]:
        rect = item["num_rect"]
        if not inside_canvas(rect, canvas):
            out.append("%s 数值块 %s 越出画布" % (item["id"], rect))
            continue
        dist = min(rect_dist(rect, d["ink"]) for d in plan["devices"])
        if dist > near_px:
            out.append("%s 数值块离最近设备 %.0fpx（> %d）" % (item["id"], dist, near_px))
        for dev in plan["devices"]:
            if rect_overlap(rect, dev["ink"]):
                out.append("%s 数值块压 %s 件图" % (item["id"], dev["id"]))
        for label in plan["labels"]:
            if rect_overlap(rect, label_box(label)):
                out.append("%s 数值块压标签 %s" % (item["id"], label["device"]))
    return out


def readout_geometry(plan, rules):
    readout = rules["tokens"]["readout"]
    size = readout["num"]
    out = []
    for item in plan["readouts"]:
        num = item["num_rect"]
        px, py = item["pin"]
        if abs((num[2] - num[0]) - size) > 1 or abs((num[3] - num[1]) - size) > 1:
            out.append("%s 数值块 %dx%d，应 %dx%d"
                       % (item["id"], num[2] - num[0], num[3] - num[1], size, size))
        bar = item["bar_rect"]
        if not 1.5 <= (bar[2] - bar[0]) <= 2.8:
            out.append("%s 色条宽 %.1f，应 %.1f" % (item["id"], bar[2] - bar[0], readout["bar_w"]))
        if (bar[3] - bar[1]) < readout["bar_h"] - 6:
            out.append("%s 色条高 %.1f，应 ≥ %d" % (item["id"], bar[3] - bar[1], readout["bar_h"]))
        dot = item["dot"]
        cx, cy = (dot[0] + dot[2]) / 2.0, (dot[1] + dot[3]) / 2.0
        if abs(cx - px) > 1.5 or abs(cy - py) > 4.0:
            out.append("%s 圆点中心 (%.1f,%.1f) 偏离取压点 (%s,%s)" % (item["id"], cx, cy, px, py))
        if abs((dot[2] - dot[0]) - readout["dot_radius"] * 2) > 1.0:
            out.append("%s 圆点直径 %.1f，应 %.1f"
                       % (item["id"], dot[2] - dot[0], readout["dot_radius"] * 2))
        side = item.get("side", "up")
        gap = (py - num[3]) if side == "up" else (num[1] - py)
        if not readout["gap_up"] - 0.5 <= gap <= readout["gap_down"] + 1:
            out.append("%s 数值块与管间距 %.1fpx，应 %d~%d"
                       % (item["id"], gap, readout["gap_up"], readout["gap_down"]))
    return out


def readout_clear(plan, rules):
    """管段不得从读数块中间穿过（num_rect / bar_rect）。

    读数块必须贴着取压点展开（P14 的 gap_up=3~16px），取压点又必须落在管上（P12），
    所以**水平段挨着块底是合规的** —— 此时管心到块边的距离就是 gap，不判违规。

    真正的缺陷是竖段从块中央穿过：组态里读数数字是文字控件、水流在它下面一层，
    竖管穿框时数字的字缝里会看见水在跑（本项目第三版 LT-101 竖段 x=255、
    PT-201 竖段 x=425 实际发生，靠下游渲染遮罩才看不出来）。
    修法是把竖段挪到块外再折 —— 框宽 48，挪到框左右各留 5px 以上即可。

    判据用**数字本体**而不是触区：``num_rect`` 是 48×48 触区，数字只占中央
    ~33×19，四边各留 ``text_inset`` 的 padding，管子走在 padding 里不算压字
    （与 P04 用标签墨迹带而非命中框同理）。``bar_rect`` 是 2.2px 细线，按原样判。
    """
    inset = rules["tokens"]["readout"].get("text_inset", 0)
    out = []
    for item in plan["readouts"]:
        for key, tol in (("num_rect", inset), ("bar_rect", 0.0)):
            rect = item.get(key)
            if not rect:
                continue
            for route in plan["routes"]:
                for a, b in segments(route):
                    if seg_rect(a, b, rect, tol):
                        out.append("%s 管段 (%g,%g)-(%g,%g) 穿过 %s 的 %s %s"
                                   % (route["id"], a[0], a[1], b[0], b[1],
                                      item["id"], key, [round(v, 1) for v in rect]))
    return out


CHECKS = {
    "port_anchor": port_anchor,
    "route_endpoints": route_endpoints,
    "no_body_cross": no_body_cross,
    "no_label_cross": no_label_cross,
    "lane_center": lane_center,
    "lane_even": lane_even,
    "pipe_token": pipe_token,
    "min_stub": min_stub,
    "sleeve_on_exit": sleeve_on_exit,
    "inline_tap": inline_tap,
    "ports_declared": ports_declared,
    "readout_pin": readout_pin,
    "readout_near": readout_near,
    "readout_geometry": readout_geometry,
    "readout_clear": readout_clear,
}


def check_plan(plan, rules):
    """跑全部规则，返回 {rule_id: [violation, …]}。"""
    need(plan.get("schema") == SCHEMA_PLAN, "路由表 schema 应为 %s" % SCHEMA_PLAN)
    result = {}
    for rule in rules["rules"]:
        result[rule["id"]] = CHECKS[rule["check"]](plan, rules)
    return result


def violations_of(plan, rules):
    found = check_plan(plan, rules)
    return [(rid, msg) for rid, rows in found.items() for msg in rows]


# ---------------------------------------------------------------- 反例
def bad_cases():
    """每个规则一个反例：改动正例，必须被对应规则拒绝。"""
    def set_route(plan, rid, points=None, **kw):
        route = route_by_id(plan, rid)
        if points is not None:
            route["points"] = points
        route.update(kw)
        return route

    def set_device(plan, did, **kw):
        for dev in plan["devices"]:
            if dev["id"] == did:
                dev.update(kw)
                return dev
        raise KeyError(did)

    def set_readout(plan, rid, **kw):
        for item in plan["readouts"]:
            if item["id"] == rid:
                item.update(kw)
                return item
        raise KeyError(rid)

    return [
        ("P01 端口坐标被手改 4px",
         lambda p: p["devices"][0]["ports"].__setitem__("r@0.74", [221, 214]), "P01"),
        ("P02 路由少走最后一段（断口）",
         lambda p: set_route(p, "r01", p["routes"][0]["points"][:-1]), "P02"),
        ("P03 支管抬高穿膜组",
         lambda p: set_route(p, "r03", [[456, 142], [456, 200], [591, 200]]), "P03"),
        ("P04 产水管下移压标签",
         lambda p: set_route(p, "r04", [[609, 262], [790, 262], [790, 158], [825, 158]]), "P04"),
        ("P05 泳道中心线挪 6px",
         lambda p: p["lanes"]["UF"].__setitem__("cy", 194), "P05"),
        ("P06 设备被拉开 20px（不等距）",
         lambda p: set_device(p, "ov_p_p102", rect=[730, 166, 768, 210]), "P06"),
        ("P07 支路按主线宽画",
         lambda p: set_route(p, "r07", width=3.8), "P07"),
        ("P08 插入 4px 碎横段",
         lambda p: set_route(p, "r01",
                             [[221, 218], [255, 218], [259, 218], [259, 188], [298, 188]]),
         "P08"),
        ("P09 掉一个穿墙套管",
         lambda p: p["sleeves"].remove([1006, 218]), "P09"),
        ("P10 加药点抬高 63px 离管",
         lambda p: p["inline_devices"][0].__setitem__("tap", [304, 300]), "P10"),
        ("P11 删掉一条支路且不声明",
         lambda p: p["routes"].remove(route_by_id(p, "r07")), "P11"),
        ("P12 取压点离线 18px",
         lambda p: set_readout(p, "lt101", pin=[255, 236]), "P12"),
        ("P13 读数块挪到底栏",
         lambda p: set_readout(p, "lt102", num_rect=[200, 530, 248, 578]), "P13"),
        ("P14 数值块压成 30 宽",
         lambda p: set_readout(p, "lt101", num_rect=[231, 167, 261, 215]), "P14"),
        ("P15 竖管从读数块中央穿过去",
         lambda p: set_route(p, "r01",
                             [[221, 218], [255, 218], [255, 188], [298, 188]]), "P15"),
    ]


# ---------------------------------------------------------------- 自检
def _rule_asset():
    rules = load(RULES_PATH)
    need(rules.get("schema") == SCHEMA_RULES, "规则资产 schema 不对")
    need(rules.get("native_acceptance") == "unverified", "native_acceptance 必须保持 unverified")
    rows = rules["rules"]
    need(len(rows) == len(CHECKS), "规则条数 %d 与判据 %d 不一致" % (len(rows), len(CHECKS)))
    ids = [r["id"] for r in rows]
    need(len(set(ids)) == len(ids), "规则 id 重复")
    need(ids == ["P%02d" % i for i in range(1, len(rows) + 1)], "规则 id 不连续：%s" % ids)
    for row in rows:
        for key in ("name", "check", "why", "fix", "severity"):
            need(row.get(key), "%s 缺 %s" % (row["id"], key))
        need(row["severity"] in SEVERITY, "%s severity 非法" % row["id"])
        need(row["check"] in CHECKS, "%s 的判据 %r 不存在" % (row["id"], row["check"]))
    need(len({r["check"] for r in rows}) == len(rows), "有两条规则共用同一判据")
    token = rules["tokens"]
    for name in ("canvas", "content", "pipe", "chevron", "sleeve", "port", "readout",
                 "label", "thresholds", "lane"):
        need(name in token, "tokens 缺 " + name)
    need(set(token["pipe"]["width"]) == {"main", "branch", "concentrate"}, "线宽令牌不全")
    need(set(token["pipe"]["medium_class"]) == MEDIA, "介质映射不全")
    need(set(token["pipe"]["color"]) == MEDIA, "介质颜色不全")
    return rules


def run():
    rules = _rule_asset()
    example = load(EXAMPLE_PATH)
    items = [{"item": "rules asset",
              "status": "pass",
              "detail": "%d rules / %d checks / %d tokens"
                        % (len(rules["rules"]), len(CHECKS), len(rules["tokens"]))}]

    found = check_plan(example, rules)
    for rule in rules["rules"]:
        rows = found[rule["id"]]
        items.append({"item": "rule %s %s" % (rule["id"], rule["check"]),
                      "status": "pass" if not rows else "fail",
                      "detail": "0 violations on example" if not rows else rows[0]})

    items.append({"item": "example inventory",
                  "status": "pass",
                  "detail": "%d devices / %d routes / %d readouts / %d sleeves / "
                            "%d inline / %d deviations"
                            % (len(example["devices"]), len(example["routes"]),
                               len(example["readouts"]), len(example["sleeves"]),
                               len(example.get("inline_devices", [])),
                               len(example.get("deviations", [])))})

    for name, mutate, rule_id in bad_cases():
        plan = copy.deepcopy(example)
        try:
            mutate(plan)
            bad = violations_of(plan, rules)
            hit = [rid for rid, _ in bad]
        except Exception as error:  # noqa: BLE001 - 反例自身出错也要报出来
            items.append({"item": "reject " + name, "status": "fail",
                          "detail": "mutation failed: %s" % error})
            continue
        ok = rule_id in hit
        items.append({"item": "reject " + name,
                      "status": "pass" if ok else "fail",
                      "detail": "rejected by %s" % rule_id if ok
                                else "not rejected (got %s)" % (hit[:3] or "nothing")})

    covered = {rule for _, _, rule in bad_cases()}
    missing = [r["id"] for r in rules["rules"] if r["id"] not in covered]
    items.append({"item": "every rule has a bad case",
                  "status": "pass" if not missing else "fail",
                  "detail": "%d/%d" % (len(covered), len(rules["rules"])) if not missing
                            else "missing: " + ", ".join(missing)})

    passed = sum(1 for r in items if r["status"] == "pass")
    return {"status": "pass" if passed == len(items) else "fail",
            "total": len(items), "passed": passed, "failed": len(items) - passed,
            "items": items, "native_acceptance": "unverified"}


# ---------------------------------------------------------------- 路由表模式
def check_plan_file(path):
    rules = _rule_asset()
    plan = load(path)
    found = check_plan(plan, rules)
    total = sum(len(rows) for rows in found.values())
    print("route plan: %s" % path)
    for rule in rules["rules"]:
        rows = found[rule["id"]]
        print("  [%s] %-4s %-18s %s"
              % ("PASS" if not rows else "FAIL", rule["id"], rule["check"],
                 "0" if not rows else "%d: %s" % (len(rows), rows[0])))
    print("-" * 78)
    print("%s  %d violations / %d devices / %d routes"
          % ("PASS" if total == 0 else "FAILED", total,
             len(plan.get("devices", [])), len(plan.get("routes", []))))
    print("native_acceptance: unverified (通过只代表路由表自洽)")
    return 0 if total == 0 else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routes", help="check a real route plan JSON")
    args = parser.parse_args()
    if args.routes:
        return check_plan_file(args.routes)
    result = run()
    for row in result["items"]:
        print("[%s] %-46s %s" % ("PASS" if row["status"] == "pass" else "FAIL",
                                 row["item"], row["detail"]))
    print("-" * 78)
    print("%s  %d/%d checks (native_acceptance: %s)"
          % ("ALL_PASS" if result["status"] == "pass" else "FAILED",
             result["passed"], result["total"], result["native_acceptance"]))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
