# -*- coding: utf-8 -*-
"""Unified offline compiler: haiwell-project/1.0 (or hw_scene_spec) -> encrypted .hwdev.

Fuses the haiwell-scada-import design & image_face pipeline with the
Haiwell 3.51.0.15 offline SQLite/SQLCipher engineering generator.

Usage:
    # Mode A: Compile haiwell-project/1.0 -> encrypted .hwdev + ImageCache + audit report
    python scripts/build_hwdev.py --source project.json --out build-hwdev-r1 --name MyProject

    # Mode A + local draggable HTML editor & svgdata clipboard backup in one shot:
    python scripts/build_hwdev.py --source project.json --out build-hwdev-r1 --name MyProject --with-editor --allow-copy

    # Mode B: Compile declarative hw_scene_spec JSON (e.g. offline_runtime/examples/minimal.json):
    python scripts/build_hwdev.py --source minimal.json --out build-hwdev-r1
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from PIL import Image, ImageEnhance

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
OFFLINE_BUILD_PY = SKILL_ROOT / "offline_runtime" / "build.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def find_haiwell_sqlite_dll(explicit: str | None = None) -> Path | None:
    """Locate local 32-bit Haiwell System.Data.SQLite.dll without modifying host config."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_dll = os.environ.get("HAIWELL_SQLITE_DLL", "").strip()
    if env_dll:
        candidates.append(Path(env_dll))

    # Windows registry uninstall entries for HaiwellScada3
    if os.name == "nt":
        try:
            import winreg

            reg_roots = [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            ]
            for root, sub in reg_roots:
                try:
                    with winreg.OpenKey(root, sub) as key:
                        count = winreg.QueryInfoKey(key)[0]
                        for i in range(count):
                            try:
                                name = winreg.EnumKey(key, i)
                                with winreg.OpenKey(key, name) as entry:
                                    disp = ""
                                    loc = ""
                                    try:
                                        disp = str(winreg.QueryValueEx(entry, "DisplayName")[0] or "")
                                    except OSError:
                                        pass
                                    try:
                                        loc = str(winreg.QueryValueEx(entry, "InstallLocation")[0] or "")
                                    except OSError:
                                        pass
                                    if loc and ("haiwell" in disp.lower() or "海为" in disp or "haiwell" in name.lower()):
                                        candidates.append(Path(loc) / "System.Data.SQLite.dll")
                            except OSError:
                                continue
                except OSError:
                    continue
        except Exception:
            pass

    for folder in (
        r"C:\Program Files (x86)\Haiwell\HaiwellScada3",
        r"C:\Program Files\Haiwell\HaiwellScada3",
        r"D:\Haiwell\HaiwellScada3",
        r"D:\Program Files (x86)\Haiwell\HaiwellScada3",
        r"D:\Program Files\Haiwell\HaiwellScada3",
    ):
        candidates.append(Path(folder) / "System.Data.SQLite.dll")

    for cand in candidates:
        try:
            resolved = cand.resolve(strict=True)
            if resolved.is_file() and resolved.name.lower() == "system.data.sqlite.dll":
                return resolved
        except OSError:
            continue
    return None


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name.strip())
    return cleaned or "HaiwellProject"


def _md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _pressed_variant(png_bytes: bytes, factor: float = 0.84) -> bytes:
    """Create a visibly pressed/distinct S1 PNG so two-state controls never share identical MD5."""
    with Image.open(io.BytesIO(png_bytes)) as img:
        rgba = img.convert("RGBA")
        r, g, b, a = rgba.split()
        rgb = Image.merge("RGB", (r, g, b))
        darker = ImageEnhance.Brightness(rgb).enhance(factor)
        dr, dg, db = darker.split()
        out_img = Image.merge("RGBA", (dr, dg, db, a))
        buf = io.BytesIO()
        out_img.save(buf, format="PNG")
        out = buf.getvalue()
    if _md5_bytes(out) == _md5_bytes(png_bytes):
        return _nudge_unique(out, 1)
    return out


def _nudge_unique(png_bytes: bytes, salt: int) -> bytes:
    """Guarantee distinct PNG bytes/MD5 for distinct states when colors collide."""
    with Image.open(io.BytesIO(png_bytes)) as img:
        rgba = img.convert("RGBA")
        px = rgba.load()
        r, g, b, a = px[0, 0]
        r = (r + (salt % 5) + 1) % 256
        px[0, 0] = (r, g, b, a if a > 0 else 1)
        buf = io.BytesIO()
        rgba.save(buf, format="PNG")
        return buf.getvalue()


def _ensure_distinct_states(png_list: list[bytes]) -> list[bytes]:
    seen: set[str] = set()
    out: list[bytes] = []
    for idx, raw in enumerate(png_list):
        cur = raw
        salt = idx + 1
        while _md5_bytes(cur) in seen:
            cur = _nudge_unique(cur, salt)
            salt += 1
        seen.add(_md5_bytes(cur))
        out.append(cur)
    return out


def _transparent_png(w: int, h: int) -> bytes:
    img = Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _stage_png_bytes(asset_dir: Path, stem: str, data: bytes) -> str:
    digest = _md5_bytes(data)[:12]
    rel = f"{_safe_filename(stem)}_{digest}.png"
    target = asset_dir / rel
    if not target.exists():
        target.write_bytes(data)
    return rel


def _stage_png_file(asset_dir: Path, src_file: Path, stem: str) -> str:
    with Image.open(src_file) as img:
        buf = io.BytesIO()
        img.convert("RGBA").save(buf, format="PNG")
        data = buf.getvalue()
    return _stage_png_bytes(asset_dir, stem, data)


def _resolve_picture_file(pic_ref: str, asset_root: Path | None, source_dir: Path) -> Path:
    rel = str(pic_ref).replace("\\", "/").lstrip("/")
    candidates = []
    if asset_root:
        candidates.append(asset_root / rel)
    candidates.append(source_dir / rel)
    candidates.append(source_dir.parent / rel)
    if Path(pic_ref).is_absolute():
        candidates.append(Path(pic_ref))
    for cand in candidates:
        try:
            r = cand.resolve(strict=True)
            if r.is_file():
                return r
        except OSError:
            continue
    raise FileNotFoundError(f"无法定位项目引用的图片文件: {pic_ref}")


