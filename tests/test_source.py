"""取り込みのテスト (Node 版 aegis-lib-p2p の source テストの鏡像)。

📌 1回取得 (fetch_once) を差し替えて検証する。作法の固定:
- 4xx は即失敗、5xx とネットワークエラーはリトライ
  (fetch_json_with_retry。本パッケージが正の置き場)
- fetch_p2p_history はコード (551 / 552 / 556) ごとに変換器を
  振り分け、offset は指定時のみ URL へ付く
"""

import _bootstrap  # noqa: F401
import json
import unittest
from pathlib import Path

from aegis_lib_p2p import HttpError, fetch_json_with_retry, fetch_p2p_history
from aegis_lib_p2p.source import P2pFetchOptions

_FIXTURES = Path(__file__).parent / "fixtures"
FAST = P2pFetchOptions(delays_ms=[1, 1])


def fixture(name: str):
    return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))


def _no_sleep(_seconds: float) -> None:
    pass


class FetchJsonWithRetryTest(unittest.TestCase):
    def test_4xxは即失敗する(self):
        seen: list[str] = []

        def once(url: str, _timeout: float):
            seen.append(url)
            raise HttpError(404, url)

        with self.assertRaises(HttpError) as ctx:
            fetch_json_with_retry(
                "https://example.invalid/x", FAST, fetch_once=once, sleep=_no_sleep
            )
        self.assertEqual(ctx.exception.status, 404)
        self.assertEqual(len(seen), 1)

    def test_5xxはリトライして後の成功を返す(self):
        calls = {"n": 0}

        def once(url: str, _timeout: float):
            calls["n"] += 1
            if calls["n"] == 1:
                raise HttpError(503, url)
            return {"ok": True}

        data = fetch_json_with_retry(
            "https://example.invalid/x", FAST, fetch_once=once, sleep=_no_sleep
        )
        self.assertEqual(data, {"ok": True})
        self.assertEqual(calls["n"], 2)

    def test_ネットワークエラーはリトライする(self):
        calls = {"n": 0}

        def once(_url: str, _timeout: float):
            calls["n"] += 1
            if calls["n"] < 3:
                raise TypeError("fetch failed")
            return [1, 2]

        data = fetch_json_with_retry(
            "https://example.invalid/x", FAST, fetch_once=once, sleep=_no_sleep
        )
        self.assertEqual(data, [1, 2])
        self.assertEqual(calls["n"], 3)

    def test_リトライを使い切ると最後のエラーを投げる(self):
        calls = {"n": 0}

        def once(url: str, _timeout: float):
            calls["n"] += 1
            raise HttpError(500, url)

        with self.assertRaises(HttpError) as ctx:
            fetch_json_with_retry(
                "https://example.invalid/x", FAST, fetch_once=once, sleep=_no_sleep
            )
        self.assertEqual(ctx.exception.status, 500)
        self.assertEqual(calls["n"], 3)  # 初回 + リトライ2回


class FetchP2pHistoryTest(unittest.TestCase):
    def _stub(self, body, seen: list[str]):
        def once(url: str, _timeout: float):
            seen.append(url)
            return body

        return once

    def test_551は地震の下書きと_offset_なし_url(self):
        seen: list[str] = []
        drafts = fetch_p2p_history(
            551, 20, fetch_once=self._stub(fixture("p2p-551.json"), seen), sleep=_no_sleep
        )
        self.assertGreaterEqual(len(drafts), 1)
        self.assertEqual(drafts[0].kind, "quake")
        self.assertEqual(seen[0], "https://api.p2pquake.net/v2/history?codes=551&limit=20")

    def test_552は津波の下書きと_offset_つき_url(self):
        seen: list[str] = []
        drafts = fetch_p2p_history(
            552, 5, 5, fetch_once=self._stub(fixture("p2p-552.json"), seen), sleep=_no_sleep
        )
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].kind, "tsunami")
        self.assertEqual(
            seen[0], "https://api.p2pquake.net/v2/history?codes=552&limit=5&offset=5"
        )

    def test_556は_eew_の下書きを返す(self):
        seen: list[str] = []
        drafts = fetch_p2p_history(
            556, 20, fetch_once=self._stub(fixture("p2p-556.json"), seen), sleep=_no_sleep
        )
        self.assertEqual(len(drafts), 2)
        self.assertTrue(all(d.kind == "eew" for d in drafts))

    def test_9611は感知情報の下書きを返す(self):
        seen: list[str] = []
        drafts = fetch_p2p_history(
            9611, 20, fetch_once=self._stub(fixture("p2p-9611.json"), seen), sleep=_no_sleep
        )
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].kind, "userquake")
        self.assertEqual(seen[0], "https://api.p2pquake.net/v2/history?codes=9611&limit=20")

    def test_形式の壊れた履歴は例外になる(self):
        seen: list[str] = []
        with self.assertRaises(ValueError):
            fetch_p2p_history(
                551,
                20,
                fetch_once=self._stub({"error": "oops"}, seen),
                sleep=_no_sleep,
            )


if __name__ == "__main__":
    unittest.main()
