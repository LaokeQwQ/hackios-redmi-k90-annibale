"""In-memory Mach-O layout for the AIR record tests. Never a runnable dylib."""
import struct


def tag_fixture(identity, copies=1):
    data = b"K90:AIR:1:" + identity.encode("ascii") + b"\0"
    length = 72 + 80 * copies
    offset = 32 + length
    header = struct.pack("<8I", 0xfeedfacf, 0x0100000c, 2, 6, 1, length, 0, 0)
    segment = struct.pack("<II16s4Q4I", 0x19, length, b"__TEXT", 0, 4096, 0,
                          offset + len(data), 5, 5, copies, 0)
    section = struct.pack("<16s16s2Q8I", b"__k90_air", b"__TEXT", offset, len(data), offset,
                          0, 0, 0, 0, 0, 0, 0)
    return header + segment + section * copies + data
