"""P2P 経路のイベント型 (地震・EEW・津波) (Node 版 aegis-lib-p2p の types の Python 版)。

📌 封筒 (A2sEventBase) を含むフィールド名・規則は Node 版と同一に
保ち、`to_dict()` は Node 版のオブジェクトと同じ camelCase の
辞書を返す (言語間契約。tests/test_contract.py で Node 版の出力
と一致することを固定している)。
📌 地震の形は aegis-lib-foreign-py が、EEW の形は
aegis-lib-wolfx-py が先に分離したものと同一に保つ (経路間で形が
食い違うと同一視・統合が崩れるため)。津波の形と grade の語彙は
本パッケージ (552 の経路) が正になる。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# 🌊 津波の見通し (tsunamiKind) の閉じた語彙 (判断記録 24)。
# 国外経路 (USGS / EMSC / BMKG / CWA) が出すのは
# {None, Warning, Unknown} の部分集合
TSUNAMI_KINDS: tuple[str, ...] = (
    "None",
    "Checking",
    "NonEffective",
    "Forecast",
    "Advisory",
    "Warning",
    "Unknown",
)


def normalize_tsunami_kind(value: object) -> str:
    """tsunamiKind の正規化。語彙外 (未知の分類・空・非文字列) は "Unknown" へ倒す。"""
    return value if isinstance(value, str) and value in TSUNAMI_KINDS else "Unknown"



# 🌊 津波情報の grade の閉じた語彙 (判断記録 24)。イベント級は
# 区域級の最上位判定 (MajorWarning > Warning > Watch) で導出する
TSUNAMI_GRADES: tuple[str, ...] = (
    "MajorWarning",
    "Warning",
    "Watch",
    "Forecast",
    "Unknown",
)


def normalize_tsunami_grade(value: object) -> str:
    """grade の正規化。語彙外 (未知の分類・空・非文字列) は "Unknown" へ倒す。"""
    return value if isinstance(value, str) and value in TSUNAMI_GRADES else "Unknown"


@dataclass
class QuakePrefScale:
    """都道府県 (県市) 別の最大震度。"""

    pref: str
    scale: float

    def to_dict(self) -> dict:
        return {"pref": self.pref, "scale": self.scale}


@dataclass
class QuakePoint:
    """震度観測点・地域代表点。

    📍 lat / lon は観測点 (is_area=False) の座標。CWA の観測点
    だけが上流 (EqStation) から座標を持つ。座標が無い点は
    Node 版のオブジェクトと同様、to_dict() に lat / lon の
    キー自体を含めない (判断記録 14)。
    """

    pref: str
    name: str
    scale: float
    is_area: bool
    lat: float | None = None
    lon: float | None = None

    def to_dict(self) -> dict:
        d: dict = {
            "pref": self.pref,
            "name": self.name,
            "scale": self.scale,
            "isArea": self.is_area,
        }
        if self.lat is not None:
            d["lat"] = self.lat
        if self.lon is not None:
            d["lon"] = self.lon
        return d


@dataclass
class QuakeLgArea:
    """都道府県・区域ごとの最大長周期地震動階級。"""

    pref: str
    name: str
    max_lg_int: float

    def to_dict(self) -> dict:
        return {"pref": self.pref, "name": self.name, "maxLgInt": self.max_lg_int}


@dataclass
class QuakeLgStation:
    """観測点ごとの長周期地震動階級。"""

    name: str
    lg_int: float

    def to_dict(self) -> dict:
        return {"name": self.name, "lgInt": self.lg_int}


@dataclass
class QuakeLgInfo:
    """長周期地震動の観測情報 (VXSE62 由来。DMDSS 経路だけが持つ)。"""

    max_lg_int: float
    category: float | None
    areas: list[QuakeLgArea] = field(default_factory=list)
    stations: list[QuakeLgStation] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "maxLgInt": self.max_lg_int,
            "category": self.category,
            "areas": [a.to_dict() for a in self.areas],
            "stations": [s.to_dict() for s in self.stations],
        }


@dataclass
class QuakeDraft:
    """地震イベントの下書き (封筒の id / source / sources /
    received_at / updated_at を除いたもの。Node 版 QuakeDraft 相当)。

    📌 長周期地震動 (lg) は DMDSS 経路だけが持つため下書きの
    形には含めない (国外経路の下書きには現れない)。
    """

    kind: Literal["quake"]
    # 🌍 同一視キー ("551:<発生時刻>|@<緯度1桁>,<経度1桁>")
    key: str
    # 📌 最初に取り込んだ電文・報告の ID (経路ごとの語彙)
    telegram_id: str
    # 🕐 代表時刻 (P2P 表記 "2026/11/19 06:41:00")
    time: str
    # 🕐 主電文の発表時刻 (P2P 表記)
    announced_time: str
    # 🕐 発生時刻 (P2P 表記)。キーに埋め込まれる時刻と一致する
    origin_time: str
    # 🌍 震源地名 (各機関の原文)
    hypocenter: str
    magnitude: float | None
    # 📌 深さ (km)。None は不明、0 は「ごく浅い」
    depth_km: float | None
    # 📳 最大震度コード (10=1, 45=5弱, 70=7)。-1 は不明 (国外地震)
    max_scale: float
    # 🌊 津波の見通し (TSUNAMI_KINDS の閉じた語彙)
    tsunami_kind: str
    # 🌊 津波に関する原文コメント。無ければ None
    tsunami_text: str | None
    # 🌍 国外地震情報かどうか
    foreign: bool
    # 🚨 issue の種別 (Foreign 等) と訂正区分
    issue_type: str
    issue_correct: str
    lat: float | None
    lon: float | None
    # 📳 最大震度を観測した地点名 (あれば)。地域震度の場合は top_point_is_area=True
    top_point: str | None
    top_point_is_area: bool
    # 📳 都道府県別の最大震度 (降順)
    pref_scales: list[QuakePrefScale] = field(default_factory=list)
    # 📳 観測点・地域の全点
    points: list[QuakePoint] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Node 版のオブジェクトと同一形状 (camelCase) の辞書。"""
        return {
            "kind": self.kind,
            "key": self.key,
            "telegramId": self.telegram_id,
            "time": self.time,
            "announcedTime": self.announced_time,
            "originTime": self.origin_time,
            "hypocenter": self.hypocenter,
            "magnitude": self.magnitude,
            "depthKm": self.depth_km,
            "maxScale": self.max_scale,
            "tsunamiKind": self.tsunami_kind,
            "tsunamiText": self.tsunami_text,
            "foreign": self.foreign,
            "issueType": self.issue_type,
            "issueCorrect": self.issue_correct,
            "lat": self.lat,
            "lon": self.lon,
            "topPoint": self.top_point,
            "topPointIsArea": self.top_point_is_area,
            "prefScales": [p.to_dict() for p in self.pref_scales],
            "points": [p.to_dict() for p in self.points],
        }


