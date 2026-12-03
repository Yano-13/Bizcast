"""警告（P4。EP-25〜EP-27・EP-59・EP-60、WR-01〜WR-26、PR-53・PR-54、docs/03 §3）。

- 警告は派生値。判定のたびに現在のデータから算出し、保存しない（WR-11）
- 保存するのは「確認済み」（WARNING_ACK）だけ。基準値が変わると未確認に戻り、条件が解消すると削除する（WR-25）
- 設定値は `setting` テーブル（EP-59・EP-60）。変更は CHANGE_LOG の対象にしない
- モジュール名を `warnings` にしないのは標準ライブラリとの衝突を避けるため
"""
import datetime as dt

from . import authz
from .authz import visible_contents
from .clock import from_db
from .db import tx
from .errors import AppError, validation_error

# docs/03 §3.3: (既定値, 下限, 上限)。キーは setting.key
SETTINGS = {
    "warn_campaign_end_days": (7, 1, 90),
    "warn_publish_grace_days": (0, 0, 30),
    "warn_campaign_overdue_grace_days": (0, 0, 30),
    "warn_outdated_published_days": (180, 30, 730),
    "warn_stale_days": (30, 1, 365),
}

# WR-24: 緊急性の高い順 ③ → ② → ⑥ → ① → ④ → ⑤
WARNING_ORDER = ("CAMPAIGN_END_OVERDUE", "PUBLISH_OVERDUE", "EXPIRED_STILL_ACTIVE",
                 "CAMPAIGN_END_NEAR", "OUTDATED", "STALE")
_RANK = {c: i for i, c in enumerate(WARNING_ORDER)}


def _camel(key):
    head, *rest = key.split("_")
    return head + "".join(p.capitalize() for p in rest)


_KEY_BY_CAMEL = {_camel(k): k for k in SETTINGS}
RANGES = {_camel(k): (lo, hi) for k, (_, lo, hi) in SETTINGS.items()}  # 画面の許容範囲表示用


# ---------------------------------------------------------------------
# 設定値（EP-59・EP-60）
# ---------------------------------------------------------------------

def _load_settings(db):
    stored = {r["key"]: r["value"] for r in db.execute("SELECT key, value FROM setting")}
    return {k: stored.get(k, d) for k, (d, _, _) in SETTINGS.items()}


def get_settings(db, actor, log=None):
    """EP-59。"""
    authz.require(db, actor, "settings.manage", None, log)  # PR-54
    return {_camel(k): v for k, v in _load_settings(db).items()}


