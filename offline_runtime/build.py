"""Offline entry point for the user-supplied Haiwell HMI Suite 1.1."""

from contextlib import closing
from hashlib import md5, sha256
import io
from html import unescape
import json
from pathlib import Path
import re
import sqlite3
from datetime import datetime
from subprocess import TimeoutExpired
import sys
from uuid import uuid4

from PIL import Image

ROOT = Path(__file__).resolve().parent
SUITE = ROOT / "suite"
REFERENCE = SUITE / "assets" / "reference.sqlite"
REFERENCE_SHA256 = "c7a0a9240e251de9fb9ace1748f50aef5c7d18ac0a0ec22a84ffbcfdb27da744"
sys.path.insert(0, str(SUITE / "scripts"))
sys.path.insert(1, str(ROOT / "clipboard_compat" / "scripts"))

import audit_project
import hwgen
import hw_scene_spec
import plc_inject


def select_factory(width, height):
    directory = SUITE / "assets" / "3.51.0.15"
    presets = ((1024, 600), (1280, 800), (1920, 1080))
    w, h = min(presets, key=lambda pair: (pair[0]-width)**2 + (pair[1]-height)**2)
    size = f"{w}x{h}"
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    path = directory / (size + ".sqlite")
    digest = sha256(path.read_bytes()).hexdigest()
    if digest != manifest[size]["sha256"]:
        raise ValueError(f"海为 3.51.0.15 基准库 {size} 的 SHA-256 校验失败。")
    return path, {"resolution": size, "width": w, "height": h, "exact": (w, h) == (width, height), "sha256": digest}


def contained_png(asset_root, value):
    if not isinstance(value, str) or not value:
        raise ValueError("海为图片缺少 PNG 文件。")
    candidate = (asset_root / value).resolve(strict=True)
    if asset_root not in candidate.parents or candidate.suffix.lower() != ".png":
        raise ValueError("海为图片须使用本次导出目录里的 PNG 文件。")
    if not candidate.is_file() or candidate.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("海为 PNG 文件必须有效且不超过 8 MB。")
    with Image.open(candidate, formats=["PNG"]) as picture:
        if picture.width * picture.height > 16 * 1024 * 1024:
            raise ValueError("海为 PNG 超出导出像素范围。")
        picture.verify()
    return str(candidate)


def prepare_spec(spec, asset_root):
    if not isinstance(spec, dict):
        raise ValueError("海为工程参数无效。")
    if not isinstance(spec.get("name"), str) or not spec["name"].strip() or len(spec["name"]) > 500:
        raise ValueError("海为工程名称需要为 1 到 500 个字符。")
    for dimension in ("width", "height"):
        if type(spec.get(dimension)) is not int or not 1 <= spec[dimension] <= 8192:
            raise ValueError("海为工程画布尺寸无效。")
    pages = spec.get("pages")
    if not isinstance(pages, list) or not 1 <= len(pages) <= 64:
        raise ValueError("海为工程需要 1 到 64 个画面。")
    names = set()
    pictures = {}

    def resolve_picture(source):
        if not isinstance(source, str) or not source:
            raise ValueError("海为图片缺少 PNG 文件。")
        if source not in pictures:
            pictures[source] = contained_png(asset_root, source)
        return pictures[source]

    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("name"), str) or not page["name"].strip():
            raise ValueError("海为画面缺少名称。")
        if page["name"] in names:
            raise ValueError("海为画面名称必须唯一。")
        names.add(page["name"])
        for dimension in ("width", "height"):
            size = page.setdefault(dimension, spec[dimension])
            if type(size) is not int or not 1 <= size <= 8192:
                raise ValueError(f"海为画面「{page['name']}」的宽和高须为 1 到 8192 的整数。")
        elements = page.get("elements")
        if not isinstance(elements, list) or len(elements) > 10000 or any(not isinstance(item, dict) for item in elements):
            raise ValueError("海为画面元素列表无效。")
        for item in elements:
            kind = item.get("kind")
            if kind in ("pix", "bg", "background", "backdrop"):
                item["png"] = resolve_picture(item.get("png"))
            elif kind in ("button", "lamp", "switch", "mutisw", "wordlamp") and "state_images" in item:
                images = item["state_images"]
                expected = len(item["states"]) if kind in ("mutisw","wordlamp") else 2
                if not isinstance(images, list) or len(images) != expected or not any(images):
                    raise ValueError("海为控件的状态底图数与状态表不一致。")
                item["state_images"] = [None if source is None else resolve_picture(source) for source in images]
            elif kind in ("image", "bar"):
                raise ValueError("海为原生工程请使用已验证的图片或控件类型。")


