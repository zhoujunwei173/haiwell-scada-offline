# -*- coding: utf-8 -*-
"""One project source -> preview + coverage + session + portable CMD launcher.

    python scripts/build_project.py --source project.json --out build-r1 \
        --port 18790 --allow-copy

Outputs (all outside the installed skill directory):
    coverage.json, pages.json, source/project.json, session/,
    runtime/, open-editor.cmd, open-editor.ps1, build-report.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from project_source import SKILL, load, save_json
from prepare_session import prepare
from create_launcher import add_runtime


def default_asset_root(source_file):
    """Picture references are relative to the delivery root, i.e. the folder
    that holds the project source's parent directory (source usually lives in
    <delivery>/haiwell/project.json)."""
    src = Path(source_file).resolve()
    for candidate in (src.parent.parent, src.parent):
        if candidate.is_dir():
            return candidate
    return None


def audit_assets(catalog, root):
    """Report whether every board picture actually exists under the asset root.

    The design view can only render what it can read, so a wrong relative path
    has to surface at build time instead of showing a blank canvas.
    """
    refs = [(p["id"], c["id"], c["picture"]) for p in catalog["pages"]
            for c in p["model"]["components"] if c.get("picture")]
    if root is None:
        return {"root": None, "status": "no_root", "count": len(refs),
                "missing": [r[2] for r in refs]}
    root = Path(root).resolve()
    missing = []
    for _pid, _cid, pic in refs:
        rel = str(pic).replace("\\", "/").lstrip("/")
        if ":" in rel.split("/")[0]:
            missing.append(pic)          # absolute reference cannot be served
            continue
        target = (root / rel).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            missing.append(pic)
            continue
        if not target.is_file():
            missing.append(pic)
    return {"root": str(root), "status": "ok" if not missing else "missing",
            "count": len(refs), "missing": sorted(set(missing))}


def build(source_file, out, port: int = 18790, allow_copy: bool = False,
          asset_root=None) -> dict:
    source, catalog, coverage = load(source_file)
    out = Path(out)
    if out.resolve().is_relative_to(SKILL.resolve()):
        raise ValueError("build the project outside the installed skill directory")
    if out.exists():
        raise ValueError("use a new output batch; existing sources/sessions are retained")
    out.mkdir(parents=True)
    save_json(out / "coverage.json", coverage)
    if coverage["status"] == "fail":
        raise ValueError("content coverage failed; see " + str(out / "coverage.json"))
    (out / "source").mkdir()
    save_json(out / "source" / "project.json", source)
    save_json(out / "pages.json", catalog)
    root = Path(asset_root).resolve() if asset_root else default_asset_root(source_file)
    assets = audit_assets(catalog, root)
    session = prepare(catalog, out / "session", port, allow_copy, root)
    launcher = add_runtime(out)
    report = {
        "schema": "haiwell-build-report/1.0",
        "source_sha256": coverage["source_sha256"],
        "coverage": coverage["status"],
        "pages": [{"id": p["id"], "name": p["name"],
                   "components": len(p["model"]["components"])} for p in catalog["pages"]],
        "native_types_used": sorted({c["type"] for p in catalog["pages"]
                                     for c in p["model"]["components"]}),
        "downgraded_types": [],
        "session": "session/session.json",
        "launcher": "open-editor.cmd",
        "assets": assets,
        "clipboard_format": "svgdata",
        "binding_mode": "unbound",
        "native_application": "not_run",
        "native_acceptance": "unverified",
        "boundary": "Not a .hwdev project. Paste/display/save/reopen/compile/run in Haiwell has NOT been validated.",
    }
    save_json(out / "build-report.json", report)
    return {"session": str(session), "launcher": str(launcher),
            "coverage": coverage["status"], "assets": assets["status"],
            "assets_missing": assets["missing"], "out": str(out)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--port", type=int, default=18790)
    p.add_argument("--allow-copy", action="store_true")
    p.add_argument("--asset-root", type=Path, default=None,
                   help="board picture root, defaults to the source's grandparent")
    a = p.parse_args()
    try:
        result = build(a.source, a.out, a.port, a.allow_copy, a.asset_root)
    except (ValueError, OSError, KeyError, TypeError) as error:
        p.exit(1, str(error) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["assets"] != "ok":
        p.exit(3, "board pictures not resolvable; the design view will show them as unavailable\n")
