"""Compose an offline Cursor 9 from the workbench's captured native sample."""
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import sys
from xml.etree import ElementTree

import hwgen
from hw_controls import _set_root_box

CLIPBOARD_RUNTIME = Path(__file__).resolve().parents[2] / "clipboard_compat"
sys.path.insert(0, str(CLIPBOARD_RUNTIME / "scripts"))
from control_factory import adapt_cursor9, split_top_groups
from svgdata_codec import decode
from skinned_instrument import make_instrument


def add_instrument(builder, page, element):
    filename = CLIPBOARD_RUNTIME / "assets" / "templates" / "cursor9.svgdata.bin"
    _, groups = split_top_groups(decode(filename.read_bytes())["svg"])
    serial, position = builder._next_ids("HWIstrument1", page.index)
    name = f"HWIstrument1_{position}"
    x,y,w,h = (element[k] for k in ("x","y","w","h"))
    fragment, symbol = make_instrument(dict(element,id=name,rect=[x,y,x+w,y+h]),f"{name}_{serial}",groups[0]["fragment"],False)
    page.fragments.append(_set_root_box(fragment,x,y,w,h))
    page.symbols.append(dict(symbol, WinId=str(page.index)))


@lru_cache(maxsize=1)
def _template():
    filename = CLIPBOARD_RUNTIME / "assets" / "templates" / "cursor9.svgdata.bin"
    _, groups = split_top_groups(decode(filename.read_bytes())["svg"])
    if len(groups) != 1 or groups[0]["type"] != "HWCursor12":
        raise ValueError("游标9样本缺少原生控件。")
    sample = groups[0]
    root = ElementTree.fromstring(sample["fragment"])
    data = root.find("{*}symdata")
    if data is None:
        raise ValueError("游标9样本缺少原生记录。")
    catalog = json.loads(data.text)
    cached = json.loads(root.get("symCache"))
    symbol = catalog["Symbol"]
    if (symbol != cached["ProjectSymbol"] or symbol["Hwkey"] != sample["hwkey"]
            or symbol["Name"] != "HWCursor12" or not sample["id"].startswith("Cursor12_")
            or symbol["StateCount"] != 0 or catalog["ListSymbolText"] or cached["DicSymText"]):
        raise ValueError("游标9样本的原生记录与图层不一致。")
    # The clipboard includes records inline. An offline project stores those
    # records in SQLite tables, where the designer rebuilds the clipboard cache.
    fragment = hwgen.drop_attr(sample["fragment"], "symCache")
    fragment = re.sub(r"<symdata\b[^>]*>.*?</symdata>", "", fragment, count=1, flags=re.S)
    return sample["id"], sample["hwkey"], fragment, symbol


def add_cursor9(builder, page, element):
    x, y, width, height = (float(element[key]) for key in ("x", "y", "w", "h"))
    if not all(math.isfinite(value) for value in (x, y, width, height)) or min(width, height) <= 0:
        raise ValueError("游标9位置与尺寸无效。")
    old_id, old_key, donor, symbol = _template()
    serial, position = builder._next_ids("HWCursor12", page.index)
    name = f"Cursor12_{position}"
    key = f"{name}_{serial}"
    fragment = donor.replace(f'id="{old_id}"', f'id="{name}"', 1)
    fragment = fragment.replace(f'hwkey="{old_key}"', f'hwkey="{key}"', 1)
    fragment = fragment.replace(f'id="{old_key}"', f'id="{key}"', 1)
    fragment, _ = adapt_cursor9(fragment, element, (x, y, x + width, y + height))
    # Clipboard placement rounds to whole pixels; offline designs retain the authored coordinates.
    transform = f'matrix(1,0,0,1,{hwgen.fmt(x)},{hwgen.fmt(y)})'
    fragment = re.sub(r'transform="[^"]*"', f'transform="{transform}"', fragment, count=1)
    page.fragments.append(_set_root_box(fragment, x, y, width, height))
    page.symbols.append(dict(symbol, SymbolName=name, Hwkey=key, WinId=str(page.index), SymbolVariableUsing=None))
