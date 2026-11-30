"""High School Story: protobuf schemas and config decoding, no protobuf package needed.

The Android libHSS.so embeds its FileDescriptorProtos (full protobuf runtime). This module pulls them out,
turns them into a small message table, and decodes the game's .protobin files with it.

    python -I hss_proto.py schema <libHSS.so>                 -> prints every message/enum as .proto text
    python -I hss_proto.py dump <libHSS.so> <file> <Message>  -> JSON of the decoded message (to stdout)

First written as a research tool (2026-10-28, reference/Other Games/docs/HIGH_SCHOOL_STORY.md); hss.py reads the
config through it. Hollywood U's libHSS.so embeds the same schemas.
"""
import json
import re
import struct
import sys

# ---------------------------------------------------------------- wire format

def varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            return r, i


def fields(b):
    i, n = 0, len(b)
    while i < n:
        key, i = varint(b, i)
        fn, wt = key >> 3, key & 7
        if wt == 0:
            v, i = varint(b, i)
        elif wt == 1:
            v = b[i:i + 8]
            i += 8
        elif wt == 2:
            ln, i = varint(b, i)
            v = b[i:i + ln]
            i += ln
        elif wt == 5:
            v = b[i:i + 4]
            i += 4
        else:
            raise ValueError("wire type %d at %d" % (wt, i))
        if i > n:
            raise ValueError("overrun")
        yield fn, wt, v

# ---------------------------------------------------------------- descriptors

def parse_file_descriptor(b):
    """FileDescriptorProto -> dict(name, package, messages{full: [(num,name,label,type,type_name)]}, enums{full: {num:name}})."""
    out = {"name": "", "package": "", "messages": {}, "enums": {}}
    for fn, wt, v in fields(b):
        if fn == 1:
            out["name"] = v.decode()
        elif fn == 2:
            out["package"] = v.decode()
    pkg = "." + out["package"] if out["package"] else ""

    def enum(v, prefix):
        name, vals = "", {}
        for fn, wt, x in fields(v):
            if fn == 1:
                name = x.decode()
            elif fn == 2:
                en, num = "", 0
                for f2, w2, y in fields(x):
                    if f2 == 1:
                        en = y.decode()
                    elif f2 == 2:
                        num = y if y < 1 << 63 else y - (1 << 64)
                vals[num] = en
        out["enums"][prefix + "." + name] = vals

    def message(v, prefix):
        name, flds = "", []
        nested, enums = [], []
        for fn, wt, x in fields(v):
            if fn == 1:
                name = x.decode()
            elif fn == 2:
                f = {"name": "", "number": 0, "label": 1, "type": 0, "type_name": ""}
                for f2, w2, y in fields(x):
                    if f2 == 1:
                        f["name"] = y.decode()
                    elif f2 == 3:
                        f["number"] = y
                    elif f2 == 4:
                        f["label"] = y
                    elif f2 == 5:
                        f["type"] = y
                    elif f2 == 6:
                        f["type_name"] = y.decode()
                    elif f2 == 7:
                        f["default"] = y.decode()
                flds.append(f)
            elif fn == 3:
                nested.append(x)
            elif fn == 4:
                enums.append(x)
        full = prefix + "." + name
        out["messages"][full] = flds
        for x in nested:
            message(x, full)
        for x in enums:
            enum(x, full)

    for fn, wt, v in fields(b):
        if fn == 4:
            message(v, pkg)
        elif fn == 5:
            enum(v, pkg)
    return out


def load_schema(so_path):
    data = open(so_path, "rb").read()
    msgs, enums, files = {}, {}, []
    for m in re.finditer(rb"\x0a(.)([A-Za-z]+\.proto)\x12", data):
        if m.group(1)[0] != len(m.group(2)):
            continue
        # grow the slice until it stops parsing; descriptors are followed by other data
        start = m.start()
        best = None
        hi = start + 2
        # walk top-level fields manually so we stop at the first invalid key
        i = start
        try:
            while True:
                key, j = varint(data, i)
                fn, wt = key >> 3, key & 7
                if fn == 0 or fn > 12 or wt not in (0, 2):
                    break
                if wt == 0:
                    _, j = varint(data, j)
                else:
                    ln, j = varint(data, j)
                    j += ln
                i = j
                best = i
        except IndexError:
            pass
        fd = parse_file_descriptor(data[start:best])
        files.append(fd["name"])
        msgs.update(fd["messages"])
        enums.update(fd["enums"])
    return files, msgs, enums

# ---------------------------------------------------------------- decoding

TYPE = {1: "double", 2: "float", 3: "int64", 4: "uint64", 5: "int32", 6: "fixed64", 7: "fixed32", 8: "bool",
        9: "string", 10: "group", 11: "message", 12: "bytes", 13: "uint32", 14: "enum", 15: "sfixed32",
        16: "sfixed64", 17: "sint32", 18: "sint64"}


def decode(b, full, msgs, enums):
    spec = {f["number"]: f for f in msgs.get(full, [])}
    out = {}
    for fn, wt, v in fields(b):
        f = spec.get(fn)
        if f is None:
            key, val = "_%d" % fn, (v.hex() if isinstance(v, (bytes, bytearray)) else v)
        else:
            key, t = f["name"], f["type"]
            if t == 11:
                val = decode(v, f["type_name"], msgs, enums)
            elif t == 9:
                val = v.decode("utf-8", "replace")
            elif t == 12:
                val = v.hex()
            elif t == 14:
                if wt == 2:  # packed
                    val, i = [], 0
                    while i < len(v):
                        x, i = varint(v, i)
                        val.append(enums.get(f["type_name"], {}).get(x, x))
                    out.setdefault(key, []).extend(val)
                    continue
                val = enums.get(f["type_name"], {}).get(v, v)
            elif t == 8:
                val = bool(v)
            elif t == 2:
                val = struct.unpack("<f", v)[0]
            elif t == 1:
                val = struct.unpack("<d", v)[0]
            elif t in (5, 3) and wt == 0:
                val = v if v < 1 << 63 else v - (1 << 64)
            elif t in (17, 18):
                val = (v >> 1) ^ -(v & 1)
            elif wt == 2 and t in (5, 13, 3, 4):  # packed ints
                val, i = [], 0
                while i < len(v):
                    x, i = varint(v, i)
                    val.append(x)
                out.setdefault(key, []).extend(val)
                continue
            else:
                val = v
            if f["label"] != 3:
                out[key] = val
                continue
        out.setdefault(key, []).append(val)
    return out


def print_schema(files, msgs, enums):
    lab = {1: "optional", 2: "required", 3: "repeated"}
    print("// files:", ", ".join(files))
    for name in sorted(enums):
        print("enum %s {" % name)
        for n, v in sorted(enums[name].items()):
            print("  %s = %d;" % (v, n))
        print("}")
    for name in sorted(msgs):
        print("message %s {" % name)
        for f in msgs[name]:
            t = f["type_name"] or TYPE.get(f["type"], f["type"])
            print("  %s %s %s = %d;" % (lab.get(f["label"]), t, f["name"], f["number"]))
        print("}")


if __name__ == "__main__":
    files, msgs, enums = load_schema(sys.argv[2])
    if sys.argv[1] == "schema":
        print_schema(files, msgs, enums)
    elif sys.argv[1] == "dump":
        full = sys.argv[4] if sys.argv[4].startswith(".") else "." + sys.argv[4]
        obj = decode(open(sys.argv[3], "rb").read(), full, msgs, enums)
        json.dump(obj, sys.stdout, indent=1, ensure_ascii=False)
