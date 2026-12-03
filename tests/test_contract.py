"""言語間契約テスト: Node 版 aegis-lib-p2p の出力との完全一致。

期待値 (tests/fixtures/expected/) は Node 版の dist ビルドで
実フィクスチャを変換した実出力。Python 版の to_dict() が
構造として完全一致することを固定する (SPLIT-PLAN §7.2)。
数値は int / float の表記差を吸収して比較する (45 と 45.0 は
同じ値として扱う)。
"""

import _bootstrap  # noqa: F401
import json
import unittest
from pathlib import Path

from aegis_lib_p2p import parse_eews, parse_quakes, parse_tsunamis

_FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str):
    return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))


def expected(name: str):
    return json.loads((_FIXTURES / "expected" / name).read_text(encoding="utf-8"))


class ContractTest(unittest.TestCase):
    def test_551_国内地震が_node_版と一致する(self):
        actual = [d.to_dict() for d in parse_quakes(fixture("p2p-551.json"))]
        self.assertEqual(actual, expected("quakes.json"))

    def test_551_国外混在が_node_版と一致する(self):
        actual = [d.to_dict() for d in parse_quakes(fixture("p2p-551-foreign.json"))]
        self.assertEqual(actual, expected("quakes-foreign.json"))

    def test_552_津波が_node_版と一致する(self):
        actual = [d.to_dict() for d in parse_tsunamis(fixture("p2p-552.json"))]
        self.assertEqual(actual, expected("tsunamis.json"))

    def test_556_eew_が_node_版と一致する(self):
        actual = [d.to_dict() for d in parse_eews(fixture("p2p-556.json"))]
        self.assertEqual(actual, expected("eews.json"))


if __name__ == "__main__":
    unittest.main()
