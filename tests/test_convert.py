"""変換のテスト (Node 版 aegis-lib-p2p の convert テストの鏡像)。

フィクスチャは実電文 (tests/fixtures/)。変換は純粋関数のため
時計固定は不要 (時刻は入力データの中だけにある)。
"""

import _bootstrap  # noqa: F401
import copy
import json
import unittest
from pathlib import Path

from aegis_lib_p2p import parse_eews, parse_quakes, parse_tsunamis

_FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str):
    return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))


class QuakeConversionTest(unittest.TestCase):
    def test_実フィクスチャを共通形式へ変換する(self):
        quakes = parse_quakes(fixture("p2p-551.json"))
        self.assertGreaterEqual(len(quakes), 1)
        q = quakes[0]
        self.assertEqual(q.kind, "quake")
        self.assertEqual(q.hypocenter, "熊本県天草・芦北地方")
        self.assertEqual(q.max_scale, 20)
        self.assertEqual(q.foreign, False)
        # 🌍 同一視キーは groupKey 形式 (発生時刻 + 座標丸め)
        self.assertEqual(q.key, "551:2026/11/19 06:41:00|@32.3,130.4")
        self.assertTrue(any(p.pref == "熊本県" and p.scale == 20 for p in q.pref_scales))
        self.assertTrue(
            any(p.name == "球磨村渡" and p.scale == 20 and p.is_area is False for p in q.points)
        )
        self.assertEqual(q.top_point, "球磨村渡")

    def test_国外地震はフラグと発生時刻と津波コメントを保持する(self):
        quakes = parse_quakes(fixture("p2p-551-foreign.json"))
        foreign = [q for q in quakes if q.foreign]
        self.assertEqual(len(foreign), 2)
        for q in foreign:
            self.assertEqual(q.issue_type, "Foreign")
            self.assertEqual(q.max_scale, -1)
        domestic = [q for q in quakes if not q.foreign]
        self.assertEqual(len(domestic), 1)
        self.assertEqual(domestic[0].issue_type, "DetailScale")
        indo = next(q for q in foreign if q.hypocenter == "インドネシア付近")
        self.assertEqual(indo.magnitude, 6.4)
        self.assertEqual(indo.origin_time, "2026/11/19 05:58:00")
        self.assertEqual(indo.tsunami_text, "この地震による津波の心配はありません。")
        pacific = next(
            q for q in quakes if q.tsunami_text == "太平洋の広域に津波発生の可能性があります。"
        )
        self.assertTrue(pacific.origin_time)

    def test_国内電文の欠落は_null_になる(self):
        q = parse_quakes(fixture("p2p-551.json"))[0]
        self.assertEqual(q.origin_time, q.time)
        self.assertIsNone(q.tsunami_text)

    def test_速報のみでも県別震度と地域点を保持する(self):
        data = [
            {
                "id": "s1",
                "issue": {"time": "2026/11/20 21:47:33", "type": "ScalePrompt", "correct": "None"},
                "time": "2026/11/20 21:47:33",
                "earthquake": {
                    "time": "2026/11/20 21:46:00",
                    "maxScale": 40,
                    "domesticTsunami": "Checking",
                    "hypocenter": {
                        "name": "",
                        "magnitude": -1,
                        "depth": -1,
                        "latitude": -200,
                        "longitude": -200,
                    },
                },
                "points": [
                    {"pref": "熊本県", "addr": "熊本県天草・芦北", "scale": 40, "isArea": True},
                    {"pref": "鹿児島県", "addr": "鹿児島県薩摩", "scale": 30, "isArea": True},
                ],
            }
        ]
        [q] = parse_quakes(data)
        self.assertEqual(
            [p.to_dict() for p in q.pref_scales],
            [{"pref": "熊本県", "scale": 40}, {"pref": "鹿児島県", "scale": 30}],
        )
        self.assertTrue(len(q.points) == 2 and all(p.is_area for p in q.points))
        self.assertEqual(q.top_point, "熊本県天草・芦北")
        self.assertEqual(q.top_point_is_area, True)

    def test_同じ国外地震の続報は1件に統合される(self):
        items = fixture("p2p-551-foreign.json")
        indo = next(i for i in items if i["earthquake"]["hypocenter"]["name"] == "インドネシア付近")
        follow_up = copy.deepcopy(indo)
        follow_up["id"] = "foreign-followup-002"
        follow_up["time"] = "2026/11/19 06:15:00"
        follow_up["issue"] = {**indo["issue"], "time": "2026/11/19 06:15:00"}
        quakes = parse_quakes([indo, follow_up])
        matches = [q for q in quakes if q.hypocenter == "インドネシア付近"]
        self.assertEqual(len(matches), 1)
        self.assertTrue(matches[0].key.startswith("551:2026/11/19 05:58:00|"))

    def test_不正な入力は空配列でなく例外になる(self):
        # 🛡️ 判断記録 37: 形式変更を「成功・0件」に化けさせない
        with self.assertRaises(ValueError):
            parse_quakes(None)
        with self.assertRaises(ValueError):
            parse_quakes({})
        with self.assertRaises(ValueError):
            parse_quakes([None, {"earthquake": None}])
        # 📌 空配列は構造が保証する正当な0件
        self.assertEqual(parse_quakes([]), [])


