"""Review・Reviewer（P3。EP-20〜EP-24、RR-01〜RR-11、PR-36〜PR-38、SR-28、SR-33、HR-06、HR-16）。

- REVIEW・REVIEW_CHECK は追記のみ（PR-38、RR-08）。ここから更新・削除しない
- 記録しても Status は変えない（SR-11、RR-04）。記録者・日時はサーバが設定（RR-06）
- 閲覧範囲は lifecycle.load_content（visible_contents）を通す（SC-06）
"""
from . import authz
from .db import tx
from .errors import AppError, validation_error
from .lifecycle import load_content
from .validation import clean_str, is_blank

CHECK_CODES = ("TARGET_AUDIENCE", "CTA", "DATE", "URL", "REQUIRED_INFO", "CHANNEL_FIT", "OUTDATED")
CHECK_RESULTS = ("OK", "NG", "NOT_CHECKED")
RESULTS = ("APPROVED", "REVISION_REQUESTED")
MAX_TEXT = 5_000
MAX_NOTE = 1_000


def _text(data, key, limit, errors):
    v = data.get(key)
    if v is None:
        return None
    if not isinstance(v, str):
        errors.append({"field": key, "reason": "INVALID_TYPE"})
        return None
    v = clean_str(v)  # VR-07: 空白のみは値なし
    if v is not None and len(v) > limit:
        errors.append({"field": key, "reason": "TOO_LONG"})
    return v


def _parse_checks(raw, errors):
    if raw is None:
        return []
    if not isinstance(raw, list):
        errors.append({"field": "checks", "reason": "INVALID_TYPE"})
        return []
    out, seen = [], set()
    for i, c in enumerate(raw):
        f = f"checks[{i}]"
        if not isinstance(c, dict):
            errors.append({"field": f, "reason": "INVALID_TYPE"})
            continue
        code, res, note = c.get("checkCode"), c.get("checkResult"), c.get("note")
        if not isinstance(code, str) or code not in CHECK_CODES:
            errors.append({"field": f"{f}.checkCode", "reason": "INVALID_CHECK_CODE"})
            continue
        if code in seen:  # RR-03: 同一 checkCode は1件
            errors.append({"field": f"{f}.checkCode", "reason": "DUPLICATE"})
            continue
        seen.add(code)
        if not isinstance(res, str) or res not in CHECK_RESULTS:
            errors.append({"field": f"{f}.checkResult", "reason": "INVALID_CHECK_RESULT"})
            continue
        if note is not None and not isinstance(note, str):
            errors.append({"field": f"{f}.note", "reason": "INVALID_TYPE"})
            continue
        note = clean_str(note)
        if note is not None and len(note) > MAX_NOTE:
            errors.append({"field": f"{f}.note", "reason": "TOO_LONG"})
        out.append((code, res, note))
    return out


def _review_dicts(db, rows, latest_version_id):
    ids = [r["review_id"] for r in rows]
    checks = {i: [] for i in ids}
    if ids:
        q = ",".join("?" * len(ids))
        # q は "?" だけ（件数分のプレースホルダ）
        for c in db.execute(
                f"SELECT * FROM review_check WHERE review_id IN ({q}) ORDER BY review_check_id",  # nosec B608
                ids):
            checks[c["review_id"]].append(
                {"checkCode": c["check_code"], "checkResult": c["check_result"], "note": c["note"]})
    return [{
        "reviewId": r["review_id"], "contentId": r["content_id"],
        "targetVersionId": r["target_version_id"], "targetVersionNo": r["version_no"],
        "isTargetLatest": r["target_version_id"] == latest_version_id,  # RR-05
        "recordedBy": r["recorded_by"], "reviewedAt": r["reviewed_at"],
        "comment": r["comment"], "revisionNote": r["revision_note"], "result": r["result"],
        "checks": checks[r["review_id"]],
    } for r in rows]


_SELECT = ("SELECT r.*, v.version_no FROM review r JOIN content_version v"
           " ON v.content_version_id = r.target_version_id WHERE r.content_id = ?")
_ORDER = " ORDER BY r.reviewed_at DESC, r.review_id DESC"  # RR-08: 最新 = reviewed_at が最も新しい


def record_review(db, actor, clock, content_id, data, log=None):
    """EP-20: Review の記録。Status は変えない。updated_at を更新（HR-06）。"""
    row = load_content(db, actor, content_id)
    authz.require(db, actor, "review.record", row, log)  # PR-36

    errors = []
    comment = _text(data, "comment", MAX_TEXT, errors)
    revision_note = _text(data, "revisionNote", MAX_TEXT, errors)
    result = data.get("result")
    if is_blank(result):
        result = None
    elif not isinstance(result, str) or result not in RESULTS:
        errors.append({"field": "result", "reason": "INVALID_RESULT"})
    checks = _parse_checks(data.get("checks"), errors)

    # RR-05: 対象版の既定は最新版
    target = data.get("targetVersionId")
    if target is None:
        target = row["latest_version_id"]
        if target is None:
            errors.append({"field": "targetVersionId", "reason": "REQUIRED"})
    elif isinstance(target, bool) or not isinstance(target, int):
        errors.append({"field": "targetVersionId", "reason": "INVALID_TYPE"})
    elif not db.execute("SELECT 1 FROM content_version WHERE content_id = ? AND content_version_id = ?",
                        (content_id, target)).fetchone():
        errors.append({"field": "targetVersionId", "reason": "NOT_A_VERSION_OF_CONTENT"})

    # RR-07: いずれも空の記録は保存しない
    if not errors and comment is None and revision_note is None and result is None and not checks:
        errors.append({"field": "review", "reason": "AT_LEAST_ONE_REQUIRED"})
    if errors:
        raise validation_error(errors)

    now = clock.now_db()
    with tx(db):
        review_id = db.execute(
            "INSERT INTO review(content_id, target_version_id, recorded_by, reviewed_at, comment,"
            " revision_note, result) VALUES(?,?,?,?,?,?,?)",
            (content_id, target, actor.user_id, now, comment, revision_note, result)).lastrowid
        for code, res, note in checks:
            db.execute("INSERT INTO review_check(review_id, check_code, check_result, note) VALUES(?,?,?,?)",
                       (review_id, code, res, note))
        db.execute("UPDATE content SET updated_at = ? WHERE content_id = ?", (now, content_id))  # HR-06
    r = db.execute(_SELECT + " AND r.review_id = ?", (content_id, review_id)).fetchone()
    return _review_dicts(db, [r], row["latest_version_id"])[0]