@dataclass
class QuakeEvent(QuakeDraft):
    """地震情報イベント (封筒つき。Node 版 QuakeEvent 相当)。

    封筒フィールド (id / source / sources / received_at /
    updated_at) はハブのストアが割り当てるため、下書き
    (QuakeDraft) には含まれない。lg は DMDSS 経路だけが持つ
    任意フィールドで、無い場合は to_dict() に含めない。
    """

    id: str = ""
    source: str = ""
    sources: tuple[str, ...] = ()
    received_at: str = ""
    updated_at: str = ""
    lg: QuakeLgInfo | None = None

    def to_dict(self) -> dict:
        base = super().to_dict()
        d: dict = {
            "kind": base["kind"],
            "id": self.id,
            "key": base["key"],
            "source": self.source,
            "sources": list(self.sources),
            **{k: v for k, v in base.items() if k not in ("kind", "key")},
            "receivedAt": self.received_at,
            "updatedAt": self.updated_at,
        }
        if self.lg is not None:
            d["lg"] = self.lg.to_dict()
        return d


@dataclass
class EewAreaArrival:
    """都道府県ごとの主要動到達予想時刻 (発表値)。"""

    pref: str
    # 🕐 到達予想時刻 (P2P 表記)
    arrival_time: str

    def to_dict(self) -> dict:
        return {"pref": self.pref, "arrivalTime": self.arrival_time}


