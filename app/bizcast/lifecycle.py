"""版・Status・履歴（P2。EP-13〜EP-18、SR-02〜SR-16、VR-04、HR-10〜HR-12、D-03）。

- 書き込みは1トランザクション（SR-13、V-03）。履歴は追記のみで、ここから更新・削除しない（HR-01）
- 実行者はサーバが決める（引数 actor）。閲覧範囲は authz.visible_contents を通す（SC-06）
- 履歴の統合時系列を返す EP は設けない（AD-02）。`timeline` は画面が使う合成関数
"""
from . import alerts, authz
from .authz import visible_contents
from .db import tx
from .errors import AppError, validation_error
from .validation import clean_str, is_blank, parse_date, parse_url

MAX_BODY_CHARS = 50_000
MAX_REASON_CHARS = 1_000
STATUSES = ("DRAFT", "CONTENT_REVIEW", "SCHEDULED", "PUBLISHED")

# 許可された遷移（SR-02〜SR-09）。これ以外は SR-10 で拒否する
TRANSITIONS = {
    ("DRAFT", "CONTENT_REVIEW"): "SR-02",
    ("DRAFT", "SCHEDULED"): "SR-03",
    ("CONTENT_REVIEW", "SCHEDULED"): "SR-04",
    ("SCHEDULED", "PUBLISHED"): "SR-05",
    ("CONTENT_REVIEW", "DRAFT"): "SR-06",
    ("SCHEDULED", "DRAFT"): "SR-07",
    ("SCHEDULED", "CONTENT_REVIEW"): "SR-08",
    ("PUBLISHED", "SCHEDULED"): "SR-09",
}


def allowed_targets(status):
    """現在の Status から許可された遷移先（画面が選択肢を出すために使う。SR-10）。"""
    return [t for (f, t) in TRANSITIONS if f == status]


def load_content(db, actor, content_id):
    # visible_contents は固定の SQL 断片
    row = db.execute(
        f"SELECT * FROM ({visible_contents(actor)}) WHERE content_id = ?",  # nosec B608
        (content_id,)).fetchone()
    if not row:
        raise AppError(404, "NOT_FOUND")
    return row


def _version_dict(r, latest_id):
    return {
        "versionId": r["content_version_id"],
        "versionNo": r["version_no"],
        "body": r["body"],
        "origin": r["origin"],
        "savedBy": r["saved_by"],
        "savedAt": r["saved_at"],
        "isLatest": r["content_version_id"] == latest_id,
    }


# =====================================================================
# EP-13 / EP-14 / EP-15  版
# =====================================================================

def save_version(db, actor, clock, content_id, data, log=None):
    """EP-13: 新しい版を保存（手入力。origin = MANUAL_EDIT）。最新版にし updated_at を更新する。"""
    row = load_content(db, actor, content_id)
    authz.require(db, actor, "content.version.save", row, log)

    body = data.get("body")
    if not isinstance(body, str) or is_blank(body):
        raise validation_error([{"field": "body", "reason": "REQUIRED"}])
    if len(body) > MAX_BODY_CHARS:
        raise validation_error([{"field": "body", "reason": "TOO_LONG"}])

    now = clock.now_db()
    with tx(db):
        version_no = db.execute(
            "SELECT COALESCE(MAX(version_no), 0) + 1 FROM content_version WHERE content_id = ?",
            (content_id,)).fetchone()[0]
        cur = db.execute(
            "INSERT INTO content_version(content_id, version_no, body, origin, saved_by, saved_at)"
            " VALUES(?,?,?,'MANUAL_EDIT',?,?)",
            (content_id, version_no, body, actor.user_id, now))
        version_id = cur.lastrowid
        # HR-10: 版が履歴を持つため CHANGE_LOG には残さない
        db.execute("UPDATE content SET latest_version_id = ?, updated_at = ? WHERE content_id = ?",
                   (version_id, now, content_id))
    return {"versionId": version_id, "versionNo": version_no, "origin": "MANUAL_EDIT",
            "savedBy": actor.user_id, "savedAt": now, "isLatest": True}


def list_versions(db, actor, content_id, version_id=None):
    """EP-14: 版一覧（新しい順・本文を含む）。version_id 指定なら1版。対象 Content の版でなければ 404。"""
    row = load_content(db, actor, content_id)
    latest = row["latest_version_id"]
    if version_id is not None:
        r = db.execute("SELECT * FROM content_version WHERE content_id = ? AND content_version_id = ?",
                       (content_id, version_id)).fetchone()
        if not r:
            raise AppError(404, "NOT_FOUND")
        return _version_dict(r, latest)
    rows = db.execute("SELECT * FROM content_version WHERE content_id = ? ORDER BY version_no DESC",
                      (content_id,)).fetchall()
    return [_version_dict(r, latest) for r in rows]