def _resolve_nav_target(comp: dict, current_page: dict, pages_meta: list[dict]) -> tuple[str, bool]:
    """Resolve WinOpBtn target page name; returns (target_page_name, matched_explicitly)."""
    by_id = {p["id"].casefold(): p["name"] for p in pages_meta}
    by_name = {p["name"].casefold(): p["name"] for p in pages_meta}

    for key in ("target_page", "target", "target_page_id", "target_page_name"):
        val = comp.get(key)
        if isinstance(val, str) and val.strip():
            low = val.strip().casefold()
            if low in by_name:
                return by_name[low], True
            if low in by_id:
                return by_id[low], True

    text = str(comp.get("text") or "").strip()
    cid = str(comp.get("id") or "").strip()

    # Exact or substring match against page names
    if text:
        low_t = text.casefold()
        if low_t in by_name:
            return by_name[low_t], True
        for p in pages_meta:
            pn = p["name"]
            if pn.casefold() in low_t or low_t in pn.casefold():
                return pn, True
        # Match 2+ char common core (e.g. "返回总览" -> "运行总览", "手动操作" -> "手动界面")
        for p in pages_meta:
            pn = p["name"]
            for n in range(min(len(text), len(pn)), 1, -1):
                for s in range(len(text) - n + 1):
                    sub = text[s : s + n]
                    if sub in pn and sub not in ("界面", "页面", "画面", "返回", "进入", "切换"):
                        return pn, True

    # Match component id token against page id (e.g. to_manual -> manual, back_overview -> overview)
    if cid:
        tokens = {t.casefold() for t in re.split(r"[^A-Za-z0-9]+", cid) if t}
        for p in pages_meta:
            if p["id"].casefold() in tokens:
                return p["name"], True

    # Fallback: current page (keeps audit valid while flagging pending manual binding)
    return current_page["name"], False


def _color_from_face(face: dict | None, default: str = "#243040") -> str:
    if not isinstance(face, dict):
        return default
    if isinstance(face.get("fill"), str) and face["fill"].startswith("#"):
        return face["fill"]
    states = face.get("states")
    if isinstance(states, list) and states and isinstance(states[0], dict):
        f0 = states[0].get("fill")
        if isinstance(f0, str) and f0.startswith("#"):
            return f0
    return default


def _state_colors_from_face(face: dict | None, count: int) -> list[str]:
    palette = ["#5A6B7C", "#2E9E5B", "#E67E22", "#E74C3C", "#2E68AA", "#8E44AD"]
    colors = []
    states = (face or {}).get("states") if isinstance(face, dict) else None
    base_fill = (face or {}).get("fill") if isinstance(face, dict) else None
    for i in range(count):
        c = None
        if isinstance(states, list) and i < len(states) and isinstance(states[i], dict):
            c = states[i].get("fill")
        if not (isinstance(c, str) and c.startswith("#")):
            c = base_fill if (isinstance(base_fill, str) and base_fill.startswith("#")) else palette[i % len(palette)]
        colors.append(c)
    return colors


def _hex_luminance(color: str | None) -> float | None:
    if not isinstance(color, str):
        return None
    h = color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return None
    return 0.299 * r + 0.587 * g + 0.114 * b


def _scale_face_for_ratio(face: dict, ratio: int) -> dict:
    """Scale radius and border_width proportionally when rendering 2x HD skins."""
    if ratio <= 1:
        return face
    scaled = dict(face)
    if "radius" in scaled and isinstance(scaled["radius"], (int, float)):
        scaled["radius"] = scaled["radius"] * ratio
    else:
        scaled["radius"] = 6 * ratio
    if "border_width" in scaled and isinstance(scaled["border_width"], (int, float)):
        scaled["border_width"] = scaled["border_width"] * ratio
    if isinstance(scaled.get("states"), list):
        new_states = []
        for st in scaled["states"]:
            if isinstance(st, dict):
                st2 = dict(st)
                if "radius" in st2 and isinstance(st2["radius"], (int, float)):
                    st2["radius"] = st2["radius"] * ratio
                if "border_width" in st2 and isinstance(st2["border_width"], (int, float)):
                    st2["border_width"] = st2["border_width"] * ratio
                new_states.append(st2)
            else:
                new_states.append(st)
        scaled["states"] = new_states
    return scaled


def _render_face_pngs(control_factory, face: dict, size_px: tuple[int, int], ratio: int = 2) -> list[bytes]:
    r = 2 if ratio == 2 else 1
    scaled_size = (max(1, size_px[0] * r), max(1, size_px[1] * r))
    scaled_face = _scale_face_for_ratio(face, r)
    return control_factory.image_face_pngs(scaled_face, scaled_size)


def _render_face_png(control_factory, face: dict, size_px: tuple[int, int], ratio: int = 1) -> bytes:
    r = 2 if ratio == 2 else 1
    scaled_size = (max(1, size_px[0] * r), max(1, size_px[1] * r))
    scaled_face = _scale_face_for_ratio(face, r)
    return control_factory.image_face_png(scaled_face, scaled_size)


