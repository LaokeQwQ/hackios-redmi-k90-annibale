#!/usr/bin/env python3
"""Exercise the package's AIR library and reflection ABI checks without building an image."""
import ast
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1]
SOURCE = TOOLS / "package.py"
sys.path.insert(0, str(TOOLS))
import air_inputs  # noqa: E402
sys.path.insert(0, str(TOOLS / "tests"))
from air_tag_fixture import tag_fixture  # noqa: E402


class AirIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse(SOURCE.read_text())
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
        start = next(i for i, node in enumerate(main.body)
                     if any(isinstance(part, ast.Name) and part.id == "AIR_RECORD" for part in ast.walk(node)))
        statements = []
        for node in main.body[start:]:
            statements.append(node)
            if any(isinstance(part, ast.Name) and isinstance(part.ctx, ast.Store) and part.id == "air_source"
                   for part in ast.walk(node)):
                break
        else:
            raise AssertionError("AIR source record assignment is missing")
        cls.check = compile(ast.Module(body=statements, type_ignores=[]), str(SOURCE), "exec")

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.air = self.root / "libannibaleair.dylib"
        self.header = self.root / "tools/userland-driver/air_metal_reflection.h"
        self.header.parent.mkdir(parents=True)
        self.src = self.root / "tools/mesa/air"
        self.tree = self.root / "mesa-26.2.5/src/compiler/air"
        self.tree.mkdir(parents=True)
        self.src.mkdir(parents=True)
        self.patch = self.src.parent / "rebase-26/test.patch"
        self.patch.parent.mkdir()
        self.patch.write_bytes(b"version-specific")
        (self.src.parent / "test.patch").write_bytes(b"common")
        self.record_path = self.root / "air-build-record.json"
        self.record = {
            "inputs_sha256": air_inputs.digest(TOOLS / "air_inputs.py"),
            "builder_sha256": air_inputs.digest(TOOLS / "build-air.py"),
            "patches_sha256": hashlib.sha256(b"commonversion-specific").hexdigest(),
        }
        for name in air_inputs.FILES:
            self.assertEqual(name, Path(name).name)
            (self.src / name).write_bytes(name.encode())
            (self.tree / name).write_bytes(name.encode())
            for kind in ("source", "tree"):
                self.record[f"{kind}_sha256:{name}"] = hashlib.sha256(name.encode()).hexdigest()
        self.header.write_bytes(self.header.name.encode())
        identity = air_inputs.input_id(self.record, self.record["patches_sha256"])
        self.record["air_input_id"] = identity
        (self.tree / air_inputs.HEADER).write_bytes(air_inputs.header(identity))
        compiler = air_inputs.nir_compiler_id(self.src, self.tree.parents[2].name)
        self.record["nir_compiler_id"] = compiler
        (self.tree / air_inputs.NIR_HEADER).write_text(air_inputs.nir_header(compiler))
        self.air.write_bytes(tag_fixture(identity))
        self.record["library_sha256"] = air_inputs.digest(self.air)

    def invoke(self, *, missing_record=False, library_mismatch=False, missing_abi=False, abi_mismatch=False):
        record = self.record.copy()
        if library_mismatch:
            record["library_sha256"] = "0" * 64
        if abi_mismatch:
            self.header.write_bytes(b"different header")
        if missing_abi:
            del record["tree_sha256:air_metal_reflection.h"]
        if not missing_record:
            self.record_path.write_text(json.dumps(record))
        namespace = {"AIR_RECORD": self.record_path, "air": self.air, "SRC_ROOT": self.root,
                     "HERE": TOOLS, "sha": air_inputs.digest, "json": json, "air_inputs": air_inputs}
        try:
            exec(self.check, namespace)
        except ValueError:
            return False, namespace
        return True, namespace

    def test_stale_build_of_current_filename(self):
        for directory in (self.src, self.tree):
            for name in ("air_metal_texture.inc", "air_metal_resource_private.h", "air_metal.c"):
                with self.subTest(name=name, tree=directory == self.tree):
                    path = directory / name
                    path.write_bytes(b"updated code, old build")
                    self.assertFalse(self.invoke()[0])
                    path.write_bytes(name.encode())

    def test_missing_and_unlisted_sources(self):
        self.assertEqual(len(set(air_inputs.FILES)), len(air_inputs.FILES))
        self.record["source_sha256:../not-an-input"] = "0" * 64
        self.assertFalse(self.invoke()[0])
        self.record.pop("source_sha256:../not-an-input")
        self.record.pop("source_sha256:air_metal_texture.inc")
        self.assertFalse(self.invoke()[0])

    def test_new_mesa_patches_reject_old_library(self):
        self.patch.write_bytes(b"different")
        self.assertFalse(self.invoke()[0])

    def test_missing_tree_input_rejects_same_library(self):
        (self.tree / "air_metal_bind.inc").unlink()
        self.assertFalse(self.invoke()[0])

    def test_outdated_builder_is_rejected(self):
        self.record["builder_sha256"] = "0" * 64
        self.assertFalse(self.invoke()[0])

    def test_old_dylib_with_updated_file_hash_is_rejected(self):
        self.air.write_bytes(tag_fixture("a" * 64))
        self.record["library_sha256"] = air_inputs.digest(self.air)
        self.assertFalse(self.invoke()[0])

    def test_generated_compiler_key_is_bound_to_frontend_inputs(self):
        self.assertTrue(self.invoke()[0])
        self.record["nir_compiler_id"] = "air-" + "0" * 32
        self.assertFalse(self.invoke()[0])
        self.record["nir_compiler_id"] = air_inputs.nir_compiler_id(self.src, self.tree.parents[2].name)
        (self.tree / air_inputs.NIR_HEADER).write_text("stale")
        self.assertFalse(self.invoke()[0])

    def test_missing_generated_header(self):
        (self.tree / air_inputs.HEADER).unlink()
        self.assertFalse(self.invoke()[0])

    def test_matching_library_and_abi_keep_source_record(self):
        accepted, values = self.invoke()
        self.assertTrue(accepted)
        self.assertEqual(values["air_source"], self.record["source_sha256:air_metal.c"])
        self.assertIn("tree_sha256:air_metal_reflection.h", values["air_sources"])

    def test_missing_build_record_is_rejected(self):
        self.assertFalse(self.invoke(missing_record=True)[0])

    def test_mismatched_library_is_rejected(self):
        self.assertFalse(self.invoke(library_mismatch=True)[0])

    def test_missing_reflection_abi_is_rejected(self):
        self.assertFalse(self.invoke(missing_abi=True)[0])

    def test_mismatched_reflection_abi_is_rejected(self):
        self.assertFalse(self.invoke(abi_mismatch=True)[0])


if __name__ == "__main__":
    unittest.main()
