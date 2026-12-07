# 실제 CLI 출력, 종료 코드, IR과 최종 파일을 검증한다.
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
EXAMPLES = ROOT / "examples"
sys.path.insert(0, str(ROOT / "src"))
from semantic import matches_type
from ir import remap


def cli(phase, path):
    # Windows에서도 같은 main.py를 실행할 수 있다.
    return subprocess.run([sys.executable, str(ROOT / "src/main.py"), "--phase", phase, str(path)],
                          capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=10)


class CompilerTests(unittest.TestCase):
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
        self.assertEqual(len(result.stderr.splitlines()), 1)
        self.assertNotIn("Traceback", result.stderr)

    def test_lexer_easy(self):
        out = self.good("lex", TESTS / "lexer/easy.usda")
        self.assertEqual(out.splitlines()[0], 'HEADER\t"#usda 1.0"\t1:1')
        self.assertIn('DEF\t"def"\t3:1', out)
        self.assertIn('EQUALS\t"="', out)
        self.assertNotIn("comment", out)

    def test_lexer_medium(self):
        out = self.good("lex", EXAMPLES / "composition/scene.usda")
        for token in ("ASSET_PATH", "PRIM_PATH", "VARIANTSET", "STRING", "IDENTIFIER", "NUMBER"):
            self.assertIn(token + "\t", out)
        self.assertIn('"primvars:displayColor"', out)

    def test_lexer_errors(self):
        self.bad("lex", TESTS / "lexer/error.usda", "LEX001")
        for name in ("empty", "zero_bytes"):
            self.bad("lex", TESTS / f"lexer/{name}.usda", "LEX002")

    def test_parser_easy(self):
        out = self.good("parse", TESTS / "parser/easy.usda")
        self.assertIn("  PrimSpec(def, Xform, World)\n    PrimSpec(def, Sphere, Ball)", out)

    def test_parser_medium(self):
        out = self.good("parse", EXAMPLES / "composition/scene.usda")
        for text in ("SubLayer(./strong.usda)", "VariantSet(size)", "Variant(large)", "PrimSpec(over, -, Ghost)"):
            self.assertIn(text, out)

    def test_parser_errors(self):
        self.bad("parse", TESTS / "parser/error.usda", "PAR001")
        self.bad("parse", TESTS / "lexer/error.usda", "LEX001")
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "bad.usda"
            f.write_text('#usda 1.0\ndef Sphere "A" { variantSet = "size" = { "x" {} } }', encoding="utf-8")
            self.bad("parse", f, "PAR001")

    def test_parser_recovery(self):
        # 정상 선언 사이에 오류가 있어도 이후 위치의 오류까지 찾아야 한다.
        source = TESTS / "parser/recovery.usda"
        for phase in ("parse", "sema", "ir", "codegen"):
            with self.subTest(phase=phase):
                result = cli(phase, source)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr.splitlines(), [
                    f"{source}:4:5: error[PAR001]: unexpected token 'double'",
                    f"{source}:5:20: error[PAR001]: unexpected token ']'",
                    f"{source}:9:5: error[PAR001]: unexpected token '}}'",
                    f"{source}:13:18: error[PAR001]: unexpected token '}}'",
                ])

    def test_recovery_boundaries(self):
        from parser import parse
        from errors import CompileError
        cases = (
            ('wrong\ndef Xform "A" {}\nbogus\ndef Xform "B" {}', [2, 4]),
            ('def Xform "A" {\n double bad = ]\n double good = 1\n', [3, 5]),
            ('def Xform "A" {\n variantSet = "size" = { "small" {} }\n'
             ' double good = 1\n double bad = ]\n}', [3, 5]),
            ('def Xform "A" {\n double[] bad = [1, ] ]\n double good = 1\n'
             ' double[] bad2 = [1, }\ndef Xform "B" {}', [3, 5]),
            ('def Xform "A" (references = ) {}\n'
             'def Xform "B" { double a = ] }\ndef Xform "C" {}', [2, 3]),
            ('wrong wrong wrong', [2]),
        )
        for source, expected_lines in cases:
            with self.subTest(source=source):
                with self.assertRaises(CompileError) as caught:
                    parse("#usda 1.0\n" + source, Path("test.usda"))
                self.assertEqual([int(line.split(":")[1]) for line in str(caught.exception).splitlines()],
                                 expected_lines)

    def test_semantic_easy_and_medium(self):
        self.assertEqual(self.good("sema", TESTS / "semantic/easy.usda"), "OK: 1 layer(s), 1 defined prim(s)\n")
        self.assertEqual(self.good("sema", EXAMPLES / "composition/scene.usda"), "OK: 4 layer(s), 5 defined prim(s)\n")

    def test_all_semantic_error_codes(self):
        names = ["unsupported_type", "wrong_type", "duplicate_prim", "duplicate_property",
                 "missing_file", "missing_reference", "cycle", "unknown_set", "unknown_variant",
                 "bad_relationship", "invalid_name", "duplicate_variant"]
        for i, name in enumerate(names, 1):
            with self.subTest(name=name):
                self.bad("sema", TESTS / f"semantic/{name}.usda", f"SEM{i:03d}")
        for name in ("bad_vector", "bad_array", "bad_int", "bad_bool"):
            with self.subTest(name=name):
                self.bad("sema", TESTS / f"semantic/{name}.usda", "SEM002")

    def test_diagnostic_single_line(self):
        # 문자열에서 복원된 줄바꿈도 오류 메시지를 여러 줄로 만들면 안 된다.
        cases = (
            (r'def Xform "bad\nname" {}', "SEM011", r"bad\nname"),
            (r'def Xform "bad\rname" {}', "SEM011", r"bad\rname"),
            (r'def Xform "bad\u2028name" {}', "SEM011", r"bad\u2028name"),
            (r'def Sphere "A" (variants = { string size = "bad\nchoice" }) '
             r'{ variantSet "size" = { "small" {} } }', "SEM009", r"bad\nchoice"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "bad.usda"
            for source, code, expected in cases:
                with self.subTest(code=code, expected=expected):
                    file.write_text("#usda 1.0\n" + source, encoding="utf-8")
                    result = cli("sema", file)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
                    self.assertRegex(result.stderr, rf":\d+:\d+: error\[{code}\]: .+\n$")
                    self.assertIn(expected, result.stderr)
                    self.assertNotIn("Traceback", result.stderr)

    def test_ast_unicode_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "unicode.usda"
            file.write_text('#usda 1.0\n' + r'def Xform "bad\ud800name" {}', encoding="utf-8")
            self.assertIn(r"bad\ud800name", self.good("parse", file))
            self.bad("sema", file, "SEM011")
            file.write_text('#usda 1.0\ndef Xform "A" { string label = "한글" }', encoding="utf-8")
            self.assertIn("한글", self.good("parse", file))

    def test_numeric_ranges(self):
        import math
        from semantic import FLOAT_MAX, DOUBLE_MAX
        # 경계값과 바로 다음 표현 가능한 값, 배열/벡터, bool, 비유한값 검사.
        for type_name, limit in (("float", FLOAT_MAX), ("double", DOUBLE_MAX)):
            for sign in (-1, 1):
                self.assertTrue(matches_type(type_name, sign * limit))
                self.assertFalse(matches_type(type_name, sign * math.nextafter(limit, math.inf)))
            for value in (True, math.inf, -math.inf, math.nan, 10**400):
                self.assertFalse(matches_type(type_name, value))
        for value in (-2**31, 2**31 - 1):
            self.assertTrue(matches_type("int", value))
        for value in (-2**31 - 1, 2**31):
            self.assertFalse(matches_type("int", value))
        self.assertTrue(matches_type("double3", (1e100, 0, 0)))
        for kind, size in (("float2", 2), ("float3", 3), ("float4", 4), ("color3f", 3), ("double3", 3)):
            limit = DOUBLE_MAX if kind == "double3" else FLOAT_MAX
            valid = (limit,) + (0,) * (size - 1)
            invalid = (-math.nextafter(limit, math.inf),) + (0,) * (size - 1)
            self.assertTrue(matches_type(kind, valid))
            self.assertFalse(matches_type(kind, invalid))
            self.assertTrue(matches_type(kind + "[]", [valid]))
            self.assertFalse(matches_type(kind + "[]", [valid, invalid]))
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "range.usda"
            for declaration in ("float v = 1e100", "double v = 1e309", "int v = 2147483648",
                                "float[] v = [1, -1e100]", "color3f[] v = [(1e100, 0, 0)]",
                                "double3 v = (1e309, 0, 0)"):
                with self.subTest(declaration=declaration):
                    file.write_text('#usda 1.0\ndef Xform "A" { ' + declaration + ' }', encoding="utf-8")
                    self.good("parse", file)
                    self.bad("sema", file, "SEM002")
            file.write_text('#usda 1.0\ndef Xform "A" { float a = 3.4e38 double b = 1e100 '
                            'double3 c = (1e100, 0, 0) int d = -2147483648 }', encoding="utf-8")
            stage = json.loads(self.good("ir", file))
            self.assertEqual(stage["/A"]["attributes"]["b"]["value"], 1e100)
            flattened = self.good("codegen", file)
            file.write_text(flattened, encoding="utf-8")
            self.assertEqual(json.loads(self.good("ir", file)), stage)

    def test_phase_independence(self):
        # 값의 타입 오류는 lex/parse에서 허용되고 sema에서만 검출된다.
        f = TESTS / "semantic/wrong_type.usda"
        self.good("lex", f)
        self.good("parse", f)
        self.bad("sema", f, "SEM002")
        # parse는 참조 파일을 읽지 않는다.
        f = TESTS / "semantic/missing_file.usda"
        self.good("parse", f)
        self.bad("sema", f, "SEM005")

    def test_ir_easy(self):
        stage = json.loads(self.good("ir", TESTS / "ir/easy.usda"))
        self.assertEqual(set(stage), {"/Ball"})
        self.assertEqual(stage["/Ball"]["attributes"]["radius"]["value"], 1)

    def test_submitted_example(self):
        actual = json.loads(self.good("ir", EXAMPLES / "scene.usda"))
        expected = json.loads((TESTS / "ir/expected_scene.json").read_text())
        self.assertEqual(actual, expected)
        actual = self.good("codegen", EXAMPLES / "scene.usda")
        self.assertEqual(actual, (TESTS / "integration/expected_scene.usda").read_text())

    def test_composition_medium(self):
        stage = json.loads(self.good("ir", EXAMPLES / "composition/scene.usda"))
        car = stage["/World/Car1"]
        self.assertEqual(car["attributes"]["priority"]["value"], 50)
        self.assertEqual(car["attributes"]["layerOnly"]["value"], 20)
        self.assertEqual(car["relationships"]["wheel"], "/World/Car1/Wheel")
        self.assertEqual(stage["/World/Car2"]["relationships"]["wheel"], "/World/Car2/Wheel")
        self.assertEqual(stage["/World/Car1/Wheel"]["attributes"]["radius"]["value"], 1.0)
        self.assertEqual(stage["/World/Car2/Wheel"]["attributes"]["radius"]["value"], .5)
        self.assertNotIn("/World/Ghost", stage)
        self.assertEqual(len(stage), 5)

    def test_strength_fallbacks(self):
        # 동일한 Property에서 강한 의견을 하나씩 제거하여 우선순위를 검증한다.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for source in (EXAMPLES / "composition").glob("*.usda"):
                (root / source.name).write_text(source.read_text(), encoding="utf-8")
            scene = root / "scene.usda"
            text = scene.read_text()
            for removed, expected in (("double priority = 50", 40), ("double priority = 40", 35), ("double priority = 35", 30), ("references = @./asset.usda@</Car>", 10)):
                # 네 번째 제거는 Car1의 Reference만 제거한다. 관련 over/rel은 남아도 안전하다.
                text = text.replace(removed, "", 1)
                scene.write_text(text, encoding="utf-8")
                stage = json.loads(self.good("ir", scene))
                self.assertEqual(stage["/World/Car1"]["attributes"]["priority"]["value"], expected)

    def test_cross_layer_over_kept_until_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "weak.usda").write_text('#usda 1.0\nover "A" { double value = 4 }', encoding="utf-8")
            f = root / "scene.usda"
            f.write_text('#usda 1.0\n(subLayers = [@weak.usda@])\ndef Xform "A" {}', encoding="utf-8")
            stage = json.loads(self.good("ir", f))
            self.assertEqual(stage["/A"]["attributes"]["value"]["value"], 4)

    def test_nested_dependency_relative_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sub").mkdir()
            (root / "sub/asset.usda").write_text('#usda 1.0\ndef Sphere "S" { double radius = 3 }', encoding="utf-8")
            (root / "sub/layer.usda").write_text('#usda 1.0\ndef Sphere "A" (references = @asset.usda@</S>) {}', encoding="utf-8")
            f = root / "scene.usda"
            f.write_text('#usda 1.0\n(subLayers = [@sub/layer.usda@])', encoding="utf-8")
            stage = json.loads(self.good("ir", f))
            self.assertEqual(stage["/A"]["attributes"]["radius"]["value"], 3)

    def test_reference_cycle_and_missing_in_unselected_variant(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / "a.usda"
            f.write_text('#usda 1.0\ndef Xform "A" (references = @b.usda@</B>) {}', encoding="utf-8")
            (root / "b.usda").write_text('#usda 1.0\ndef Xform "B" (references = @a.usda@</A>) {}', encoding="utf-8")
            self.bad("sema", f, "SEM007")
            (root / "b.usda").write_text('#usda 1.0\ndef Xform "B" {}', encoding="utf-8")
            f.write_text('#usda 1.0\ndef Xform "A" { variantSet "choice" = { "unused" { def Xform "R" (references = @b.usda@</Missing>) {} } } }', encoding="utf-8")
            self.bad("sema", f, "SEM006")

    def test_ir_error_and_robustness(self):
        for file, code in ((TESTS / "lexer/zero_bytes.usda", "LEX002"), (TESTS / "lexer/error.usda", "LEX001"), (TESTS / "parser/error.usda", "PAR001"), (TESTS / "semantic/bad_relationship.usda", "SEM010")):
            self.bad("ir", file, code)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "garbage.usda"
            f.write_bytes(b"\xff\xfe")
            self.bad("ir", f, "LEX001")
            f.write_text('#usda 1.0\n(subLayers = [@bad\x00file@])', encoding="utf-8")
            self.bad("ir", f, "LEX001")

    def test_codegen_roundtrip(self):
        for name in ("scene.usda", "composition/scene.usda"):
            source = EXAMPLES / name
            expected = json.loads(self.good("ir", source))
            text = self.good("codegen", source)
            self.assertNotRegex(text, r"\b(subLayers|references|variantSet|over)\b\s*[=\"]")
            with tempfile.TemporaryDirectory() as tmp:
                f = Path(tmp) / "flat.usda"
                f.write_text(text, encoding="utf-8")
                self.assertEqual(json.loads(self.good("ir", f)), expected)

    def test_generated_cases(self):
        # 고정 seed로 작은 Layer/override 조합을 만들고 독립적인 기대값과 비교한다.
        rng = random.Random(3204)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for case in range(8):
                expected, definitions, overrides = {}, [], []
                for index in range(rng.randint(1, 4)):
                    name = f"Ball{index}"
                    initial, updated = rng.randint(1, 10), rng.randint(11, 20)
                    definitions.append(f'def Sphere "{name}" {{ double radius = {initial} int id = {index} }}')
                    changed = rng.choice([True, False])
                    if changed:
                        overrides.append(f'over "{name}" {{ double radius = {updated} }}')
                    expected[f"/{name}"] = (updated if changed else initial, index)
                (root / "base.usda").write_text('#usda 1.0\n' + '\n'.join(definitions), encoding="utf-8")
                f = root / "scene.usda"
                f.write_text('#usda 1.0\n(subLayers = [@base.usda@])\n' + '\n'.join(overrides) + '\nover "Ghost" {}', encoding="utf-8")
                stage = json.loads(self.good("ir", f))
                self.assertEqual(set(stage), set(expected))
                for path, (radius, index) in expected.items():
                    self.assertEqual(stage[path]["attributes"]["radius"]["value"], radius)
                    self.assertEqual(stage[path]["attributes"]["id"]["value"], index)

    def test_unit_type_and_path(self):
        self.assertTrue(matches_type("color3f[]", [(1, 0, 0)]))
        self.assertTrue(matches_type("float[]", []))
        self.assertFalse(matches_type("double", True))
        self.assertFalse(matches_type("float3", [1, 2, 3]))
        self.assertEqual(remap("/Car/Wheel", "/Car", "/World/A"), "/World/A/Wheel")
        self.assertEqual(remap("/Carpet/Wheel", "/Car", "/World/A"), "/Carpet/Wheel")

    def test_cross_opinion_type_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "base.usda").write_text('#usda 1.0\ndef Xform "W" {\n double radius = 1.0\n rel target = </W>\n}', encoding="utf-8")
            scene = root / "scene.usda"
            # 속성 타입 충돌(double vs string) -> SEM002
            scene.write_text('#usda 1.0\n(subLayers = [@./base.usda@])\nover "W" { string radius = "big" }', encoding="utf-8")
            self.bad("sema", scene, "SEM002")
            # rel vs Attribute 충돌 -> SEM002
            scene.write_text('#usda 1.0\n(subLayers = [@./base.usda@])\nover "W" { int target = 42 }', encoding="utf-8")
            self.bad("sema", scene, "SEM002")
            # 동일 Prim 내 Variant vs Local 타입 충돌 -> SEM002
            scene.write_text('#usda 1.0\ndef Sphere "S" (variants = { string v = "a" }) {\n variantSet "v" = { "a" { double r = 1.0 } }\n int r = 2\n}', encoding="utf-8")
            self.bad("sema", scene, "SEM002")
            # Prim type_name 재정의(def Cube가 def Sphere 덮어씀)는 허용
            (root / "base.usda").write_text('#usda 1.0\ndef Sphere "W" { double r = 1.0 }', encoding="utf-8")
            scene.write_text('#usda 1.0\n(subLayers = [@./base.usda@])\ndef Cube "W" { double s = 2.0 }', encoding="utf-8")
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/W"]["type"], "Cube")

    def test_cross_layer_and_reference_variant_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "asset.usda").write_text(
                '#usda 1.0\ndef Cube "Crate" (\n variants = { string size = "small" }\n) {\n'
                ' variantSet "size" = {\n  "small" { double val = 1.0\n double onlySmall = 9.0 }\n'
                '  "large" { double val = 3.0 }\n }\n}',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            # SubLayer의 Variant를 상위 over에서 선택
            scene.write_text(
                '#usda 1.0\n(subLayers = [@./asset.usda@])\n'
                'over "Crate" (variants = { string size = "large" }) {}',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/Crate"]["attributes"]["val"]["value"], 3.0)
            self.assertNotIn("onlySmall", stage["/Crate"]["attributes"])

            # Reference 대상의 Variant를 호출자에서 선택(기존 선택 덮어쓰기)
            scene.write_text(
                '#usda 1.0\ndef Cube "MyCrate" (\n references = @./asset.usda@</Crate>\n variants = { string size = "large" }\n) {}',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/MyCrate"]["attributes"]["val"]["value"], 3.0)
            self.assertNotIn("onlySmall", stage["/MyCrate"]["attributes"])

            # SubLayer(strong) -> SubLayer(weak) 전이적 Variant 선택 오버라이드
            (root / "strong.usda").write_text('#usda 1.0\nover "Crate" (variants = { string size = "large" }) {}', encoding="utf-8")
            scene.write_text('#usda 1.0\n(subLayers = [@./strong.usda@, @./asset.usda@])', encoding="utf-8")
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/Crate"]["attributes"]["val"]["value"], 3.0)

            # 존재하지 않는 VariantSet / Choice 검사
            scene.write_text('#usda 1.0\n(subLayers = [@./asset.usda@])\nover "Crate" (variants = { string nope = "x" }) {}', encoding="utf-8")
            self.bad("sema", scene, "SEM008")
            scene.write_text('#usda 1.0\n(subLayers = [@./asset.usda@])\nover "Crate" (variants = { string size = "huge" }) {}', encoding="utf-8")
            self.bad("sema", scene, "SEM009")

    def test_variantsets_metadata_ordering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\ndef Xform "W" (\n'
                ' prepend variantSets = ["style", "size"]\n'
                ' variants = { string size = "large"\n string style = "sport" }\n) {\n'
                ' variantSet "size" = { "large" { double p = 10 } }\n'
                ' variantSet "style" = { "sport" { double p = 20 } }\n}',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            self.assertEqual(stage["/W"]["attributes"]["p"]["value"], 20)

    def test_standard_layer_metadata_multi_ref_and_untyped_def(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.usda").write_text(
                '#usda 1.0\n(\n defaultPrim = "Root"\n upAxis = "Y"\n)\n'
                'def "Root" {\n double x = 1.0\n double aOnly = 10.0\n}',
                encoding="utf-8",
            )
            (root / "b.usda").write_text(
                '#usda 1.0\ndef Xform "B" {\n double x = 2.0\n double bOnly = 20.0\n}',
                encoding="utf-8",
            )
            scene = root / "scene.usda"
            scene.write_text(
                '#usda 1.0\n(\n defaultPrim = "World"\n upAxis = "Z"\n metersPerUnit = 1.0\n doc = "demo"\n)\n'
                'def "World" (\n references = [@./a.usda@, @./b.usda@</B>]\n) {}\n'
                'def "Plain" {\n int flag = 1\n}',
                encoding="utf-8",
            )
            stage = json.loads(self.good("ir", scene))
            # untyped def는 기존 약한 의견(b.usda의 Xform)의 타입을 지우지 않는다.
            self.assertEqual(stage["/World"]["type"], "Xform")
            # 타입 의견이 전혀 없는 untyped def는 type=None으로 유지되며 prune되지 않는다.
            self.assertIsNone(stage["/Plain"]["type"])
            # 리스트 앞쪽(@./a.usda@)이 더 강함
            self.assertEqual(stage["/World"]["attributes"]["x"]["value"], 1.0)
            self.assertEqual(stage["/World"]["attributes"]["aOnly"]["value"], 10.0)
            self.assertEqual(stage["/World"]["attributes"]["bOnly"]["value"], 20.0)

            flattened = self.good("codegen", scene)
            self.assertIn('defaultPrim = "World"', flattened)
            self.assertIn('upAxis = "Z"', flattened)
            self.assertIn('def "Plain" {', flattened)
            flat_file = root / "flat.usda"
            flat_file.write_text(flattened, encoding="utf-8")
            self.assertEqual(json.loads(self.good("ir", flat_file)), stage)

            # defaultPrim 없는 파일 경로 생략 참조 -> SEM006
            scene.write_text('#usda 1.0\ndef "World" (references = @./b.usda@) {}', encoding="utf-8")
            self.bad("sema", scene, "SEM006")
            # 중복 레이어 메타데이터 -> SEM012
            scene.write_text('#usda 1.0\n(\n upAxis = "Y"\n upAxis = "Z"\n)\ndef "World" {}', encoding="utf-8")
            self.bad("sema", scene, "SEM012")
            # 잘못된 defaultPrim 타입/이름 -> SEM002 / SEM011
            scene.write_text('#usda 1.0\n(defaultPrim = 123)\ndef "World" {}', encoding="utf-8")
            self.bad("sema", scene, "SEM002")
            scene.write_text('#usda 1.0\n(defaultPrim = "bad-name")\ndef "World" {}', encoding="utf-8")
            self.bad("sema", scene, "SEM011")

    def test_prim_level_cycle_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 서로 다른 Prim을 상호 참조하는 경우 (비순환) -> 허용
            a = root / "a.usda"
            b = root / "b.usda"
            a.write_text('#usda 1.0\ndef Xform "W" { double x = 1 }\ndef Xform "X" (references = @./b.usda@</Y>) {}', encoding="utf-8")
            b.write_text('#usda 1.0\ndef Xform "Y" { double y = 2 }\ndef Xform "Z" (references = @./a.usda@</W>) {}', encoding="utf-8")
            stage_a = json.loads(self.good("ir", a))
            stage_b = json.loads(self.good("ir", b))
            self.assertEqual(stage_a["/X"]["attributes"]["y"]["value"], 2)
            self.assertEqual(stage_b["/Z"]["attributes"]["x"]["value"], 1)

            # 같은 파일 내 비겹침 자기 참조 (B -> A) -> 허용
            a.write_text('#usda 1.0\ndef Xform "A" { double x = 1 }\ndef Xform "B" (references = @./a.usda@</A>) {}', encoding="utf-8")
            stage_self = json.loads(self.good("ir", a))
            self.assertEqual(stage_self["/B"]["attributes"]["x"]["value"], 1)

            # 혼합 subLayers + references 순환 -> SEM007
            sub = root / "sub.usda"
            sub.write_text('#usda 1.0\ndef Xform "A" (references = @./a.usda@</A>) {}', encoding="utf-8")
            a.write_text('#usda 1.0\n(subLayers = [@./sub.usda@])\nover "A" {}', encoding="utf-8")
            self.bad("sema", a, "SEM007")

            # 조상-자손 경로 겹침 자기 참조 -> SEM007
            a.write_text('#usda 1.0\ndef Xform "A" {\n def Xform "B" (references = @./a.usda@</A>) {}\n}', encoding="utf-8")
            self.bad("sema", a, "SEM007")

            # 직접 순환(a/X -> b/Y -> a/X) -> SEM007
            a.write_text('#usda 1.0\ndef Xform "X" (references = @./b.usda@</Y>) {}', encoding="utf-8")
            b.write_text('#usda 1.0\ndef Xform "Y" (references = @./a.usda@</X>) {}', encoding="utf-8")
            self.bad("sema", a, "SEM007")

            # 선택되지 않은 Variant 내부 순환 참조 -> SEM007
            a.write_text(
                '#usda 1.0\ndef Xform "X" {\n variantSet "v" = {\n  "unused" {\n'
                '   def Xform "R" (references = @./b.usda@</Y>) {}\n  }\n }\n}',
                encoding="utf-8",
            )
            b.write_text('#usda 1.0\ndef Xform "Y" (references = @./a.usda@</X>) {}', encoding="utf-8")
            self.bad("sema", a, "SEM007")

    @unittest.skipIf(os.name == "nt", "run.sh requires bash; Python CLI is tested above")
    def test_official_run_sh(self):
        result = subprocess.run([str(ROOT / "run.sh"), "--phase", "ir", str(EXAMPLES / "scene.usda")],
                                cwd=TESTS, env={**os.environ, "PYTHON": sys.executable},
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("/World/Ball", json.loads(result.stdout))
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
