# aegis-lib-p2p (Python 版)

P2P地震情報 経路の取り込みライブラリの Python 版。
Node 版 `aegis-lib-p2p` の移植で、外部の開発者が自分の
プログラムへ解析処理を組み込めるよう、両言語で同じ挙動を
提供する (二言語方針は `https://github.com/aegis-app/aegis-lib-core/blob/main/SPLIT-PLAN.md` 参照)。

- 変換 (`convert`): P2P 履歴 JSON を下書きへ変換する
  - 551 地震情報 (`parse_quakes`): 複数報をグルーピングして
    1イベントに統合する。震央座標の近接判定 (50km 以内) は
    共有基盤の `haversine_km` を使う (本段で core-py へ追加)
  - 552 津波予報 (`parse_tsunamis`): grade は閉じた語彙へ
    正規化し、最上位グレードをイベント級とする
  - 556 緊急地震速報（警報） (`parse_eews`): 同一視キー
    (base_key) は Node 版・他経路と完全に一致させる
  - 9611 地震感知情報 (`parse_userquake_evaluations`): ユーザ
    報告の集計評価をエピソード単位 (同一視キー
    `9611:<started_at>`、最新報へ統合) に変換する。地域別の
    confidence の -1 (判定不能センチネル) は None へ正規化し、
    地域名は P2PQuake 公式の EPSP 地域コード表
    (p2pquake/epsp-specifications の epsp-area.csv、369 件)
    から引く。計器観測ではなくユーザ報告である点に注意
  - 形式の壊れた応答は「成功・0件」に化けさせず例外にする
    (判断記録 37)
- HTTP 取得 (`source`): `fetch_p2p_history(code, limit, offset=0)`
  が履歴 API を取得して変換する。リトライつき取得
  (`fetch_json_with_retry` / `HttpError`) の正の置き場は
  Node 版と同じく本パッケージ (aegis-lib-foreign-py /
  aegis-lib-wolfx-py は同じ作法の複製を同梱)
- 型 (`types`): `QuakeDraft` / `EewDraft` / `TsunamiDraft` /
  `UserquakeDraft` 等
  (dataclass。属性は snake_case、`to_dict()` が Node 版と同一の
  camelCase 辞書を返す)

依存: `aegis-lib-core` (Python 版。数値解釈・同一視キー規則・
2点間距離)、Python 標準ライブラリのみ (Python 3.11+)

## 使い方 (Python)

変換だけを使う場合 (取得は自前で行う組み込み):

```python
import json
from aegis_lib_p2p import parse_quakes

drafts = parse_quakes(json.load(open("history-551.json")))
for d in drafts:
    print(d.hypocenter, d.max_scale)
```

取得から変換までを使う場合:

```python
from aegis_lib_p2p import fetch_p2p_history

drafts = fetch_p2p_history(556, 20)
for d in drafts:
    print(d.base_key, d.est_scale)
```

## 使い方 (Node 版・参考)

```ts
import { fetchP2pHistory } from "aegis-lib-p2p";

const drafts = await fetchP2pHistory(551, 20);
for (const d of drafts) {
  if (d.kind === "quake") console.log(d.hypocenter, d.maxScale);
}
```

## Node 版との契約 (言語間契約テスト)

- フィクスチャ (P2P の実 JSON) は Node 版と同一のものを同梱する
- `tests/fixtures/expected/` は Node 版の変換器 (dist ビルド) の
  出力そのもので、Python 版の出力が完全一致することを
  `tests/test_contract.py` で固定している。再生成手順: Node 版
  リポジトリで `npm run build` し、`dist/src/convert.js` の
  `parseQuakes` / `parseTsunamis` / `parseEews` を実フィクスチャ
  へ通して戻り値を JSON 化し、本フォルダへ置く
- 出力に影響する JavaScript の癖は再現している: Number() の
  数値解釈と座標キーの toFixed 丸め (共有基盤)、Date の ISO
  解釈の繰り越し (2月31日→3月3日、24:00→翌日0時。p2p_time)
- 表現差として意図的に残しているもの: 数値は Python の float
  で保持する (JSON として等価。契約テストは構造で比較)。
  String(数値) の整形は 1e21 以上の指数表記など実電文に
  現れない範囲を再現しない。時刻解釈で西暦 0000 年は Python
  の datetime で表現できないため解釈不能とする

## テスト

```sh
python -m unittest discover -s tests   # 23件 (変換の鏡像11 + 取得の鏡像8 + 契約4)
```

ローカル開発では未インストールでも回せるよう、テストが兄弟
リポジトリ `aegis-lib-core-py` の src を自動で参照する。配布時は
`pip install ../aegis-lib-core-py` のように依存を導入すること。