def restore_version(db, actor, clock, content_id, data, log=None):
    """EP-15: 最新版の切り替え（復元）。新しい版は作らず、変更前後を CHANGE_LOG に追記（HR-11）。"""
    row = load_content(db, actor, content_id)
    authz.require(db, actor, "content.version.restore", row, log)

    vid = data.get("latestVersionId")
    if isinstance(vid, bool) or not isinstance(vid, int):
        raise validation_error([{"field": "latestVersionId", "reason": "REQUIRED"}])
    ver = db.execute("SELECT version_no FROM content_version WHERE content_id = ? AND content_version_id = ?",
                     (content_id, vid)).fetchone()
    if not ver:
        raise validation_error([{"field": "latestVersionId", "reason": "NOT_A_VERSION_OF_CONTENT"}])

    before = row["latest_version_id"]
    updated_at = row["updated_at"]
    if before != vid:  # HR-03: 変更前後が同じなら記録しない
        now = updated_at = clock.now_db()
        with tx(db):
            db.execute("UPDATE content SET latest_version_id = ?, updated_at = ? WHERE content_id = ?",
                       (vid, now, content_id))
            db.execute(
                "INSERT INTO change_log(content_id, field_name, before_value, after_value, changed_by, changed_at)"
                " VALUES(?, 'latest_version_id', ?, ?, ?, ?)",
                (content_id, None if before is None else str(before), str(vid), actor.user_id, now))
    return {"contentId": content_id, "latestVersionId": vid, "latestVersionNo": ver["version_no"],
            "updatedAt": updated_at}


# =====================================================================
# EP-16  Status 変更（docs/03 §7.3、docs/06 §3.5。判定順: 409 → 422 → 403 → 422 → 422）
# =====================================================================

def change_status(db, actor, clock, content_id, data, log=None):
    row = load_content(db, actor, content_id)

    expected, target = data.get("expectedCurrentStatus"), data.get("targetStatus")
    bad = [{"field": f, "reason": "REQUIRED" if v is None else "INVALID_STATUS"}
           for f, v in (("expectedCurrentStatus", expected), ("targetStatus", target))
           if not isinstance(v, str) or v not in STATUSES]
    if bad:
        raise AppError(400, "INVALID_PARAMETER", bad)

    current = row["status"]
    if current != expected:  # SR-12
        raise AppError(409, "STATUS_CONFLICT")
    if (current, target) not in TRANSITIONS:  # SR-10
        raise AppError(422, "TRANSITION_NOT_ALLOWED", [{"field": "targetStatus", "reason": "NOT_ALLOWED"}])

    authz.require(db, actor, "content.status.change", {"from": current, "to": target}, log)

    # VR-04: 遷移後の Status の必須項目。不足を全件返す（SR-15）
    missing = []
    if target in ("CONTENT_REVIEW", "SCHEDULED", "PUBLISHED") and row["latest_version_id"] is None:
        missing.append({"field": "latestVersionId", "reason": "REQUIRED"})
    if target in ("SCHEDULED", "PUBLISHED") and row["scheduled_date"] is None:
        missing.append({"field": "scheduledDate", "reason": "REQUIRED"})
    pub_date = pub_url = None
    if target == "PUBLISHED":
        if is_blank(data.get("publishedDate")):
            missing.append({"field": "publishedDate", "reason": "REQUIRED"})
        else:
            pub_date = parse_date(data.get("publishedDate"), "publishedDate", missing)
        if is_blank(data.get("publishedUrl")):
            missing.append({"field": "publishedUrl", "reason": "REQUIRED"})
        else:
            pub_url = parse_url(data.get("publishedUrl"), "publishedUrl", missing)
    else:  # SR-30: 公開日・公開URLは PUBLISHED への遷移でのみ受ける
        missing += [{"field": f, "reason": "NOT_APPLICABLE"}
                    for f in ("publishedDate", "publishedUrl") if not is_blank(data.get(f))]
    if missing:
        raise validation_error(missing)

    # 遷移固有の条件
    reason = data.get("reason")
    if reason is not None and not isinstance(reason, str):
        raise validation_error([{"field": "reason", "reason": "INVALID_TYPE"}])
    reason = clean_str(reason)
    specific = []
    if pub_date is not None and pub_date > clock.today().isoformat():  # SR-05 / VR-03
        specific.append({"field": "publishedDate", "reason": "FUTURE_DATE"})
    if current == "PUBLISHED" and reason is None:  # SR-09
        specific.append({"field": "reason", "reason": "REQUIRED"})
    if reason is not None and len(reason) > MAX_REASON_CHARS:
        specific.append({"field": "reason", "reason": "TOO_LONG"})
    if specific:
        raise validation_error(specific)

    now = clock.now_db()
    with tx(db):
        sets, params = ["status = ?", "updated_at = ?"], [target, now]  # SR-14
        if target == "PUBLISHED":
            sets += ["published_date = ?", "published_url = ?"]
            params += [pub_date, pub_url]
        # 条件付き更新: 想定 Status と異なれば 0 件（V-04）
        # sets は固定の列名だけ
        cur = db.execute(
            f"UPDATE content SET {', '.join(sets)} WHERE content_id = ? AND status = ?",  # nosec B608
            params + [content_id, current])
        if cur.rowcount != 1:
            raise AppError(409, "STATUS_CONFLICT")
        hist_id = db.execute(
            "INSERT INTO status_history(content_id, from_status, to_status, changed_by, changed_at, reason)"
            " VALUES(?,?,?,?,?,?)",
            (content_id, current, target, actor.user_id, now, reason)).lastrowid  # SR-13
        if target == "PUBLISHED":  # 再公開で値を上書きした場合は訂正として残す（HR-07、HR-20）
            for col, old, new in (("published_date", row["published_date"], pub_date),
                                  ("published_url", row["published_url"], pub_url)):
                if old is not None and old != new:
                    db.execute(
                        "INSERT INTO change_log(content_id, field_name, before_value, after_value, changed_by,"
                        " changed_at) VALUES(?,?,?,?,?,?)", (content_id, col, old, new, actor.user_id, now))
    # 遷移直後に該当する警告（確認済みを除く。API は拒否せず知らせるだけ: SR-16、RR-04）
    warnings = [{"warningCode": i["warningCode"], "detail": i["detail"]}
                for i in alerts.evaluate(db, actor, clock, content_id) if not i["acknowledged"]]
    return {"contentId": content_id, "status": target, "statusHistoryId": hist_id, "warnings": warnings}


