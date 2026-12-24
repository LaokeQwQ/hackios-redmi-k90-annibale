"""Source-to-build-to-pack identity checks for the public AIR frontend.

A library hash alone proves only that the last local build was copied. The
current userland checkout and the actual compilation tree must also agree.
"""

import hashlib
import struct
from pathlib import Path

# One list drives the copy and all later checks. A manifest cannot choose which
# files to verify or supply file paths outside this list.
FILES = ["air_metal.c", "air_metal.h", "air_metal_render.h", "air_clear_plan.h", "air_metal_clear.inc",
         "air_to_nir.c", "air_globals.inc", "air_instruction.inc", "air_entry.inc", "air_private.h",
         "air_cfg.inc", "air_interface.inc", "air_ops.inc", "air_sampler.inc",
         "air_bitcode.c", "air_bitcode.h", "air_layout.c", "air_metallib.c",
         "air_module.c", "air_module.h", "air_module_function.inc", "air_module_metadata.inc", "air_print.c",
         "air_metal_copy.inc", "air_metal_copy.h", "air_metal_compute.inc", "air_intrinsics.c",
         "air_convert.inc", "air_fmod.inc", "air_math_private.h", "air_metal_lowering.inc", "air_metal_resource_private.h",
         "air_link.inc", "air_stitch.inc", "air_stitch_test.c", "air_stitch_test.metal",
         "air_stitch_link_test.c", "nir_air.h", "air_call.inc",
         "air_metal_purgeable.h", "air_metal_purgeable.inc",
         "air_metal_texture.inc", "air_metal_texels.inc", "air_metal_fence.inc", "air_metal_state.inc",
         "air_metal_dispatch.inc", "air_metal_diag.inc", "air_metal_argbuf.inc", "air_metal_texture_shape.inc", "air_metal_bind.inc",
         "air_metal_sampler.inc", "air_metal_offsets.inc", "air_metal_reflect_vertex.inc", "air_metal_render_create.inc",
         "air_metal_render_draw.inc", "air_texture.inc", "air_llvm.inc", "air_argbuf.inc",
         "air_metal_depth_stencil.inc", "air_metal_alpha.inc", "air_metal_rast.inc", "air_metal_pointcoord.inc",
         "air_metal_windowspace.inc",
         "air_ptr_slot.inc", "air_ptr_phi.inc", "air_debug.inc",
         "air_run_gallium.inc", "air_run_compute.inc", "air_run.c",
         "air_metal_vertex_cache.inc", "air_metal_yuv.h", "air_metal_yuv.inc",
         "air_metal_formats.inc", "air_metal_pvrtc.inc", "air_metal_allocation.inc", "air_yuv_test.c", "air_gep.inc",
         "air_metal_rgb2p.h", "air_metal_rgb2p.inc", "air_metal_rgb2p_private.h", "air_metal_bicubic.inc",
         "air_metal_nircache.inc", "air_reflection.c", "air_reflection.h", "air_metal_reflection.h",
         "air_function_reflection.c",
         "air_simd.inc", "air_imageblock.inc", "air_metal_blend.inc", "air_metal_blend_tables.inc",
         "air_metal_test.c", "air_metal_test_argbuf.inc", "air_metal_test_attrib.inc",
         "air_metal_test_blend.inc", "air_metal_test_depth.inc", "air_metal_test_draw.inc",
         "air_metal_test_index.inc", "air_metal_test_ms.inc", "air_metal_test_windowspace.inc",
         "air_metal_test_resolve.inc", "air_metal_test_fbfetch.inc",
         "air_reflection_test.c", "air_copy_test.c", "air_compute_limits_test.c", "air2nir.c", "meson.build"]