def update_settings(db, actor, data, log=None):
    """EP-60: 指定した項目だけ更新する。許容範囲外・未知の項目は 422。"""
    authz.require(db, actor, "settings.manage", None, log)
    errors, updates = [], {}
    if not data:
        errors.append({"field": "settings", "reason": "AT_LEAST_ONE_REQUIRED"})
    for name, v in data.items():
        key = _KEY_BY_CAMEL.get(name)
        if key is None:
            errors.append({"field": str(name), "reason": "UNKNOWN_FIELD"})
            continue
        _, lo, hi = SETTINGS[key]
        if isinstance(v, bool) or not isinstance(v, int):
            errors.append({"field": name, "reason": "INVALID_TYPE"})
        elif not lo <= v <= hi:
            errors.append({"field": name, "reason": "OUT_OF_RANGE"})
        else:
            updates[key] = v
    if errors:
        raise validation_error(errors)
    with tx(db):
        for k, v in updates.items():
            db.execute("INSERT INTO setting(key, value) VALUES(?,?)"
                       " ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, v))
    return get_settings(db, actor, log)


# ---------------------------------------------------------------------
# 判定（WR-01〜WR-06）
# ---------------------------------------------------------------------

def _d(s):
    return dt.date.fromisoformat(s)


def _judge(row, today, local_updated, s, latest_outdated_ng):
    """1件の Content が該当する警告を返す。(code, basis_value, sort_date, detail) のリスト。"""
    out = []
    published = row["status"] == "PUBLISHED"
    active = bool(row["is_active"])
    end = _d(row["end_date"]) if row["end_date"] else None
    sched = _d(row["scheduled_date"]) if row["scheduled_date"] else None
    exp = _d(row["expires_at"]) if row["expires_at"] else None

    if active and not published:  # WR-13: 無効は①〜⑤の対象外。公開済みは①②③⑤の対象外
        if end is not None:
            remain = (end - today).days
            if 0 <= remain <= s["warn_campaign_end_days"]:  # WR-01
                out.append(("CAMPAIGN_END_NEAR", row["end_date"], end,
                            {"endDate": row["end_date"], "daysRemaining": remain}))
            if end < today - dt.timedelta(days=s["warn_campaign_overdue_grace_days"]):  # WR-03
                out.append(("CAMPAIGN_END_OVERDUE", row["end_date"], end,
                            {"endDate": row["end_date"], "daysOverdue": (today - end).days}))
        if sched is not None and sched < today - dt.timedelta(days=s["warn_publish_grace_days"]):  # WR-02
            out.append(("PUBLISH_OVERDUE", row["scheduled_date"], sched,
                        {"scheduledDate": row["scheduled_date"], "daysOverdue": (today - sched).days}))
        if (today - local_updated).days >= s["warn_stale_days"]:  # WR-05
            out.append(("STALE", local_updated.isoformat(), local_updated,
                        {"updatedAt": row["updated_at"], "daysSinceUpdate": (today - local_updated).days}))
        if latest_outdated_ng:  # WR-04(a)
            out.append(("OUTDATED", str(row["latest_version_id"]), local_updated,
                        {"reason": "REVIEW_OUTDATED_NG"}))
    if active and published and exp is None and row["published_date"]:  # WR-04(b)
        pub = _d(row["published_date"])
        days = (today - pub).days
        if days >= s["warn_outdated_published_days"]:
            out.append(("OUTDATED", str(row["latest_version_id"]), pub,
                        {"reason": "PUBLISHED_NO_EXPIRY", "daysSincePublished": days}))
    if active and exp is not None and exp < today:  # WR-06: すべての Status
        out.append(("EXPIRED_STILL_ACTIVE", row["expires_at"], exp,
                    {"expiresAt": row["expires_at"], "daysOverdue": (today - exp).days}))
    return out


def _outdated_ng_ids(db):
    """WR-04(a): 最新のレビューの対象版が最新版と一致し、観点 OUTDATED が NG の Content ID。"""
    rows = db.execute(
        "SELECT r.content_id FROM review r JOIN content c ON c.content_id = r.content_id"
        " JOIN review_check rc ON rc.review_id = r.review_id"
        " AND rc.check_code = 'OUTDATED' AND rc.check_result = 'NG'"
        " WHERE r.target_version_id = c.latest_version_id AND r.review_id = ("
        " SELECT r2.review_id FROM review r2 WHERE r2.content_id = r.content_id"
        " ORDER BY r2.reviewed_at DESC, r2.review_id DESC LIMIT 1)").fetchall()
    return {r["content_id"] for r in rows}


def evaluate(db, actor, clock, content_id=None):
    """閲覧可能な Content の警告を判定し、確認済みを反映して返す。

    条件が解消した確認済みは削除する（WR-25 (2)）。戻り値は警告 dict のリスト（WR-24 の順）。
    content_id 指定時は、その Content だけを判定・整理する。
    """
    today = clock.today()
    s = _load_settings(db)
    where, params = "", []
    if content_id is not None:
        where, params = " WHERE c.content_id = ?", [content_id]
    # visible_contents は固定の SQL 断片
    rows = db.execute(
        "SELECT c.*, camp.campaign_title, camp.end_date FROM (" + visible_contents(actor) + ") c"  # nosec B608
        " JOIN campaign camp ON camp.campaign_id = c.campaign_id" + where, params).fetchall()
    ng_ids = _outdated_ng_ids(db)
    acks = {(a["content_id"], a["warning_code"]): a for a in db.execute(
        "SELECT * FROM warning_ack WHERE user_id = ?", (actor.user_id,))}

    items, live = [], set()
    for row in rows:
        local_updated = clock.local_date(from_db(row["updated_at"]))
        for code, basis, sort_date, detail in _judge(row, today, local_updated, s, row["content_id"] in ng_ids):
            live.add((row["content_id"], code))
            a = acks.get((row["content_id"], code))
            acked = a is not None and a["basis_value"] == basis  # WR-25 (1)
            items.append({
                "contentId": row["content_id"], "campaignId": row["campaign_id"],
                "campaignTitle": row["campaign_title"], "contentTitle": row["content_title"],
                "channelCode": row["channel_code"], "status": row["status"], "warningCode": code,
                "detail": detail, "acknowledged": acked,
                "acknowledgedAt": a["acknowledged_at"] if acked else None,
                "_basis": basis, "_sort": sort_date,
            })
    seen = {r["content_id"] for r in rows}
    stale = [k for k in acks if k[0] in seen and k not in live]
    if stale:  # WR-25 (2): 該当しなくなった確認済みを削除
        with tx(db):
            for cid, code in stale:
                db.execute("DELETE FROM warning_ack WHERE content_id = ? AND user_id = ? AND warning_code = ?",
                           (cid, actor.user_id, code))
    items.sort(key=lambda i: (_RANK[i["warningCode"]], i["_sort"], i["contentId"]))
    return items


def _public(item):
    return {k: v for k, v in item.items() if not k.startswith("_")}


def list_warnings(db, actor, clock, codes=None, include_acknowledged=False, limit=20, offset=0, log=None):
    """EP-25: 警告一覧と条件別件数（確認済みを除く）。"""
    authz.require(db, actor, "warning.view", None, log)  # PR-53
    items = evaluate(db, actor, clock)
    counts = {c: 0 for c in WARNING_ORDER}
    for i in items:
        if not i["acknowledged"]:
            counts[i["warningCode"]] += 1
    shown = [i for i in items
             if (not codes or i["warningCode"] in codes) and (include_acknowledged or not i["acknowledged"])]
    page = [_public(i) for i in shown[offset:offset + limit]]
    return {"counts": counts, "items": page}, {"total": len(shown), "offset": offset, "limit": limit}


def content_warnings(db, actor, clock, content_id, log=None):
    """EP-26: 1件の Content の警告（確認済みを含む）。"""
    authz.require(db, actor, "warning.view", None, log)
    _require_visible(db, actor, content_id)
    return [_public(i) for i in evaluate(db, actor, clock, content_id)]


def _require_visible(db, actor, content_id):
    if not db.execute("SELECT 1 FROM (" + visible_contents(actor) + ") WHERE content_id = ?",  # nosec B608
                      (content_id,)).fetchone():
        raise AppError(404, "NOT_FOUND")


def acknowledge(db, actor, clock, content_id, code, log=None):
    """EP-27: 本文なし。基準値と確認日時はサーバが現在の判定結果から設定する。"""
    authz.require(db, actor, "warning.acknowledge", None, log)  # WR-22、WR-26
    if code not in _RANK:
        raise AppError(400, "INVALID_PARAMETER", [{"field": "warningCode", "reason": "INVALID"}])
    _require_visible(db, actor, content_id)
    hit = next((i for i in evaluate(db, actor, clock, content_id) if i["warningCode"] == code), None)
    if hit is None:  # 現在該当していなければ確認済みにできない
        raise AppError(422, "WARNING_NOT_APPLICABLE", [{"field": "warningCode", "reason": "NOT_APPLICABLE"}])
    now = clock.now_db()
    with tx(db):
        db.execute(
            "INSERT INTO warning_ack(content_id, user_id, warning_code, basis_value, acknowledged_at)"
            " VALUES(?,?,?,?,?) ON CONFLICT(content_id, user_id, warning_code)"
            " DO UPDATE SET basis_value = excluded.basis_value, acknowledged_at = excluded.acknowledged_at",
            (content_id, actor.user_id, code, hit["_basis"], now))  # 同一キーの再実行は上書き
    return {"contentId": content_id, "warningCode": code, "acknowledged": True, "acknowledgedAt": now}


def unacknowledged_codes(db, actor, clock, content_id):
    """画面・EP-10・EP-16 用: 確認済みを除く警告コード（バッジ。WR-22）。"""
    return [i["warningCode"] for i in evaluate(db, actor, clock, content_id) if not i["acknowledged"]]


def home_summary(db, actor, clock, upcoming_days=7, recent=5):
    """SCN-01 の「今後の投稿予定」と「進行中の作業」（Status が PUBLISHED 以外。docs/04 §6.1）。"""
    today = clock.today()
    until = today + dt.timedelta(days=upcoming_days)
    base = ("SELECT c.content_id, c.status, c.channel_code, c.content_title, c.scheduled_date, c.updated_at,"
            " camp.campaign_title FROM (" + visible_contents(actor) + ") c"  # nosec B608
            " JOIN campaign camp ON camp.campaign_id = c.campaign_id WHERE c.status <> 'PUBLISHED'")
    upcoming = [dict(r) for r in db.execute(
        base + " AND c.scheduled_date BETWEEN ? AND ? ORDER BY c.scheduled_date, c.content_id",  # nosec B608
        (today.isoformat(), until.isoformat()))]
    counts = {"DRAFT": 0, "CONTENT_REVIEW": 0, "SCHEDULED": 0}
    for r in db.execute("SELECT c.status, COUNT(*) n FROM (" + visible_contents(actor) + ") c"  # nosec B608
                        " WHERE c.status <> 'PUBLISHED' GROUP BY c.status"):
        counts[r["status"]] = r["n"]
    latest = [dict(r) for r in db.execute(
        base + " ORDER BY c.updated_at DESC, c.content_id DESC LIMIT ?", (recent,))]  # nosec B608
    return {"upcoming": upcoming, "inProgress": counts, "recent": latest}