def _detect_theme(
    source: dict,
    catalog: dict,
    resolved_root: Path | None,
    source_dir: Path,
    theme_mode: str = "auto",
) -> tuple[bool, str, dict]:
    """Detect whether the project uses a light (metal-light/clear-blue/light-3D) or dark theme."""
    explicit_bg = source.get("canvas_color") or source.get("canvas", {}).get("background")
    is_light: bool | None = None

    if theme_mode == "light":
        is_light = True
    elif theme_mode == "dark":
        is_light = False
    else:
        # 1. Explicit style/theme tag in source
        style_hint = " ".join(
            str(source.get(k) or "") for k in ("style", "theme", "visual_style")
        ).lower()
        if any(k in style_hint for k in ("metal-light", "clear-blue", "clearblue", "light", "daylight", "wireframe", "draft")):
            is_light = True
        elif any(k in style_hint for k in ("dark", "deep", "night", "3d-dark")):
            is_light = False

        # 2. Explicit canvas background color luminance
        if is_light is None and explicit_bg:
            lum = _hex_luminance(explicit_bg)
            if lum is not None:
                is_light = lum >= 140

        # 3. Full-canvas background picture corner luminance
        if is_light is None:
            cw = int(source["canvas"]["width"])
            ch = int(source["canvas"]["height"])
            for p in catalog["pages"]:
                for c in p["model"]["components"]:
                    if c.get("type") in ("Shape", "HWBoard4") and c.get("picture") and not c.get("is_part"):
                        l, t, r, b = [float(v) for v in c["rect"]]
                        if abs(r - l - cw) <= 4 and abs(b - t - ch) <= 4:
                            try:
                                pic_path = _resolve_picture_file(c["picture"], resolved_root, source_dir)
                                with Image.open(pic_path) as img:
                                    rgb = img.convert("RGB")
                                    w, h = rgb.size
                                    pts = [rgb.getpixel((min(4, w - 1), min(4, h - 1))),
                                           rgb.getpixel((max(0, w - 5), min(4, h - 1))),
                                           rgb.getpixel((min(4, w - 1), max(0, h - 5))),
                                           rgb.getpixel((max(0, w - 5), max(0, h - 5)))]
                                    avg_lum = sum(0.299 * x[0] + 0.587 * x[1] + 0.114 * x[2] for x in pts) / len(pts)
                                    is_light = avg_lum >= 140
                                    break
                            except Exception:
                                pass
                if is_light is not None:
                    break

        # 4. Heuristic from text colors & clear-blue/metal-light image_face tokens
        if is_light is None:
            light_votes = 0
            dark_votes = 0
            for p in catalog["pages"]:
                for c in p["model"]["components"]:
                    face = c.get("image_face") if isinstance(c.get("image_face"), dict) else None
                    if face:
                        if face.get("shape") in ("segment", "nav"):
                            light_votes += 2
                        fill_lum = _hex_luminance(face.get("fill"))
                        if fill_lum is not None:
                            if fill_lum >= 190:
                                light_votes += 1
                            elif fill_lum <= 65:
                                dark_votes += 1
                    if c.get("type") == "TxtBlock":
                        tc_lum = _hex_luminance(c.get("text_color") or c.get("color"))
                        if tc_lum is not None:
                            if tc_lum <= 105:
                                light_votes += 1
                            elif tc_lum >= 180:
                                dark_votes += 1
            is_light = light_votes > dark_votes

    canvas_bg = explicit_bg or ("#F2F6FA" if is_light else "#14181D")
    if is_light:
        theme_dict = {
            "name": "daylight",
            "light": True,
            "panel": "#FFFFFF",
            "panel2": "#EFF6FE",
            "soft": "#EFF6FE",
            "text": "#10263C",
            "line": "#C9D8E6",
            "accent": "#2E68AA",
            "accent_d": "#1D4E86",
            "alarm_bg": "#FFFFFF",
            "alarm_fg": "#10263C",
            "alarm_head": "#EFF6FE",
            "alarm_title": "#E7F0FA",
            "alarm_grid": "#C9D8E6",
            "alarm_frame": "#B4C7DC",
        }
    else:
        theme_dict = {
            "name": "deep-dark",
            "light": False,
            "panel": "#131A21",
            "panel2": "#232C36",
            "soft": "#232C36",
            "text": "#E9EFF6",
            "line": "#33404E",
            "accent": "#38BDF8",
            "accent_d": "#0284C7",
            "alarm_bg": "#131A21",
            "alarm_fg": "#E9EFF6",
            "alarm_head": "#232C36",
            "alarm_title": "#1D2630",
            "alarm_grid": "#33404E",
            "alarm_frame": "#0B0F14",
        }
    return bool(is_light), canvas_bg, theme_dict


def _bright_flow_stroke(hex_color: str) -> str:
    """Lighten a pipe flow color so Polyline_Water dashes pop crisply inside a 3D pipe body."""
    s = str(hex_color or "#38BDF8").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return "#E0F2FE"
    try:
        r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return "#E0F2FE"
    mix = 0.55
    nr = min(255, int(round(r + (255 - r) * mix)))
    ng = min(255, int(round(g + (255 - g) * mix)))
    nb = min(255, int(round(b + (255 - b) * mix)))
    return f"#{nr:02X}{ng:02X}{nb:02X}"


def _load_flow_paths_by_page(source_file: Path, source: dict, flow_paths_file: Path | None = None) -> dict[str, list[dict]]:
    """Auto-discover flow_paths.json (explicit arg, source.flow_paths, or <source_dir>/assets/flow_paths.json)."""
    cand = None
    if flow_paths_file is not None:
        cand = flow_paths_file.resolve()
    else:
        src_ref = source.get("flow_paths")
        if isinstance(src_ref, str) and src_ref.strip():
            p = Path(src_ref)
            cand = p if p.is_absolute() else (source_file.resolve().parent / p)
        else:
            default_p = source_file.resolve().parent / "assets" / "flow_paths.json"
            if default_p.is_file():
                cand = default_p
    if cand is None or not cand.is_file():
        return {}
    data = json.loads(cand.read_text(encoding="utf-8-sig"))
    pages = data.get("pages") if isinstance(data, dict) else None
    if isinstance(pages, dict):
        return {str(k): list(v) for k, v in pages.items() if isinstance(v, list)}
    return {}


