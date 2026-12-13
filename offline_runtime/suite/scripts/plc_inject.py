# -*- coding: utf-8 -*-
"""Offline PLC device, variable, and alarm configuration injector for Haiwell .hwdev.

Follows the exact row structures verified from Haiwell Cloud Scada Designer 3.50.1.19
projects for Siemens S7-200 SMART (Siemens.S7-200.TCP / S7COMM_TCP).
"""
from __future__ import annotations

import json
import re
import sqlite3

import audit_project
import hwgen

_BIT_ADDR_RE = re.compile(r"^([IQMV])(\d+)\.([0-7])$", re.I)

# Verified S7-200 SMART TCP register descriptors from Haiwell 3.50.1.19
_S7_200_BIT_AREAS = {
    "I": {"DevAddressType": 0, "DevAddressEnd": 31, "AddressReadWrite": "r"},
    "Q": {"DevAddressType": 3, "DevAddressEnd": 31, "AddressReadWrite": "rw"},
    "M": {"DevAddressType": 6, "DevAddressEnd": 31, "AddressReadWrite": "rw"},
    "V": {"DevAddressType": 10, "DevAddressEnd": 20479, "AddressReadWrite": "rw"},
}

_DEFAULT_ALERT_ACTION = {
    "Trigger": {
        "EnableExecuteTask": False,
        "TaskId": None,
        "TaskName": None,
        "TaskPosition": 2,
        "EnableNotifyWordVariable": False,
        "WordSetValue": None,
        "WordVairiable": None,
        "WordVairiableVarFullName": None,
        "EnableNotifyBitVariable": False,
        "BitSetValue": None,
        "BitVairiable": None,
        "BitVairiableVarFullName": None,
        "EnableScreenOperation": False,
        "FunctionValue": None,
        "ScreenId": None,
        "ScreenName": None,
        "ScreenLocation": None,
        "ScreenLocationX": 0,
        "ScreenLocationY": 0,
        "ExecuteMode": "0",
        "TimeInterval": 1,
    },
    "Confirm": {"TaskPosition": 2},
    "Recovery": {"TaskPosition": 2},
}


def _table_cols(cur: sqlite3.Cursor, table: str) -> set[str]:
    return {r[1] for r in cur.execute(f'PRAGMA table_info("{table}")')}


def _insert_row(cur: sqlite3.Cursor, table: str, data: dict) -> int:
    valid = _table_cols(cur, table)
    cols = [k for k in data if k in valid]
    qcols = ",".join(f'"{c}"' for c in cols)
    marks = ",".join("?" for _ in cols)
    cur.execute(f'INSERT INTO "{table}" ({qcols}) VALUES ({marks})', [data[c] for c in cols])
    return int(cur.lastrowid)


def _sanitize_var_name(name: str) -> str:
    """Keep Chinese/alphanumeric/underscore identifier safe for Haiwell variable parser."""
    cleaned = name.strip().replace("#", "号").replace(".", "_").replace(" ", "_")
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", "_", cleaned)
    return cleaned or "Var"


