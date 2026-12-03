"""実績（P6。EP-45・EP-46、SR-34、PR-39〜PR-41、docs/02 §3.14・§3.15、docs/04 §10.3）。

- 追記のみ（PR-41）。更新・削除は提供しない。誤りは新しい取得回で補う
- 記録できるのは PUBLISHED のみ。チャネルに適用される指標のみ（OI-13）
- CONTENT.updated_at は更新しない（docs/02 §5.3、HR-06）
"""
import datetime as dt

from . import authz
from .clock import UTC, to_db
from .db import tx
from .errors import AppError, validation_error
from .lifecycle import load_content
from .validation import clean_str

METRIC_CODES = ("LIKE", "COMMENT", "SHARE", "CLICK", "IMPRESSION", "EMAIL_OPEN", "CTA_CLICK", "OTHER")
MAX_VALUE = 10**12
MAX_OTHER_NAME = 100


def applicable_metrics(db, channel_code):
    order = {m: i for i, m in enumerate(METRIC_CODES)}
    codes = [r["metric_code"] for r in db.execute(
        "SELECT metric_code FROM channel_metric WHERE channel_code = ?", (channel_code,))]
    return sorted(codes, key=order.__getitem__)


def _parse_fetched_at(v, clock, errors):
    """省略は現在日時。オフセット付きの ISO 8601 のみ（Q-52）。未来は 422。"""
    if v is None:
        return clock.now_db()
    if not isinstance(v, str):
        errors.append({"field": "fetchedAt", "reason": "INVALID_DATETIME"})
        return None
    try:
        d = dt.datetime.fromisoformat(v.strip())
    except ValueError:
        errors.append({"field": "fetchedAt", "reason": "INVALID_DATETIME"})
        return None
    if d.tzinfo is None:
        errors.append({"field": "fetchedAt", "reason": "INVALID_DATETIME"})
        return None
    d = d.astimezone(UTC)
    if d > clock.now():
        errors.append({"field": "fetchedAt", "reason": "FUTURE_DATETIME"})
        return None
    return to_db(d)


def _parse_values(raw, allowed, errors):
    if not isinstance(raw, list) or not raw:  # 0件の取得回は保存しない
        errors.append({"field": "values", "reason": "REQUIRED"})
        return []
    out, seen = [], set()
    for i, v in enumerate(raw):
        f = f"values[{i}]"
        if not isinstance(v, dict):
            errors.append({"field": f, "reason": "INVALID_TYPE"})
            continue
        code, val, other = v.get("metricCode"), v.get("value"), v.get("otherMetricName")
        if not isinstance(code, str) or code not in METRIC_CODES:
            errors.append({"field": f"{f}.metricCode", "reason": "INVALID_METRIC"})
            continue
        if code not in allowed:  # OI-13: 適用外は記録しない
            errors.append({"field": f"{f}.metricCode", "reason": "METRIC_NOT_APPLICABLE"})
            continue
        if code in seen:  # docs/02 §3.15
            errors.append({"field": f"{f}.metricCode", "reason": "DUPLICATE_METRIC"})
            continue
        seen.add(code)
        if isinstance(val, bool) or not isinstance(val, int) or not 0 <= val <= MAX_VALUE:
            errors.append({"field": f"{f}.value", "reason": "INVALID_VALUE"})
            continue
        if code == "OTHER":
            if other is not None and not isinstance(other, str):
                errors.append({"field": f"{f}.otherMetricName", "reason": "INVALID_TYPE"})
                continue
            other = clean_str(other)
            if other is None:
                errors.append({"field": f"{f}.otherMetricName", "reason": "REQUIRED"})
                continue
            if len(other) > MAX_OTHER_NAME:
                errors.append({"field": f"{f}.otherMetricName", "reason": "TOO_LONG"})
                continue
        else:
            other = None
        out.append((code, other, val))
    return out


def _perf_dicts(db, rows):
    ids = [r["performance_id"] for r in rows]
    vals = {i: [] for i in ids}
    if ids:
        q = ",".join("?" * len(ids))
        # q は "?" だけ（件数分のプレースホルダ）
        for v in db.execute(
                f"SELECT * FROM performance_value WHERE performance_id IN ({q}) ORDER BY performance_value_id",  # nosec B608
                ids):
            vals[v["performance_id"]].append(
                {"metricCode": v["metric_code"], "otherMetricName": v["other_metric_name"], "value": v["value"]})
    return [{"performanceId": r["performance_id"], "contentId": r["content_id"], "fetchedAt": r["fetched_at"],
             "source": r["source"], "recordedBy": r["recorded_by"], "values": vals[r["performance_id"]]}
            for r in rows]


def add_performance(db, actor, clock, content_id, data, log=None):
    """EP-45: 実績の取得回を追加。"""
    row = load_content(db, actor, content_id)
    authz.require(db, actor, "performance.record", row, log)  # PR-39
    if row["status"] != "PUBLISHED":  # SR-34
        raise AppError(422, "NOT_PUBLISHED", [{"field": "status", "reason": "NOT_PUBLISHED"}])

    errors = []
    fetched_at = _parse_fetched_at(data.get("fetchedAt"), clock, errors)
    values = _parse_values(data.get("values"), applicable_metrics(db, row["channel_code"]), errors)
    if errors:
        raise validation_error(errors)

    with tx(db):
        pid = db.execute(
            "INSERT INTO performance(content_id, fetched_at, source, recorded_by) VALUES(?,?,'MANUAL',?)",
            (content_id, fetched_at, actor.user_id)).lastrowid
        for code, other, val in values:
            db.execute("INSERT INTO performance_value(performance_id, metric_code, other_metric_name, value)"
                       " VALUES(?,?,?,?)", (pid, code, other, val))
    return _perf_dicts(db, db.execute("SELECT * FROM performance WHERE performance_id = ?", (pid,)).fetchall())[0]


def list_performances(db, actor, content_id, limit=20, offset=0):
    """EP-46: 実績の時系列（fetchedAt 降順）と、チャネルで適用される指標。"""
    row = load_content(db, actor, content_id)
    total = db.execute("SELECT COUNT(*) FROM performance WHERE content_id = ?", (content_id,)).fetchone()[0]
    rows = db.execute("SELECT * FROM performance WHERE content_id = ?"
                      " ORDER BY fetched_at DESC, performance_id DESC LIMIT ? OFFSET ?",
                      (content_id, limit, offset)).fetchall()
    data = {"applicableMetricCodes": applicable_metrics(db, row["channel_code"]),
            "performances": _perf_dicts(db, rows)}
    return data, {"total": total, "offset": offset, "limit": limit}
