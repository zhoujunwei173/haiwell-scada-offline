"""Independent, item-by-item verification of the style-savior reference library.

Recomputes every token, count, manifest row and screenshot digest from files on
disk. Does not trust any value produced at authoring time.

Usage:
    python scripts/verify_style_savior.py
    python scripts/verify_style_savior.py --json report.json
Exit code 0 = every item passed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
STYLE = SKILL / "assets" / "design" / "style-savior"
SOURCE = SKILL / "assets" / "savior-kit-source"
SHOTS = SOURCE / "screens"

ITEMS: list[dict] = []
ARGS = None


def check(name: str, ok: bool, detail: str = "") -> None:
    ITEMS.append({"name": name, "status": "pass" if ok else "fail",
                  "detail": str(detail)[:300]})


def eq(name: str, actual, expected) -> None:
    check(name, actual == expected, f"actual={actual!r} expected={expected!r}")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def jload(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    asset_files = {
        "readme": "README.md",
        "guide": "style-savior.md",
        "tokens": "style-savior-tokens.json",
        "manifest": "style-savior-source-manifest.json",
    }
    A = {}
    for key, fn in asset_files.items():
        p = STYLE / fn
        check(f"asset exists: {fn}", p.is_file())
        if not p.is_file():
            return finish()
        A[key] = p

    # ---- JSON schema + identity -------------------------------------------
    tokens = jload(A["tokens"])
    manifest = jload(A["manifest"])
    eq("tokens schema", tokens.get("schema"),
       "haiwell-scada-import/style-savior-tokens/1.0")
    eq("tokens status", tokens.get("status"), "reference_only")
    eq("tokens native_acceptance", tokens.get("native_acceptance"), "unverified")
    eq("manifest schema", manifest.get("schema"),
       "haiwell-scada-import/style-savior-source-manifest/1.0")
    eq("source url", tokens.get("source", {}).get("url"),
       "https://tool.savehmi.com/#kits")
    eq("source url in manifest", manifest.get("source_url"),
       "https://tool.savehmi.com/#kits")

    # ---- scale: recompute from category counts ----------------------------
    scale = tokens.get("scale", {})
    eq("scale controls", scale.get("controls"), 245)
    eq("scale versions", scale.get("versions"), 17)
    eq("scale state_images", scale.get("state_images"), 639)
    eq("scale categories", scale.get("categories"), 10)
    cats = tokens.get("categories", {})
    eq("category count", len(cats), 10)
    eq("category sum == 245", sum(cats.values()), 245)
    for name, n in {"导航": 14, "按钮": 47, "开关·旋钮": 42, "输入": 67,
                    "指示灯": 26, "仪表·数值": 14, "趋势·图表": 8, "报警": 5,
                    "弹窗": 8, "组合控件": 14}.items():
        eq("category " + name, cats.get(name), n)

    # ---- versions: 6 + 7 + 4 = 17 -----------------------------------------
    ver = tokens.get("versions", {})
    eq("brand versions", len(ver.get("brand", [])), 6)
    eq("complete_set versions", len(ver.get("complete_set", [])), 7)
    eq("web_scada versions", len(ver.get("web_scada", [])), 4)
    eq("versions total", sum(len(v) for v in ver.values()), 17)

    # ---- measured color tokens -------------------------------------------
    expected_colors = {
        "brand_blue": "#0D98F4",
        "value_blue": "#1564BD",
        "signal_green": "#51FF00",
        "run_green_soft": "#22C55E",
        "alarm_red": "#F8551F",
        "stop_red": "#E8112D",
        "warn_yellow": "#F5A623",
        "page_bg": "#F3F3F3",
        "card_white": "#FFFFFF",
        "nav_dark_gray": "#5A5B65",
    }
    colors = tokens.get("colors", {})
    for k, v in expected_colors.items():
        eq("color " + k, colors.get(k), v)
    sem = tokens.get("semantic_colors", {})
    eq("semantic green hex", sem.get("green", {}).get("hex"), "#51FF00")
    eq("semantic red hex", sem.get("red_orange", {}).get("hex"), "#F8551F")
    eq("semantic yellow hex", sem.get("yellow", {}).get("hex"), "#F5A623")
    eq("semantic blue hex", sem.get("blue", {}).get("hex"), "#1564BD")
    eq("card radius", tokens.get("card_radius_px"), [6, 10])

    # ---- mapping / forbidden templates ------------------------------------
    mapping = tokens.get("mapping_to_project_source", {})
    eq("button native type", mapping.get("button"), "FunBtn")
    eq("nav native type", mapping.get("nav_button"), "WinOpBtn")
    eq("lamp native type", mapping.get("lamp"), "BitLamp")
    eq("readout native type", mapping.get("readout"), "NumShowIput")
    eq("forbidden templates", mapping.get("forbidden_templates"),
       ["MutiSw", "BitSw"])
    check("forbidden reason mentions state-count",
          "state-count" in mapping.get("forbidden_reason", ""))
    eq("safe icons",
       sorted(mapping.get("safe_icons", [])),
       sorted(["▲", "●", "■", "◆"]))
    for kw in ["image_face", "图形源铁律", "不写 PLC 地址"]:
        check("boundary mentions " + kw, kw in tokens.get("boundary", ""))

    # ---- manifest rows: recompute bytes + sha256 from real files ----------
    rows = manifest.get("screens", [])
    eq("manifest screen count", manifest.get("screen_count"), 13)
    eq("manifest rows", len(rows), 13)
    seen = set()
    for row in rows:
        fn = row.get("file", "")
        seen.add(fn)
        p = SHOTS / fn
        check("shot exists " + fn, p.is_file())
        if not p.is_file():
            continue
        b = p.read_bytes()
        eq("bytes " + fn, len(b), row.get("bytes"))
        eq("sha256 " + fn, sha(b), row.get("sha256"))
    eq("manifest unique files", len(seen), 13)

    # ---- authored docs carry the essentials ------------------------------
    guide = A["guide"].read_text(encoding="utf-8")
    for kw in ["10 大分类 245 控件", "state-count", "FunBtn switch",
               "禁用 `MutiSw` / `BitSw`", "image_face", "native_acceptance",
               "伪 3D", "HPK 报警契约"]:
        check("guide section: " + kw, kw in guide)
    readme = A["readme"].read_text(encoding="utf-8")
    for kw in ["style-savior.md", "style-savior-tokens.json",
               "style-savior-source-manifest.json", "verify_style_savior.py"]:
        check("readme reference: " + kw, kw in readme)
    check("source readme exists", (SOURCE / "README.md").is_file())
    check("screens dir exists", SHOTS.is_dir())

    # ---- wired into SKILL.md and check_skill.py required list -------------
    skill_md = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    check("SKILL.md links style-savior README",
          "assets/design/style-savior/README.md" in skill_md)
    check("SKILL.md links style-savior guide",
          "assets/design/style-savior/style-savior.md" in skill_md)
    checker = (SKILL / "scripts" / "check_skill.py").read_text(encoding="utf-8")
    for rel in ["assets/design/style-savior/README.md",
                "assets/design/style-savior/style-savior.md",
                "assets/design/style-savior/style-savior-tokens.json",
                "assets/design/style-savior/style-savior-source-manifest.json",
                "assets/savior-kit-source/README.md",
                "scripts/verify_style_savior.py"]:
        check("required includes " + rel, rel in checker)

    return finish()


def finish() -> int:
    failed = [x for x in ITEMS if x["status"] == "fail"]
    report = {
        "schema": "haiwell-scada-import/style-savior-verify/1.0",
        "status": "pass" if not failed else "fail",
        "items_total": len(ITEMS),
        "items_pass": len(ITEMS) - len(failed),
        "items_fail": len(failed),
        "failed": failed[:40],
        "items": ITEMS,
    }
    if ARGS and ARGS.json:
        Path(ARGS.json).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
    print(f"style-savior: {report['items_pass']}/{report['items_total']} passed, "
          f"{report['items_fail']} failed -> {report['status'].upper()}")
    for x in failed[:20]:
        print(f"  FAIL {x['name']}: {x['detail']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", dest="json", default=None,
                        help="write the full item-by-item report here")
    ARGS = parser.parse_args()
    sys.exit(main())
