# -*- coding: utf-8 -*-
"""Loopback-only HTML editor and Haiwell `svgdata` clipboard bridge.

Security model: bind 127.0.0.1 exclusively, require exact Host/Origin,
a per-process random token, a model revision match, an explicit request
field whitelist and a bounded body. No page is served from any other host.
"""
from __future__ import annotations

import datetime
import json
import re
import secrets
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from functools import lru_cache
from pathlib import Path

from urllib.parse import parse_qs, unquote, urlsplit

from runtime_context import context, ASSET_KINDS, RUNTIME_REVISION
from clipboard_win import Sequence, publish, available as clipboard_available
from model_validation import apply_patches, need, validate
from control_factory import build_payload, template_catalog

try:
    from project_source import candidate_variable_keys
except ImportError:                                    # pragma: no cover
    candidate_variable_keys = lambda _type: []          # noqa: E731

CTX = context()
KIT = Path(__file__).resolve().parent
ROOT = CTX.root
CATALOG = CTX.catalog
TOKEN = secrets.token_urlsafe(32)
PORT = CTX.port
ORIGIN = "http://127.0.0.1:%d" % PORT
CLIPBOARD_LOCK = threading.Lock()

# Per-type template keys as the catalog stores them ("seq000093:TxtBlock_1").
# Exposed to the design view so a control's appearance can be switched, and
# used to refuse a template that does not belong to the control's native type.
TEMPLATES_BY_TYPE = {
    native_type: ["seq%s:%s" % (item["seq"], item["id"]) for item in items]
    for native_type, items in template_catalog()["by_type"].items()
}

STATIC = {
    "/": "index.html",
    "/app.js": "app.js",
    "/style.css": "style.css",
    "/preview_runtime.js": "preview_runtime.js",
}

_HEX_TOKEN = re.compile(r"#[0-9A-Fa-f]{6}")