def digest(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"missing AIR input: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def patches_digest(mesa):
    """Use the same byte stream as the Mesa build-tree stamp."""
    common = sorted(mesa.glob("*.patch"))
    rebase = sorted((mesa / "rebase-26").glob("*.patch"))
    if not common or not rebase:
        raise ValueError("missing Mesa patch set")
    total = hashlib.sha256()
    for path in common + rebase:
        total.update(path.read_bytes())
    return total.hexdigest()


HEADER = "k90_air_build_id.h"
TAG = b"K90:AIR:1:"


def input_id(sources, patches):
    """Fixed names and fixed-size file digests, independent of paths and timestamps."""
    h = hashlib.sha256(TAG + patches.encode("ascii"))
    for name in FILES:
        h.update(name.encode("ascii") + b"\0" + sources["source_sha256:" + name].encode("ascii"))
    return h.hexdigest()


def header(identity):
    return b'#define K90_AIR_INPUT_ID "' + TAG + identity.encode("ascii") + b'"\n'


def check_tag(library, identity):
    """Read only the dedicated file-backed section of a thin ARM64 dylib.

    A matching string in trailing data, debug paths or a neighboring build
    record is not evidence that the compiler saw the current header.
    """
    blob = library.read_bytes()
    error = ValueError("missing, invalid or stale linked AIR input ID")
    if len(blob) < 32:
        raise error
    magic, cpu, _, kind, ncmds, size = struct.unpack_from("<6I", blob)
    pos, end = 32, 32 + size
    if (magic, cpu, kind) != (0xfeedfacf, 0x0100000c, 6) or end > len(blob) or ncmds > size // 8:
        raise error
    seen = False
    expected = TAG + identity.encode("ascii") + b"\0"
    for _ in range(ncmds):
        if pos + 8 > end:
            raise error
        command, length = struct.unpack_from("<II", blob, pos)
        if length < 8 or length % 8 or pos + length > end:
            raise error
        if command == 0x19:  # LC_SEGMENT_64
            if length < 72:
                raise error
            lo, span = struct.unpack_from("<QQ", blob, pos + 40)
            count = struct.unpack_from("<I", blob, pos + 64)[0]
            if length != 72 + count * 80 or lo + span > len(blob):
                raise error
            for i in range(count):
                at = pos + 72 + 80 * i
                section, parent = struct.unpack_from("<16s16s", blob, at)
                if section.rstrip(b"\0") != b"__k90_air":
                    continue
                if seen or parent.rstrip(b"\0") != b"__TEXT" or blob[pos + 8:pos + 24] != parent:
                    raise error
                n, offset = struct.unpack_from("<QI", blob, at + 40)
                flags = struct.unpack_from("<I", blob, at + 64)[0]
                if flags & 0xff or offset < max(end, lo) or offset + n > lo + span:
                    raise error
                if n < len(expected) or n > len(expected) + 15 or blob[offset:offset+n] != expected.ljust(n, b"\0"):
                    raise error
                seen = True
        pos += length
    if pos != end or not seen:
        raise error


def check_sources(src, sources, patches, *, tree=None):
    if not isinstance(sources, dict):
        raise ValueError("missing AIR input record")
    keys = {prefix + name for name in FILES for prefix in ("source_sha256:", "tree_sha256:")}
    if sources.keys() != keys:
        raise ValueError("incomplete or unknown AIR input set")
    if patches_digest(src.parent) != patches:
        raise ValueError("Mesa patches differ from the AIR build")
    for name in FILES:
        expected = digest(src / name)
        if sources["source_sha256:" + name] != expected:
            raise ValueError(f"AIR source changed: {name}")
        if sources["tree_sha256:" + name] != expected or (tree is not None and digest(tree / name) != expected):
            raise ValueError(f"stale AIR build-tree copy: {name}")


def check_build(src, tree, library, record, tools):
    if not isinstance(record, dict) or record.get("library_sha256") != digest(library):
        raise ValueError("AIR library does not match its build record")
    if record.get("builder_sha256") != digest(tools / "build-air.py") or \
            record.get("inputs_sha256") != digest(tools / "air_inputs.py"):
        raise ValueError("AIR builder or input list changed")
    sources = {k: v for k, v in record.items() if k.startswith(("source_sha256:", "tree_sha256:"))}
    check_sources(src, sources, record.get("patches_sha256"), tree=tree)
    identity = input_id(sources, record["patches_sha256"])
    tag = tree / HEADER
    if record.get("air_input_id") != identity or not tag.is_file() or tag.read_bytes() != header(identity):
        raise ValueError("stale AIR build ID or compiler input")
    check_tag(library, identity)
    return sources


def check_pack(root, record, library):
    """Repeat the check from a separate release checkout, without the build tree."""
    src = root / "hackios-xnu-userland/tools/mesa/air"
    tools = root / "tools/k90auto"
    if record.get("build_air_sha256") != digest(tools / "build-air.py") or \
            record.get("air_inputs_sha256") != digest(tools / "air_inputs.py"):
        raise ValueError("packed AIR builder or input list differs")
    sources = record.get("air_sources")
    check_sources(src, sources, record.get("air_patches_sha256"))
    identity = input_id(sources, record["air_patches_sha256"])
    if record.get("air_input_id") != identity:
        raise ValueError("stale packed AIR input ID")
    check_tag(library, identity)
    if record.get("air_source_sha256") != sources["source_sha256:air_metal.c"]:
        raise ValueError("inconsistent AIR entry point digest")
    abi = root / "hackios-xnu-kernel/tools/userland-driver/air_metal_reflection.h"
    if digest(abi) != sources["tree_sha256:air_metal_reflection.h"]:
        raise ValueError("driver reflection ABI differs from the AIR build")
