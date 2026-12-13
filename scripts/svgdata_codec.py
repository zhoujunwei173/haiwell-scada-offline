# -*- coding: utf-8 -*-
"""Haiwell Cloud Scada Designer ``svgdata`` clipboard codec.

Binary layout, recomputed from all 37 real captures on 2026-11-08 (not
inherited from an earlier report)::

    38 B FIXED_HEADER
    variable-length .NET 7-bit encoded length of the UTF-8 JSON body
    UTF-8 JSON  {"Id":"<guid>","Text":"<svg ...>...</svg>"}
    1 B 0x0b

Observed facts: one single 38-byte fixed header across 37/37 captures;
trailing byte always 0x0b; prefix length 2 or 3 bytes; prefix value equals
the JSON UTF-8 byte length in 37/37 captures; registered format IDs were
49758 and 49829 in different sessions -- therefore the format MUST be
resolved by the *name* ``svgdata``, never by a hardcoded numeric ID.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

FIXED_HEADER = bytes.fromhex(
    "96a79efd133b7043a67956106bb288fb0001000000"
    "ffffffff01000000000000000601000000"
)
assert len(FIXED_HEADER) == 38, "fixed header must be exactly 38 bytes"

TAIL = b"\x0b"
ENVELOPE_MARKER = b'{"Id"'
FORMAT_NAME = "svgdata"
MAX_SIZE = 16 * 1024 * 1024

__all__ = [
    "FIXED_HEADER", "TAIL", "FORMAT_NAME", "MAX_SIZE",
    "encode_7bit", "decode_7bit", "encode", "decode", "round_trip",
    "envelope_bytes", "svg_from_bytes",
]


def encode_7bit(value: int) -> bytes:
    """.NET BinaryWriter Write7BitEncodedInt: low group first, high bit set
    on every group except the last."""
    if not isinstance(value, int) or value < 0:
        raise ValueError("length must be a non-negative integer")
    out = bytearray()
    while True:
        group = value & 0x7F
        value >>= 7
        out.append(group | 0x80 if value else group)
        if not value:
            return bytes(out)


def decode_7bit(raw: bytes, pos: int):
    """Return (value, position_after_prefix)."""
    value = shift = 0
    while pos < len(raw):
        byte = raw[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return value, pos
        shift += 7
        if shift > 35:
            raise ValueError("7-bit length prefix exceeds 5 groups")
    raise ValueError("truncated 7-bit length prefix")


def envelope_bytes(envelope: dict) -> bytes:
    """Serialize the envelope exactly as Haiwell does (compact, UTF-8)."""
    if not isinstance(envelope, dict) or set(envelope) != {"Id", "Text"}:
        raise ValueError("envelope must contain exactly Id and Text")
    if not isinstance(envelope["Id"], str) or not isinstance(envelope["Text"], str):
        raise ValueError("Id and Text must be strings")
    if not envelope["Text"].lstrip().startswith("<svg"):
        raise ValueError("Text must be an SVG control tree")
    return json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def encode(envelope: dict) -> bytes:
    body = envelope_bytes(envelope)
    payload = FIXED_HEADER + encode_7bit(len(body)) + body + TAIL
    if not 0 < len(payload) <= MAX_SIZE:
        raise ValueError("payload size out of bounds")
    return payload


def decode(raw: bytes) -> dict:
    """Validate every field of the binary shell and return its parts."""
    if not isinstance(raw, (bytes, bytearray)):
        raise TypeError("raw must be bytes")
    raw = bytes(raw)
    start = raw.find(ENVELOPE_MARKER)
    if start < 0:
        raise ValueError("JSON envelope marker not found")
    if not raw.startswith(FIXED_HEADER):
        raise ValueError("fixed header does not match the captured 38-byte header")
    length, pos = decode_7bit(raw, len(FIXED_HEADER))
    if pos != start:
        raise ValueError("length prefix does not end at the JSON envelope")
    text = raw[start:].decode("utf-8")
    envelope, end = json.JSONDecoder().raw_decode(text)
    json_bytes = len(text[:end].encode("utf-8"))
    if length != json_bytes:
        raise ValueError("length prefix (%d) != JSON UTF-8 length (%d)" % (length, json_bytes))
    suffix = raw[start + json_bytes:]
    if suffix != TAIL:
        raise ValueError("unexpected trailing bytes: %s" % suffix.hex())
    if set(envelope) != {"Id", "Text"}:
        raise ValueError("unexpected envelope keys: %s" % sorted(envelope))
    return {
        "envelope": envelope,
        "svg": envelope["Text"],
        "fixed_header": FIXED_HEADER,
        "fixed_header_bytes": len(FIXED_HEADER),
        "prefix_bytes": pos - len(FIXED_HEADER),
        "length_prefix_value": length,
        "json_utf8_bytes": json_bytes,
        "suffix": suffix,
        "total_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def svg_from_bytes(raw: bytes) -> str:
    return decode(raw)["svg"]


def round_trip(raw: bytes) -> bool:
    """decode -> encode must reproduce the original bytes exactly."""
    return encode(decode(raw)["envelope"]) == bytes(raw)


def round_trip_file(path) -> bool:
    return round_trip(Path(path).read_bytes())
