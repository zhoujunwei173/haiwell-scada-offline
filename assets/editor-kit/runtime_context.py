# -*- coding: utf-8 -*-
"""Self-contained session identity, native type whitelist and runtime paths."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from model_validation import load_catalog, need

KIT = Path(__file__).resolve().parent          # runtime/assets/editor-kit
RUNTIME = KIT.parent.parent                    # runtime
sys.path.insert(0, str(RUNTIME / "scripts"))

RUNTIME_REVISION = "haiwell-import-1.0"
SESSION_SCHEMA = "haiwell-editor-session/1.0"

# Only raster formats a board picture may use; the loopback server serves
# nothing else, which keeps the exposure to the delivery's own artwork.
ASSET_KINDS = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


class Session:
    def __init__(self, session_file):
        self.file = Path(session_file).resolve()
        self.root = self.file.parent
        self.config = json.loads(self.file.read_text(encoding="utf-8-sig"))
        need(self.config.get("schema") == SESSION_SCHEMA,
             "unsupported session schema: " + str(self.config.get("schema")))
        control_map = RUNTIME / "assets" / "platform" / "control-map.json"
        need(control_map.is_file(), "runtime is missing control-map.json")
        index = RUNTIME / "assets" / "templates" / "template-index.json"
        need(index.is_file(), "runtime is missing template-index.json")
        self.template_index = json.loads(index.read_text(encoding="utf-8"))
        # Captured types + every type that ships a template. control-map.json
        # is the attribute union of the 15 controls we happened to capture, not
        # the product's control list: the Designer defines hundreds
        # (HWAlarmTableControlNew, HWHistoricalDataTable, HWOperationLog...).
        # Reading it as the whitelist rejected the native alarm table with
        # "unsupported native type" (2026-11-21).
        types = set(json.loads(control_map.read_text(encoding="utf-8")).keys())
        for row in self.template_index.get("templates", []):
            types.update(row.get("types") or [])
        self.native_types = tuple(sorted(types))
        self.catalog = load_catalog(self.resolve(self.config["catalog"]), self.native_types)
        self.port = int(self.config.get("port", 18790))
        need(1024 <= self.port <= 65535, "session port out of range")
        self.copy_authorized = self.config.get("copy_authorized") is True
        self.binding_mode = "unbound"
        self.asset_root = self._asset_root()
        self.runtime_revision = RUNTIME_REVISION
        self.identity = hashlib.sha256(canonical({
            "file": str(self.file), "config": self.config,
            "catalog": self.catalog, "runtime": RUNTIME_REVISION,
        }).encode("utf-8")).hexdigest()
        self.native_error = None
        try:
            from control_factory import template_catalog
            catalog = template_catalog()
            missing = set(self.native_types) - set(catalog["by_type"])
            if missing:
                raise ValueError("templates missing for native types: " + ", ".join(sorted(missing)))
        except Exception as error:
            self.native_error = "模板库预检未通过：" + str(error)

    def resolve(self, value):
        p = Path(value)
        return p.resolve() if p.is_absolute() else (self.root / p).resolve()

    def _asset_root(self):
        """Directory that picture references in the catalog are relative to.

        Optional on purpose: a session built without it still works, the design
        view simply reports the board as unavailable instead of inventing an
        image path.
        """
        raw = self.config.get("asset_root")
        if not raw:
            return None
        candidate = self.resolve(raw)
        return candidate if candidate.is_dir() else None

    def asset(self, rel):
        """Resolve one catalog picture reference, or None when unusable.

        Rejects absolute paths, parent traversal and anything that escapes the
        asset root, so the loopback server never reads outside the delivery.
        """
        if self.asset_root is None or not rel:
            return None
        rel = str(rel).replace("\\", "/").lstrip("/")
        if not rel or ":" in rel.split("/")[0]:
            return None
        candidate = (self.asset_root / rel).resolve()
        try:
            candidate.relative_to(self.asset_root)
        except ValueError:
            return None
        if candidate.suffix.lower() not in ASSET_KINDS or not candidate.is_file():
            return None
        return candidate

    def model(self, page_id=None):
        page = next((p for p in self.catalog["pages"]
                     if p["id"] == (page_id or self.catalog["pages"][0]["id"])), None)
        if page is None:
            raise ValueError("unknown page: " + str(page_id))
        return page["model"]

    def native_ready(self):
        return self.copy_authorized and self.native_error is None


_CONTEXT = None


def configure(session_file):
    global _CONTEXT
    if _CONTEXT is not None:
        raise RuntimeError("session already configured")
    _CONTEXT = Session(session_file)
    return _CONTEXT


def context():
    if _CONTEXT is None:
        raise RuntimeError("use start_editor.py --session")
    return _CONTEXT