def convert_project_to_offline_spec(
    source_file: Path,
    asset_dir: Path,
    project_name: str | None = None,
    asset_root: Path | None = None,
    theme_mode: str = "auto",
    pixel_ratio: int = 2,
    flow_paths_file: Path | None = None,
    emit_flow_pipes: bool = True,
) -> tuple[dict, dict]:
    """Translate a haiwell-project/1.0 JSON into (hw_scene_spec dict, conversion_report dict)."""
    import control_factory
    from build_project import default_asset_root
    import project_source

    source, catalog, coverage = project_source.load(source_file)
    if coverage["status"] == "fail":
        raise ValueError("项目源覆盖校验失败，请先修正 project.json 中的 requirements / components。")

    resolved_root = asset_root.resolve() if asset_root else default_asset_root(source_file)
    source_dir = source_file.resolve().parent

    canvas_w = int(source["canvas"]["width"])
    canvas_h = int(source["canvas"]["height"])
    is_light, canvas_bg, theme_dict = _detect_theme(
        source, catalog, resolved_root, source_dir, theme_mode=theme_mode
    )
    default_text_color = "#10263C" if is_light else "#E9EFF6"
    default_panel_fill = "#FFFFFF" if is_light else "#1D242C"
    skin_ratio = 2 if pixel_ratio == 2 else 1

    derived_name = project_name or source.get("name") or (
        f"{source.get('context', {}).get('industry', 'Haiwell')}_{source.get('revision', 'r1')}"
    )

    pages_meta = [{"id": p["id"], "name": p["name"]} for p in catalog["pages"]]
    allow_flow = emit_flow_pipes and (source.get("flow_animation", True) is not False)
    flow_by_page = _load_flow_paths_by_page(source_file, source, flow_paths_file) if allow_flow else {}
    out_pages = []
    mappings = []
    pending_nav = []
    unbound_controls = []
    total_flow_pipes = 0

    for page_entry in catalog["pages"]:
        pid = page_entry["id"]
        pname = page_entry["name"]
        comps = page_entry["model"]["components"]
        elements = []
        last_pipe_el_idx = -1

        for comp in comps:
            cid = comp["id"]
            ctype = comp["type"]
            l, t, r, b = [float(v) for v in comp["rect"]]
            x, y, w, h = l, t, max(1.0, r - l), max(1.0, b - t)
            size_px = (max(1, int(round(w))), max(1, int(round(h))))
            face = comp.get("image_face") if isinstance(comp.get("image_face"), dict) else None
            pic = comp.get("picture")
            is_part = bool(comp.get("is_part", False))
            text = comp.get("text")
            font_size = comp.get("font_size")
            text_color = comp.get("text_color") or comp.get("color")
            bold = bool(comp.get("bold", False))
            align = comp.get("align")

            if ctype in ("Shape", "HWBoard4"):
                if pic:
                    pic_path = _resolve_picture_file(pic, resolved_root, source_dir)
                    rel_png = _stage_png_file(asset_dir, pic_path, f"{pid}_{cid}")
                    is_full_bg = (not is_part) and abs(x) <= 2 and abs(y) <= 2 and abs(w - canvas_w) <= 4 and abs(h - canvas_h) <= 4
                    if is_full_bg:
                        elements.append({"kind": "bg", "x": x, "y": y, "w": w, "h": h, "png": rel_png, "fit": "stretch"})
                        mappings.append({"page": pname, "id": cid, "from": ctype, "to": "bg(BitLamp-shell)", "png": rel_png})
                    else:
                        elements.append({"kind": "pix", "x": x, "y": y, "w": w, "h": h, "png": rel_png, "fit": "stretch"})
                        if cid.startswith("pipe_") or "pipe" in cid.lower():
                            last_pipe_el_idx = len(elements) - 1
                        mappings.append({"page": pname, "id": cid, "from": ctype, "to": "pix(BitLamp-shell)", "png": rel_png})
                elif face:
                    png_data = _render_face_png(control_factory, face, size_px, ratio=1)
                    rel_png = _stage_png_bytes(asset_dir, f"{pid}_{cid}_face", png_data)
                    elements.append({"kind": "pix", "x": x, "y": y, "w": w, "h": h, "png": rel_png, "fit": "stretch"})
                    mappings.append({"page": pname, "id": cid, "from": ctype, "to": "pix(image_face)", "png": rel_png})
                else:
                    fill = comp.get("hw_backcolor") or comp.get("fill") or default_panel_fill
                    radius = comp.get("radius", 8)
                    elements.append({"kind": "panel", "x": x, "y": y, "w": w, "h": h, "fill": fill, "radius": radius})
                    mappings.append({"page": pname, "id": cid, "from": ctype, "to": "panel(Shape)"})
                # Preserve explicit caption on Shape if author put text on it
                if text and not pic:
                    elements.append({
                        "kind": "text", "x": x + 6, "y": y + 6, "w": max(20.0, w - 12), "h": min(28.0, max(18.0, h - 12)),
                        "text": str(text), "color": text_color or default_text_color, "size": font_size or 12, "bold": bold,
                    })

            elif ctype == "TxtBlock":
                if comp.get("offline_kind") == "clock":
                    el = {
                        "kind": "clock", "x": x, "y": y, "w": w, "h": h,
                        "color": text_color or default_text_color,
                        "size": font_size or 11,
                    }
                    if comp.get("clockFormat"):
                        el["clock_format"] = comp["clockFormat"]
                    elements.append(el)
                    mappings.append({"page": pname, "id": cid, "from": "TxtBlock(clock)", "to": "clock(HWClock4)"})
                else:
                    el = {
                        "kind": "text", "x": x, "y": y, "w": w, "h": h,
                        "text": str(text if text is not None else ""),
                        "color": text_color or default_text_color,
                        "size": font_size or 13,
                        "bold": bold,
                    }
                    if align:
                        el["align"] = align
                    elements.append(el)
                    mappings.append({"page": pname, "id": cid, "from": ctype, "to": "text(TxtBlock)"})

            elif ctype in ("NumShowIput", "TxtShowIput", "DataShowIput"):
                if face:
                    bg_png = _render_face_png(control_factory, face, size_px, ratio=1)
                    rel_png = _stage_png_bytes(asset_dir, f"{pid}_{cid}_bg", bg_png)
                    elements.append({"kind": "pix", "x": x, "y": y, "w": w, "h": h, "png": rel_png, "fit": "stretch"})
                is_input = bool(comp.get("input", False)) or comp.get("input_mode") == "input"
                face_lum = _hex_luminance((face or {}).get("fill")) if face else None
                num_color = text_color or (("#10263C" if face_lum >= 140 else "#E9EFF6") if face_lum is not None else default_text_color)
                el = {
                    "kind": "input" if is_input else "number",
                    "x": x, "y": y, "w": w, "h": h,
                    "color": num_color,
                    "size": font_size or 14,
                    "transparent_face": bool(face),
                }
                if align:
                    el["align"] = align
                elements.append(el)
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": f"{el['kind']}(NumShowIput)"})
                unbound_controls.append({"page": pname, "id": cid, "type": "NumShowIput", "slots": comp.get("unbound_variable_keys", [])})

            elif ctype == "WordSw":
                if face:
                    bg_png = _render_face_png(control_factory, face, size_px, ratio=1)
                    rel_png = _stage_png_bytes(asset_dir, f"{pid}_{cid}_bg", bg_png)
                    elements.append({"kind": "pix", "x": x, "y": y, "w": w, "h": h, "png": rel_png, "fit": "stretch"})
                face_lum = _hex_luminance((face or {}).get("fill")) if face else None
                num_color = text_color or (("#10263C" if face_lum >= 140 else "#E9EFF6") if face_lum is not None else default_text_color)
                el = {
                    "kind": "input",
                    "x": x, "y": y, "w": w, "h": h,
                    "color": num_color,
                    "size": font_size or 14,
                    "transparent_face": bool(face),
                }
                elements.append(el)
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": "input(NumShowIput)"})
                unbound_controls.append({"page": pname, "id": cid, "type": "NumShowIput", "slots": comp.get("unbound_variable_keys", [])})

            elif ctype == "BitLamp":
                if face:
                    pngs = _render_face_pngs(control_factory, face, size_px, ratio=skin_ratio)
                    if len(pngs) == 1:
                        pngs = [pngs[0], _pressed_variant(pngs[0], 1.18)]
                    if comp.get("off_transparent"):
                        # State 0 = completely transparent (invisible when var == 0); State 1 = single active color (e.g. yellow fault)
                        pngs = [_transparent_png(size_px[0] * skin_ratio, size_px[1] * skin_ratio), pngs[1]]
                    pngs = _ensure_distinct_states(pngs[:2])
                    rels = [_stage_png_bytes(asset_dir, f"{pid}_{cid}_s{i}", bdata) for i, bdata in enumerate(pngs)]
                    elements.append({
                        "kind": "lamp", "x": x, "y": y, "w": w, "h": h,
                        "state_images": rels,
                        "pixel_ratio": skin_ratio,
                        "state": int(face.get("design_state", 0)),
                    })
                else:
                    elements.append({
                        "kind": "lamp", "x": x, "y": y, "d": min(w, h),
                        "color": comp.get("color") or "#3EC38A",
                    })
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": "lamp(BitLamp)"})
                unbound_controls.append({"page": pname, "id": cid, "type": "BitLamp", "slots": comp.get("unbound_variable_keys", [])})

            elif ctype in ("BitSw", "FunBtn", "MutiSw"):
                states_def = face.get("states") if (face and isinstance(face.get("states"), list)) else []
                n_states = len(states_def)
                if n_states > 2 or ctype == "MutiSw":
                    count = max(3, n_states)
                    if face:
                        # hw_scene_spec always resizes mutisw state_images to 2x
                        pngs = _render_face_pngs(control_factory, face, size_px, ratio=2)
                        while len(pngs) < count:
                            pngs.append(_pressed_variant(pngs[-1], 0.9))
                        pngs = _ensure_distinct_states(pngs[:count])
                        rels = [_stage_png_bytes(asset_dir, f"{pid}_{cid}_s{i}", bdata) for i, bdata in enumerate(pngs)]
                    else:
                        rels = None
                    labels = comp.get("states") or [str(text or f"档{i}") for i in range(count)]
                    if len(labels) != count:
                        labels = [f"{text or '状态'}{i}" for i in range(count)]
                    el = {
                        "kind": "mutisw", "x": x, "y": y, "w": w, "h": h,
                        "states": labels,
                        "state_colors": _state_colors_from_face(face, count),
                        "color": text_color or "#FFFFFF",
                        "state": int((face or {}).get("design_state", 0)) % count,
                    }
                    if rels:
                        el["state_images"] = rels
                    elements.append(el)
                    mappings.append({"page": pname, "id": cid, "from": ctype, "to": "mutisw(MutiSw)"})
                    unbound_controls.append({"page": pname, "id": cid, "type": "MutiSw", "slots": comp.get("unbound_variable_keys", [])})
                else:
                    el = {
                        "kind": "switch", "x": x, "y": y, "w": w, "h": h,
                        "color": text_color or "#FFFFFF",
                        "bit_action": comp.get("bit_action") or ("sw" if (face and face.get("shape") in ("switch", "segment")) else "prs"),
                        "state": int((face or {}).get("design_state", 0)) % 2,
                    }
                    if face:
                        pngs = _render_face_pngs(control_factory, face, size_px, ratio=skin_ratio)
                        if len(pngs) == 1:
                            pngs = [pngs[0], _pressed_variant(pngs[0], 0.84)]
                        pngs = _ensure_distinct_states(pngs[:2])
                        el["state_images"] = [_stage_png_bytes(asset_dir, f"{pid}_{cid}_s{i}", bdata) for i, bdata in enumerate(pngs)]
                        el["pixel_ratio"] = skin_ratio
                        # For segment switches text is baked into PNG; keep states empty
                        if face.get("shape") in ("segment", "switch"):
                            el["states"] = ["", ""]
                        elif text:
                            el["states"] = [str(text), str(text)]
                        else:
                            el["states"] = ["", ""]
                    elif text:
                        el["states"] = [str(text), str(text)]
                    elements.append(el)
                    mappings.append({"page": pname, "id": cid, "from": ctype, "to": "switch(BitSw)"})
                    unbound_controls.append({"page": pname, "id": cid, "type": "BitSw", "slots": comp.get("unbound_variable_keys", [])})

            elif ctype == "WordLamp":
                is_valve = bool(face and face.get("shape") in ("valve_h", "valve_v"))
                states_def = face.get("states") if (face and isinstance(face.get("states"), list)) else []
                count = max(2, len(states_def), len(comp.get("states") or []))
                if is_valve and len(states_def) != 2 and count < 3:
                    count = 3
                if isinstance(comp.get("states"), list) and len(comp["states"]) == count:
                    labels = [str(s) for s in comp["states"]]
                elif is_valve:
                    labels = [""] * count
                else:
                    labels = [f"状态{i}" for i in range(count)]
                el = {
                    "kind": "wordlamp", "x": x, "y": y, "w": w, "h": h,
                    "states": labels,
                    "state_colors": _state_colors_from_face(face, count),
                    "color": text_color or "#FFFFFF",
                    "state": int((face or {}).get("design_state", 0)) % count,
                }
                show_type = comp.get("show_type") or ("bit_cmb" if is_valve else None)
                if show_type:
                    el["show_type"] = str(show_type)
                if face:
                    pngs = _render_face_pngs(control_factory, face, size_px, ratio=2)
                    while len(pngs) < count:
                        pngs.append(_pressed_variant(pngs[-1], 0.9))
                    pngs = _ensure_distinct_states(pngs[:count])
                    el["state_images"] = [_stage_png_bytes(asset_dir, f"{pid}_{cid}_s{i}", bdata) for i, bdata in enumerate(pngs)]
                elements.append(el)
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": "wordlamp(WordLamp)"})
                unbound_controls.append({"page": pname, "id": cid, "type": "WordLamp", "slots": comp.get("unbound_variable_keys", [])})

            elif ctype == "WinOpBtn":
                target_name, matched = _resolve_nav_target(comp, page_entry, pages_meta)
                if not matched:
                    pending_nav.append({"page": pname, "id": cid, "text": text, "fallback_target": target_name})
                el = {
                    "kind": "button", "x": x, "y": y, "w": w, "h": h,
                    "text": str(text if text is not None else target_name),
                    "target": target_name,
                    "color": text_color or "#FFFFFF",
                    "size": font_size or 13,
                    "bold": bold,
                    "fill": _color_from_face(face, "#2E68AA" if is_light else "#243040"),
                }
                if face:
                    pngs = _render_face_pngs(control_factory, face, size_px, ratio=skin_ratio)
                    if len(pngs) == 1:
                        pngs = [pngs[0], _pressed_variant(pngs[0], 0.84)]
                    pngs = _ensure_distinct_states(pngs[:2])
                    el["state_images"] = [_stage_png_bytes(asset_dir, f"{pid}_{cid}_s{i}", bdata) for i, bdata in enumerate(pngs)]
                    el["pixel_ratio"] = skin_ratio
                elements.append(el)
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": f"button(WinOpBtn->{target_name})"})

            elif ctype == "HWAlarmTableControlNew":
                el = {"kind": "alarm", "x": x, "y": y, "w": w, "h": h, "theme": theme_dict}
                if comp.get("alarm_mode") in ("realtime", "history"):
                    el["mode"] = comp["alarm_mode"]
                elements.append(el)
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": "alarm(HWAlarmTableControlNew)"})

            elif ctype == "HWCursor12":
                # Cursor 9 native vertical/horizontal level bar
                el = {
                    "kind": "cursor9", "x": x, "y": y, "w": w, "h": h,
                    "min": comp.get("min", 0),
                    "max": comp.get("max", 100),
                    "fill": comp.get("fill") or comp.get("bar_color") or "#2E9E5B",
                    "trackFill": comp.get("trackFill") or "transparent",
                    "direction": comp.get("direction") or "up",
                    "digits": int(comp.get("digits", 0)),
                }
                elements.append(el)
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": "cursor9(HWCursor12)"})
                unbound_controls.append({"page": pname, "id": cid, "type": "HWCursor12", "slots": ["HWNumVar"]})

            elif ctype == "HWClock4":
                el = {"kind": "clock", "x": x, "y": y, "w": w, "h": h, "color": text_color or default_text_color, "size": font_size or 13}
                if comp.get("clockFormat"):
                    el["clock_format"] = comp["clockFormat"]
                elements.append(el)
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": "clock(HWClock4)"})

            elif ctype == "HWDate":
                elements.append({"kind": "date", "x": x, "y": y, "w": w, "h": h, "color": text_color or default_text_color, "size": font_size or 13})
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": "date(HWDate)"})

            elif ctype in ("BarChart", "PieChart", "HwTrendCurve"):
                kind_map = {"BarChart": "barchart", "PieChart": "piechart", "HwTrendCurve": "trend"}
                elements.append({"kind": kind_map[ctype], "x": x, "y": y, "w": w, "h": h, "theme": theme_dict, "hint": True})
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": f"{kind_map[ctype]}({ctype})"})

            else:
                # Fallback: render face or panel so no visual element vanishes silently
                if face:
                    png_data = _render_face_png(control_factory, face, size_px, ratio=1)
                    rel_png = _stage_png_bytes(asset_dir, f"{pid}_{cid}_fallback", png_data)
                    elements.append({"kind": "pix", "x": x, "y": y, "w": w, "h": h, "png": rel_png, "fit": "stretch"})
                else:
                    elements.append({"kind": "panel", "x": x, "y": y, "w": w, "h": h, "fill": default_panel_fill, "radius": 6})
                mappings.append({"page": pname, "id": cid, "from": ctype, "to": "fallback(panel/pix)"})

        page_flows = flow_by_page.get(pid) or flow_by_page.get(pname) or []
        if page_flows:
            flow_els = []
            for fp in page_flows:
                pts = fp.get("points")
                if not isinstance(pts, list) or len(pts) < 2:
                    continue
                stroke_col = fp.get("stroke") or fp.get("flow_color") or _bright_flow_stroke(fp.get("color") or "#38BDF8")
                sw = max(3, min(6, int(round(float(fp.get("stroke_width") or (float(fp.get("width") or 3.2) * 1.25))))))
                expr = str(fp.get("express") or fp.get("variable") or "").strip()
                flow_el = {
                    "kind": "flowpipe",
                    "points": pts,
                    "color": stroke_col,
                    "width": sw,
                    "dasharray": str(fp.get("dasharray") or "10 10"),
                    "enable": bool(fp.get("enable", False) or expr),
                    "express": expr,
                    "direction": str(fp.get("direction") or "forward"),
                }
                flow_els.append(flow_el)
                mappings.append({
                    "page": pname,
                    "id": str(fp.get("id") or f"flow_{len(flow_els)}"),
                    "from": "flow_paths.json",
                    "to": "flowpipe(Polyline_Water)",
                    "color": stroke_col,
                    "width": sw,
                })
            if flow_els:
                # Insert right after the last 3D pipe pix so clicking any pipe selects native
                # Polyline_Water first, while labels & indicator lamps remain cleanly on top.
                insert_at = (last_pipe_el_idx + 1) if last_pipe_el_idx >= 0 else len(elements)
                elements[insert_at:insert_at] = flow_els
                total_flow_pipes += len(flow_els)

        out_pages.append({
            "name": pname,
            "width": canvas_w,
            "height": canvas_h,
            "canvas": page_entry.get("canvas") or canvas_bg,
            "elements": elements,
        })

    spec = {
        "name": derived_name,
        "width": canvas_w,
        "height": canvas_h,
        "canvas": canvas_bg,
        "theme": theme_dict,
        "pages": out_pages,
    }
    conv_report = {
        "schema": "haiwell-offline-conversion/1.0",
        "source_schema": "haiwell-project/1.0",
        "source_file": str(source_file.resolve()),
        "source_sha256": coverage["source_sha256"],
        "coverage_status": coverage["status"],
        "detected_theme": "light" if is_light else "dark",
        "canvas_background": canvas_bg,
        "skin_pixel_ratio": skin_ratio,
        "pages": len(out_pages),
        "flow_pipes": total_flow_pipes,
        "mappings": mappings,
        "pending_nav_targets": pending_nav,
        "unbound_controls": unbound_controls,
    }
    return spec, conv_report


