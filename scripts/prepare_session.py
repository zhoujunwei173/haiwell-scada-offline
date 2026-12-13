# -*- coding: utf-8 -*-
"""Create a project-local editor session from the compiled page catalog."""
from __future__ import annotations

import json
import os
from pathlib import Path

from project_source import save_json

SESSION_SCHEMA = "haiwell-editor-session/1.0"


def prepare(catalog: dict, out, port: int = 18790, allow_copy: bool = False,
            asset_root=None):
    out = Path(out)
    if out.exists():
        raise ValueError("会话目录已存在，请使用新批次")
    if not 1024 <= int(port) <= 65535:
        raise ValueError("session port out of range")
    out.mkdir(parents=True)
    save_json(out / "pages.json", catalog)
    config = {
        "schema": SESSION_SCHEMA,
        "catalog": "pages.json",
        "port": int(port),
        "copy_authorized": bool(allow_copy),
        "binding_mode": "unbound",
        "native_acceptance": "unverified",
    }
    if asset_root is not None:
        root = Path(asset_root).resolve()
        if not root.is_dir():
            raise ValueError("asset_root 不是目录: " + str(root))
        # Store it relative to the session folder: the batch has to stay
        # portable, so no absolute user path may be baked in.
        try:
            rel = Path(os.path.relpath(root, out.resolve())).as_posix()
        except ValueError:
            rel = root.as_posix()
        config["asset_root"] = rel
    session_file = out / "session.json"
    save_json(session_file, config)
    return session_file


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--port", type=int, default=18790)
    p.add_argument("--allow-copy", action="store_true")
    p.add_argument("--asset-root", type=Path, default=None,
                   help="root that board picture references are relative to")
    a = p.parse_args()
    catalog = json.loads(a.catalog.read_text(encoding="utf-8"))
    try:
        print(prepare(catalog, a.out, a.port, a.allow_copy, a.asset_root))
    except (ValueError, OSError) as error:
        p.exit(1, str(error) + "\n")