def inspect_database(filename, inspect_skins=False, expected_version="3.51.0.15", allow_plc=False):
    with closing(sqlite3.connect(filename.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("海为工程数据库完整性校验失败。")
        conn.row_factory = sqlite3.Row
        forbidden = ("DataServerCenter", "MqttCustomConfig", "OpcuaConfig", "SymbolScripts", "ProjectAttachment")
        if not allow_plc:
            forbidden = ("device",) + forbidden
        for table in forbidden:
            if conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]:
                raise ValueError("海为工程包含外部设备、连接或脚本配置。")
        if not allow_plc and conn.execute("SELECT COUNT(*) FROM variable WHERE IFNULL(HwSys,0) <> 1").fetchone()[0]:
            raise ValueError("海为工程包含未经配置的用户变量。")
        if conn.execute("SELECT RemoteOperation FROM project").fetchone()[0]:
            raise ValueError("海为工程意外启用了远程操作。")
        audit = audit_project.audit(conn, binding_policy="allow" if allow_plc else "unbound", require_new_alarm=False,
                                    max_pages_outside=None, enforce_named_alarm=False)
        if audit["errors"]:
            raise ValueError("海为原生结构校验失败。" + "；".join(audit["errors"][:8]))
        project = conn.execute("SELECT Name,Width,Height,ScreenSize,StartWindowId,IsCompiled,HMIOrPC FROM project").fetchone()
        version = dict(conn.execute("SELECT CloudScadaVersion,ModificationScadaVersion,DbSchemaVersion2,DbSchemaCode,NeedScadaVersion,NeedHMIVersion FROM haiwell").fetchone())
        if version["CloudScadaVersion"] != expected_version or version["ModificationScadaVersion"] != expected_version:
            raise ValueError(f"海为原厂版本元数据与 {expected_version} 目标版本不一致。")
        pages = []
        for page in conn.execute("SELECT ID,Name,Width,Height FROM window WHERE IFNULL(HwSys,0) <> 1 ORDER BY OrderId,ID"):
            controls = [dict(row) for row in conn.execute(
                "SELECT SymbolName AS name,Name AS type,PropertyValue AS props,Hwkey AS hwkey,CollectionContent AS collection, "
                "SymbolStateMd5Config AS state_pictures "
                "FROM ProjectSymbol WHERE CAST(WinId AS INTEGER)=? ORDER BY ID",
                (page["ID"],),
            )]
            document = conn.execute("SELECT Document,RuntimeDocument FROM windowDocument WHERE ID=?", (page["ID"],)).fetchone()
            document_sizes = {}
            for label, source in zip(("designerSize", "runtimeSize"), document):
                root = audit_project.parse_xml_text(source)
                width, height = (root.get(dimension) for dimension in ("width", "height"))
                if (width, height) != (str(page["Width"]), str(page["Height"])):
                    raise ValueError(f"海为画面「{page['Name']}」的文档尺寸与窗口记录不一致。")
                document_sizes[label] = {"width": int(width), "height": int(height)}
            control_heads = {hwgen.attr(head, "hwkey"): head for head, _ in hwgen.all_g_fragments(document[0] or "")}
            boxes = {hwgen.attr(head, "hwkey"): audit_project.element_box(head, frag)
                     for head, frag in hwgen.all_g_fragments(document[1] or "")}
            skin_images = {}
            if inspect_skins:
                indices = {key:index for index,key in enumerate(control_heads)}
            for control in controls:
                key = control.pop("hwkey")
                collection = control.pop("collection")
                state_pictures = control.pop("state_pictures")
                if boxes.get(key):
                    left, top, right, bottom = boxes[key]
                    control["bounds"] = [left, top, right-left, bottom-top]
                if inspect_skins:
                    control["drawIndex"] = indices[key]
                if control["type"] in ("BitLamp", "BitSw", "MutiSw", "WordLamp", "WinOpBtn", "NumShowIput") and state_pictures:
                    control["statePictures"] = json.loads(state_pictures)
                    if inspect_skins:
                        control["png"] = {}
                        for state, digest in control["statePictures"].items():
                            if digest not in skin_images:
                                row = conn.execute("SELECT SourcePicture FROM windowDocumentPicture WHERE PicMd5=? LIMIT 1",(digest,)).fetchone()
                                if not row:
                                    continue
                                data = row[0]
                                if md5(data).hexdigest() != digest:
                                    raise ValueError("海为工程 PNG 摘要回读不一致。")
                                with Image.open(io.BytesIO(data)) as image:
                                    skin_images[digest] = {"width":image.width,"height":image.height,
                                        "alpha":list(image.convert("RGBA").getchannel("A").getextrema()),"sha256":sha256(data).hexdigest()}
                            control["png"][state] = skin_images[digest]
                if control["type"] == "BitSw":
                    control["bitAction"] = hwgen.attr(control_heads[key], "ActnType")
                if control["type"] == "NumShowIput":
                    control["inputEnabled"] = hwgen.attr(control_heads[key], "IsIput") == "true"
                if control["type"] == "HWClock4":
                    control["clock"] = {field:hwgen.attr(control_heads[key],field) for field in
                                        ("DateEnable","DataType","DataSign","TimeType","TimeSign","HWBackOpacity")}
                if control["type"] == "HWAlarmTableControlNew":
                    head = control_heads[key]
                    name = "NewHWAlarmTypeMultiple"
                    items = json.loads(collection)[name]
                    modes = [item["AlarmKey"] for item in items if item["Checked"] == "true"]
                    if (hwgen.attr(head, "HwAlarmTableStyle") != "multiple"
                            or hwgen.attr(head, "HWAlarmTypeMultiple") != ",".join(modes)
                            or json.loads(unescape(hwgen.attr(head, name + "Items"))) != items):
                        raise ValueError("海为报警表的模式属性与工程记录不一致。")
                    control["alarmModes"] = modes
            flow_pipes = len(re.findall(r'titleType="Polyline_Water"', document[0] or ""))
            pages.append({"id": page["ID"], "name": page["Name"], "width": page["Width"], "height": page["Height"],
                          **document_sizes, "controls": controls, "flowPipes": flow_pipes,
                          "documents": [sha256((doc or "").encode("utf-8")).hexdigest() for doc in document]})
        pictures = [tuple(row) for row in conn.execute(
            "SELECT PicMd5, length(SourcePicture) FROM windowDocumentPicture ORDER BY PicMd5,ID"
        )]
        out = {"project": dict(project), "version": version, "pages": pages, "pictures": pictures, "audit": audit}
        if allow_plc:
            bad_alarms = conn.execute(
                "SELECT COUNT(*) FROM alertVariable WHERE AlertGroupId IS NULL OR AlertLevelId IS NULL"
            ).fetchone()[0]
            if bad_alarms:
                raise ValueError("alertVariable 存在 AlertGroupId/AlertLevelId 为 NULL 的记录（海为报警变量管理器将无法显示，必须为空字符串 ''）。")
            out["plc"] = {
                "devices": [dict(r) for r in conn.execute(
                    "SELECT ID,Name,DevType,DevLine,ChannelType,TcpHost,TcpPort,ProductProtocol,Memo FROM device ORDER BY ID"
                )],
                "variables": [dict(r) for r in conn.execute(
                    "SELECT ID,DevId,Name,FullName,AddressName,AddressDesc,AddressStart,AddressBit,DataType,AddressReadWrite,Memo "
                    "FROM variable WHERE IFNULL(HwSys,0)<>1 AND Name NOT LIKE '_comm%' ORDER BY ID"
                )],
                "alarms": [dict(r) for r in conn.execute(
                    "SELECT ID,VarId,VarFullName,AlertConfigName,AlertContent,AlertCondition,AlertGroupId,AlertLevelId,Memo FROM alertVariable ORDER BY ID"
                )],
                "alertTexts": [dict(r) for r in conn.execute(
                    "SELECT ID,AlertID,VarID,VarFullName,Language,Content FROM ProjectAlertText ORDER BY ID"
                )],
                "boundSymbols": [dict(r) for r in conn.execute(
                    "SELECT WinId,SymbolName,Name,Hwkey,SymbolVariableUsing FROM ProjectSymbol "
                    "WHERE SymbolVariableUsing IS NOT NULL AND SymbolVariableUsing <> '' ORDER BY ID"
                )],
            }
            expected_text_rows = len(out["plc"]["alarms"]) * 2
            if len(out["plc"]["alertTexts"]) < expected_text_rows:
                raise ValueError("ProjectAlertText 缺少与 alertVariable 对应的 zh_0/single 报警文本记录。")
        return out


def build(request_file):
    request = json.loads(request_file.read_text(encoding="utf-8"))
    spec = request["spec"]
    prepare_spec(spec, Path(request["assets"]).resolve(strict=True))
    if sha256(REFERENCE.read_bytes()).hexdigest() != REFERENCE_SHA256:
        raise ValueError("海为原厂工程参考库校验失败。")
    entry = Path(request["projectFile"])
    staging = request_file.parent
    spec_file = staging / "checked-spec.json"
    plain = staging / "plain.sqlite"
    restored = staging / "restored.sqlite"
    spec_file.write_text(json.dumps(spec, ensure_ascii=False, allow_nan=False), encoding="utf-8")

    base, template = select_factory(spec["width"], spec["height"])
    ref = hwgen.Reference(str(REFERENCE))
    try:
        builder = hwgen.ProjectBuilder(ref, spec["width"], spec["height"], base_path=str(base))
        pages = hw_scene_spec.build(builder, str(spec_file))
        for page, page_spec in zip(pages, spec["pages"]):
            if page_spec.get("canvas"):
                page.canvas = page_spec["canvas"]
        hwgen.build_plain(builder, str(plain), spec["name"], str(REFERENCE), base_path=str(base))
    finally:
        ref.close()

    target_version = str(request.get("targetVersion") or "3.51.0.15").strip()
    if target_version not in ("3.51.0.15", "3.50.1.19"):
        raise ValueError(f"不支持的海为目标版本: {target_version}（支持 3.50.1.19 / 3.51.0.15）。")
    plc_config = request.get("plcConfig")
    allow_plc = bool(plc_config)

    with closing(sqlite3.connect(plain)) as db, db:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute("UPDATE project SET RemoteOperation=0, ModifyComputer='', CreateTime=?, ModifyTime=? WHERE ID=1", (stamp,stamp))
        db.execute("UPDATE haiwell SET ProjectCode=?, CreateDateTime=?, ModificationDateTime=?", (uuid4().hex,stamp,stamp))
        if target_version == "3.50.1.19":
            # Exact schema alignment with verified Haiwell Cloud Scada 3.50.1.19:
            # 1) haiwell version & DbSchemaCode (DbSchemaVersion2=3.0.199, UpdateVersion=120 match identically)
            db.execute(
                "UPDATE haiwell SET CloudScadaVersion='3.50.1.19', ModificationScadaVersion='3.50.1.19', "
                "DbSchemaCode='4bf658d92f35a1b86ce7cf914a61a725'"
            )
            # 2) Rebuild empty peripheral table without 3.51-only WorkStation column & copy promptLang_0/1 from 3.50 reference
            with closing(sqlite3.connect(REFERENCE)) as ref_db:
                periph_ddl = ref_db.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='peripheral'"
                ).fetchone()[0]
                db.execute('DROP TABLE IF EXISTS "peripheral"')
                db.execute(periph_ddl)
                hwgen.ensure_runtime_tables(db.cursor(), [ref_db])
        if allow_plc:
            plc_inject.apply_plc_config(db, plc_config)
    inspect_skins = any(item.get("pixel_ratio")==2 or item.get("transparent_face") or item["kind"]=="instrument"
                        for page in spec["pages"] for item in page["elements"])
    authored = inspect_database(plain, inspect_skins, expected_version=target_version, allow_plc=allow_plc)
    project = authored["project"]
    width, height = spec["width"], spec["height"]
    if (project["Width"], project["Height"], project["ScreenSize"]) != (width, height, f"{width}x{height}"):
        raise ValueError("海为工程回读的分辨率与输入不一致。")
    if [page["name"] for page in authored["pages"]] != [page["name"] for page in spec["pages"]]:
        raise ValueError("海为工程画面列表与输入不一致。")
    for page_spec, page in zip(spec["pages"], authored["pages"]):
        if (page["width"], page["height"]) != (page_spec["width"], page_spec["height"]):
            raise ValueError(f"海为画面「{page['name']}」回读的尺寸与输入不一致。")
        requested = [item.get("mode") for item in page_spec["elements"] if item["kind"] in ("alarm", "alarmtable")]
        written = [control["alarmModes"] for control in page["controls"] if control["type"] == "HWAlarmTableControlNew"]
        if any(requested) and (len(written) != len(requested) or any(
                mode and actual != [mode] for mode, actual in zip(requested, written))):
            raise ValueError("海为报警表回读的模式与输入不一致。")
    hwgen.crypt("enc", str(plain), str(entry))
    if not hwgen.is_encrypted_head(hwgen.head_of(entry)):
        raise ValueError("海为导出文件缺少原生加密容器头。")
    hwgen.crypt("dec", str(entry), str(restored))
    readback = inspect_database(restored, inspect_skins, expected_version=target_version, allow_plc=allow_plc)
    if readback != authored:
        raise ValueError("海为工程解包回读与写入的画面、控件或引用不一致。")

    for page in readback["pages"]:
        del page["documents"]
        for control in page["controls"]:
            del control["props"]
    result = {"pages": readback["pages"], "controlCount": sum(len(page["controls"]) for page in readback["pages"]),
            "factoryTemplate": {**template, "model": project["HMIOrPC"]}, "versionMetadata": readback["version"],
            "projectSize": {"width": width, "height": height, "screenSize": readback["project"]["ScreenSize"]},
            "structuralAudit": readback["audit"], "unbound": not allow_plc, "roundtripVerified": True,
            "editorCompile": "unverified", "simulation": "unverified",
            "startupPageId": readback["project"]["StartWindowId"], "pictureCount": len(readback["pictures"])}
    if allow_plc:
        result["plcReadback"] = readback["plc"]
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(build(Path(sys.argv[1]).resolve(strict=True)), ensure_ascii=False))
    except TimeoutExpired:
        raise SystemExit("海为工程原生打包或回读超时。") from None
    except (KeyError, TypeError, ValueError, OSError, sqlite3.Error, hwgen.GenError) as error:
        raise SystemExit(str(error)) from None
