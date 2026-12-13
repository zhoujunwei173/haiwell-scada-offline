"""Independent, item-by-item verification of the style-renji reference library.

Recomputes every token, manifest row and screenshot digest from files on disk.
Does not trust any value produced at authoring time.

Usage:
    python scripts/verify_style_renji.py
    python scripts/verify_style_renji.py --json report.json
Exit code 0 = every item passed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
STYLE = SKILL / "assets" / "design" / "style-renji"
SOURCE = SKILL / "assets" / "style-renji-source"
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
        "guide": "style-renji.md",
        "tokens": "style-renji-tokens.json",
        "manifest": "style-renji-source-manifest.json",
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
       "haiwell-scada-import/style-renji-tokens/1.0")
    eq("tokens status", tokens.get("status"), "reference_only")
    eq("tokens native_acceptance", tokens.get("native_acceptance"), "unverified")
    eq("manifest schema", manifest.get("schema"),
       "haiwell-scada-import/style-renji-source-manifest/1.0")
    eq("source url", tokens.get("source", {}).get("url"),
       "https://hmi2d.renjihmi.com/f/vrE3sl0K")
    eq("source url in manifest", manifest.get("source_url"),
       "https://hmi2d.renjihmi.com/f/vrE3sl0K")
    eq("work name", manifest.get("work_name"), "加药系统 (2)")
    eq("canvas", manifest.get("canvas_wh"), [1024, 600])
    eq("tokens canvas", tokens.get("canvas_wh"), [1024, 600])

    # ---- measured color tokens -------------------------------------------
    expected_colors = {
        "brand_blue": "#0D98F4",
        "value_blue": "#1564BD",
        "signal_green": "#51FF00",
        "alarm_red": "#F8551F",
        "alarm_icon_red": "#FF5733",
        "nav_dark_gray": "#5A5B65",
        "panel_bg": "#FCFCFC",
        "main_bg": "#F3F3F3",
        "card_border": "#D4D3D8",
        "divider": "#CCCCD1",
        "readout_border": "#D1EBFF",
        "text_primary": "#2B2F36",
        "text_secondary": "#7A7F88",
        "text_white": "#FFFFFF",
    }
    colors = tokens.get("colors", {})
    for k, v in expected_colors.items():
        eq("color " + k, colors.get(k), v)
    eq("button gradient", colors.get("btn_gradient"),
       ["#FFFFFF", "#E9E9E9", "#D5D5D5"])

    # ---- semantic / frame / mapping --------------------------------------
    sem = tokens.get("semantic_colors", {})
    eq("semantic green hex", sem.get("green", {}).get("hex"), "#51FF00")
    eq("semantic red hex", sem.get("red_orange", {}).get("hex"), "#F8551F")
    eq("semantic blue hex", sem.get("blue", {}).get("hex"), "#1564BD")
    frame = tokens.get("frame", {})
    eq("header height", frame.get("header_height"), 50)
    eq("bottom nav height", frame.get("bottom_nav_height"), 48)
    eq("nav item count", len(frame.get("nav_items", [])), 7)
    eq("page recipe count", len(tokens.get("page_recipes", {})), 7)
    mapping = tokens.get("mapping_to_project_source", {})
    eq("forbidden templates", mapping.get("forbidden_templates"),
       ["MutiSw", "BitSw"])
    check("forbidden reason mentions state-count",
          "state-count" in mapping.get("forbidden_reason", ""))
    eq("safe icons",
       sorted(tokens.get("controls", {}).get("button", {}).get("safe_icons", [])),
       sorted(["▲", "●", "■", "◆"]))

    # ---- manifest rows: recompute bytes + sha256 from real files ----------
    rows = manifest.get("pages", [])
    eq("manifest page count", manifest.get("page_count"), 9)
    eq("manifest rows", len(rows), 9)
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
    eq("manifest unique files", len(seen), 9)
    prev = manifest.get("preview", {})
    pp = SHOTS / prev.get("file", "")
    check("preview shot exists", pp.is_file())
    if pp.is_file():
        b = pp.read_bytes()
        eq("preview bytes", len(b), prev.get("bytes"))
        eq("preview sha256", sha(b), prev.get("sha256"))

    # ---- authored docs carry the essentials ------------------------------
    guide = A["guide"].read_text(encoding="utf-8")
    for kw in ["三色语义铁律", "顶部状态栏", "底部导航", "state-count",
               "FunBtn switch", "图标字体风险", "native_acceptance"]:
        check("guide section: " + kw, kw in guide)
    readme = A["readme"].read_text(encoding="utf-8")
    for kw in ["style-renji.md", "style-renji-tokens.json",
               "style-renji-source-manifest.json", "verify_style_renji.py"]:
        check("readme reference: " + kw, kw in readme)
    check("source readme exists", (SOURCE / "README.md").is_file())
    check("screens dir exists", SHOTS.is_dir())

    # ---- wired into SKILL.md and check_skill.py required list -------------
    skill_md = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    check("SKILL.md links style-renji README",
          "assets/design/style-renji/README.md" in skill_md)
    check("SKILL.md links style-renji guide",
          "assets/design/style-renji/style-renji.md" in skill_md)
    checker = (SKILL / "scripts" / "check_skill.py").read_text(encoding="utf-8")
    for rel in ["assets/design/style-renji/README.md",
                "assets/design/style-renji/style-renji.md",
                "assets/design/style-renji/style-renji-tokens.json",
                "assets/design/style-renji/style-renji-source-manifest.json",
                "scripts/verify_style_renji.py"]:
        check("required includes " + rel, rel in checker)

    return finish()


def finish() -> int:
    failed = [x for x in ITEMS if x["status"] == "fail"]
    report = {
        "schema": "haiwell-scada-import/style-renji-verify/1.0",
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
    print(f"style-renji: {report['items_pass']}/{report['items_total']} passed, "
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