def stage_declarative_spec(source_file: Path, asset_dir: Path, project_name: str | None = None) -> tuple[dict, dict]:
    """Load an existing hw_scene_spec JSON and stage any referenced PNGs inside asset_dir."""
    spec = json.loads(source_file.read_text(encoding="utf-8-sig"))
    if project_name:
        spec["name"] = project_name
    base_dir = source_file.resolve().parent

    def stage_ref(ref: str | None, tag: str) -> str | None:
        if not ref:
            return None
        cand = Path(ref) if Path(ref).is_absolute() else (base_dir / ref)
        if not cand.is_file():
            raise FileNotFoundError(f"规格引用的图片不存在: {ref}")
        return _stage_png_file(asset_dir, cand, tag)

    for pi, page in enumerate(spec.get("pages") or []):
        for ei, el in enumerate(page.get("elements") or []):
            if el.get("png"):
                el["png"] = stage_ref(el["png"], f"p{pi}_e{ei}")
            if isinstance(el.get("state_images"), list):
                el["state_images"] = [
                    stage_ref(item, f"p{pi}_e{ei}_s{si}") if item else None
                    for si, item in enumerate(el["state_images"])
                ]

    conv_report = {
        "schema": "haiwell-offline-conversion/1.0",
        "source_schema": "hw-scene-spec/1.0",
        "source_file": str(source_file.resolve()),
        "pages": len(spec.get("pages") or []),
    }
    return spec, conv_report


