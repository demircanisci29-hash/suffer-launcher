"""Hand-assembled JVM class files (no javac in this environment).
Main : prints every argument (one per line), then the value of java.library.path, exits 0.
Crash: prints an OutOfMemoryError line and exits with code 1."""
import struct


class CP:
    def __init__(self): self.e, self.m = [], {}
    def _add(self, key, raw):
        if key in self.m: return self.m[key]
        self.e.append(raw); self.m[key] = len(self.e); return self.m[key]
    def utf8(self, s): b = s.encode(); return self._add(("u", s), b"\x01" + struct.pack(">H", len(b)) + b)
    def cls(self, n): return self._add(("c", n), b"\x07" + struct.pack(">H", self.utf8(n)))
    def string(self, s): return self._add(("s", s), b"\x08" + struct.pack(">H", self.utf8(s)))
    def nat(self, n, d): return self._add(("n", n, d), b"\x0c" + struct.pack(">HH", self.utf8(n), self.utf8(d)))
    def field(self, c, n, d): return self._add(("f", c, n, d), b"\x09" + struct.pack(">HH", self.cls(c), self.nat(n, d)))
    def method(self, c, n, d): return self._add(("m", c, n, d), b"\x0a" + struct.pack(">HH", self.cls(c), self.nat(n, d)))


def _build(name, code_fn, max_stack, max_locals):
    cp = CP()
    this, sup = cp.cls(name), cp.cls("java/lang/Object")
    mname, mdesc, code_attr = cp.utf8("main"), cp.utf8("([Ljava/lang/String;)V"), cp.utf8("Code")
    code = code_fn(cp)
    body = struct.pack(">HHI", max_stack, max_locals, len(code)) + code + struct.pack(">HH", 0, 0)
    method = struct.pack(">HHHH", 0x0009, mname, mdesc, 1) + struct.pack(">HI", code_attr, len(body)) + body
    out = b"\xca\xfe\xba\xbe" + struct.pack(">HHH", 0, 49, len(cp.e) + 1) + b"".join(cp.e)
    return out + struct.pack(">HHHHHH", 0x0021, this, sup, 0, 0, 1) + method + struct.pack(">H", 0)


def main_class() -> bytes:
    def code(cp):
        out = cp.field("java/lang/System", "out", "Ljava/io/PrintStream;")
        pl = cp.method("java/io/PrintStream", "println", "(Ljava/lang/String;)V")
        gp = cp.method("java/lang/System", "getProperty", "(Ljava/lang/String;)Ljava/lang/String;")
        s = cp.string("java.library.path")
        return (bytes([0x03, 0x3c, 0x1b, 0x2a, 0xbe, 0xa2]) + struct.pack(">h", 18)
                + bytes([0xb2]) + struct.pack(">H", out) + bytes([0x2a, 0x1b, 0x32, 0xb6]) + struct.pack(">H", pl)
                + bytes([0x84, 0x01, 0x01, 0xa7]) + struct.pack(">h", -18)
                + bytes([0xb2]) + struct.pack(">H", out) + bytes([0x13]) + struct.pack(">H", s)
                + bytes([0xb8]) + struct.pack(">H", gp) + bytes([0xb6]) + struct.pack(">H", pl) + bytes([0xb1]))
    return _build("Main", code, 3, 2)


def crash_class() -> bytes:
    def code(cp):
        out = cp.field("java/lang/System", "out", "Ljava/io/PrintStream;")
        pl = cp.method("java/io/PrintStream", "println", "(Ljava/lang/String;)V")
        ex = cp.method("java/lang/System", "exit", "(I)V")
        s = cp.string('Exception in thread "main" java.lang.OutOfMemoryError: Java heap space')
        return (bytes([0xb2]) + struct.pack(">H", out) + bytes([0x13]) + struct.pack(">H", s) + bytes([0xb6])
                + struct.pack(">H", pl) + bytes([0x04, 0xb8]) + struct.pack(">H", ex) + bytes([0xb1]))
    return _build("Crash", code, 2, 1)