@dataclass
class EewAreaScale:
    """細分区域ごとの予想震度。

    scale は下限値。scale_to は上限値で、99 は「〜程度以上」。
    lg_from / lg_to は区域ごとの予想長周期地震動階級 (1〜4) で
    DMDSS 由来の区域だけが持つ。Wolfx 由来では常に欠落 (None)
    のため、to_dict では None の間はキー自体を出さない (Node 版
    の Wolfx 下書きがキーを持たないことと揃える)。
    """

    pref: str
    name: str
    scale: int
    scale_to: int | None
    lg_from: int | None = None
    lg_to: int | None = None

    def to_dict(self) -> dict:
        d: dict = {
            "pref": self.pref,
            "name": self.name,
            "scale": self.scale,
            "scaleTo": self.scale_to,
        }
        if self.lg_from is not None:
            d["lgFrom"] = self.lg_from
        if self.lg_to is not None:
            d["lgTo"] = self.lg_to
        return d


@dataclass
class EewDraft:
    """EEW イベントの下書き (封筒の id / source / sources /
    received_at / updated_at を除いたもの。Node 版 EewDraft 相当)。
    """

    kind: Literal["eew"]
    # 🌍 同一視キー (取消時は base_key + "-cancel")
    key: str
    # 🌍 イベント同一性キー (取消でも変わらない)
    base_key: str
    # 🕐 発表時刻 (P2P 表記)。announced_time と同値の従来フィールド
    time: str
    # 🕐 発表時刻 (P2P 表記)。time と常に同値 (判断記録 25)
    announced_time: str
    # 🕐 発生時刻 (P2P 表記)
    origin_time: str
    cancel: bool
    # ⚠️ 警報かどうか
    is_warn: bool
    # 📌 最終報かどうか (Wolfx の isFinal)。P2P 556 由来は常に False
    is_final: bool
    # 📌 報番号 (Wolfx Serial / P2P 556 issue.serial)。取れない場合は None
    serial: int | None
    # 📌 イベント ID (Wolfx EventID / P2P 556 issue.eventId)。取れない場合は None
    event_id: str | None
    # 🌍 仮定震源要素かどうか
    is_assumption: bool
    hypocenter: str
    # 📳 推定最大震度コード。-1 は不明
    est_scale: int
    est_magnitude: float | None
    # 🔁 対象の都道府県 (重複なし、最大6件)
    prefs: list[str]
    lat: float | None
    lon: float | None
    depth_km: float | None
    # 🕐 都道府県ごとの主要動到達予想時刻 (発表値、あれば)
    area_arrivals: list[EewAreaArrival] = field(default_factory=list)
    # 📳 細分区域ごとの予想震度
    area_scales: list[EewAreaScale] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Node 版のオブジェクトと同一形状 (camelCase) の辞書。"""
        return {
            "kind": self.kind,
            "key": self.key,
            "baseKey": self.base_key,
            "time": self.time,
            "announcedTime": self.announced_time,
            "originTime": self.origin_time,
            "cancel": self.cancel,
            "isWarn": self.is_warn,
            "isFinal": self.is_final,
            "serial": self.serial,
            "eventId": self.event_id,
            "isAssumption": self.is_assumption,
            "hypocenter": self.hypocenter,
            "estScale": self.est_scale,
            "estMagnitude": self.est_magnitude,
            "prefs": list(self.prefs),
            "lat": self.lat,
            "lon": self.lon,
            "depthKm": self.depth_km,
            "areaArrivals": [a.to_dict() for a in self.area_arrivals],
            "areaScales": [a.to_dict() for a in self.area_scales],
        }


@dataclass
class EewEvent(EewDraft):
    """EEW イベント (封筒つき。Node 版 EewEvent 相当)。

    封筒フィールド (id / source / sources / received_at /
    updated_at) はハブのストアが割り当てるため、下書き
    (EewDraft) には含まれない。lg_forecast は DMDSS 経路だけが
    持つ予想長周期地震動階級のイベント最大で、Wolfx 由来では
    欠落 (None) し、to_dict でもキーを出さない。
    """

    id: str = ""
    source: str = ""
    sources: tuple[str, ...] = ()
    received_at: str = ""
    updated_at: str = ""
    # 📳 予想長周期地震動階級のイベント最大 ({"from": int, "to": int | None}。
    # DMDSS 経路だけが持つ)
    lg_forecast: dict | None = None

    def to_dict(self) -> dict:
        base = super().to_dict()
        d: dict = {
            "kind": base["kind"],
            "id": self.id,
            "key": base["key"],
            "source": self.source,
            "sources": list(self.sources),
            **{k: v for k, v in base.items() if k not in ("kind", "key")},
            "receivedAt": self.received_at,
            "updatedAt": self.updated_at,
        }
        if self.lg_forecast is not None:
            d["lgForecast"] = self.lg_forecast
        return d

@dataclass
class TsunamiArea:
    """津波予報の区域ごとの予報。"""

    name: str
    # 🌊 grade (TSUNAMI_GRADES の閉じた語彙)
    grade: str
    # 🌊 予想される津波の高さの説明 (例 "1m")。無ければ None
    max_height_label: str | None
    # 🌊 予想される津波の高さの数値 (m)。数値化できない場合は None
    max_height_value: float | None
    # 🕐 第1波到達予想時刻の "HH:MM" 表記。無ければ None
    arrival_label: str | None
    # 📌 第1波の condition (例「第1波の到達を確認」)。無ければ None
    first_height_condition: str | None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "grade": self.grade,
            "maxHeightLabel": self.max_height_label,
            "maxHeightValue": self.max_height_value,
            "arrivalLabel": self.arrival_label,
            "firstHeightCondition": self.first_height_condition,
        }


@dataclass
class TsunamiObservation:
    """津波の観測値 (VTSE51 / VTSE52 由来。DMDSS 経路だけが持つ)。"""

    station: str
    # 🕐 観測時刻 (P2P 表記)
    observed_at: str
    # 📏 観測された津波の高さ (m)。数値が読めなければ None
    height: float | None
    # 📏 高さの原文ラベル (例 "0.5m"、数値化できない場合は "微弱" 等)
    height_label: str
    # 🌊 沖合観測 (VTSE52) かどうか
    offshore: bool

    def to_dict(self) -> dict:
        return {
            "station": self.station,
            "observedAt": self.observed_at,
            "height": self.height,
            "heightLabel": self.height_label,
            "offshore": self.offshore,
        }


@dataclass
class TsunamiDraft:
    """津波イベントの下書き (封筒を除いたもの。Node 版 TsunamiDraft 相当)。

    📌 event_id と observations は DMDSS 経路だけが持つため、
    P2P 由来の下書きでは欠落 (None) し、to_dict() でもキー自体を
    出さない (Node 版の下書きがキーを持たないことと揃える)。
    """

    kind: Literal["tsunami"]
    # 🌍 同一視キー ("552:<P2P 電文 ID>")
    key: str
    # 🕐 発表時刻 (P2P 表記)
    time: str
    cancelled: bool
    # 🌊 最も高いグレード (TSUNAMI_GRADES の閉じた語彙)
    grade: str
    areas: list[TsunamiArea] = field(default_factory=list)
    # 🆔 気象庁イベント ID (DMDSS 経路のみ)
    event_id: str | None = None
    # 🌊 津波の観測値 (DMDSS 経路のみ)
    observations: list[TsunamiObservation] | None = None

    def to_dict(self) -> dict:
        d: dict = {
            "kind": self.kind,
            "key": self.key,
            "time": self.time,
            "cancelled": self.cancelled,
            "grade": self.grade,
            "areas": [a.to_dict() for a in self.areas],
        }
        if self.event_id is not None:
            d["eventId"] = self.event_id
        if self.observations is not None:
            d["observations"] = [o.to_dict() for o in self.observations]
        return d


@dataclass
class TsunamiEvent(TsunamiDraft):
    """津波イベント (封筒つき。Node 版 TsunamiEvent 相当)。"""

    id: str = ""
    source: str = ""
    sources: tuple[str, ...] = ()
    received_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict:
        base = super().to_dict()
        d: dict = {
            "kind": base["kind"],
            "id": self.id,
            "key": base["key"],
            "source": self.source,
            "sources": list(self.sources),
            **{k: v for k, v in base.items() if k not in ("kind", "key")},
            "receivedAt": self.received_at,
            "updatedAt": self.updated_at,
        }
        return d


@dataclass
class UserquakeArea:
    """地震感知情報 (9611) の地域ごとの集計。"""

    # 🌍 P2P 地域コード (EPSP 体系。例 250)
    area_code: int
    # 🌍 地域名。地域コード表で引けない場合は None (コードは保持する)
    area_name: str | None
    count: int
    # 📌 地域別の信頼度。-1 (判定不能センチネル) は None へ正規化済み
    confidence: float | None
    # 📌 P2P の表示ランク (A〜F)。生値を保持し、文言は表示側で引く
    display: str

    def to_dict(self) -> dict:
        return {
            "areaCode": self.area_code,
            "areaName": self.area_name,
            "count": self.count,
            "confidence": self.confidence,
            "display": self.display,
        }


@dataclass
class UserquakeDraft:
    """地震感知情報イベントの下書き (封筒を除いたもの。Node 版 UserquakeDraft 相当)。

    📌 matched_quake_key はハブ側の試験評価用フィールドで、
    下書きには含めない (イベント側だけが持つ)。
    """

    kind: Literal["userquake"]
    # 🌍 同一視キー ("9611:<エピソード開始時刻>")。9611 の個別 id は
    # 更新ごとに変わるため使わない
    key: str
    # 🕐 エピソード開始時刻 (P2P 表記を保持)
    started_at: str
    # 🕐 P2P 側のエピソード更新時刻 (updated_at、P2P 表記)
    episode_updated_at: str
    # 📌 エピソード全体の信頼度 0..1
    confidence: float
    # 📌 報告総数
    count: int
    # 📳 地域ごとの集計 (count 降順、同数はコード昇順)
    areas: list[UserquakeArea] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Node 版のオブジェクトと同一形状 (camelCase) の辞書。"""
        return {
            "kind": self.kind,
            "key": self.key,
            "startedAt": self.started_at,
            "episodeUpdatedAt": self.episode_updated_at,
            "confidence": self.confidence,
            "count": self.count,
            "areas": [a.to_dict() for a in self.areas],
        }


@dataclass
class UserquakeEvent(UserquakeDraft):
    """地震感知情報イベント (封筒つき。Node 版 UserquakeEvent 相当)。

    matched_quake_key はハブが取り込み時に突合する評価専用
    フィールド (表示には使わない)。ライブラリの下書きからは
    生まれず、既定は None。
    """

    id: str = ""
    source: str = ""
    sources: tuple[str, ...] = ()
    received_at: str = ""
    updated_at: str = ""
    # 🔍 突合した地震イベント (551 由来) の同一視キー。無ければ None
    matched_quake_key: str | None = None

    def to_dict(self) -> dict:
        base = super().to_dict()
        d: dict = {
            "kind": base["kind"],
            "id": self.id,
            "key": base["key"],
            "source": self.source,
            "sources": list(self.sources),
            **{k: v for k, v in base.items() if k not in ("kind", "key")},
            "matchedQuakeKey": self.matched_quake_key,
            "receivedAt": self.received_at,
            "updatedAt": self.updated_at,
        }
        return d
