# 추가 엣지 케이스, 수업 PPT 예제 B, 복합 컴포지션 시나리오를 검증한다.
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def cli(phase, path):
    return subprocess.run(
        [sys.executable, str(ROOT / "src/main.py"), "--phase", phase, str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=10,
    )


class EdgeCaseTests(unittest.TestCase):
    def good(self, phase, path):
        result = cli(phase, path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def bad(self, phase, path, code):
        result = cli(phase, path)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertRegex(result.stderr, rf":\d+:\d+: error\[{code}\]: .+\n$")
        self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_ppt_composition_exercise_example_b(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "geom.usda").write_text(
                '#usda 1.0\n'
                'def Xform "Bottle" {\n'
                '    def Mesh "Body" {\n'
                '        int[] faceVertexCounts = [3]\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            (root / "overrides.usda").write_text(
                '#usda 1.0\n'
                'over "World" {\n'
                '    over "Line1" {\n'
                '        over "Slot_B" {\n'
                '            token visibility = "invisible"\n'
                '        }\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n'
                '(\n'
                '    subLayers = [@./overrides.usda@]\n'
                ')\n'
                'def Xform "World" {\n'
                '    def Scope "Line1" {\n'
                '        def Xform "Slot_B" (\n'
                '            references = @./geom.usda@</Bottle>\n'
                '        ) {\n'
                '            float3 xformOp:translate = (4, 0, 0)\n'
                '        }\n'
                '    }\n'
                '    def Cube "Crate" (\n'
                '        variants = {\n'
                '            string size = "large"\n'
                '        }\n'
                '    ) {\n'
                '        variantSet "size" = {\n'
                '            "small" { double size = 1.0 }\n'
                '            "large" { double size = 3.0 }\n'
                '        }\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/World/Crate"]["attributes"]["size"]["value"], 3.0)
            self.assertEqual(stage["/World/Line1/Slot_B"]["attributes"]["visibility"]["value"], "invisible")
            self.assertEqual(stage["/World/Line1/Slot_B"]["attributes"]["xformOp:translate"]["value"], [4, 0, 0])
            self.assertIn("/World/Line1/Slot_B/Body", stage)
            self.assertEqual(stage["/World/Line1/Slot_B/Body"]["type"], "Mesh")

            flattened = self.good("codegen", scene)
            flat_file = root / "flat.usda"
            flat_file.write_text(flattened, encoding="utf-8")
            self.assertEqual(json.loads(self.good("ir", flat_file)), stage)

    def test_same_asset_referenced_twice_with_different_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "asset.usda").write_text(
                '#usda 1.0\n'
                'def Cube "Crate" {\n'
                '    variantSet "size" = {\n'
                '        "small" { double val = 1.0\n double onlySmall = 11.0 }\n'
                '        "large" { double val = 3.0\n double onlyLarge = 33.0 }\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n'
                'def Xform "World" {\n'
                '    def Cube "SmallCrate" (references = @./asset.usda@</Crate> variants = { string size = "small" }) {}\n'
                '    def Cube "LargeCrate" (references = @./asset.usda@</Crate> variants = { string size = "large" }) {}\n'
                '}\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            small_attrs = stage["/World/SmallCrate"]["attributes"]
            large_attrs = stage["/World/LargeCrate"]["attributes"]
            self.assertEqual(small_attrs["val"]["value"], 1.0)
            self.assertEqual(small_attrs["onlySmall"]["value"], 11.0)
            self.assertNotIn("onlyLarge", small_attrs)
            self.assertEqual(large_attrs["val"]["value"], 3.0)
            self.assertEqual(large_attrs["onlyLarge"]["value"], 33.0)
            self.assertNotIn("onlySmall", large_attrs)

    def test_nested_child_variant_selected_across_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "asset.usda").write_text(
                '#usda 1.0\n'
                'def Xform "Car" {\n'
                '    def Sphere "Wheel" (\n'
                '        variants = { string tire = "summer" }\n'
                '    ) {\n'
                '        variantSet "tire" = {\n'
                '            "summer" { double grip = 1.0\n double onlySummer = 1.0 }\n'
                '            "winter" { double grip = 2.5 }\n'
                '        }\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n'
                'def Xform "World" {\n'
                '    def Xform "MyCar" (references = @./asset.usda@</Car>) {\n'
                '        over "Wheel" (variants = { string tire = "winter" }) {}\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            wheel_attrs = stage["/World/MyCar/Wheel"]["attributes"]
            self.assertEqual(wheel_attrs["grip"]["value"], 2.5)
            self.assertNotIn("onlySummer", wheel_attrs)

    def test_variant_with_child_reference_and_rel_remapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "parts.usda").write_text(
                '#usda 1.0\n'
                'def Xform "V8" {\n'
                '    double hp = 450.0\n'
                '    def Sphere "Turbo" { double boost = 1.5 }\n'
                '    rel turboRel = </V8/Turbo>\n'
                '}\n',
                encoding="utf-8",
            )
            (root / "asset.usda").write_text(
                '#usda 1.0\n'
                'def Xform "Car" {\n'
                '    variantSet "trim" = {\n'
                '        "sport" {\n'
                '            rel primaryEngine = </Car/Engine>\n'
                '            def Xform "Engine" (references = @./parts.usda@</V8>) {}\n'
                '        }\n'
                '        "eco" {\n'
                '            def Xform "Battery" { double kwh = 75.0 }\n'
                '        }\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n'
                'def Xform "World" {\n'
                '    def Xform "MyCar" (\n'
                '        references = @./asset.usda@</Car>\n'
                '        variants = { string trim = "sport" }\n'
                '    ) {\n'
                '        over "Engine" { double hp = 500.0 }\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/World/MyCar"]["relationships"]["primaryEngine"], "/World/MyCar/Engine")
            self.assertEqual(stage["/World/MyCar/Engine"]["relationships"]["turboRel"], "/World/MyCar/Engine/Turbo")
            self.assertEqual(stage["/World/MyCar/Engine"]["attributes"]["hp"]["value"], 500.0)
            self.assertEqual(stage["/World/MyCar/Engine/Turbo"]["attributes"]["boost"]["value"], 1.5)
            self.assertNotIn("/World/MyCar/Battery", stage)

            flattened = self.good("codegen", scene)
            flat_file = root / "flat.usda"
            flat_file.write_text(flattened, encoding="utf-8")
            self.assertEqual(json.loads(self.good("ir", flat_file)), stage)

    def test_variant_choices_merged_across_layers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "base.usda").write_text(
                '#usda 1.0\n'
                'def Cube "Crate" {\n'
                '    variantSet "size" = {\n'
                '        "small" { double val = 1.0 }\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n'
                '(subLayers = [@./base.usda@])\n'
                'over "Crate" (variants = { string size = "xl" }) {\n'
                '    variantSet "size" = {\n'
                '        "xl" { double val = 5.0 }\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/Crate"]["attributes"]["val"]["value"], 5.0)

    def test_variant_rel_target_selected_vs_unselected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scene = root / "scene.usda"
            template = (
                '#usda 1.0\n'
                'def Xform "Rig" (variants = {{ string mode = "{mode}" }}) {{\n'
                '    rel target = </Rig/Helper>\n'
                '    variantSet "mode" = {{\n'
                '        "on" {{ def Xform "Helper" {{}} }}\n'
                '        "off" {{ double disabled = 1.0 }}\n'
                '    }}\n'
                '}}\n'
            )
            scene.write_text(template.format(mode="on"), encoding="utf-8")
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/Rig"]["relationships"]["target"], "/Rig/Helper")

            scene.write_text(template.format(mode="off"), encoding="utf-8")
            self.bad("sema", scene, "SEM010")

    def test_chained_narrow_reference_subtree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "inner.usda").write_text(
                '#usda 1.0\n'
                'def Xform "Inner" {\n'
                '    def Mesh "Body" { double mass = 2.5 }\n'
                '    def Mesh "Other" { double mass = 9.0 }\n'
                '}\n',
                encoding="utf-8",
            )
            (root / "mid.usda").write_text(
                '#usda 1.0\n'
                'def Xform "Wrapper" (references = @./inner.usda@</Inner>) {}\n',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n'
                'def Mesh "ImportedBody" (references = @./mid.usda@</Wrapper/Body>) {}\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(set(stage), {"/ImportedBody"})
            self.assertEqual(stage["/ImportedBody"]["attributes"]["mass"]["value"], 2.5)

            # 중간 소스가 undefined(over만 존재)면 SEM006
            (root / "mid.usda").write_text(
                '#usda 1.0\n'
                'over "Wrapper" (references = @./inner.usda@</Missing>) {}\n',
                encoding="utf-8",
            )
            self.bad("sema", scene, "SEM006")

    def test_over_defined_by_reference_and_orphan_ancestor_pruning(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "geom.usda").write_text(
                '#usda 1.0\n'
                'def Xform "Bottle" {\n'
                '    def Mesh "Body" { double height = 10.0 }\n'
                '}\n',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n'
                'def Xform "World" {\n'
                '    over "Slot" (references = @./geom.usda@</Bottle>) {}\n'
                '    over "MissingParent" {\n'
                '        def Sphere "OrphanChild" { double r = 1.0 }\n'
                '    }\n'
                '}\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            self.assertIn("/World/Slot", stage)
            self.assertEqual(stage["/World/Slot"]["type"], "Xform")
            self.assertIn("/World/Slot/Body", stage)
            self.assertNotIn("/World/MissingParent", stage)
            self.assertNotIn("/World/MissingParent/OrphanChild", stage)

            # 고아 over를 가리키는 rel은 prune 후 SEM010
            scene.write_text(
                '#usda 1.0\n'
                'def Xform "A" { rel target = </Ghost> }\n'
                'over "Ghost" {}\n',
                encoding="utf-8",
            )
            self.bad("sema", scene, "SEM010")

    def test_default_prim_pointing_to_over_fails_sem006(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.usda").write_text(
                '#usda 1.0\n'
                '(defaultPrim = "Root")\n'
                'over "Root" { double x = 1.0 }\n',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text('#usda 1.0\ndef Xform "W" (references = @./a.usda@) {}\n', encoding="utf-8")
            self.bad("sema", scene, "SEM006")

    def test_multi_reference_property_type_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.usda").write_text('#usda 1.0\ndef Xform "A" { string val = "hi" }\n', encoding="utf-8")
            (root / "b.usda").write_text('#usda 1.0\ndef Xform "B" { double val = 1.0 }\n', encoding="utf-8")
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\ndef Xform "W" (references = [@./a.usda@</A>, @./b.usda@</B>]) {}\n',
                encoding="utf-8",
            )
            self.bad("sema", scene, "SEM002")

    def test_pre_header_comment_trailing_commas_and_empty_containers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "base.usda").write_text('#usda 1.0\n', encoding="utf-8")
            scene = root / "scene.usda"
            scene.write_text(
                '# leading comment\n'
                '#usda 1.0\n'
                '()\n'
                'def Xform "Empty" () {}\n'
                'def Xform "Trailing" (\n'
                '    references = []\n'
                '    variantSets = []\n'
                '    variants = {}\n'
                ') {\n'
                '    float[] nums = [1.0, 2.0,]\n'
                '    float2 vec = (1.0, 2.0,)\n'
                '}\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/Trailing"]["attributes"]["nums"]["value"], [1.0, 2.0])
            self.assertEqual(stage["/Trailing"]["attributes"]["vec"]["value"], [1.0, 2.0])

            scene.write_text(
                '#usda 1.0\n'
                '(subLayers = [@./base.usda@, ])\n'
                'def Xform "A" (variantSets = ["v", ]) {\n'
                '    variantSet "v" = { "a" {} }\n'
                '}\n',
                encoding="utf-8",
            )
            self.good("sema", scene)

    def test_layer_metadata_types_and_escaped_strings_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n'
                '(\n'
                '    defaultPrim = "World"\n'
                '    metersPerUnit = 0.01\n'
                '    customFlag = true\n'
                '    customVec = (1, 2, 3)\n'
                '    customList = ["a", "b"]\n'
                '    doc = "line1\\n\\t\\"quoted\\" 한글"\n'
                ')\n'
                'def Xform "World" {\n'
                '    string note = "hello\\nworld \\"ok\\""\n'
                '}\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            flattened = self.good("codegen", scene)
            flat_file = root / "flat.usda"
            flat_file.write_text(flattened, encoding="utf-8")
            self.assertEqual(json.loads(self.good("ir", flat_file)), stage)
            self.assertIn('metersPerUnit = 0.01', flattened)
            self.assertIn('customFlag = true', flattened)
            self.assertIn('customVec = (1, 2, 3)', flattened)
            self.assertIn('customList = ["a", "b"]', flattened)

    def test_diamond_sublayer_dag_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "base.usda").write_text(
                '#usda 1.0\ndef Xform "W" { double a = 1\n double b = 1\n double c = 1\n double d = 1 }\n',
                encoding="utf-8",
            )
            (root / "left.usda").write_text(
                '#usda 1.0\n(subLayers = [@./base.usda@])\nover "W" { double b = 2\n double c = 2 }\n',
                encoding="utf-8",
            )
            (root / "right.usda").write_text(
                '#usda 1.0\n(subLayers = [@./base.usda@])\nover "W" { double c = 3\n double d = 3 }\n',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n(subLayers = [@./left.usda@, @./right.usda@])\nover "W" { double d = 4 }\n',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            attrs = stage["/W"]["attributes"]
            self.assertEqual(attrs["a"]["value"], 1)  # base
            self.assertEqual(attrs["b"]["value"], 2)  # left > base
            self.assertEqual(attrs["c"]["value"], 2)  # left > right
            self.assertEqual(attrs["d"]["value"], 4)  # scene > right

    def test_non_finite_layer_metadata_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scene = root / "scene.usda"
            scene.write_text('#usda 1.0\n(metersPerUnit = 1e400)\ndef Xform "W" {}\n', encoding="utf-8")
            self.bad("sema", scene, "SEM002")
            scene.write_text('#usda 1.0\n(customVec = (1, 1e400, 0))\ndef Xform "W" {}\n', encoding="utf-8")
            self.bad("sema", scene, "SEM002")


if __name__ == "__main__":
    unittest.main(verbosity=2)