# =====================================================================
# EP-17 / EP-18  履歴の取得
# =====================================================================

def _paged(db, sql_from, params, order, limit, offset, to_dict):
    total = db.execute(f"SELECT COUNT(*) FROM {sql_from}", params).fetchone()[0]  # nosec B608
    # sql_from・order は呼び出し側の固定文字列
    rows = db.execute(
        f"SELECT * FROM {sql_from} ORDER BY {order} LIMIT ? OFFSET ?",  # nosec B608
        [*params, limit, offset]).fetchall()
    return [to_dict(r) for r in rows], {"total": total, "offset": offset, "limit": limit}


def _status_dict(r):
    return {"statusHistoryId": r["status_history_id"], "fromStatus": r["from_status"],
            "toStatus": r["to_status"], "changedBy": r["changed_by"], "changedAt": r["changed_at"],
            "reason": r["reason"]}


def _change_dict(r):
    return {"changeLogId": r["change_log_id"], "fieldName": r["field_name"],
            "beforeValue": r["before_value"], "afterValue": r["after_value"],
            "changedBy": r["changed_by"], "changedAt": r["changed_at"]}


def list_status_history(db, actor, content_id, limit=20, offset=0):
    """EP-17: STATUS_HISTORY（古い順）。"""
    load_content(db, actor, content_id)
    return _paged(db, "status_history WHERE content_id = ?", [content_id],
                  "changed_at, status_history_id", limit, offset, _status_dict)


def list_change_log(db, actor, content_id, field_name=None, limit=20, offset=0):
    """EP-18: CHANGE_LOG（古い順）。field_name で絞り込み可。"""
    load_content(db, actor, content_id)
    where, params = "change_log WHERE content_id = ?", [content_id]
    if field_name is not None:
        where, params = where + " AND field_name = ?", [content_id, field_name]
    return _paged(db, where, params, "changed_at, change_log_id", limit, offset, _change_dict)


def timeline(db, actor, content_id):
    """画面用: STATUS_HISTORY・CONTENT_VERSION・CHANGE_LOG・REVIEW を新しい順に統合する（docs/04 §8.5、AD-02）。"""
    load_content(db, actor, content_id)
    items = []
    for r in db.execute("SELECT * FROM status_history WHERE content_id = ?", (content_id,)):
        items.append({"kind": "STATUS", "at": r["changed_at"], "id": r["status_history_id"],
                      "by": r["changed_by"], "from": r["from_status"], "to": r["to_status"],
                      "reason": r["reason"]})
    for r in db.execute("SELECT content_version_id, version_no, origin, saved_by, saved_at"
                        " FROM content_version WHERE content_id = ?", (content_id,)):
        items.append({"kind": "VERSION", "at": r["saved_at"], "id": r["content_version_id"],
                      "by": r["saved_by"], "versionNo": r["version_no"], "origin": r["origin"]})
    for r in db.execute("SELECT * FROM change_log WHERE content_id = ?", (content_id,)):
        items.append({"kind": "CHANGE", "at": r["changed_at"], "id": r["change_log_id"],
                      "by": r["changed_by"], "field": r["field_name"],
                      "before": r["before_value"], "after": r["after_value"]})
    for r in db.execute("SELECT r.review_id, r.reviewed_at, r.recorded_by, r.result, v.version_no"
                        " FROM review r JOIN content_version v ON v.content_version_id = r.target_version_id"
                        " WHERE r.content_id = ?", (content_id,)):
        items.append({"kind": "REVIEW", "at": r["reviewed_at"], "id": r["review_id"],
                      "by": r["recorded_by"], "versionNo": r["version_no"], "result": r["result"]})
    items.sort(key=lambda i: (i["at"], i["kind"], i["id"]), reverse=True)
    return items
