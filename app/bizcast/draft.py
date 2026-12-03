"""新規Briefの下書き（サーバのメモリだけに置く。ディスク・DB・ログには書かない）。

- 利用者は1人のため、下書きは1件
- アプリ（サーバ）を終了すると消える
- 許可リストの項目だけを受け、型と長さを検査する
"""
import threading

from .errors import AppError

_SHORT, _LONG = 2000, 20000
FIELDS = {
    "campaignTitle": _SHORT, "purpose": _LONG, "targetAudienceText": _SHORT, "productServiceText": _SHORT,
    "startDate": 10, "endDate": 10, "tone": _SHORT, "requiredInfo": _SHORT, "avoidExpressions": _SHORT,
    "referenceUrl": _SHORT, "note": _LONG, "channelCode": 64, "cta": _SHORT, "contentTitle": _SHORT,
    "postingUrl": _SHORT, "scheduledDate": 10, "expiresAt": 10, "initialBody": _LONG,
}
LIST_FIELDS = ("targetAudienceIds", "productIds")
_MAX_IDS = 200


def sanitize(data, strict=True):
    """許可リストの項目だけを取り出す。strict=True は型・長さの違反を 400 にする（下書きの保存）。
    strict=False は違反を捨てる（入力エラー時の再表示用）。"""
    if not isinstance(data, dict):
        raise AppError(400, "INVALID_BODY")
    out = {}
    for key, limit in FIELDS.items():
        if key not in data:
            continue
        v = data[key]
        if not isinstance(v, str) or len(v) > limit:
            if strict:
                raise AppError(400, "INVALID_BODY")
            continue
        out[key] = v
    for key in LIST_FIELDS:
        if key not in data:
            continue
        v = data[key]
        if isinstance(v, str):
            v = [v]
        ok = isinstance(v, list) and len(v) <= _MAX_IDS and all(isinstance(x, str) and x.isdigit() and len(x) <= 9 for x in v)
        if not ok:
            if strict:
                raise AppError(400, "INVALID_BODY")
            continue
        out[key] = list(v)
    return out


class DraftStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._data = None

    def get(self):
        with self._lock:
            return dict(self._data) if self._data else None

    def put(self, data):
        clean = sanitize(data)
        with self._lock:
            self._data = clean or None

    def clear(self):
        with self._lock:
            self._data = None
