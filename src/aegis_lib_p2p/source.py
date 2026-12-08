"""P2P地震情報 API の取り込み (551 / 552 / 556 / 9611) (Python 版)。

📌 P2P 履歴 API をポーリングし、変換器 (convert) で共通
フォーマットの下書きへ変換する。本モジュールは取得 (リトライ
つき fetch) だけを担い、変換規則は変換器側に一本化する。
API: https://api.p2pquake.net/v2/history?codes=<code>&limit=<n>
  551 = 地震情報 / 552 = 津波予報 / 556 = 緊急地震速報（警報）
  9611 = 地震感知情報 (ユーザ報告の集計評価)
  ※ 554 は「緊急地震速報 発表検出」のみで中身を持たないため使わない。

📌 リトライつき取得 (fetch_json_with_retry / HttpError) の正の
置き場は Node 版・Python 版とも本パッケージ (aegis-lib-p2p)。
先に分離した aegis-lib-foreign / aegis-lib-wolfx (と各 Python 版)
は同じ作法の複製を内部に同梱している (作法を変えるときは各
パッケージの複製もそろえること)。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Union

from aegis_lib_core import USER_AGENT

from .convert import parse_eews, parse_quakes, parse_tsunamis, parse_userquake_evaluations
from .types import EewDraft, QuakeDraft, TsunamiDraft, UserquakeDraft

# 🌐 P2P 履歴 API のベース URL
P2P_HISTORY_URL = "https://api.p2pquake.net/v2/history"

# 📥 P2P 経路が生成する下書きの判別共用体 (Node 版 P2pDraft 相当)
P2pDraft = Union[QuakeDraft, TsunamiDraft, EewDraft, UserquakeDraft]


# ------------------------------------------
# 🔄 取得 (リトライつき)
# ------------------------------------------
# ⏳ リトライ規則は Aegis Discord Bot の fetchHistory (v1.5.2) と同じ:
# ネットワークエラーと HTTP 5xx のみ最大3回 (初回+リトライ2回、
# 待機 1秒→3秒)、4xx は即失敗。タイムアウトは15秒/回
@dataclass
class P2pFetchOptions:
    """リトライつき取得のオプション (Node 版 P2pFetchOptions 相当)。"""

    # ⏳ リトライ間隔 (ms)。要素数が試行回数-1 になる
    delays_ms: list[float] = field(default_factory=lambda: [1000, 3000])
    # ⏱️ 1回あたりのタイムアウト (ms)
    timeout_ms: float = 15000


class HttpError(Exception):
    """HTTP ステータス由来の失敗。4xx か 5xx かでリトライ可否を判定する。"""

    def __init__(self, status: int, url: str) -> None:
        super().__init__(f"HTTP {status} ({url})")
        self.status = status
        self.url = url


# 🔄 1回だけ JSON を取得する処理の差し替え口 (テスト用)
FetchJsonOnce = Callable[[str, float], object]


def _fetch_json_once(url: str, timeout_ms: float) -> object:
    """urllib で JSON を1回取得する。HTTP エラーは HttpError。"""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout_ms / 1000) as res:
            body: bytes = res.read()
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, url) from e
    return json.loads(body.decode("utf-8"))


def fetch_json_with_retry(
    url: str,
    options: P2pFetchOptions | None = None,
    *,
    fetch_once: FetchJsonOnce | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> object:
    """リトライつきで JSON を取得する (Node 版 fetchJsonWithRetry と同じ作法)。"""
    opts = options if options is not None else P2pFetchOptions()
    once = fetch_once if fetch_once is not None else _fetch_json_once
    delays = opts.delays_ms
    last_error: BaseException | None = None
    for attempt in range(len(delays) + 1):
        try:
            return once(url, opts.timeout_ms)
        except HttpError as e:
            # ⏳ 4xx は即失敗。それ以外 (ネットワークエラー・5xx) はリトライする
            if e.status < 500:
                raise
            last_error = e
        except Exception as e:  # noqa: BLE001 (Node 版も全例外をリトライ対象にする)
            last_error = e
        if attempt < len(delays):
            sleep(delays[attempt] / 1000)
    assert last_error is not None
    raise last_error


def fetch_p2p_history(
    code: int,
    limit: int,
    offset: int = 0,
    *,
    fetch_once: FetchJsonOnce | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[P2pDraft]:
    """P2P 履歴 API から指定コードの履歴を取得して変換する。

    offset は履歴のページングで、ポーリング窓を広げて電文の
    取りこぼしを減らすために使う (ハブ側が満杯時に2ページ目まで
    広げる)。
    """
    if code not in (551, 552, 556, 9611):
        raise ValueError(f"未対応の P2P コードです: {code}")
    offset_part = f"&offset={int(offset)}" if offset > 0 else ""
    data = fetch_json_with_retry(
        f"{P2P_HISTORY_URL}?codes={code}&limit={limit}{offset_part}",
        fetch_once=fetch_once,
        sleep=sleep,
    )
    if code == 551:
        return parse_quakes(data)
    if code == 552:
        return parse_tsunamis(data)
    if code == 9611:
        return parse_userquake_evaluations(data)
    return parse_eews(data)
