"""Haiwell Instrument 1 with a transparent, independently placed needle.

The installed instrument drives the line with localid "zhizhen" by rotating
it about (100,100). Its zero-angle line points down. Keep that native frame
inside the authored dial transform so the editor and runtime share a pivot.
"""
import json
import math
from xml.etree import ElementTree as ET


def make_instrument(component, key, donor, clipboard):
    geometry = component["needle"]
    px, py = map(float, geometry["pivot"])
    lx, ly = float(geometry["lengthX"]), float(geometry["lengthY"])
    start, end = float(geometry["startAngle"]), float(geometry["endAngle"])
    low, high = float(component["min"]), float(component["max"])
    if (not all(math.isfinite(v) for v in (px,py,lx,ly,start,end,low,high))
            or min(lx,ly) <= 0 or high <= low or not 0 < end-start <= 360):
        raise ValueError("海为仪表的量程、指针长度或扫描角度无效。")
    ident = component["id"]
    x, y, right, bottom = component["rect"]
    root = ET.Element("g", {"transform":f"matrix(1,0,0,1,{x:g},{y:g})", "sym-type":"HWIstrument1",
        "hw-PowerTime":"10", "v":"0.1", "id":ident, "hwkey":key, "HWNumVar":"", "HWPoints":"0",
        "HwLimit":"num", "HWMaxValue":f"{high:g}", "HWMinValue":f"{low:g}", "MaxVar":"", "MinVar":"",
        "HWBigNum":"10", "HWSmallNum":"5", "HWZhizhen":"30", "HWKKJD":f"{360-end+start:g}",
        "HWQSJD":"0", "HWKDQSJD":f"{(360-end+start)/2:g}", "HWJBZ":"70", "HWNumberColor":"black",
        "HWLineColor":"black", "HWAbnormalColor":"red"})
    ET.SubElement(root,"hwsymbol", {"id":key,"name":"HWIstrument1","newsym":"true","ChangeToPicture":"true",
        "IsShowSafe":"false","IsShowRemoteControl":"false","IsShowShortcutKey":"false","title":"仪表1",
        "title-zh-cn":"仪表1","title-zh-tw":"儀錶1","title-en":"Instrument 1"})
    drawing = ET.SubElement(root, "g", {"sign":"svg"})
    ET.SubElement(drawing,"rect", {"width":f"{right-x:g}","height":f"{bottom-y:g}","fill":"none","stroke":"none"})
    main = ET.SubElement(drawing,"g", {"localid":"main", "transform":
        f"translate({px-x:g} {py-y:g}) scale({lx/60:.12g} {ly/60:.12g}) translate(-100 -100)"})
    # Hide the native scale even when the Designer repopulates the plate on reconfiguration.
    hidden = ET.SubElement(main,"g",{"opacity":"0"})
    ET.SubElement(hidden,"g",{"localid":"plate"})
    ET.SubElement(hidden,"textBlock",{"localid":"myshuzhi","x":"0","y":"0","width":"100","height":"20"})
    half_gap = (360-end+start)/2
    fixed = ET.SubElement(main,"g",{"transform":f"rotate({start-180-half_gap:g} 100 100)"})
    value = min(high,max(low,float(component.get("value",low))))
    angle = half_gap + (value-low)/(high-low)*(end-start)
    color = component.get("needleColor") or "#284153"
    ET.SubElement(fixed,"line",{"localid":"zhizhen","x1":"100","y1":"100","x2":"100","y2":"160",
        "stroke":color,"stroke-width":"2.8","stroke-linecap":"round","transform":f"rotate({angle:g} 100 100)"})
    ET.SubElement(main,"circle",{"cx":"100","cy":"100","r":"3.8","fill":color})
    catalog = json.loads(ET.fromstring(donor).find("{*}symdata").text)
    symbol = dict(catalog["Symbol"], SymbolName=ident, Name="HWIstrument1", Hwkey=key)
    if clipboard:
        cache = json.loads(ET.fromstring(donor).get("symCache"))
        cache["ProjectSymbol"] = catalog["Symbol"] = symbol
        root.set("symCache",json.dumps(cache,ensure_ascii=False,separators=(",",":")))
        ET.SubElement(root,"symdata").text = json.dumps(catalog,ensure_ascii=False,separators=(",",":"))
    return ET.tostring(root,encoding="unicode"), symbol