class TsunamiConversionTest(unittest.TestCase):
    def test_予報を最上位グレードと区域詳細つきで変換する(self):
        tsunamis = parse_tsunamis(fixture("p2p-552.json"))
        self.assertEqual(len(tsunamis), 1)
        t = tsunamis[0]
        self.assertEqual(t.kind, "tsunami")
        self.assertEqual(t.key, "552:synthetic-552-001")
        self.assertEqual(t.grade, "Watch")
        self.assertEqual(t.cancelled, False)
        self.assertEqual(len(t.areas), 2)
        self.assertEqual(t.areas[0].max_height_label, "1m")
        self.assertEqual(t.areas[0].max_height_value, 1)
        self.assertEqual(t.areas[1].max_height_value, 1)
        self.assertEqual(t.areas[0].arrival_label, "07:10")
        self.assertEqual(t.areas[1].first_height_condition, "第1波の到達を確認")


class StructureGuardTest(unittest.TestCase):
    def test_552_556_非配列と全滅は例外になる(self):
        with self.assertRaises(ValueError):
            parse_tsunamis(None)
        with self.assertRaises(ValueError):
            parse_tsunamis({})
        with self.assertRaises(ValueError):
            parse_eews(None)
        with self.assertRaises(ValueError):
            parse_eews({})
        with self.assertRaises(ValueError):
            parse_eews([{"foo": 1}, {"bar": 2}])
        self.assertEqual(parse_tsunamis([]), [])
        self.assertEqual(parse_eews([]), [])


class EewConversionTest(unittest.TestCase):
    def test_警報本体を変換する(self):
        eews = parse_eews(fixture("p2p-556.json"))
        self.assertEqual(len(eews), 2)
        first = next(e for e in eews if e.serial == 1)
        self.assertEqual(first.is_warn, True)
        self.assertEqual(first.cancel, False)
        self.assertEqual(first.event_id, "20261119022225")
        self.assertEqual(first.est_scale, 45)  # areas の scaleFrom 最大値
        self.assertEqual(first.est_magnitude, 4.6)
        self.assertEqual(first.hypocenter, "熊本県天草・芦北地方")
        self.assertEqual(first.base_key, "eew-id:20261119022225")
        self.assertEqual(first.key, first.base_key)
        self.assertTrue(
            any(a.name == "熊本県天草・芦北" and a.scale == 45 for a in first.area_scales)
        )
        # 📌 arrivalTime が null の地域は到達予想に入らない
        self.assertEqual(len(first.area_arrivals), 2)
        amakusa = next(a for a in first.area_scales if a.name == "熊本県天草・芦北")
        self.assertEqual(amakusa.scale, 45)
        self.assertEqual(amakusa.scale_to, 99)
        kumamoto = next(a for a in first.area_scales if a.name == "熊本県熊本地方")
        self.assertEqual(kumamoto.scale_to, 40)
        # 📌 556 に最終報の概念は無いため isFinal は常に False
        self.assertEqual(first.is_final, False)

    def test_取消は同じ_base_key_に_cancel_を付ける(self):
        eews = parse_eews(fixture("p2p-556.json"))
        cancel = next(e for e in eews if e.serial == 2)
        self.assertEqual(cancel.cancel, True)
        self.assertEqual(cancel.key, f"{cancel.base_key}-cancel")
        self.assertEqual(cancel.base_key, "eew-id:20261119022225")

    def test_event_id_が無い場合は発生時刻と座標へフォールバックする(self):
        raw = copy.deepcopy(fixture("p2p-556.json"))
        del raw[0]["issue"]["eventId"]
        eew = parse_eews(raw)[0]
        self.assertIsNone(eew.event_id)
        self.assertEqual(eew.base_key, "eew-2026/11/19 02:22:25@32.3,130.5")


if __name__ == "__main__":
    unittest.main()