def list_reviews(db, actor, content_id, limit=20, offset=0):
    """EP-21: Review 一覧（reviewedAt 降順。観点の結果を含む）。"""
    row = load_content(db, actor, content_id)
    total = db.execute("SELECT COUNT(*) FROM review WHERE content_id = ?", (content_id,)).fetchone()[0]
    rows = db.execute(_SELECT + _ORDER + " LIMIT ? OFFSET ?", (content_id, limit, offset)).fetchall()
    items = _review_dicts(db, rows, row["latest_version_id"])
    latest = db.execute("SELECT review_id FROM review r WHERE r.content_id = ?" + _ORDER + " LIMIT 1",  # nosec B608
                        (content_id,)).fetchone()
    for it in items:
        it["isLatest"] = latest is not None and it["reviewId"] == latest["review_id"]
    return items, {"total": total, "offset": offset, "limit": limit}


# =====================================================================
# EP-22 / EP-23 / EP-24  Reviewer
# =====================================================================

def _reviewer_ids(db, content_id):
    return [r["user_id"] for r in db.execute(
        "SELECT user_id FROM content_reviewer WHERE content_id = ? ORDER BY user_id", (content_id,))]


def _ids_str(ids):
    return ",".join(str(i) for i in ids) or None


def _log_reviewers(db, actor, content_id, before, after, now):
    db.execute(
        "INSERT INTO change_log(content_id, field_name, before_value, after_value, changed_by, changed_at)"
        " VALUES(?, 'reviewers', ?, ?, ?, ?)",
        (content_id, _ids_str(before), _ids_str(after), actor.user_id, now))  # HR-16


def add_reviewer(db, actor, clock, content_id, data, log=None):
    """EP-22: Reviewer を指定（複数可・任意・本人可）。戻り値は (data, 新規か)。updated_at は更新しない（docs/02 §5.3）。"""
    row = load_content(db, actor, content_id)
    authz.require(db, actor, "content.reviewer.manage", row, log)  # PR-29、SR-28

    uid = data.get("userId")
    if isinstance(uid, bool) or not isinstance(uid, int):
        raise validation_error([{"field": "userId", "reason": "REQUIRED"}])
    # PR-08: 指定先は存在する利用者に限る
    if not db.execute("SELECT 1 FROM app_user WHERE user_id = ?", (uid,)).fetchone():
        raise validation_error([{"field": "userId", "reason": "UNKNOWN_USER"}])

    before = _reviewer_ids(db, content_id)
    if uid in before:  # 既に指定済み: 何も変えない（HR-03）
        return {"contentId": content_id, "reviewerUserIds": before}, False
    now = clock.now_db()
    with tx(db):
        db.execute("INSERT INTO content_reviewer(content_id, user_id, assigned_by, assigned_at) VALUES(?,?,?,?)",
                   (content_id, uid, actor.user_id, now))
        after = _reviewer_ids(db, content_id)
        _log_reviewers(db, actor, content_id, before, after, now)
    return {"contentId": content_id, "reviewerUserIds": after}, True


def remove_reviewer(db, actor, clock, content_id, user_id, log=None):
    """EP-23: Reviewer を解除。指定されていなければ 404。"""
    row = load_content(db, actor, content_id)
    authz.require(db, actor, "content.reviewer.manage", row, log)
    before = _reviewer_ids(db, content_id)
    if user_id not in before:
        raise AppError(404, "NOT_FOUND")
    now = clock.now_db()
    with tx(db):
        db.execute("DELETE FROM content_reviewer WHERE content_id = ? AND user_id = ?", (content_id, user_id))
        _log_reviewers(db, actor, content_id, before, _reviewer_ids(db, content_id), now)
    return {"contentId": content_id, "reviewerUserIds": _reviewer_ids(db, content_id)}


def list_reviewers(db, actor, content_id):
    """EP-24: Reviewer 一覧。"""
    load_content(db, actor, content_id)
    return [{"userId": r["user_id"], "assignedBy": r["assigned_by"], "assignedAt": r["assigned_at"]}
            for r in db.execute(
                "SELECT * FROM content_reviewer WHERE content_id = ? ORDER BY user_id", (content_id,))]


def latest_review_result(db, content_id):
    """画面用: 最新のレビューの result（RR-04 の確認表示に使う）。"""
    r = db.execute("SELECT result FROM review r WHERE r.content_id = ?" + _ORDER + " LIMIT 1",  # nosec B608
                   (content_id,)).fetchone()
    return r["result"] if r else None


def reviewed_latest_version_no(db, content_id):
    """画面用: 現在の最新版が Review の対象になっていれば、その版番号（RR-05。変更前の注意表示）。"""
    r = db.execute("SELECT v.version_no FROM content c JOIN review rv ON rv.target_version_id = c.latest_version_id"
                   " JOIN content_version v ON v.content_version_id = c.latest_version_id"
                   " WHERE c.content_id = ? LIMIT 1", (content_id,)).fetchone()
    return r["version_no"] if r else None
