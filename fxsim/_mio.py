"""Typed binary streams owned by one batch session."""
import math
import struct

from ._marray import Array, LIMIT, integer, need, scalar

FORMATS = {"double":"d","float64":"d","single":"f","float32":"f","int64":"q","uint64":"Q",
           "int32":"i","uint32":"I","int16":"h","uint16":"H","int8":"b","uint8":"B"}
ORDER = {"n":"=", "native":"=", "l":"<", "ieee-le":"<", "b":">", "ieee-be":">"}


def json_text(value):
    """Encode the compact scalar-struct, real matrix and ASCII text subset."""
    import json

    def encode(v):
        if isinstance(v, str):
            need(all(32 <= ord(c) < 127 and c != "/" for c in v), "jsonencode character range")
            return json.dumps(v, ensure_ascii=True)
        if isinstance(v, dict):
            return "{" + ",".join(encode(k) + ":" + encode(item) for k, item in v.items()) + "}"
        if isinstance(v, Array):
            need(v.kind in ("double", "logical"), "jsonencode array class")
            if not v.data:
                return "[]"
            def element(x):
                if v.kind == "logical":
                    return "true" if x else "false"
                need(isinstance(x, (int, float)), "jsonencode real values")
                return encode(float(x))
            if len(v.data) == 1:
                return element(v.data[0])
            def row(items):
                return "[" + ",".join(map(element, items)) + "]"
            if v.rows == 1 or v.cols == 1:
                return row(v.data)
            return "[" + ",".join(row(v.at(i, j) for j in range(v.cols)) for i in range(v.rows)) + "]"
        if isinstance(v, bool):
            return "true" if v else "false"
        need(isinstance(v, (int, float)) and math.isfinite(v), "jsonencode finite real")
        if v == 0:
            need(math.copysign(1, v) > 0, "jsonencode negative zero")
            return "0"
        need(1e-12 <= abs(v) < 1e15, "jsonencode numeric range")
        short = format(v, ".15g")
        text = short if float(short) == v else format(v, ".17g")
        mantissa, sep, exponent = text.partition("e")
        return mantissa + "E" + str(int(exponent)) if sep else text

    return encode(value)


