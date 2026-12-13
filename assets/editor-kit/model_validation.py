# -*- coding: utf-8 -*-
"""Fail-closed validation of the Haiwell editor model and page catalog."""
from __future__ import annotations

import json
import re
from pathlib import Path

MODEL_SCHEMA = "haiwell-editor-model/1.0"
CATALOG_SCHEMA = "haiwell-editor-pages/1.0"
_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,31}\Z")
_HEX = re.compile(r"#[0-9A-Fa-f]{6}\Z")
# Design-time variable intent. A name is carried per control so the operator
# can plan bindings before pasting; it is NOT a native binding claim.
_VAR_KINDS = ("bit", "num", "str")
_TEXT_ALIGNS = ("left", "center", "right")
# Types whose two declared backgrounds are a *state pair* the operator must be
# able to tell apart (write/input face vs resting face). Display-only types are
# deliberately absent: a readout or a table cell legitimately has one colour.
_STATEFUL_FILL_TYPES = frozenset({"BitSw", "WordSw", "MutiSw", "FunBtn", "WinOpBtn"})


def need(ok, message):
    if not ok:
        raise ValueError(message)


ALLOWED_CANVASES = {(1024, 600), (1280, 800), (1920, 1080)}


def validate(model: dict, allowed_types) -> dict:
    need(isinstance(model, dict) and model.get("schema") == MODEL_SCHEMA,
         "expected " + MODEL_SCHEMA)
    cw, ch = model.get("width"), model.get("height")
    need((cw, ch) in ALLOWED_CANVASES,
         "engineering canvas must be 1024x600, 1280x800, or 1920x1080")
    need(isinstance(model.get("revision"), str) and model["revision"], "revision required")
    nodes = model.get("components")
    need(isinstance(nodes, list) and 1 <= len(nodes) <= 300, "expected 1..300 components")
    variables = model.get("variables", [])
    need(isinstance(variables, list) and not variables,
         "design variables only; native variable bindings must stay unbound")
    seen = set()
    for node in nodes:
        ident = node.get("id")
        need(isinstance(ident, str) and _ID.fullmatch(ident) and ident not in seen,
             "component id must be unique ASCII (max 32): " + str(ident))
        seen.add(ident)
        need(node.get("type") in allowed_types,
             "unsupported native type: " + str(node.get("type")))
        rect = node.get("rect")
        need(isinstance(rect, list) and len(rect) == 4
             and all(type(v) is int for v in rect)
             and 0 <= rect[0] < rect[2] <= cw and 0 <= rect[1] < rect[3] <= ch,
             "invalid bounds: " + ident)
        need(isinstance(node.get("template", "auto"), str), "template must be a string: " + ident)
        if "text" in node:
            need(isinstance(node["text"], str), "text must be a string: " + ident)
        if "font_size" in node and node["font_size"] is not None:
            need(type(node["font_size"]) is int and 6 <= node["font_size"] <= 72,
                 "font_size must be an int in 6..72: " + ident)
        if "text_color" in node and node["text_color"] is not None:
            need(_HEX.fullmatch(str(node["text_color"])),
                 "text_color must be #RRGGBB: " + ident)
        if "align" in node and node["align"] is not None:
            need(node["align"] in _TEXT_ALIGNS,
                 "align must be left/center/right: " + ident)
        if "bold" in node:
            need(isinstance(node["bold"], bool), "bold must be a boolean: " + ident)
        if "picture" in node:
            # A picture is either the full-page board or one device/pipe cut-out.
            # Both render through the captured Shape template, so the path is
            # resolved against the asset root at build time, never inside JS.
            need(isinstance(node["picture"], str) and node["picture"].strip(),
                 "picture must be a non-empty string: " + ident)
        if "is_part" in node:
            # ``is_part`` marks a device graphic rather than the base board. It
            # must ride on a picture, otherwise the flag means nothing.
            need(isinstance(node["is_part"], bool),
                 "is_part must be a boolean: " + ident)
            need("picture" in node,
                 "is_part requires a picture on the same component: " + ident)
        colors = node.get("colors") or {}
        need(isinstance(colors, dict), "colors must be an object: " + ident)
        for a, b in colors.items():
            need(_HEX.fullmatch(str(a)) and _HEX.fullmatch(str(b)),
                 "colors must map #RRGGBB -> #RRGGBB: " + ident)
        if node.get("frame") is not None:
            # ``frame`` nests two filled rects inside the symbol to give it a
            # visible border. Fail closed: a silent no-op would ship a value box
            # with no border and nobody would notice until the panel was pasted.
            frame = node["frame"]
            need(isinstance(frame, dict), "frame must be an object: " + ident)
            need(set(frame) <= {"color", "width", "radius", "inner"},
                 "frame accepts only color/width/radius/inner: " + ident)
            for key in ("color", "inner"):
                if frame.get(key) is not None:
                    need(_HEX.fullmatch(str(frame[key])),
                         "frame.%s must be #RRGGBB: %s" % (key, ident))
            if frame.get("width") is not None:
                width = frame["width"]
                need(isinstance(width, (int, float)) and not isinstance(width, bool)
                     and 0 < float(width) <= 12,
                     "frame.width must be a number in (0, 12]: " + ident)
            if frame.get("radius") is not None:
                radius = frame["radius"]
                need(isinstance(radius, (int, float)) and not isinstance(radius, bool)
                     and 0 <= float(radius) <= 50,
                     "frame.radius must be a number in [0, 50]: " + ident)
            need("picture" not in node,
                 "frame is for native symbols, not picture components: " + ident)
        if node.get("hw_backcolor") is not None:
            # ``hw_backcolor`` is the only background that survives a runtime
            # repaint: Haiwell stores one colour per symbol state in symdata, so
            # both states have to be declared. Combining it with ``frame`` is a
            # contradiction - the property repaints the face and drops the
            # stacked border, which is exactly the "背景颜色运行后显示不对"
            # symptom reported from the panel on 2026-11-12.
            hb = node["hw_backcolor"]
            need(isinstance(hb, dict), "hw_backcolor must be an object: " + ident)
            need(set(hb) == {"0", "1"},
                 "hw_backcolor needs exactly the states 0 and 1: " + ident)
            for key in ("0", "1"):
                need(_HEX.fullmatch(str(hb[key])),
                     "hw_backcolor.%s must be #RRGGBB: %s" % (key, ident))
            # Only types that own an input / press state need two distinguishable
            # fills: on a BitSw the "off" face has to differ or the operator
            # cannot see the write take effect. A display-only cell has no such
            # state - a table cell painted the same colour in both states is the
            # whole point of a native table (2026-11-21: the alarm grid is 36
            # TxtShowIput cells whose two states are deliberately identical).
            if node.get("type") in _STATEFUL_FILL_TYPES:
                need(str(hb["0"]).upper() != str(hb["1"]).upper(),
                     "hw_backcolor states must differ or the input state is invisible: " + ident)
            need(node.get("frame") is None,
                 "hw_backcolor excludes frame - the runtime repaint erases the border: " + ident)
            need("picture" not in node,
                 "hw_backcolor is for native symbols, not picture components: " + ident)
        if node.get("image_face") is not None:
            # ``image_face`` swaps the placeholder rect for a PNG rendered into the
            # payload (see image_symbol.py). The runtime blits that picture instead
            # of asking the symbol library for a built-in symbol, which is what
            # made the panel show an empty hole ("运行后图源丢了"). Because the
            # picture *is* the face, a frame or a property background has nothing
            # left to paint.
            face = node["image_face"]
            need(isinstance(face, dict), "image_face must be an object: " + ident)
            need(set(face) <= {"fill", "border", "radius", "shade", "density",
                               "border_width", "no_store", "shape", "states",
                               "design_state", "glow", "scale", "glow_pad",
                               "icon", "icon_color", "bar", "text_box"},
                 "image_face accepts only fill/border/radius/shade/density/border_width/no_store/shape/states/design_state/glow/scale/glow_pad/icon/icon_color/bar/text_box: "
                 + ident)
            states = face.get("states")
            if states is None:
                need(_HEX.fullmatch(str(face.get("fill") or "")),
                     "image_face.fill must be #RRGGBB: " + ident)
            elif face.get("fill") is not None:
                need(_HEX.fullmatch(str(face["fill"])),
                     "image_face.fill must be #RRGGBB: " + ident)
            if face.get("border") is not None:
                need(_HEX.fullmatch(str(face["border"])),
                     "image_face.border must be #RRGGBB: " + ident)
            # ``shape`` picks the geometry drawn into the picture: a rounded face
            # for buttons and readouts, a sphere for a bit lamp, a pill+knob for a
            # bit switch. Anything else would have to be drawn by hand.
            need(face.get("shape") in (None, "face", "lamp", "switch",
                                       "segment", "nav", "valve_h", "valve_v"),
                 "image_face.shape must be face/lamp/switch/segment/nav/valve_h/valve_v: " + ident)
            if states is not None:
                # ``states[i]`` is the picture for state i - the bit lamp's off
                # and on faces. Without it a lamp would keep one picture for both
                # states and never appear to change.
                need(isinstance(states, list) and 2 <= len(states) <= 8,
                     "image_face.states must be a list of 2..8 states: " + ident)
                for i, row in enumerate(states):
                    need(isinstance(row, dict),
                         "image_face.states[%d] must be an object: %s" % (i, ident))
                    need(set(row) <= {"fill", "border", "shade", "knob", "arc",
                                      "radius", "border_width", "density",
                                      "glow", "scale"},
                         "bad key in image_face.states[%d]: %s" % (i, ident))
                    need(_HEX.fullmatch(str(row.get("fill") or "")),
                         "image_face.states[%d].fill must be #RRGGBB: %s" % (i, ident))
                    if row.get("knob") is not None:
                        need(_HEX.fullmatch(str(row["knob"])),
                             "image_face.states[%d].knob must be #RRGGBB: %s" % (i, ident))
                    if row.get("arc") is not None:
                        need(isinstance(row["arc"], (int, float))
                             and 0.0 <= float(row["arc"]) <= 1.0,
                             "image_face.states[%d].arc must be 0..1: %s" % (i, ident))
                if face.get("design_state") is not None:
                    need(isinstance(face["design_state"], int)
                         and 0 <= face["design_state"] < len(states),
                         "image_face.design_state must index states: " + ident)
            need(node.get("frame") is None,
                 "image_face excludes frame - the picture carries its own border: " + ident)
            need(node.get("hw_backcolor") is None,
                 "image_face excludes hw_backcolor - the picture carries its own fill: " + ident)
            need("picture" not in node,
                 "image_face is for native symbols, not picture components: " + ident)
        need(isinstance(node.get("unbound_variable_keys", []), list),
             "unbound_variable_keys must be a list: " + ident)
        if node.get("variable") is not None:
            _check_variable(node["variable"], ident)
    return model


