"""P2P地震情報の変換 (551 / 552 / 556 / 9611) (Python 版)。

Node 版 aegis-lib-p2p の convert の移植。P2P地震情報 API の
履歴データ (JSON) を共通フォーマットへ変換する。規則は Node 版
(および Aegis ファミリー各実装) と一致させ、同じ地震が経路に
よらず同じ姿になるようにする。
  551 = 地震情報 (国外地震は issue.type="Foreign")
  552 = 津波予報
  556 = 緊急地震速報 (警報)
  9611 = 地震感知情報 (ユーザ報告の集計評価。計器観測ではない)
  ※ 554 は「緊急地震速報 発表検出」のみで中身を持たないため使わない。

📌 Node 版との表現差 (意図的に残すもの。README にも明記):
- 数値は Python の float で保持する (Node の number と JSON 上
  等価。契約テストは構造として比較する)
- String(数値) の整形は通常の範囲 (整数・通常の小数) では一致
  するが、1e21 以上の指数表記など実電文に現れない範囲は再現
  しない
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import cmp_to_key

from aegis_lib_core import (
    depth_or_null,
    eew_base_key,
    haversine_km,
    num_or_null,
    rounded_coord_key,
)

from .areas import userquake_area_name
from .types import (
    EewAreaArrival,
    EewAreaScale,
    EewDraft,
    QuakeDraft,
    QuakePoint,
    QuakePrefScale,
    TsunamiArea,
    TsunamiDraft,
    UserquakeArea,
    UserquakeDraft,
    normalize_tsunami_grade,
    normalize_tsunami_kind,
)


def _js_str(v: object) -> str:
    """JavaScript の String() 変換 (数値・真偽値の表記を揃える)。"""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _str_or_empty(v: object) -> str:
    """JavaScript の String(v ?? "") と同じ。"""
    return "" if v is None else _js_str(v)


def _get(obj: object, key: str) -> object:
    """JavaScript の obj?.key (obj が辞書でなければ None)。"""
    return obj.get(key) if isinstance(obj, dict) else None


# ------------------------------------------
# 🌍 地震情報 (551)
# ------------------------------------------
# 📌 報の完全さの順位。詳細な報ほど大きく、主電文の選定に使う
_QUAKE_TYPE_RANK: dict[str, float] = {
    "DetailScale": 4,
    "ScaleAndDestination": 3,
    "Foreign": 3,
    "Destination": 2,
    "ScalePrompt": 1,
}


@dataclass
class _QuakeRecord:
    raw_id: str
    time: str
    issue_time: str
    issue_type: str
    issue_correct: str
    type_rank: float
    hypocenter: str
    magnitude: float | None
    depth_km: float | None
    max_scale: float
    tsunami_kind: str
    origin_time: str | None
    tsunami_text: str | None
    lat: float | None
    lon: float | None
    points: list = field(default_factory=list)


def _non_empty_string(v: object) -> str | None:
    return v if isinstance(v, str) and v.strip() != "" else None


def _parse_quake_record(item: object) -> _QuakeRecord | None:
    eq = _get(item, "earthquake")
    if not isinstance(eq, dict):
        return None
    hypo = eq.get("hypocenter")
    if not isinstance(hypo, dict):
        hypo = {}
    mag_raw = num_or_null(hypo.get("magnitude"))
    issue = _get(item, "issue")
    issue_type = _str_or_empty(_get(issue, "type"))
    issue_correct = _str_or_empty(_get(issue, "correct"))
    lat_raw = num_or_null(hypo.get("latitude"))
    lon_raw = num_or_null(hypo.get("longitude"))
    # 🌍 P2P は震源未確定時に -200 等の範囲外座標を入れることがあるため範囲外は無効にする
    lat_ok = lat_raw is not None and -90 <= lat_raw <= 90
    lon_ok = lon_raw is not None and -180 <= lon_raw <= 180
    comments = _get(item, "comments")
    if not isinstance(comments, dict):
        comments = {}
    points_raw = _get(item, "points")
    max_scale = num_or_null(eq.get("maxScale"))
    return _QuakeRecord(
        raw_id=_str_or_empty(_get(item, "id")),
        time=_str_or_empty(eq.get("time") if eq.get("time") is not None else _get(item, "time")),
        issue_time=_str_or_empty(
            _get(issue, "time") if _get(issue, "time") is not None else _get(item, "time")
        ),
        issue_type=issue_type,
        issue_correct=issue_correct,
        type_rank=_QUAKE_TYPE_RANK.get(issue_type, 0),
        hypocenter=_str_or_empty(hypo.get("name")).strip(),
        magnitude=mag_raw if mag_raw is not None and mag_raw >= 0 else None,
        depth_km=depth_or_null(hypo.get("depth")),
        max_scale=max_scale if max_scale is not None else -1,
        # 🌊 閉じた語彙へ正規化する (判断記録 24)。欠落 (null) の
        # ときだけ "None" を補い、語彙外は "Unknown" へ倒す
        tsunami_kind=normalize_tsunami_kind(
            eq.get("domesticTsunami") if eq.get("domesticTsunami") is not None else "None"
        ),
        origin_time=_non_empty_string(eq.get("originTime")),
        tsunami_text=_non_empty_string(comments.get("freeFormComment"))
        or _non_empty_string(comments.get("text")),
        lat=lat_raw if lat_ok and lon_ok else None,
        lon=lon_raw if lat_ok and lon_ok else None,
        points=points_raw if isinstance(points_raw, list) else [],
    )


def _build_quake_event(records: list[_QuakeRecord]) -> QuakeDraft:
    # 🕐 完全な報 (種別ランク高) を主とし、同ランクでは発表時刻が新しいものを優先
    def _cmp(a: _QuakeRecord, b: _QuakeRecord) -> int:
        if b.type_rank != a.type_rank:
            return -1 if b.type_rank - a.type_rank < 0 else 1
        if a.issue_time < b.issue_time:
            return 1
        if a.issue_time > b.issue_time:
            return -1
        return 0

    sorted_records = sorted(records, key=cmp_to_key(_cmp))

    def pick(fn):
        for r in sorted_records:
            v = fn(r)
            if v is not None:
                return v
        return None

    primary = sorted_records[0]
    hypocenter = pick(lambda r: r.hypocenter if r.hypocenter else None) or "不明"
    lat = pick(lambda r: r.lat)
    lon = pick(lambda r: r.lon)
    max_scale = max(r.max_scale for r in records)
    # 📳 観測点は全報分を統合し、同一地点は最大震度を残す
    point_map: dict[str, QuakePoint] = {}
    for r in records:
        for pt in r.points:
            if not isinstance(pt, dict):
                pt = {}
            sc = num_or_null(pt.get("scale"))
            sc = sc if sc is not None else 0
            key = (
                f"{_str_or_empty(pt.get('pref'))}|{_str_or_empty(pt.get('addr'))}"
                f"|{'area' if pt.get('isArea') else 'point'}"
            )
            prev = point_map.get(key)
            if prev is None or sc > prev.scale:
                point_map[key] = QuakePoint(
                    pref=_str_or_empty(pt.get("pref")),
                    name=_str_or_empty(pt.get("addr")),
                    scale=sc,
                    is_area=bool(pt.get("isArea")),
                )
    points = list(point_map.values())
    at_max = [pt for pt in points if pt.scale == max_scale]
    top = next((pt for pt in at_max if not pt.is_area), at_max[0] if at_max else None)
    pref_max: dict[str, float] = {}
    for pt in points:
        if not pt.pref:
            continue
        pref_max[pt.pref] = max(pref_max.get(pt.pref, 0), pt.scale)
    pref_scales = [
        QuakePrefScale(pref=pref, scale=scale)
        for pref, scale in sorted(pref_max.items(), key=lambda kv: -kv[1])
    ]
    # 🌍 同一性キーは震央座標 (小数1桁丸め) を優先し、座標が無い場合のみ震源名を使う
    coord_key = rounded_coord_key(lat, lon)
    key_time = (
        (pick(lambda r: r.origin_time) or primary.time)
        if primary.issue_type == "Foreign"
        else primary.time
    )
    group_key = (
        f"551:{key_time}|{coord_key if coord_key else hypocenter}"
        if key_time
        else f"551:id:{primary.raw_id}"
    )
    origin_time = key_time
    # 🌊 津波は確定した値を優先し、確認中しかなければ主報の値を残す
    tsunami_kind = (
        pick(lambda r: r.tsunami_kind if r.tsunami_kind not in ("Checking", "Unknown") else None)
        or primary.tsunami_kind
    )
    return QuakeDraft(
        kind="quake",
        key=group_key,
        telegram_id=primary.raw_id,
        time=primary.time,
        announced_time=primary.issue_time,
        origin_time=origin_time,
        hypocenter=hypocenter,
        magnitude=pick(lambda r: r.magnitude),
        depth_km=pick(lambda r: r.depth_km),
        max_scale=max_scale,
        tsunami_kind=tsunami_kind,
        tsunami_text=pick(lambda r: r.tsunami_text),
        foreign=primary.issue_type == "Foreign",
        issue_type=primary.issue_type,
        issue_correct=primary.issue_correct,
        lat=lat,
        lon=lon,
        top_point=(top.name or top.pref or None) if top else None,
        top_point_is_area=top.is_area if top else False,
        pref_scales=pref_scales,
        points=points,
    )


def _grouping_time(r: _QuakeRecord) -> str:
    return r.origin_time if r.issue_type == "Foreign" and r.origin_time else r.time


def parse_quakes(data: object) -> list[QuakeDraft]:
    """P2P の地震履歴を地震イベントの一覧に変換する (複数報は統合する)。

    🛡️ 構造の番人 (判断記録 37): 最上位が配列でない応答や、レコードが
    1件も解釈できない応答は、形式変更として例外にする。空を返すのは
    配列であることが構造で保証された場合だけにする。
    """
    if not isinstance(data, list):
        raise ValueError("P2P 551 の応答が配列ではありません (形式変更の疑い)")
    groups: list[list[_QuakeRecord]] = []
    parsed = 0
    for item in data:
        rec = _parse_quake_record(item)
        if rec is None:
            continue
        parsed += 1
        group: list[_QuakeRecord] | None = None
        for g in groups:
            head = g[0]
            if _grouping_time(head) != _grouping_time(rec):
                continue
            if not head.hypocenter or not rec.hypocenter:
                group = g
                break
            if head.hypocenter == rec.hypocenter:
                group = g
                break
            if (
                head.lat is not None
                and head.lon is not None
                and rec.lat is not None
                and rec.lon is not None
                and haversine_km(head.lat, head.lon, rec.lat, rec.lon) <= 50
            ):
                group = g
                break
        if group is None:
            group = []
            groups.append(group)
        group.append(rec)
    if len(data) > 0 and parsed == 0:
        raise ValueError("P2P 551 の応答に解釈できる電文が1件もありません (形式変更の疑い)")
    drafts = [_build_quake_event(g) for g in groups]
    # 🕐 代表時刻の降順 (Node 版の比較関数と同一。安定ソート)
    drafts.sort(
        key=cmp_to_key(lambda a, b: 1 if a.time < b.time else -1 if a.time > b.time else 0)
    )
    return drafts


# ------------------------------------------
# 🌊 津波予報 (552)
# ------------------------------------------
# 📌 グレードの順位 (最上位グレードの判定用)
_GRADE_RANK: dict[str, float] = {"MajorWarning": 3, "Warning": 2, "Watch": 1}


def parse_tsunamis(data: object) -> list[TsunamiDraft]:
    """P2P の津波電文を津波イベントの一覧に変換する。

    🛡️ 構造の番人 (判断記録 37): 最上位が配列でない応答は形式変更
    として例外にする。
    """
    if not isinstance(data, list):
        raise ValueError("P2P 552 の応答が配列ではありません (形式変更の疑い)")
    out: list[TsunamiDraft] = []
    for item in data:
        areas_raw = _get(item, "areas")
        areas: list[TsunamiArea] = []
        for a in areas_raw if isinstance(areas_raw, list) else []:
            first_height = _get(a, "firstHeight")
            at_raw = _get(first_height, "arrivalTime")
            at = at_raw if isinstance(at_raw, str) else None
            max_height = _get(a, "maxHeight")
            condition = _get(first_height, "condition")
            areas.append(
                TsunamiArea(
                    name=_str_or_empty(_get(a, "name")),
                    grade=normalize_tsunami_grade(_get(a, "grade")),
                    max_height_label=_get(max_height, "description")
                    if isinstance(_get(max_height, "description"), str)
                    else None,
                    max_height_value=num_or_null(_get(max_height, "value")),
                    arrival_label=at[11:16] if at is not None and len(at) >= 16 else at,
                    first_height_condition=condition
                    if isinstance(condition, str) and condition
                    else None,
                )
            )
        grade = "Unknown"
        for a in areas:
            if _GRADE_RANK.get(a.grade, 0) > _GRADE_RANK.get(grade, 0):
                grade = a.grade
        out.append(
            TsunamiDraft(
                kind="tsunami",
                key=f"552:{_str_or_empty(_get(item, 'id'))}",
                time=_str_or_empty(_get(item, "time")),
                cancelled=bool(_get(item, "cancelled")),
                grade=grade,
                areas=areas,
            )
        )
    return out


# ------------------------------------------
# 🚨 緊急地震速報 (警報) (556)
# ------------------------------------------
def parse_eews(data: object) -> list[EewDraft]:
    """P2P 556 の EEW 電文を EEW 下書きの一覧に変換する。

    🛡️ 構造の番人 (判断記録 37): 最上位が配列でない応答や、レコードが
    1件も解釈できない応答は形式変更として例外にする。
    """
    if not isinstance(data, list):
        raise ValueError("P2P 556 の応答が配列ではありません (形式変更の疑い)")
    out: list[EewDraft] = []
    for item in data:
        eq = _get(item, "earthquake")
        if not isinstance(eq, dict):
            continue  # プレースホルダは採用しない
        hypo = eq.get("hypocenter")
        if not isinstance(hypo, dict):
            hypo = {}
        hypo_name = _str_or_empty(hypo.get("name")) or "不明"
        cancel_raw = _get(item, "cancelled")
        cancel = bool(cancel_raw if cancel_raw is not None else _get(item, "isCancel"))
        mag_raw = num_or_null(hypo.get("magnitude"))
        lat_raw = num_or_null(hypo.get("latitude"))
        lon_raw = num_or_null(hypo.get("longitude"))
        lat = lat_raw if lat_raw is not None and -90 <= lat_raw <= 90 else None
        lon = lon_raw if lon_raw is not None and -180 <= lon_raw <= 180 else None
        prefs: list[str] = []
        area_arrivals: list[EewAreaArrival] = []
        area_scales: list[EewAreaScale] = []
        areas_raw = _get(item, "areas")
        for a in areas_raw if isinstance(areas_raw, list) else []:
            pref = _get(a, "pref")
            if pref and _js_str(pref) not in prefs and len(prefs) < 6:
                prefs.append(_js_str(pref))
            arrival = _get(a, "arrivalTime")
            if pref and isinstance(arrival, str):
                area_arrivals.append(EewAreaArrival(pref=_js_str(pref), arrival_time=arrival))
            # 📌 556 の実形式は scaleFrom、従来形式は scale。scaleFrom を優先する
            sc = num_or_null(_get(a, "scaleFrom"))
            if sc is None:
                sc = num_or_null(_get(a, "scale"))
            if pref and sc is not None:
                name = _get(a, "name")
                area_scales.append(
                    EewAreaScale(
                        pref=_js_str(pref),
                        name=_js_str(name) if name is not None else _js_str(pref),
                        scale=sc,
                        scale_to=num_or_null(_get(a, "scaleTo")),
                    )
                )
        # 📳 推定最大震度: 従来形式の maxScale があればそれを使い、無ければ
        # areas の scaleFrom の最大値 (地域が無ければ不明センチネル -1)
        max_scale_raw = num_or_null(eq.get("maxScale"))
        if max_scale_raw is not None:
            est_scale = max_scale_raw
        elif area_scales:
            est_scale = max(a.scale for a in area_scales)
        else:
            est_scale = -1
        serial_raw = num_or_null(_get(_get(item, "issue"), "serial"))
        event_id_raw = _get(_get(item, "issue"), "eventId")
        if isinstance(event_id_raw, str) and event_id_raw != "":
            event_id: str | None = event_id_raw
        elif isinstance(event_id_raw, (int, float)) and not isinstance(event_id_raw, bool):
            event_id = _js_str(event_id_raw)
        else:
            event_id = None
        # 📍 同一視キー: JMA イベント ID を優先し、無い場合のみ発生時刻+座標へ
        coord_key = rounded_coord_key(lat, lon)
        origin = _str_or_empty(
            eq.get("originTime") if eq.get("originTime") is not None else _get(item, "time")
        )
        base_key = eew_base_key(event_id, origin, coord_key, hypo_name)
        out.append(
            EewDraft(
                kind="eew",
                key=base_key + ("-cancel" if cancel else ""),
                base_key=base_key,
                time=_str_or_empty(_get(item, "time")),
                announced_time=_str_or_empty(_get(item, "time")),
                origin_time=origin,
                cancel=cancel,
                # 🚨 P2P 556 は緊急地震速報 (警報) の本体のため常に警報
                is_warn=True,
                # 📌 最終報の概念は 556 には無いため常に False
                is_final=False,
                serial=math.trunc(serial_raw) if serial_raw is not None else None,
                event_id=event_id,
                is_assumption="仮定震源要素" in _str_or_empty(eq.get("condition")),
                hypocenter=hypo_name,
                est_scale=est_scale,
                est_magnitude=mag_raw if mag_raw is not None and mag_raw >= 0 else None,
                prefs=prefs,
                lat=lat,
                lon=lon,
                depth_km=depth_or_null(hypo.get("depth")),
                area_arrivals=area_arrivals,
                area_scales=area_scales,
            )
        )
    if len(data) > 0 and len(out) == 0:
        raise ValueError("P2P 556 の応答に解釈できる電文が1件もありません (形式変更の疑い)")
    return out


# ------------------------------------------
# 👥 地震感知情報 (9611)
# ------------------------------------------
def _userquake_areas(item: object) -> list[UserquakeArea]:
    raw = _get(item, "area_confidences")
    areas: list[UserquakeArea] = []
    for code_key, entry in raw.items() if isinstance(raw, dict) else []:
        try:
            code = int(code_key)
        except (TypeError, ValueError):
            continue  # 数値化できない地域キーは採用しない
        if not isinstance(entry, dict):
            continue
        count_raw = num_or_null(entry.get("count"))
        conf_raw = num_or_null(entry.get("confidence"))
        display = entry.get("display")
        areas.append(
            UserquakeArea(
                area_code=code,
                area_name=userquake_area_name(code),
                count=math.trunc(count_raw) if count_raw is not None else 0,
                # 📌 -1 は地域別の「判定不能」センチネルのため None へ正規化する
                confidence=None if conf_raw is None or conf_raw == -1 else conf_raw,
                display=display if isinstance(display, str) else "",
            )
        )
    # 📳 count 降順、同数は地域コード昇順 (決定的な並びにする)
    areas.sort(key=lambda a: (-a.count, a.area_code))
    return areas


def parse_userquake_evaluations(data: object) -> list[UserquakeDraft]:
    """P2P 9611 (地震感知情報の解析結果) をエピソード単位の下書きへ変換する。

    同一 started_at の更新報は最新 (updated_at 最大) の1件に統合する。
    変換器は全エピソードを下書きとして返し、発火ゲート
    (confidence / count の閾値) はハブ側の責務とする。

    🛡️ 構造の番人 (判断記録 37): 最上位が配列でない応答や、レコードが
    1件も解釈できない応答は、形式変更として例外にする。
    """
    if not isinstance(data, list):
        raise ValueError("P2P 9611 の応答が配列ではありません (形式変更の疑い)")
    latest: dict[str, dict] = {}
    parsed = 0
    for item in data:
        if not isinstance(item, dict):
            continue
        started_at = _non_empty_string(item.get("started_at"))
        if started_at is None:
            continue
        parsed += 1
        prev = latest.get(started_at)
        # 🕐 P2P 表記は辞書順 = 時刻順。updated_at、同点では time の新しい方を採る
        if prev is None or (
            _str_or_empty(item.get("updated_at")), _str_or_empty(item.get("time"))
        ) >= (
            _str_or_empty(prev.get("updated_at")),
            _str_or_empty(prev.get("time")),
        ):
            latest[started_at] = item
    if len(data) > 0 and parsed == 0:
        raise ValueError("P2P 9611 の応答に解釈できる電文が1件もありません (形式変更の疑い)")
    drafts: list[UserquakeDraft] = []
    for started_at, item in latest.items():
        conf_raw = num_or_null(item.get("confidence"))
        count_raw = num_or_null(item.get("count"))
        drafts.append(
            UserquakeDraft(
                kind="userquake",
                key=f"9611:{started_at}",
                started_at=started_at,
                episode_updated_at=_str_or_empty(item.get("updated_at")),
                confidence=conf_raw if conf_raw is not None else 0,
                count=math.trunc(count_raw) if count_raw is not None else 0,
                areas=_userquake_areas(item),
            )
        )
    # 🕐 エピソード開始時刻の降順 (安定ソート)
    drafts.sort(
        key=cmp_to_key(lambda a, b: 1 if a.started_at < b.started_at else -1 if a.started_at > b.started_at else 0)
    )
    return drafts