def io_call(files, name, args, outputs):
    if name == "fopen":
        need(1 <= len(args) <= 3 and isinstance(args[0],str) and outputs in (1,2),name)
        mode=args[1] if len(args)>1 else "r"
        need(mode in ("r","rb","w","wb","a","ab"),"fopen mode")
        order=args[2] if len(args)>2 else "native"
        need(order in ORDER,name)
        try:
            stream=open(args[0],mode[0]+"b")
        except OSError as e:
            return (scalar(-1),str(e)) if outputs==2 else scalar(-1)
        key=max(files,default=2)+1
        files[key]=(stream,ORDER[order])
        return (scalar(key),"") if outputs==2 else scalar(key)
    if name=="fclose" and args==["all"]:
        need(outputs==1,name)
        for key in list(files):
            files[key][0].close()
            del files[key]
        return scalar(0)
    need(args,name,f"{name} requires an open file identifier.")
    key=integer(args[0])
    need(key in files,name,f"{name} received file identifier {key}, which is not open in this session.")
    stream,order=files[key]
    if name=="fclose":
        need(len(args)==1 and outputs==1,name)
        stream.close()
        del files[key]
        return scalar(0)
    if name=="fwrite":
        need(stream.writable() and 2<=len(args)<=5 and outputs==1,name)
        x=args[1]; precision=args[2] if len(args)>2 else "uint8"
        if isinstance(x, str):
            need(precision == "uint8" and x.isascii(), "fwrite character precision or range",
                 f"fwrite accepts character data as ASCII with uint8 precision. Received precision {precision!r}.")
            x = Array(1, len(x), tuple(map(ord, x)), "uint8")
        need(isinstance(x,Array) and isinstance(x.kind,str) and x.kind in (*FORMATS,"logical") and precision in FORMATS,name)
        need(len(args)<4 or integer(args[3])==0,name)
        if len(args)==5:
            need(args[4] in ORDER,name)
            order=ORDER[args[4]]
        code=FORMATS[precision]
        item=struct.Struct(order+code)
        result=bytearray(item.size*len(x.data))
        for i,v in enumerate(x.data):
            need(isinstance(v,(int,float)),name)
            if code not in ("f","d"):
                need(v==int(v),"fwrite integer conversion")
                v=int(v)
            try:item.pack_into(result,i*item.size,v)
            except (struct.error,OverflowError):need(False,"fwrite range")
        return scalar(stream.write(result)//item.size)
    need(stream.readable() and len(args)<=5 and outputs in (1,2),name)
    size=args[1] if len(args)>=2 and not isinstance(args[1],str) else scalar(math.inf)
    other=args[1:] if len(args)>=2 and isinstance(args[1],str) else args[2:]
    precision=other[0] if other else "uint8"
    need(len(other)<=3 and isinstance(precision,str) and (len(other)<2 or integer(other[1])==0),name)
    if len(other)==3:
        need(other[2] in ORDER,name)
        order=ORDER[other[2]]
    source,arrow,target=precision.partition("=>")
    if source.startswith("*"):
        need(not arrow,name)
        source=target=source[1:]
    elif not arrow:
        target="double"
    need(source in FORMATS and (target in (source,"double") or FORMATS.get(target)==FORMATS[source]),name)
    cls={"float32":"single","float64":"double"}.get(target,target)
    need(isinstance(size,Array) and size.kind=="double" and (len(size.data)==1 or (size.rows,size.cols)==(1,2)),name)
    def dimension(v):
        need(v==math.inf or math.isfinite(v) and v>=0 and int(v)==v,name)
        return int(v) if math.isfinite(v) else math.inf
    dims=[dimension(v) for v in size.data]
    matrix=len(dims)==2
    if matrix:
        need(dims[0]<=LIMIT,name)
    maximum=0 if 0 in dims else math.prod(dims)
    count=LIMIT+1 if maximum==math.inf else min(maximum,LIMIT+1)
    fmt=order+FORMATS[source]
    width=struct.calcsize(fmt)
    block=stream.read(count*width)
    actual,rem=divmod(len(block),width)
    need(not rem and actual<=LIMIT,name+" size or partial value")
    values=tuple(float(v) if cls=="double" else v for (v,) in struct.iter_unpack(fmt,block))
    if actual == 0:
        result = Array(0, 0, (), cls)
    elif matrix:
        rows=dims[0]
        need(actual and actual%rows==0 or maximum==0,name+" incomplete matrix")
        result=Array(rows,actual//rows,values,cls)
    else:
        result=Array(actual,1,values,cls)
    return (result,scalar(actual)) if outputs==2 else result


def typecast(x, target):
    allowed=("double","int8","uint8","int16","uint16","int32","uint32","int64","uint64")
    need(isinstance(x,Array) and x.kind in allowed and target in allowed,"typecast class")
    need(x.rows==1 or x.cols==1,"typecast vector")
    if x.kind==target:return x
    source=struct.Struct("="+FORMATS[x.kind])
    dest=struct.Struct("="+FORMATS[target])
    nbytes=source.size*len(x.data)
    need(nbytes%dest.size==0 and nbytes//dest.size<=LIMIT,"typecast size")
    buf=bytearray(nbytes)
    for i,v in enumerate(x.data):
        need(isinstance(v,(int,float)),"typecast real")
        source.pack_into(buf,i*source.size,v)
    values=tuple(v for (v,) in dest.iter_unpack(buf))
    return Array(1,len(values),values,target) if x.rows==1 else Array(len(values),1,values,target)


# Level-5 numeric matrices, including the compressed records emitted by save -v7.
_MAT_STORAGE = {1:"b", 2:"B", 3:"h", 4:"H", 5:"i", 6:"I", 7:"f", 9:"d", 12:"q", 13:"Q"}
_MAT_CLASSES = {6:"double", 7:"single", 8:"int8", 9:"uint8", 10:"int16", 11:"uint16",
                12:"int32", 13:"uint32", 14:"int64", 15:"uint64"}
_MAT_BYTES = LIMIT * 16 + 65536


def _mat_element(buf, pos, order):
    need(pos + 8 <= len(buf), "MAT record")
    kind, size = struct.unpack_from(order + "II", buf, pos)
    if kind > 65535:
        kind, size = struct.unpack_from(order + "HH", buf, pos)
        need(0 < size <= 4, "MAT small record")
        return kind, buf[pos+4:pos+4+size], pos+8
    start = pos + 8
    end = start + size
    following = end if kind == 15 else start + ((size + 7) // 8) * 8
    need(following <= len(buf), "MAT record size")
    return kind, buf[start:end], following


def _mat_matrix(buf, order, selected):
    import re
    flags_tag, flags, pos = _mat_element(buf, 0, order)
    dims_tag, dims, pos = _mat_element(buf, pos, order)
    name_tag, raw_name, pos = _mat_element(buf, pos, order)
    need(flags_tag == 6 and len(flags) == 8 and name_tag == 1, "MAT array header")
    name = bytes(raw_name).decode("ascii")
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name), "MAT variable name")
    if selected and name not in selected:
        return name, None
    mode = struct.unpack_from(order + "I", flags)[0]
    kind = _MAT_CLASSES.get(mode & 255)
    logical = bool(mode & 512)
    is_complex = bool(mode & 2048)
    need(kind and mode & ~0xaff == 0 and (not logical or kind == "uint8" and not is_complex)
         and (not is_complex or kind in ("double", "single")), "MAT numeric class")
    need(dims_tag == 5 and len(dims) == 8, "MAT two-dimensional array")
    rows, cols = struct.unpack(order + "ii", dims)
    count = rows * cols
    need(min(rows, cols) >= 0 and max(rows, cols, count) <= LIMIT, "MAT dimensions")
    def channel(pos):
        tag, raw, pos = _mat_element(buf, pos, order)
        need(tag in _MAT_STORAGE, "MAT storage")
        fmt = order + _MAT_STORAGE[tag]
        need(len(raw) == count * struct.calcsize(fmt), "MAT array size")
        return (item[0] for item in struct.iter_unpack(fmt, raw)), pos
    real, pos = channel(pos)
    if is_complex:
        imag, pos = channel(pos)
        values = tuple(map(complex, real, imag))
    else:
        conv = bool if logical else float if kind in ("double", "single") else int
        values = tuple(map(conv, real))
    need(pos == len(buf), "MAT trailing data")
    return name, Array(rows, cols, values, "logical" if logical else kind)


def mat_load(args):
    import re
    import zlib
    from pathlib import Path
    need(args and isinstance(args[0], str) and args[0] and not args[0].startswith("-"), "load filename")
    need(all(isinstance(v, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", v) for v in args[1:]), "load variable selection")
    path = Path(args[0])
    if not path.suffix:
        path = path.with_name(path.name + ".mat")
    with path.open("rb") as stream:
        data = stream.read(_MAT_BYTES + 1)
    need(len(data) <= _MAT_BYTES, "MAT level 5", f"load accepts MAT files up to {_MAT_BYTES} bytes.")
    need(len(data) >= 128 and data[126:128] in (b"IM", b"MI"), "MAT level 5",
         f"{path.name!r} has no recognized MAT Level 5 header. This load entry requires a MAT file.")
    order = "<" if data[126:128] == b"IM" else ">"
    need(struct.unpack_from(order + "H", data, 124)[0] == 256, "MAT version")
    selected = set(args[1:])
    result = {}
    pos = 128
    expanded = 0
    while pos < len(data):
        tag, buf, pos = _mat_element(memoryview(data), pos, order)
        if tag == 15:
            decoder = zlib.decompressobj()
            try:
                raw = decoder.decompress(buf, _MAT_BYTES - expanded + 1)
            except zlib.error:
                need(False, "MAT compressed record")
            expanded += len(raw)
            need(expanded <= _MAT_BYTES and decoder.eof and not decoder.unused_data, "MAT compressed size")
            tag, buf, end = _mat_element(memoryview(raw), 0, order)
            need(end == len(raw), "MAT compressed record")
        need(tag == 14, "MAT matrix record")
        name, value = _mat_matrix(buf, order, selected)
        if value is not None:
            result[name] = value
    need(selected <= result.keys(), "load missing variable")
    return result


def mat_save(args, workspace):
    import os
    import re
    import tempfile
    from pathlib import Path
    need(len(args) >= 2 and all(isinstance(a, str) for a in args) and args[0]
         and not args[0].startswith("-"), "save filename and selected numeric variables")
    path = Path(args[0])
    if not path.suffix:
        path = path.with_name(path.name + ".mat")
    names = list(dict.fromkeys(args[1:]))
    need(all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", n) and n in workspace for n in names), "save variable")
    def element(tag, body):
        return struct.pack("<II", tag, len(body)) + body + bytes(-len(body) % 8)
    import zlib
    size = 0
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        stage = Path(handle.name)
    try:
        with stage.open("wb") as out:
            out.write(b"MATLAB 5.0 MAT-file, Platform: fxsim".ljust(116,b" ") + bytes(8) + b"\x00\x01IM")
            for name in names:
                x = workspace[name]
                need(isinstance(x, Array) and x.kind in (*_MAT_CLASSES.values(), "logical"), "save numeric class")
                logical = x.kind == "logical"
                cls = "uint8" if logical else x.kind
                tag = next(k for k,v in _MAT_STORAGE.items() if v == FORMATS[cls])
                is_complex = any(isinstance(v, complex) for v in x.data)
                need(not is_complex or cls in ("double","single"), "save complex class")
                flags = next(k for k,v in _MAT_CLASSES.items() if v == cls) + 512*logical + 2048*is_complex
                pack = struct.Struct("<" + FORMATS[cls]).pack
                buf = element(6, struct.pack("<II", flags, 0)) + element(5, struct.pack("<ii",x.rows,x.cols))
                buf += element(1, name.encode("ascii"))
                buf += element(tag, b"".join(pack(v.real) for v in x.data))
                if is_complex:
                    buf += element(tag, b"".join(pack(v.imag) for v in x.data))
                packed = element(14, buf)
                size += len(packed)
                need(size <= _MAT_BYTES, "save size")
                compressed = zlib.compress(packed)
                out.write(struct.pack("<II", 15, len(compressed)) + compressed)
        os.replace(stage, path)
    finally:
        stage.unlink(missing_ok=True)
