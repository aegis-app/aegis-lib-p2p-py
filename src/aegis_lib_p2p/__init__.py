"""aegis-lib-p2p (Python 版): P2P地震情報 経路の取り込みライブラリ。

Node 版 aegis-lib-p2p の Python 移植。公開 API は Node 版の
index.ts (types / convert / source / p2p-time の全公開) と揃え、
同一フィクスチャに対する出力の一致を契約テストで固定している。
P2P 経路は履歴 API のポーリングのみで WebSocket は持たない
(ハブでも P2P は HTTP 取り込みのみ)。
"""

from .areas import USERQUAKE_AREA_NAMES, userquake_area_name
from .convert import parse_eews, parse_quakes, parse_tsunamis, parse_userquake_evaluations
from .p2p_time import format_p2p_time, parse_p2p_time
from .source import (
    P2P_HISTORY_URL,
    HttpError,
    P2pFetchOptions,
    fetch_json_with_retry,
    fetch_p2p_history,
)
from .types import (
    TSUNAMI_GRADES,
    TSUNAMI_KINDS,
    EewAreaArrival,
    EewAreaScale,
    EewDraft,
    EewEvent,
    QuakeDraft,
    QuakeEvent,
    QuakeLgArea,
    QuakeLgInfo,
    QuakeLgStation,
    QuakePoint,
    QuakePrefScale,
    TsunamiArea,
    TsunamiDraft,
    TsunamiEvent,
    TsunamiObservation,
    UserquakeArea,
    UserquakeDraft,
    UserquakeEvent,
    normalize_tsunami_grade,
    normalize_tsunami_kind,
)

__all__ = [
    "P2P_HISTORY_URL",
    "TSUNAMI_GRADES",
    "USERQUAKE_AREA_NAMES",
    "TSUNAMI_KINDS",
    "EewAreaArrival",
    "EewAreaScale",
    "EewDraft",
    "EewEvent",
    "HttpError",
    "P2pFetchOptions",
    "QuakeDraft",
    "QuakeEvent",
    "QuakeLgArea",
    "QuakeLgInfo",
    "QuakeLgStation",
    "QuakePoint",
    "QuakePrefScale",
    "TsunamiArea",
    "TsunamiDraft",
    "TsunamiEvent",
    "TsunamiObservation",
    "UserquakeArea",
    "UserquakeDraft",
    "UserquakeEvent",
    "fetch_json_with_retry",
    "fetch_p2p_history",
    "format_p2p_time",
    "normalize_tsunami_grade",
    "normalize_tsunami_kind",
    "parse_eews",
    "parse_p2p_time",
    "parse_quakes",
    "parse_tsunamis",
    "parse_userquake_evaluations",
    "userquake_area_name",
]

__version__ = "0.2.0"