def _build_comm_vars(dev_id: int, dev_name: str, ip: str, port: int, slave: int) -> list[dict]:
    parts = [int(x) for x in ip.split(".")] if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", ip) else [192, 168, 2, 1]
    base_common = {
        "HwSys": None,
        "DevId": None,
        "DevAddressStart": 0,
        "DevAddressEnd": 1,
        "AddressHex": "10",
        "AddressLength": 1,
        "IsNumType": "0",
        "EngConvert": "0",
        "IsNeedCache": 0,
        "BcastEnabled": 0,
        "CollectionAlwaysEnabled": 0,
        "ClassifyId": "0",
        "DevRegistersDevId": str(dev_id),
        "MappingEnable": 0,
        "IsDynamicCreate": "0",
    }
    specs = [
        (45, 0, "_commStatus", "_", "BOOL", "r", "外部设备通讯状态", 0),
        (45, 1, "_commOperation", "_", "BOOL", "rw", "通讯控制", 0),
        (45, 2, "_commModify", "_", "BOOL", "rw", "确认参数修改", 0),
        (45, 3, "_commDatashows", "_", "BOOL", "rw", "历史数据查看报表数据显示: 0:设备掉线数据显示上一次数据,1:设备掉线数据显示为0", 0),
        (46, 0, "_commIP1", "__", "USHORT", "rw", f"当前设备IP地址高字1，例：{ip}中的 {parts[0]}", parts[0]),
        (46, 1, "_commIP2", "__", "USHORT", "rw", f"当前设备IP地址高字2，例：{ip}中的 {parts[1]}", parts[1]),
        (46, 2, "_commIP3", "__", "USHORT", "rw", f"当前设备IP地址高字3，例：{ip}中的 {parts[2]}", parts[2]),
        (46, 3, "_commIP4", "__", "USHORT", "rw", f"当前设备IP地址高字4，例：{ip}中的 {parts[3]}", parts[3]),
        (46, 5, "_commPort", "__", "USHORT", "rw", "当前设备通讯端口", port),
        (46, 6, "_commAddress", "__", "USHORT", "rw", "当前设备站号", slave),
    ]
    rows = []
    for addr_type, real_addr, vname, aname, dtype, rw, memo, save_val in specs:
        row = dict(base_common)
        row.update({
            "DevAddressType": addr_type,
            "DevRealAddress": real_addr,
            "Name": vname,
            "FullName": f"{dev_name}.{vname}",
            "AddressDesc": str(real_addr),
            "AddressName": aname,
            "AddressStart": real_addr,
            "AddressStartHex": str(real_addr),
            "DataType": dtype,
            "AddressReadWrite": rw,
            "Memo": memo,
            "SaveValue": save_val,
        })
        rows.append(row)
    return rows