def detect_installed_haiwell_version() -> str | None:
    """Detect installed Haiwell Cloud Scada Designer version from Windows Registry."""
    if os.name != "nt":
        return None
    try:
        import winreg

        reg_roots = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        ]
        for root, sub in reg_roots:
            try:
                with winreg.OpenKey(root, sub) as key:
                    for i in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            name = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, name) as entry:
                                disp = ""
                                ver = ""
                                try:
                                    disp = str(winreg.QueryValueEx(entry, "DisplayName")[0] or "")
                                except OSError:
                                    pass
                                try:
                                    ver = str(winreg.QueryValueEx(entry, "DisplayVersion")[0] or "").strip()
                                except OSError:
                                    pass
                                if ver and ("haiwell" in disp.lower() or "海为" in disp or "haiwell" in name.lower()):
                                    return ver
                        except OSError:
                            continue
            except OSError:
                continue
    except Exception:
        pass
    return None


def resolve_target_version(requested: str = "auto") -> str:
    if requested in ("3.50.1.19", "3.51.0.15"):
        return requested
    installed = detect_installed_haiwell_version()
    if installed and installed.startswith("3.50."):
        return "3.50.1.19"
    return "3.51.0.15"


def build_hwdev(
    source_file: Path,
    out_dir: Path,
    project_name: str | None = None,
    sqlite_dll: str | None = None,
    asset_root: Path | None = None,
    with_editor: bool = True,
    port: int = 18790,
    allow_copy: bool = True,
    sync_user_cache: bool = False,
    theme_mode: str = "auto",
    pixel_ratio: int = 2,
    target_version: str = "auto",
    plc_config_file: Path | None = None,
    flow_paths_file: Path | None = None,
    emit_flow_pipes: bool = True,
) -> dict:
    source_file = source_file.resolve(strict=True)
    out_dir = out_dir.resolve()
    if out_dir.is_relative_to(SKILL_ROOT.resolve()):
        raise ValueError("输出目录必须位于技能目录之外（请输出到 D:\\Antigravity\\projects\\...）。")
    if out_dir.exists():
        raise ValueError(f"输出批次目录已存在，请使用新的批次目录: {out_dir}")

    dll_path = find_haiwell_sqlite_dll(sqlite_dll)
    if dll_path is None:
        raise FileNotFoundError(
            "未找到本机海为 32 位 System.Data.SQLite.dll。"
            "请安装 Haiwell Cloud Scada Designer，或通过 --sqlite-dll / HAIWELL_SQLITE_DLL 指定其路径。"
        )

    raw_peek = json.loads(source_file.read_text(encoding="utf-8-sig"))
    is_project_source = raw_peek.get("schema") == "haiwell-project/1.0"

    out_dir.mkdir(parents=True)
    staging = out_dir / "_staging"
    staged_assets = staging / "assets"
    image_cache = out_dir / "ImageCache"
    staging.mkdir()
    staged_assets.mkdir()
    image_cache.mkdir()

    try:
        if is_project_source:
            spec, conv_report = convert_project_to_offline_spec(
                source_file,
                staged_assets,
                project_name=project_name,
                asset_root=asset_root,
                theme_mode=theme_mode,
                pixel_ratio=pixel_ratio,
                flow_paths_file=flow_paths_file,
                emit_flow_pipes=emit_flow_pipes,
            )
        else:
            spec, conv_report = stage_declarative_spec(
                source_file, staged_assets, project_name=project_name
            )

        resolved_version = resolve_target_version(target_version)
        plc_config_data = None
        if plc_config_file is not None:
            plc_config_data = json.loads(plc_config_file.resolve(strict=True).read_text(encoding="utf-8-sig"))
        hwdev_name = _safe_filename(spec["name"]) + ".hwdev"
        hwdev_file = out_dir / hwdev_name
        req_file = staging / "request.json"
        req_payload = {
            "spec": spec,
            "assets": str(staged_assets),
            "projectFile": str(hwdev_file),
            "targetVersion": resolved_version,
        }
        if plc_config_data:
            req_payload["plcConfig"] = plc_config_data
        req_file.write_text(
            json.dumps(req_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        env = os.environ.copy()
        env["HAIWELL_SQLITE_DLL"] = str(dll_path)
        env["HAIWELL_IMAGECACHE"] = str(image_cache)

        proc = subprocess.run(
            [sys.executable, str(OFFLINE_BUILD_PY), str(req_file)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=120,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(f"海为离线打包/回读失败 (exit {proc.returncode}): {detail}")

        readback = json.loads(proc.stdout)
        (out_dir / "hwdev-readback-report.json").write_text(
            json.dumps(readback, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (out_dir / "hwdev-conversion-report.json").write_text(
            json.dumps(conv_report, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        synced_cache_count = 0
        if sync_user_cache:
            user_cache = Path(os.environ.get("USERPROFILE") or os.path.expanduser("~")) / "Documents" / "Haiwell Scada" / "Caches" / "ImageCache"
            user_cache.mkdir(parents=True, exist_ok=True)
            for f in image_cache.iterdir():
                if f.is_file():
                    shutil.copy2(f, user_cache / f.name)
                    synced_cache_count += 1

        editor_result = None
        if with_editor and is_project_source:
            import build_project

            editor_out = out_dir / "editor"
            editor_asset_root = asset_root if asset_root is not None else source_file.parent
            editor_result = build_project.build(
                source_file, editor_out, port=port, allow_copy=allow_copy, asset_root=editor_asset_root
            )
            if not emit_flow_pipes:
                # Keep CMD svgdata strictly synced with --no-flow-pipes
                for pjson in (editor_out / "session" / "pages.json", editor_out / "pages.json"):
                    if pjson.is_file():
                        pd = json.loads(pjson.read_text(encoding="utf-8"))
                        for pg in pd.get("pages") or []:
                            if isinstance(pg.get("model"), dict):
                                pg["model"]["flow_animation"] = False
                        pjson.write_text(json.dumps(pd, ensure_ascii=False, indent=2), encoding="utf-8")

        # Clean staging intermediates once verified
        shutil.rmtree(staging, ignore_errors=True)

        summary = {
            "status": "ok",
            "hwdev": str(hwdev_file),
            "hwdev_bytes": hwdev_file.stat().st_size,
            "image_cache": str(image_cache),
            "synced_user_cache_files": synced_cache_count,
            "sqlite_dll": str(dll_path),
            "target_version": resolved_version,
            "version_metadata": readback.get("versionMetadata"),
            "factory_template": readback.get("factoryTemplate"),
            "project_size": readback.get("projectSize"),
            "page_count": len(readback.get("pages") or []),
            "control_count": readback.get("controlCount"),
            "flow_pipe_count": sum(int(p.get("flowPipes") or 0) for p in (readback.get("pages") or [])),
            "picture_count": readback.get("pictureCount"),
            "roundtrip_verified": readback.get("roundtripVerified"),
            "audit_errors": len((readback.get("structuralAudit") or {}).get("errors") or []),
            "audit_warnings": len((readback.get("structuralAudit") or {}).get("warnings") or []),
            "readback_report": str(out_dir / "hwdev-readback-report.json"),
            "conversion_report": str(out_dir / "hwdev-conversion-report.json"),
            "plc_readback": readback.get("plcReadback"),
            "editor": editor_result,
            "boundary": "离线生成并已通过解密回读与结构审计；真实变量绑定、海为端编译与仿真请在 Haiwell Cloud Scada Designer 3.51.0.15 内核对。",
        }
        (out_dir / "offline-build-summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return summary
    except Exception:
        # Leave staging intact only on failure? Clean partial directory or keep diagnostics in _staging
        raise


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True, help="haiwell-project/1.0 或 hw_scene_spec JSON")
    p.add_argument("--out", type=Path, required=True, help="新建输出批次目录（必须位于技能目录外）")
    p.add_argument("--name", type=str, default=None, help="导出的 .hwdev 工程名称")
    p.add_argument("--sqlite-dll", type=str, default=None, help="本机海为 32 位 System.Data.SQLite.dll 路径（默认自动探测）")
    p.add_argument("--asset-root", type=Path, default=None, help="项目源图片根目录（默认取 source 上级目录）")
    p.add_argument("--with-editor", action="store_true", default=True, help="默认开启：同时生成本地可拖拽网页编辑器 (editor/open-editor.cmd)")
    p.add_argument("--no-editor", action="store_true", help="跳过生成本地网页编辑器，仅输出 .hwdev")
    p.add_argument("--port", type=int, default=18790, help="本地编辑器端口（默认 18790）")
    p.add_argument("--allow-copy", action="store_true", default=True, help="默认开启：允许编辑器启用 svgdata 剪贴板复制通道")
    p.add_argument("--no-copy", action="store_true", help="禁用编辑器 svgdata 剪贴板复制")
    p.add_argument("--sync-user-cache", action="store_true", help="同时将图片缓存同步到当前用户的 Documents\\Haiwell Scada\\Caches\\ImageCache")
    p.add_argument("--theme", choices=("auto", "light", "dark"), default="auto", help="离线画面主题（默认 auto 自动识别浅色 metal-light/clear-blue 或深色科技风）")
    p.add_argument("--pixel-ratio", type=int, choices=(1, 2), default=2, help="按钮/开关/灯状态图清晰度倍率（默认 2× 高清）")
    p.add_argument("--target-version", choices=("auto", "3.50.1.19", "3.51.0.15"), default="auto", help="目标海为组态软件版本（默认 auto 自动匹配本机安装版本）")
    p.add_argument("--plc-config", type=Path, default=None, help="可选：PLC 设备、变量与报警配置 JSON（西门子 S7-200 SMART）")
    p.add_argument("--flow-paths", type=Path, default=None, help="可选：管道流光中心线 flow_paths.json（默认自动读取 assets/flow_paths.json 生成原生 Polyline_Water 水流动画）")
    p.add_argument("--no-flow-pipes", action="store_true", help="跳过在 .hwdev 中叠加原生 Polyline_Water 水流动画")
    args = p.parse_args()

    try:
        res = build_hwdev(
            source_file=args.source,
            out_dir=args.out,
            project_name=args.name,
            sqlite_dll=args.sqlite_dll,
            asset_root=args.asset_root,
            with_editor=not args.no_editor,
            port=args.port,
            allow_copy=not args.no_copy,
            sync_user_cache=args.sync_user_cache,
            theme_mode=args.theme,
            pixel_ratio=args.pixel_ratio,
            target_version=args.target_version,
            plc_config_file=args.plc_config,
            flow_paths_file=args.flow_paths,
            emit_flow_pipes=not args.no_flow_pipes,
        )
    except Exception as exc:
        p.exit(1, f"[build_hwdev] ERROR: {exc}\n")

    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