def palette(param: dict):
    """Distinct colours actually present in one captured control fragment.

    The design view offers these as swatches so a colour replacement targets a
    value that exists, instead of a value guessed from a screenshot.
    """
    catalog = template_catalog()
    key = (param.get("template") or [""])[0]
    if key in ("", "auto"):
        items = catalog["by_type"].get((param.get("type") or [""])[0], [])
        if not items:
            return None
        frag = items[0]["fragment"]
        key = "seq%s:%s" % (items[0]["seq"], items[0]["id"])
    else:
        item = catalog["by_key"].get(key)
        if not item:
            return None
        frag = item["fragment"]
    counts = {}
    for match in _HEX_TOKEN.finditer(frag):
        value = match.group(0).upper()
        counts[value] = counts.get(value, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {"template": key,
            "colors": [{"hex": hexvalue, "count": count}
                       for hexvalue, count in ordered[:32]]}


def _lamp_dark_color(frag: str):
    """State-0 HWStateColor of a bit lamp, read straight out of the symbol cache.

    The value lives in the escaped ``SymbolGroupDisplayConfig`` JSON, so a plain
    regex beats json.loads here: the blob is HTML-escaped and truncated by the
    first ``&quot;,`` it contains.
    """
    found = re.search(
        r'HWStateColor\\?&quot;:\s*\\?&quot;(#[0-9A-Fa-f]{6})', frag)
    return found.group(1).upper() if found else None


def _style_of(frag: str):
    """Fill, corner radius, caption colour and caption size of one fragment."""
    state = frag.split('sign="state"', 1)[-1][:4000]
    style = {"fill": None, "radius": 0, "stroke": None,
             "textColor": None, "fontSize": None}
    rect = re.search(r'<rect\b[^>]*>', state)
    if rect:
        tag = rect.group(0)
        for name, key in (("fill", "fill"), ("rx", "radius"), ("stroke", "stroke")):
            found = re.search(r'\s%s="([^"]+)"' % name, tag)
            if not found or found.group(1) in ("none", ""):
                continue
            style[key] = int(found.group(1)) if key == "radius" else found.group(1)
    # A bit lamp paints its lens from SymbolGroupDisplayConfig, not from a
    # <rect fill>: the SVG body only carries the socket. Without this the design
    # view drew five white rings that read as "empty hole" while the pasted
    # control is a solid dark lens. State 0 is the un-lit colour, which is the
    # honest thing to show for an unbound control.
    kind = re.search(r'sym-type="([A-Za-z]+)"', frag)
    if kind and kind.group(1) in ("BitLamp", "WordLamp"):
        dark = _lamp_dark_color(frag)
        if dark:
            style["fill"] = dark
            style["lamp"] = True

    # Strip XML/HTML comments before locating <textBlock>: TxtBlock templates
    # keep two placeholder <textBlock> nodes inside <!-- ... --> comments, so a
    # naive first-match search reads stale commented defaults instead of the
    # active drawing node.
    uncommented = re.sub(r'<!--[\s\S]*?-->', '', frag)
    block = re.search(r'<textBlock\b[^>]*>', uncommented)
    if block:
        for name, key in (("text-color", "textColor"), ("font-size", "fontSize")):
            found = re.search(r'\s%s="([^"]+)"' % name, block.group(0))
            if found:
                style[key] = found.group(1)
    return style


@lru_cache(maxsize=1)
def native_styles():
    """Template key -> look, with a per-type fallback.

    The design view used to draw every control as the same blue chip, so a
    pasted 画面操作按钮 looked nothing like the preview and the difference was
    blamed on the payload. These values are read from the very templates the
    paste uses, which makes the preview a likeness instead of a promise.
    """
    by_template, by_type = {}, {}
    for native_type, items in template_catalog()["by_type"].items():
        for index, item in enumerate(items):
            style = _style_of(item["fragment"])
            by_template["seq%s:%s" % (item["seq"], item["id"])] = style
            if index == 0:
                by_type[native_type] = style
    return {"by_template": by_template, "by_type": by_type}


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        # Windows SO_REUSEADDR allows several listeners on one loopback port.
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(20)
        return connection, address


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send(self, status, data, kind="application/json; charset=utf-8"):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        return self.headers.get("Host") == "127.0.0.1:%d" % PORT

    def do_GET(self):
        if not self.valid_host():
            return self.send(403, {"error": "Host refused"})
        # Split the query off: the design view addresses pages as /?page=<id>,
        # and a raw self.path comparison would 404 on every such request.
        path = urlsplit(self.path).path
        if path in STATIC:
            kinds = {"/": "text/html; charset=utf-8",
                     "/app.js": "text/javascript; charset=utf-8",
                     "/preview_runtime.js": "text/javascript; charset=utf-8",
                     "/style.css": "text/css; charset=utf-8"}
            return self.send(200, (KIT / STATIC[path]).read_bytes(), kinds[path])
        if path == "/favicon.ico":
            return self.send(204, b"", "image/x-icon")
        if path.startswith("/asset/"):
            # Design view needs the board artwork; resolve() enforces that the
            # request stays inside the session asset root and is a raster image.
            target = CTX.asset(unquote(path[len("/asset/"):]))
            if target is None:
                return self.send(404, {"error": "asset not available"})
            return self.send(200, target.read_bytes(),
                             ASSET_KINDS[target.suffix.lower()])
        if path == "/api/palette":
            found = palette(parse_qs(urlsplit(self.path).query))
            if found is None:
                return self.send(404, {"error": "unknown template"})
            return self.send(200, found)
        if path == "/api/flow":
            data = {"pages": {}}
            if CTX.asset_root:
                candidate = (CTX.asset_root / "assets" / "flow_paths.json").resolve()
                try:
                    candidate.relative_to(CTX.asset_root.resolve())
                    if candidate.is_file():
                        data = json.loads(candidate.read_text(encoding="utf-8"))
                except (ValueError, OSError, json.JSONDecodeError):
                    data = {"pages": {}}
            return self.send(200, data)
        if path == "/api/identity":
            return self.send(200, {"schema": "haiwell-editor-identity/1.0",
                                  "identity": CTX.identity,
                                  "runtime_revision": RUNTIME_REVISION,
                                  "catalog_revision": CATALOG["revision"]})
        if path == "/api/status":
            return self.send(200, {"revision": CATALOG["revision"],
                                  "sequence": Sequence(),
                                  "native_ready": CTX.native_ready()})
        if path == "/api/config":
            page = CATALOG["pages"][0]
            return self.send(200, {
                "schema": "haiwell-editor-config/1.0",
                "model": page["model"], "pageId": page["id"], "catalog": CATALOG,
                "port": PORT, "token": TOKEN, "sequence": Sequence(),
                "native_types": list(CTX.native_types),
                "template_count": CTX.template_index["count"],
                "native_ready": CTX.native_ready(),
                "native_error": CTX.native_error,
                "clipboard_available": clipboard_available(),
                "copy_authorized": CTX.copy_authorized,
                "binding_mode": "unbound",
                "canvas": {"width": int(page["model"].get("width") or 1024),
                           "height": int(page["model"].get("height") or 600)},
                "templates_by_type": TEMPLATES_BY_TYPE,
                "native_styles": native_styles(),
                "native_acceptance": "unverified",
                "format": "svgdata",
                "status": (CTX.native_error or ("原生复制已就绪" if CTX.native_ready()
                                                else "当前会话未启用复制")),
            })
        return self.send(404, {"error": "Not found"})

    def do_POST(self):
        if (not self.valid_host()
                or self.headers.get("Origin") != ORIGIN
                or self.headers.get("X-Local-Token") != TOKEN):
            return self.send(403, {"error": "Local request refused"})
        if self.path not in ("/api/copy", "/api/check", "/api/model"):
            return self.send(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length < 8 * 1024 * 1024:
                raise ValueError("request size out of bounds")
            request = json.loads(self.rfile.read(length))
            need(isinstance(request, dict), "request must be an object")
            need(not (set(request) - {"revision", "sequence", "patches", "selection",
                                      "page_id", "include_board"}),
                 "unknown request field")
            need(isinstance(request.get("include_board", True), bool),
                 "include_board must be a boolean")
            baseline = CTX.model(request.get("page_id"))
            need(request.get("revision") == baseline["revision"],
                 "页面版本已更新，请刷新后重试。")
            by_id = {node["id"]: node for node in baseline["components"]}
            for patch in request.get("patches") or []:
                if not isinstance(patch, dict):
                    continue
                node = by_id.get(patch.get("id"))
                need(node is not None, "unknown patch target: " + str(patch.get("id")))
                setting = patch.get("set") or {}
                # A patch may switch the native type. The template must then
                # belong to the NEW type, not to the one being replaced.
                native = setting.get("type", node["type"])
                need(native in CTX.native_types, "unsupported native type: " + str(native))
                template = setting.get("template")
                if template in (None, "auto"):
                    continue
                need(template in TEMPLATES_BY_TYPE.get(native, []),
                     "模板不属于该控件类型：%s → %s" % (native, template))
            edited = apply_patches(baseline, request.get("patches"))
            # Candidate binding keys are registered per native type, so a type
            # switch invalidates the list that was derived for the old type.
            for patch in request.get("patches") or []:
                setting = patch.get("set") or {}
                if "type" not in setting:
                    continue
                for node in edited["components"]:
                    if node["id"] == patch["id"]:
                        node["unbound_variable_keys"] = candidate_variable_keys(setting["type"])
            validate(edited, CTX.native_types)
            if self.path == "/api/model":
                return self.send(200, {"ok": True, "model": edited})
            if CTX.native_error:
                raise ValueError(CTX.native_error)
            if self.path == "/api/copy" and not CTX.copy_authorized:
                raise ValueError("当前会话未启用原生复制（构建时请加 --allow-copy）。")
            need(type(request.get("sequence")) is int, "sequence required")
            data, report = build_payload(edited, request.get("selection"),
                                         asset_root=CTX.asset_root,
                                         include_board=request.get("include_board", True))
            if self.path == "/api/check":
                return self.send(200, {"ok": True, "check_only": True,
                                      "report": report,
                                      "native_acceptance": "unverified"})
            with CLIPBOARD_LOCK:
                receipt = publish(data, request["sequence"], "svgdata")
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            batch = ROOT / "copies" / stamp
            batch.mkdir(parents=True)
            (batch / "svgdata.bin").write_bytes(data)
            (batch / "model.json").write_text(
                json.dumps(edited, ensure_ascii=False, indent=2), encoding="utf-8")
            (batch / "patches.json").write_text(
                json.dumps(request.get("patches") or [], ensure_ascii=False, indent=2),
                encoding="utf-8")
            (batch / "report.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            rows = report.get("variables") or []
            if rows:
                lines = ["# 本次载荷的变量对照表", "",
                         "载荷里所有绑定槽位都是空的；下表是你在网页里记下的命名意图，",
                         "粘贴后在 Haiwell 里逐个点选变量时照此核对。", "",
                         "| 控件 id | 原生类型 | 变量名 | 类型 |", "|---|---|---|---|"]
                lines += ["| %s | %s | %s | %s |" % (r["id"], r["native_type"],
                                                    r["name"] or "（空）", r["kind"])
                          for r in rows]
                (batch / "variables.md").write_text("\n".join(lines) + "\n",
                                                    encoding="utf-8")
            result = {"ok": True, "receipt": receipt, "report": report,
                      "batch": str(batch), "native_acceptance": "unverified",
                      "next_step": "在 Haiwell Cloud Scada Designer 画布按 Ctrl+V；粘贴/显示/保存/重开/编译/运行尚未验证。"}
            (batch / "receipt.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            return self.send(200, result)
        except Exception as exc:
            return self.send(400, {"error": str(exc)})


if __name__ == "__main__":
    try:
        server = LocalServer(("127.0.0.1", PORT), Handler)
    except OSError:
        raise SystemExit("Port busy. Choose another session port; no page was opened.")
    print(ORIGIN, flush=True)
    if "--no-open" not in sys.argv:
        webbrowser.open(ORIGIN)
    server.serve_forever()