def _upsert_svg_attr(head: str, name: str, value: str) -> str:
    esc_val = (
        str(value)
        .replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    pat = r'\b' + re.escape(name) + r'="[^"]*"'
    rep = f'{name}="{esc_val}"'
    if re.search(pat, head):
        return re.sub(pat, lambda _m: rep, head, count=1)
    # Insert right before closing '>'
    return head[:-1] + f" {rep}>"


def _bind_controls(conn: sqlite3.Connection, bindings_cfg: list[dict], inserted_vars: dict[str, dict]) -> list[dict]:
    """Bind specified screen controls (matched by page + bounds + optional type) to PLC variables."""
    if not bindings_cfg:
        return []
    cur = conn.cursor()
    cur.row_factory = sqlite3.Row
    pages_by_name = {
        r["Name"]: int(r["ID"])
        for r in cur.execute("SELECT ID, Name FROM window WHERE IFNULL(HwSys,0)<>1")
    }
    bound_records = []
    # Group bindings by page id to minimize XML rewrites
    by_page: dict[int, list[dict]] = {}
    for b in bindings_cfg:
        pname = str(b["page"]).strip()
        if pname not in pages_by_name:
            raise ValueError(f"控件绑定引用的画面不存在: {pname}")
        by_page.setdefault(pages_by_name[pname], []).append(b)

    for wid, items in by_page.items():
        row = cur.execute("SELECT Document, RuntimeDocument FROM windowDocument WHERE ID=?", (wid,)).fetchone()
        doc_xml, rt_xml = row["Document"] or "", row["RuntimeDocument"] or ""
        rt_boxes = {
            hwgen.attr(head, "hwkey"): (hwgen.attr(head, "sym-type"), audit_project.element_box(head, frag))
            for head, frag in hwgen.all_g_fragments(rt_xml)
        }
        doc_heads = {hwgen.attr(head, "hwkey"): head for head, _ in hwgen.all_g_fragments(doc_xml)}
        rt_heads = {hwgen.attr(head, "hwkey"): head for head, _ in hwgen.all_g_fragments(rt_xml)}

        for b in items:
            ref = str(b.get("variable") or b.get("address") or "").strip()
            var = inserted_vars.get(ref.upper()) or inserted_vars.get(ref)
            if not var:
                raise ValueError(f"控件绑定引用的变量不存在: {ref}")
            prop = str(b.get("prop") or "RdVar").strip()
            expected_type = b.get("type") or "BitLamp"
            bx, by, bw, bh = [float(v) for v in b["bounds"]]

            matched_key = None
            for hk, (stype, box) in rt_boxes.items():
                if expected_type and stype != expected_type:
                    continue
                if not box:
                    continue
                l, t, r, bot = box
                if (
                    abs(l - bx) <= 2.5
                    and abs(t - by) <= 2.5
                    and abs((r - l) - bw) <= 2.5
                    and abs((bot - t) - bh) <= 2.5
                ):
                    matched_key = hk
                    break
            if not matched_key:
                raise ValueError(
                    f"在画面「{b['page']}」未找到位置为 {b['bounds']} 的 {expected_type} 控件用于绑定 {var['address']}。"
                )

            for xml_src, heads_map, is_doc in ((doc_xml, doc_heads, True), (rt_xml, rt_heads, False)):
                old_head = heads_map[matched_key]
                new_head = _upsert_svg_attr(old_head, prop, var["fullName"])
                new_head = _upsert_svg_attr(new_head, f"{prop}-UseAddr", "false")
                new_head = _upsert_svg_attr(new_head, f"{prop}-id", str(var["id"]))
                if is_doc:
                    doc_xml = doc_xml.replace(old_head, new_head, 1)
                    doc_heads[matched_key] = new_head
                else:
                    rt_xml = rt_xml.replace(old_head, new_head, 1)
                    rt_heads[matched_key] = new_head

            row_u = cur.execute(
                "SELECT SymbolVariableUsing FROM ProjectSymbol WHERE Hwkey=? AND CAST(WinId AS INTEGER)=?",
                (matched_key, wid),
            ).fetchone()
            existing_using = []
            if row_u and row_u[0]:
                try:
                    parsed = json.loads(row_u[0])
                    if isinstance(parsed, list):
                        existing_using = [x for x in parsed if isinstance(x, dict) and x.get("PropName") != f"{prop}-id"]
                except Exception:
                    existing_using = []
            existing_using.append(
                {"PropName": f"{prop}-id", "VariableID": var["id"], "IsCollection": False, "VariableList": []}
            )
            using_json = json.dumps(
                existing_using,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            cur.execute(
                "UPDATE ProjectSymbol SET SymbolVariableUsing=? WHERE Hwkey=? AND CAST(WinId AS INTEGER)=?",
                (using_json, matched_key, wid),
            )
            bound_records.append({
                "page": b["page"],
                "hwkey": matched_key,
                "type": expected_type,
                "prop": prop,
                "varId": var["id"],
                "varFullName": var["fullName"],
                "address": var["address"],
            })

        cur.execute(
            "UPDATE windowDocument SET Document=?, RuntimeDocument=? WHERE ID=?",
            (doc_xml, rt_xml, wid),
        )
    return bound_records


def apply_plc_config(conn: sqlite3.Connection, plc_config: dict) -> dict:
    """Inject verified S7-200 SMART device, variables, and alertVariable/ProjectAlertText rows."""
    cur = conn.cursor()
    dev_cfg = plc_config.get("device") or {}
    dev_name = str(dev_cfg.get("name") or "西门子S7_200CN_SMART_1").strip()
    tcp_host = str(dev_cfg.get("ip") or "192.168.2.1").strip()
    tcp_port = int(dev_cfg.get("port") or 102)
    slave = int(dev_cfg.get("station") or 1)
    memo = str(dev_cfg.get("memo") or "西门子200SMART-SR60").strip()

    # 1. Insert Siemens S7-200 SMART TCP device (verified 3.50.1.19 structure)
    dev_row = {
        "HwSys": 0,
        "Name": dev_name,
        "DevType": "S7-200",
        "Memo": memo,
        "OrderId": 0,
        "DevLine": "Siemens.S7-200.TCP",
        "DevFileName": r"PLC\Siemens.S7-200.TCP",
        "ChannelType": "TCP",
        "IsDynamicDevice": "0",
        "ComPort": "COM1",
        "ComDevNumber": 2,
        "ComDevNumberLocal": 1,
        "CommType": "RS-232",
        "ComProtocol": "PPI",
        "NewComProtocol": "PPI",
        "ComBaudrate": "9600",
        "ComDatabits": "8",
        "ComParity": "Even",
        "ComStopbits": "1",
        "ComHandshake": "None",
        "TcpProtocol": "S7COMM_TCP",
        "TcpHost": tcp_host,
        "TcpPort": tcp_port,
        "TcpDevNumber": slave,
        "TcpDevSlot": 0,
        "ADSPort": 801,
        "LocalAMSNetID": "192.168.1.111.1.1",
        "RemotoAMSNetID": "192.168.1.111.1.1",
        "UserInfo": "0",
        "OpcHost": "",
        "OpcName": "",
        "Priority": 0,
        "Interval": 300,
        "Interval_H": 50,
        "Interval_L": 1000,
        "Timeout": 300,
        "InitErrorCount": 1,
        "TryCommCount": 3,
        "TryIntervalSecond": 2000,
        "TryCollectionCount": 3,
        "TryConnCount": 0,
        "MaxTryMinute": 0,
        "ReConnWrite": 0,
        "HighLowSwitch": "BADC",
        "BlockLength": 10,
        "RealAddressBase": "0",
        "IntervalOfComm": 0,
        "BatchWrite": "0",
        "DelayedSending": 0,
        "SearchEnabled": 1,
        "PeneType": "RS-232",
        "PeneDevNumber": 1,
        "PeneBaudrate": "19200",
        "PeneProtocol": "Modbus",
        "PeneParity": "None",
        "PeneDatabits": "8",
        "PeneHandshake": "None",
        "PeneStopbits": "2",
        "BcastEnabled": "0",
        "BcastNumber": 255,
        "BcastWriteInterval": 0,
        "SynPLCTimeEnabled": 0,
        "SynPLCTimeInterval": 1,
        "RealSynPLCTimeEnabled": 0,
        "PLCType": "H",
        "ClassifyId": 0,
        "Disable": 0,
        "ProductProtocol": "S7COMM",
        "isFromSearching": "0",
        "IsInvalid": "0",
    }
    dev_id = _insert_row(cur, "device", dev_row)

    # 2. Insert standard device _comm* variables
    for crow in _build_comm_vars(dev_id, dev_name, tcp_host, tcp_port, slave):
        _insert_row(cur, "variable", crow)

    # 3. Insert user PLC variables
    inserted_vars: dict[str, dict] = {}
    var_list = []
    for order_idx, item in enumerate(plc_config.get("variables") or []):
        addr_raw = str(item["address"]).strip().upper()
        m = _BIT_ADDR_RE.fullmatch(addr_raw)
        if not m:
            raise ValueError(f"当前仅支持西门子 S7-200 SMART 位地址 (I/Q/M/V<字节>.<位>)，收到: {addr_raw}")
        area, byte_s, bit_s = m.group(1), int(m.group(2)), m.group(3)
        area_meta = _S7_200_BIT_AREAS[area]
        raw_name = str(item.get("name") or addr_raw).strip()
        safe_name = _sanitize_var_name(raw_name)
        full_name = f"{dev_name}.{safe_name}"
        v_memo = str(item.get("memo") or f"{addr_raw} {raw_name}").strip()

        vrow = {
            "HwSys": 0,
            "DevId": dev_id,
            "DevAddressStart": 0,
            "DevAddressEnd": area_meta["DevAddressEnd"],
            "DevAddressType": area_meta["DevAddressType"],
            "DevRealAddress": byte_s,
            "Name": safe_name,
            "FullName": full_name,
            "AddressDesc": f"{area}{byte_s}",
            "AddressName": area,
            "ParameterType": "BYTE",
            "AddressHex": "10",
            "AddressStart": byte_s,
            "AddressStartHex": str(byte_s),
            "AddressBit": bit_s,
            "AddressLength": 1,
            "IsNumType": "0",
            "DataType": "BOOL",
            "StringLength": 0,
            "AddressReadWrite": str(item.get("rw") or area_meta["AddressReadWrite"]),
            "UserInterval": 0,
            "Interval": 0,
            "IntervalType": "",
            "InitValue": "",
            "OrderId": order_idx,
            "Memo": v_memo,
            "SaveValue": 0,
            "RandMake": 0,
            "Disable": 0,
            "IndexId": 0,
            "DataId": 0,
            "DataGroupId": 0,
            "TerminalIndex": 0,
            "IsNeedCache": 0,
            "BcastEnabled": 0,
            "CollectionAlwaysEnabled": 0,
            "ClassifyId": "0",
            "MappingEnable": 0,
            "IsInvalid": 0,
        }
        vid = _insert_row(cur, "variable", vrow)
        rec = {
            "id": vid,
            "address": addr_raw,
            "name": safe_name,
            "rawName": raw_name,
            "fullName": full_name,
            "dataType": "BOOL",
            "memo": v_memo,
        }
        inserted_vars[addr_raw] = rec
        inserted_vars[safe_name] = rec
        inserted_vars[raw_name] = rec
        var_list.append(rec)

    # 4. Insert alarm configurations (alertVariable + ProjectAlertText + allAlertSetting)
    alarms_cfg = plc_config.get("alarms") or []
    alarm_list = []
    if alarms_cfg:
        cur.execute(
            "UPDATE allAlertSetting SET EnableAlertRecord=1, EnableRecordTypeByAlert=1, EnableRecordTypeByRecover=1 WHERE ID=1"
        )
        for idx, alm in enumerate(alarms_cfg, start=1):
            ref = str(alm.get("variable") or alm.get("address") or "").strip()
            target = inserted_vars.get(ref.upper()) or inserted_vars.get(ref)
            if not target:
                raise ValueError(f"报警项引用了未定义的变量或地址: {ref}")
            trigger_val = alm.get("trigger", 1)
            cond_str = "on" if str(trigger_val).lower() in ("1", "true", "on") else "off"
            alert_text = str(alm.get("text") or target["rawName"]).strip()
            recover_text = str(alm.get("recoverText") or "").strip()
            config_name = str(alm.get("configName") or f"报警_{idx}")

            cond_json = json.dumps(
                {
                    "Condition": cond_str,
                    "AlertText": alert_text,
                    "Recover": bool(recover_text),
                    "RecoverText": recover_text,
                    "IsAlertContentUseVar": False,
                    "AlertContentVarId": "0",
                },
                ensure_ascii=False,
                indent=2,
            ).replace("\n", "\r\n")
            action_json = json.dumps(_DEFAULT_ALERT_ACTION, ensure_ascii=False, indent=2).replace("\n", "\r\n")

            arow = {
                "HwSys": 0,
                "VarId": target["id"],
                "VarFullName": target["fullName"],
                "AlertContent": f"{alert_text};",
                "AlertGroupId": "" if alm.get("groupId") is None else str(alm.get("groupId")),
                "AlertLevelId": "" if alm.get("levelId") is None else str(alm.get("levelId")),
                "Memo": str(alm.get("memo") or f"{target['address']}={1 if cond_str == 'on' else 0}报警"),
                "EnableHwCloudAlert": 0,
                "EnableHwCloudRecover": 0,
                "EnableLargeScreenAlert": 0,
                "EnableLargeScreenRecover": 0,
                "AlarmScreenPush": 0,
                "NeedUpload": 0,
                "AlertCondition": cond_json,
                "AlertAction": action_json,
                "AlertConfigName": config_name,
            }
            aid = _insert_row(cur, "alertVariable", arow)

            text_content = json.dumps(
                {"Alerttext": alert_text, "Recovertext": recover_text},
                ensure_ascii=False,
                indent=2,
            ).replace("\n", "\r\n")
            for lang in ("zh_0", "single"):
                _insert_row(
                    cur,
                    "ProjectAlertText",
                    {
                        "AlertTableName": "alertVariable",
                        "AlertID": str(aid),
                        "VarID": str(target["id"]),
                        "VarFullName": target["fullName"],
                        "Language": lang,
                        "Content": text_content,
                    },
                )
            alarm_list.append({
                "id": aid,
                "configName": config_name,
                "address": target["address"],
                "varFullName": target["fullName"],
                "condition": cond_str,
                "alertText": alert_text,
            })

    # 5. Bind specified screen controls (e.g., yellow fault BitLamp -> I0.2 / I0.5)
    bound_list = _bind_controls(conn, plc_config.get("bindings") or [], inserted_vars)

    return {
        "device": {"id": dev_id, "name": dev_name, "type": "S7-200", "line": "Siemens.S7-200.TCP", "ip": tcp_host, "port": tcp_port, "memo": memo},
        "variables": var_list,
        "alarms": alarm_list,
        "bindings": bound_list,
    }