def _check_variable(value, ident) -> None:
    """A variable note is design intent only: name + kind, nothing native."""
    need(isinstance(value, dict) and set(value) <= {"name", "kind"},
         "variable must be {name, kind}: " + ident)
    name = value.get("name", "")
    need(isinstance(name, str) and len(name) <= 64
         and not any(ch in name for ch in "\r\n\t"),
         "variable name must be a single-line string (max 64): " + ident)
    kind = value.get("kind", "bit")
    need(kind in _VAR_KINDS,
         "variable kind must be one of %s: %s" % ("/".join(_VAR_KINDS), ident))


def load_catalog(path, allowed_types) -> dict:
    catalog = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    need(isinstance(catalog, dict) and catalog.get("schema") == CATALOG_SCHEMA,
         "expected " + CATALOG_SCHEMA)
    need(isinstance(catalog.get("revision"), str) and catalog["revision"],
         "catalog revision required")
    pages = catalog.get("pages")
    need(isinstance(pages, list) and 1 <= len(pages) <= 6,
         "current batch supports 1..6 pages")
    ids = set()
    for page in pages:
        need(isinstance(page.get("id"), str) and page["id"] not in ids,
             "unique page id required")
        ids.add(page["id"])
        need(isinstance(page.get("name"), str) and 0 < len(page["name"]) <= 30,
             "page name required (max 30)")
        validate(page["model"], allowed_types)
    return catalog


def apply_patches(model: dict, patches) -> dict:
    """Apply a small, explicit patch set. Unknown fields are refused."""
    if patches in (None, []):
        return model
    import copy
    out = copy.deepcopy(model)
    by_id = {c["id"]: c for c in out["components"]}
    need(isinstance(patches, list), "patches must be a list")
    for patch in patches:
        need(isinstance(patch, dict) and set(patch) == {"id", "set"},
             "patch must contain exactly id and set")
        need(patch["id"] in by_id, "unknown patch target: " + str(patch["id"]))
        allowed = {"text", "rect", "colors", "template", "picture", "type", "variable",
                   "font_size", "text_color", "align", "bold", "frame"}
        need(isinstance(patch["set"], dict) and set(patch["set"]) <= allowed,
             "only text/rect/colors/template/picture/type/variable/font_size/"
             "text_color/align/bold/frame are editable in the browser")
        if "template" in patch["set"]:
            need(isinstance(patch["set"]["template"], str),
                 "template must be a string: " + patch["id"])
        if "type" in patch["set"]:
            # A type change is a real capability: the payload carries whichever
            # native control is asked for. Membership in the allowed set is
            # checked afterwards by validate(); an unknown type cannot pass.
            need(isinstance(patch["set"]["type"], str) and patch["set"]["type"],
                 "type must be a non-empty string: " + patch["id"])
        if "picture" in patch["set"]:
            need(isinstance(patch["set"]["picture"], str),
                 "picture must be a string: " + patch["id"])
        if "variable" in patch["set"]:
            # None clears the note; an object sets name/kind.
            need(patch["set"]["variable"] is None
                 or isinstance(patch["set"]["variable"], dict),
                 "variable must be an object or null: " + patch["id"])
            if patch["set"]["variable"] is not None:
                _check_variable(patch["set"]["variable"], patch["id"])
        by_id[patch["id"]].update(patch["set"])
    return out
