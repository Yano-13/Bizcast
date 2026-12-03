"""業務サービス層（P1: マスタ・Campaign・Content・添付）。

docs/02、docs/03、docs/06 に基づく実装。
- VR-01（Campaign必須・形式・期間整合）
- VR-02（Content作成時必須）
- VR-06（URL形式）
- VR-07（空白・空文字の扱い）
- SR-01（DRAFT作成とSTATUS_HISTORY）
- SR-20〜SR-32（編集可能項目とStatus制限）
- PR-09（作成直後のContent削除）
- HR-03・HR-14・HR-15・HR-17・HR-18・HR-20（CHANGE_LOG記録）
"""
import re

from . import alerts
from .authz import visible_campaigns, visible_contents
from .db import tx
from .errors import AppError, validation_error
from .validation import (
    clean_str,
    is_blank,
    parse_url,
    validate_campaign_fields,
    validate_content_fields,
)

_CHANNEL_CODE_RX = re.compile(r"^[A-Z][A-Z0-9_]*$")
_VALID_METRICS = {
    "LIKE", "COMMENT", "SHARE", "CLICK", "IMPRESSION", "EMAIL_OPEN", "CTA_CLICK", "OTHER",
}


# =====================================================================
# マスタ系 (EP-50〜EP-58)
# =====================================================================

def list_channels(db, include_disabled=False):
    """EP-50: チャネル一覧。"""
    sql = "SELECT channel_code, channel_name, guideline_note, is_enabled FROM channel"
    if not include_disabled:
        sql += " WHERE is_enabled = 1"
    sql += " ORDER BY channel_code"
    rows = db.execute(sql).fetchall()

    metrics_rows = db.execute("SELECT channel_code, metric_code FROM channel_metric ORDER BY metric_code").fetchall()
    metrics_map = {}
    for r in metrics_rows:
        metrics_map.setdefault(r["channel_code"], []).append(r["metric_code"])

    items = []
    for r in rows:
        items.append({
            "channelCode": r["channel_code"],
            "channelName": r["channel_name"],
            "guidelineNote": r["guideline_note"],
            "isEnabled": bool(r["is_enabled"]),
            "metricCodes": metrics_map.get(r["channel_code"], []),
        })
    return items


def create_channel(db, channel_code, channel_name, guideline_note=None, metric_codes=None):
    """EP-51: チャネル追加。"""
    code = clean_str(channel_code)
    name = clean_str(channel_name)
    details = []
    if is_blank(code) or not _CHANNEL_CODE_RX.match(code):
        details.append({"field": "channelCode", "reason": "INVALID_CHANNEL_CODE"})
    if is_blank(name):
        details.append({"field": "channelName", "reason": "REQUIRED"})

    if metric_codes is not None and (not isinstance(metric_codes, list) or not all(m in _VALID_METRICS for m in metric_codes)):
        details.append({"field": "metricCodes", "reason": "INVALID_METRIC_CODE"})

    if details:
        raise validation_error(details)

    existing = db.execute("SELECT 1 FROM channel WHERE channel_code = ?", (code,)).fetchone()
    if existing:
        raise AppError(422, "DUPLICATE_CHANNEL_CODE", [{"field": "channelCode", "reason": "ALREADY_EXISTS"}])

    with tx(db):
        db.execute(
            "INSERT INTO channel(channel_code, channel_name, guideline_note, is_enabled) VALUES(?,?,?,1)",
            (code, name, clean_str(guideline_note)),
        )
        if metric_codes:
            for m in set(metric_codes):
                db.execute("INSERT INTO channel_metric(channel_code, metric_code) VALUES(?,?)", (code, m))

    return {
        "channelCode": code,
        "channelName": name,
        "guidelineNote": clean_str(guideline_note),
        "isEnabled": True,
        "metricCodes": list(set(metric_codes or [])),
    }


def update_channel(db, channel_code, channel_name=None, guideline_note=None, metric_codes=None, is_enabled=None):
    """EP-52: チャネル更新。"""
    row = db.execute("SELECT * FROM channel WHERE channel_code = ?", (channel_code,)).fetchone()
    if not row:
        raise AppError(404, "NOT_FOUND")

    details = []
    name = row["channel_name"]
    if channel_name is not None:
        name = clean_str(channel_name)
        if is_blank(name):
            details.append({"field": "channelName", "reason": "REQUIRED"})

    if metric_codes is not None and (not isinstance(metric_codes, list) or not all(m in _VALID_METRICS for m in metric_codes)):
        details.append({"field": "metricCodes", "reason": "INVALID_METRIC_CODE"})

    if is_enabled is not None and not isinstance(is_enabled, bool) and is_enabled not in (0, 1):
        details.append({"field": "isEnabled", "reason": "INVALID_BOOLEAN"})

    if details:
        raise validation_error(details)

    gnote = clean_str(guideline_note) if guideline_note is not None else row["guideline_note"]
    enabled = int(is_enabled) if is_enabled is not None else row["is_enabled"]

    with tx(db):
        db.execute(
            "UPDATE channel SET channel_name = ?, guideline_note = ?, is_enabled = ? WHERE channel_code = ?",
            (name, gnote, enabled, channel_code),
        )
        if metric_codes is not None:
            db.execute("DELETE FROM channel_metric WHERE channel_code = ?", (channel_code,))
            for m in set(metric_codes):
                db.execute("INSERT INTO channel_metric(channel_code, metric_code) VALUES(?,?)", (channel_code, m))

    curr_metrics = [
        r["metric_code"]
        for r in db.execute("SELECT metric_code FROM channel_metric WHERE channel_code = ? ORDER BY metric_code",
                            (channel_code,)).fetchall()
    ]
    return {
        "channelCode": channel_code,
        "channelName": name,
        "guidelineNote": gnote,
        "isEnabled": bool(enabled),
        "metricCodes": curr_metrics,
    }


MASTER_NAME_MAX = 100


def list_target_audiences(db, include_disabled=False):
    """EP-53: 対象者マスタ一覧。"""
    sql = "SELECT target_audience_id, name, is_enabled FROM target_audience"
    if not include_disabled:
        sql += " WHERE is_enabled = 1"
    sql += " ORDER BY target_audience_id"
    rows = db.execute(sql).fetchall()
    return [{"targetAudienceId": r["target_audience_id"], "name": r["name"], "isEnabled": bool(r["is_enabled"])} for r in rows]


def create_target_audience(db, name):
    """EP-54: 対象者追加。"""
    cleaned = clean_str(name)
    if is_blank(cleaned):
        raise validation_error([{"field": "name", "reason": "REQUIRED"}])
    if len(cleaned) > MASTER_NAME_MAX:
        raise validation_error([{"field": "name", "reason": "TOO_LONG"}])

    existing = db.execute("SELECT 1 FROM target_audience WHERE name = ?", (cleaned,)).fetchone()
    if existing:
        raise AppError(422, "DUPLICATE_NAME", [{"field": "name", "reason": "ALREADY_EXISTS"}])

    with tx(db):
        cur = db.execute("INSERT INTO target_audience(name, is_enabled) VALUES(?, 1)", (cleaned,))
        tid = cur.lastrowid
    return {"targetAudienceId": tid, "name": cleaned, "isEnabled": True}


def update_target_audience(db, target_audience_id, name=None, is_enabled=None):
    """EP-55: 対象者更新。"""
    row = db.execute("SELECT * FROM target_audience WHERE target_audience_id = ?", (target_audience_id,)).fetchone()
    if not row:
        raise AppError(404, "NOT_FOUND")

    details = []
    target_name = row["name"]
    if name is not None:
        target_name = clean_str(name)
        if is_blank(target_name):
            details.append({"field": "name", "reason": "REQUIRED"})

    if is_enabled is not None and not isinstance(is_enabled, bool) and is_enabled not in (0, 1):
        details.append({"field": "isEnabled", "reason": "INVALID_BOOLEAN"})

    if details:
        raise validation_error(details)

    enabled = int(is_enabled) if is_enabled is not None else row["is_enabled"]
    with tx(db):
        db.execute("UPDATE target_audience SET name = ?, is_enabled = ? WHERE target_audience_id = ?",
                   (target_name, enabled, target_audience_id))

    return {"targetAudienceId": target_audience_id, "name": target_name, "isEnabled": bool(enabled)}


def list_products(db, include_disabled=False):
    """EP-56: 製品マスタ一覧。"""
    sql = "SELECT product_id, name, is_enabled FROM product"
    if not include_disabled:
        sql += " WHERE is_enabled = 1"
    sql += " ORDER BY product_id"
    rows = db.execute(sql).fetchall()
    return [{"productId": r["product_id"], "name": r["name"], "isEnabled": bool(r["is_enabled"])} for r in rows]


def create_product(db, name):
    """EP-57: 製品追加。"""
    cleaned = clean_str(name)
    if is_blank(cleaned):
        raise validation_error([{"field": "name", "reason": "REQUIRED"}])
    if len(cleaned) > MASTER_NAME_MAX:
        raise validation_error([{"field": "name", "reason": "TOO_LONG"}])

    existing = db.execute("SELECT 1 FROM product WHERE name = ?", (cleaned,)).fetchone()
    if existing:
        raise AppError(422, "DUPLICATE_NAME", [{"field": "name", "reason": "ALREADY_EXISTS"}])

    with tx(db):
        cur = db.execute("INSERT INTO product(name, is_enabled) VALUES(?, 1)", (cleaned,))
        pid = cur.lastrowid
    return {"productId": pid, "name": cleaned, "isEnabled": True}


def update_product(db, product_id, name=None, is_enabled=None):
    """EP-58: 製品更新。"""
    row = db.execute("SELECT * FROM product WHERE product_id = ?", (product_id,)).fetchone()
    if not row:
        raise AppError(404, "NOT_FOUND")

    details = []
    prod_name = row["name"]
    if name is not None:
        prod_name = clean_str(name)
        if is_blank(prod_name):
            details.append({"field": "name", "reason": "REQUIRED"})

    if is_enabled is not None and not isinstance(is_enabled, bool) and is_enabled not in (0, 1):
        details.append({"field": "isEnabled", "reason": "INVALID_BOOLEAN"})

    if details:
        raise validation_error(details)

    enabled = int(is_enabled) if is_enabled is not None else row["is_enabled"]
    with tx(db):
        db.execute("UPDATE product SET name = ?, is_enabled = ? WHERE product_id = ?",
                   (prod_name, enabled, product_id))

    return {"productId": product_id, "name": prod_name, "isEnabled": bool(enabled)}


# =====================================================================
# Campaign / Content / Attachment
# =====================================================================

def _check_channel_enabled(db, channel_code):
    ch = db.execute("SELECT is_enabled FROM channel WHERE channel_code = ?", (channel_code,)).fetchone()
    if not ch:
        raise AppError(422, "INVALID_CHANNEL", [{"field": "channelCode", "reason": "CHANNEL_NOT_FOUND"}])
    if not ch["is_enabled"]:
        raise AppError(422, "INVALID_CHANNEL", [{"field": "channelCode", "reason": "CHANNEL_DISABLED"}])


def create_campaign(db, actor, clock, data):
    """EP-01: Campaign ＋ Content 一括作成。"""
    raw_contents = data.get("contents")
    if not raw_contents or not isinstance(raw_contents, list) or len(raw_contents) == 0:
        raise AppError(422, "CONTENTS_REQUIRED", [{"field": "contents", "reason": "AT_LEAST_ONE_CONTENT_REQUIRED"}])

    c_fields = validate_campaign_fields(data)
    validated_contents = [validate_content_fields(c) for c in raw_contents]

    # チャネルの有効性事前確認
    for c in validated_contents:
        _check_channel_enabled(db, c["channel_code"])

    # 添付URL（任意）
    ref_attachments = data.get("referenceAttachments") or []
    valid_refs = []
    details = []
    for i, ref in enumerate(ref_attachments):
        loc = parse_url(ref.get("location"), f"referenceAttachments[{i}].location", details)
        if loc:
            valid_refs.append({"location": loc, "display_name": clean_str(ref.get("displayName"))})
    if details:
        raise validation_error(details)

    now = clock.now_db()
    with tx(db):
        cur = db.execute(
            """INSERT INTO campaign(
                campaign_title, purpose, target_audience_text, product_service_text,
                tone, required_info, avoid_expressions, start_date, end_date, note,
                created_by, created_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                c_fields["campaign_title"], c_fields["purpose"],
                c_fields["target_audience_text"], c_fields["product_service_text"],
                c_fields["tone"], c_fields["required_info"], c_fields["avoid_expressions"],
                c_fields["start_date"], c_fields["end_date"], c_fields["note"],
                actor.user_id, now, now,
            ),
        )
        campaign_id = cur.lastrowid

        for tid in c_fields["target_audience_ids"]:
            db.execute("INSERT OR IGNORE INTO campaign_target_audience(campaign_id, target_audience_id) VALUES(?,?)",
                       (campaign_id, tid))

        for pid in c_fields["product_ids"]:
            db.execute("INSERT OR IGNORE INTO campaign_product(campaign_id, product_id) VALUES(?,?)",
                       (campaign_id, pid))

        for ref in valid_refs:
            db.execute(
                "INSERT INTO attachment(campaign_id, kind, location, display_name, added_by, added_at) VALUES(?, 'REFERENCE', ?, ?, ?, ?)",
                (campaign_id, ref["location"], ref["display_name"], actor.user_id, now),
            )

        created_contents = []
        for c in validated_contents:
            owner_id = c["owner_user_id"] or actor.user_id
            c_cur = db.execute(
                """INSERT INTO content(
                    campaign_id, channel_code, content_title, cta, posting_url,
                    status, owner_user_id, scheduled_date, review_due_date, expires_at,
                    is_active, created_by, created_at, updated_at
                ) VALUES(?,?,?,?,?, 'DRAFT', ?,?,?,?, 1, ?,?,?)""",
                (
                    campaign_id, c["channel_code"], c["content_title"], c["cta"],
                    c["posting_url"], owner_id, c["scheduled_date"], c["review_due_date"],
                    c["expires_at"], actor.user_id, now, now,
                ),
            )
            content_id = c_cur.lastrowid

            # STATUS_HISTORY (SR-01)
            db.execute(
                "INSERT INTO status_history(content_id, from_status, to_status, changed_by, changed_at, reason) VALUES(?, NULL, 'DRAFT', ?, ?, NULL)",
                (content_id, actor.user_id, now),
            )

            # Reviewers
            for r_id in c["reviewer_user_ids"]:
                db.execute(
                    "INSERT OR IGNORE INTO content_reviewer(content_id, user_id, assigned_by, assigned_at) VALUES(?,?,?,?)",
                    (content_id, r_id, actor.user_id, now),
                )

            # Initial body
            if c["initial_body"]:
                v_cur = db.execute(
                    "INSERT INTO content_version(content_id, version_no, body, origin, saved_by, saved_at) VALUES(?, 1, ?, ?, ?, ?)",
                    (content_id, c["initial_body"], c["initial_body_origin"], actor.user_id, now),
                )
                vid = v_cur.lastrowid
                db.execute("UPDATE content SET latest_version_id = ? WHERE content_id = ?", (vid, content_id))

            created_contents.append({
                "contentId": content_id,
                "channelCode": c["channel_code"],
                "status": "DRAFT",
            })

    return {"campaignId": campaign_id, "contents": created_contents}


def list_campaigns(db, actor, limit=20, offset=0):
    """EP-02: Campaign 一覧。"""
    v_sql = visible_campaigns(actor)
    total = db.execute(f"SELECT COUNT(*) FROM ({v_sql})").fetchone()[0]  # nosec B608  内部述語の埋め込みのみ

    rows = db.execute(
        f"SELECT * FROM ({v_sql}) ORDER BY updated_at DESC LIMIT ? OFFSET ?",  # nosec B608  内部述語の埋め込みのみ
        (limit, offset),
    ).fetchall()

    items = []
    for r in rows:
        cid = r["campaign_id"]
        # 集計
        cnt = db.execute("SELECT COUNT(*) FROM content WHERE campaign_id = ?", (cid,)).fetchone()[0]
        t_rows = db.execute(
            """SELECT ta.target_audience_id, ta.name FROM target_audience ta
               JOIN campaign_target_audience cta ON cta.target_audience_id = ta.target_audience_id
               WHERE cta.campaign_id = ?""", (cid,)).fetchall()
        p_rows = db.execute(
            """SELECT p.product_id, p.name FROM product p
               JOIN campaign_product cp ON cp.product_id = p.product_id
               WHERE cp.campaign_id = ?""", (cid,)).fetchall()

        items.append({
            "campaignId": cid,
            "campaignTitle": r["campaign_title"],
            "purpose": r["purpose"],
            "startDate": r["start_date"],
            "endDate": r["end_date"],
            "createdAt": r["created_at"],
            "updatedAt": r["updated_at"],
            "contentCount": cnt,
            "targetAudiences": [{"targetAudienceId": tr["target_audience_id"], "name": tr["name"]} for tr in t_rows],
            "targetAudienceText": r["target_audience_text"],
            "products": [{"productId": pr["product_id"], "name": pr["name"]} for pr in p_rows],
            "productServiceText": r["product_service_text"],
        })

    return items, {"total": total, "limit": limit, "offset": offset}


def get_campaign(db, actor, campaign_id):
    """EP-03: Campaign 詳細。"""
    v_sql = visible_campaigns(actor)
    row = db.execute(f"SELECT * FROM ({v_sql}) WHERE campaign_id = ?", (campaign_id,)).fetchone()  # nosec B608
    if not row:
        raise AppError(404, "NOT_FOUND")

    cid = row["campaign_id"]
    t_rows = db.execute(
        """SELECT ta.target_audience_id, ta.name FROM target_audience ta
           JOIN campaign_target_audience cta ON cta.target_audience_id = ta.target_audience_id
           WHERE cta.campaign_id = ? ORDER BY ta.target_audience_id""", (cid,)).fetchall()
    p_rows = db.execute(
        """SELECT p.product_id, p.name FROM product p
           JOIN campaign_product cp ON cp.product_id = p.product_id
           WHERE cp.campaign_id = ? ORDER BY p.product_id""", (cid,)).fetchall()
    refs = db.execute(
        "SELECT attachment_id, location, display_name FROM attachment WHERE campaign_id = ? AND kind = 'REFERENCE' ORDER BY attachment_id",
        (cid,)).fetchall()

    # Content集計
    status_counts = {}
    for st_row in db.execute("SELECT status, COUNT(*) as cnt FROM content WHERE campaign_id = ? GROUP BY status", (cid,)).fetchall():
        status_counts[st_row["status"]] = st_row["cnt"]

    return {
        "campaignId": cid,
        "campaignTitle": row["campaign_title"],
        "purpose": row["purpose"],
        "targetAudiences": [{"targetAudienceId": tr["target_audience_id"], "name": tr["name"]} for tr in t_rows],
        "targetAudienceText": row["target_audience_text"],
        "products": [{"productId": pr["product_id"], "name": pr["name"]} for pr in p_rows],
        "productServiceText": row["product_service_text"],
        "tone": row["tone"],
        "requiredInfo": row["required_info"],
        "avoidExpressions": row["avoid_expressions"],
        "startDate": row["start_date"],
        "endDate": row["end_date"],
        "note": row["note"],
        "referenceAttachments": [{"attachmentId": rf["attachment_id"], "location": rf["location"], "displayName": rf["display_name"]} for rf in refs],
        "contentCounts": {
            "total": sum(status_counts.values()),
            "draft": status_counts.get("DRAFT", 0),
            "contentReview": status_counts.get("CONTENT_REVIEW", 0),
            "scheduled": status_counts.get("SCHEDULED", 0),
            "published": status_counts.get("PUBLISHED", 0),
        },
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def update_campaign(db, actor, clock, campaign_id, data):
    """EP-04: Brief共通項目の更新。"""
    v_sql = visible_campaigns(actor)
    row = db.execute(f"SELECT * FROM ({v_sql}) WHERE campaign_id = ?", (campaign_id,)).fetchone()  # nosec B608
    if not row:
        raise AppError(404, "NOT_FOUND")

    curr_t_ids = [r[0] for r in db.execute("SELECT target_audience_id FROM campaign_target_audience WHERE campaign_id = ?", (campaign_id,)).fetchall()]
    curr_p_ids = [r[0] for r in db.execute("SELECT product_id FROM campaign_product WHERE campaign_id = ?", (campaign_id,)).fetchall()]
    existing = dict(row)
    existing["target_audience_ids"] = curr_t_ids
    existing["product_ids"] = curr_p_ids

    c_fields = validate_campaign_fields(data, is_patch=True, existing=existing)

    now = clock.now_db()
    with tx(db):
        db.execute(
            """UPDATE campaign SET
                campaign_title = ?, purpose = ?, target_audience_text = ?, product_service_text = ?,
                tone = ?, required_info = ?, avoid_expressions = ?,
                start_date = ?, end_date = ?, note = ?, updated_at = ?
            WHERE campaign_id = ?""",
            (
                c_fields["campaign_title"], c_fields["purpose"],
                c_fields["target_audience_text"], c_fields["product_service_text"],
                c_fields["tone"], c_fields["required_info"], c_fields["avoid_expressions"],
                c_fields["start_date"], c_fields["end_date"], c_fields["note"],
                now, campaign_id,
            ),
        )

        if "targetAudienceIds" in data:
            db.execute("DELETE FROM campaign_target_audience WHERE campaign_id = ?", (campaign_id,))
            for tid in c_fields["target_audience_ids"]:
                db.execute("INSERT OR IGNORE INTO campaign_target_audience(campaign_id, target_audience_id) VALUES(?,?)", (campaign_id, tid))

        if "productIds" in data:
            db.execute("DELETE FROM campaign_product WHERE campaign_id = ?", (campaign_id,))
            for pid in c_fields["product_ids"]:
                db.execute("INSERT OR IGNORE INTO campaign_product(campaign_id, product_id) VALUES(?,?)", (campaign_id, pid))

    return get_campaign(db, actor, campaign_id)


def add_content_to_campaign(db, actor, clock, campaign_id, data):
    """EP-05: 既存 Campaign にチャネル（Content）を追加。"""
    v_sql = visible_campaigns(actor)
    camp = db.execute(f"SELECT * FROM ({v_sql}) WHERE campaign_id = ?", (campaign_id,)).fetchone()  # nosec B608
    if not camp:
        raise AppError(404, "NOT_FOUND")

    c = validate_content_fields(data)
    _check_channel_enabled(db, c["channel_code"])

    now = clock.now_db()
    owner_id = c["owner_user_id"] or actor.user_id

    with tx(db):
        c_cur = db.execute(
            """INSERT INTO content(
                campaign_id, channel_code, content_title, cta, posting_url,
                status, owner_user_id, scheduled_date, review_due_date, expires_at,
                is_active, created_by, created_at, updated_at
            ) VALUES(?,?,?,?,?, 'DRAFT', ?,?,?,?, 1, ?,?,?)""",
            (
                campaign_id, c["channel_code"], c["content_title"], c["cta"],
                c["posting_url"], owner_id, c["scheduled_date"], c["review_due_date"],
                c["expires_at"], actor.user_id, now, now,
            ),
        )
        content_id = c_cur.lastrowid

        # STATUS_HISTORY (SR-01)
        db.execute(
            "INSERT INTO status_history(content_id, from_status, to_status, changed_by, changed_at, reason) VALUES(?, NULL, 'DRAFT', ?, ?, NULL)",
            (content_id, actor.user_id, now),
        )

        for r_id in c["reviewer_user_ids"]:
            db.execute(
                "INSERT OR IGNORE INTO content_reviewer(content_id, user_id, assigned_by, assigned_at) VALUES(?,?,?,?)",
                (content_id, r_id, actor.user_id, now),
            )

        if c["initial_body"]:
            v_cur = db.execute(
                "INSERT INTO content_version(content_id, version_no, body, origin, saved_by, saved_at) VALUES(?, 1, ?, ?, ?, ?)",
                (content_id, c["initial_body"], c["initial_body_origin"], actor.user_id, now),
            )
            vid = v_cur.lastrowid
            db.execute("UPDATE content SET latest_version_id = ? WHERE content_id = ?", (vid, content_id))

    return {"contentId": content_id, "channelCode": c["channel_code"], "status": "DRAFT"}


def list_campaign_contents(db, actor, campaign_id):
    """EP-06: 配下の Content 一覧。"""
    v_sql = visible_campaigns(actor)
    camp = db.execute(f"SELECT * FROM ({v_sql}) WHERE campaign_id = ?", (campaign_id,)).fetchone()  # nosec B608
    if not camp:
        raise AppError(404, "NOT_FOUND")

    vc_sql = visible_contents(actor)
    rows = db.execute(
        f"""SELECT c.*, ch.channel_name, cv.body as latest_body, cv.version_no as latest_version_no
            FROM ({vc_sql}) c
            JOIN channel ch ON ch.channel_code = c.channel_code
            LEFT JOIN content_version cv ON cv.content_version_id = c.latest_version_id
            WHERE c.campaign_id = ?
            ORDER BY c.content_id""", (campaign_id,)).fetchall()  # nosec B608

    items = []
    for r in rows:
        cid = r["content_id"]
        reviewers = [
            rw["user_id"] for rw in db.execute("SELECT user_id FROM content_reviewer WHERE content_id = ?", (cid,)).fetchall()
        ]
        items.append({
            "contentId": cid,
            "campaignId": r["campaign_id"],
            "channelCode": r["channel_code"],
            "channelName": r["channel_name"],
            "contentTitle": r["content_title"],
            "cta": r["cta"],
            "postingUrl": r["posting_url"],
            "status": r["status"],
            "ownerUserId": r["owner_user_id"],
            "latestVersionId": r["latest_version_id"],
            "latestVersionNo": r["latest_version_no"],
            "bodyPreview": r["latest_body"][:200] if r["latest_body"] else None,
            "scheduledDate": r["scheduled_date"],
            "publishedDate": r["published_date"],
            "publishedUrl": r["published_url"],
            "reviewDueDate": r["review_due_date"],
            "expiresAt": r["expires_at"],
            "isActive": bool(r["is_active"]),
            "reviewerUserIds": reviewers,
            "createdAt": r["created_at"],
            "updatedAt": r["updated_at"],
        })
    return items


# =====================================================================
# 添付 (EP-07, EP-08)
# =====================================================================

def add_attachment(db, actor, clock, data):
    """EP-07: 参考資料（REFERENCE）または画像（IMAGE）のURL添付。"""
    kind = clean_str(data.get("kind"))
    details = []
    if kind not in ("REFERENCE", "IMAGE"):
        details.append({"field": "kind", "reason": "INVALID_KIND"})

    camp_id = data.get("campaignId")
    cont_id = data.get("contentId")

    if kind == "REFERENCE" and (not camp_id or cont_id):
        details.append({"field": "campaignId", "reason": "REFERENCE_REQUIRES_CAMPAIGN_ONLY"})
    elif kind == "IMAGE" and (not cont_id or camp_id):
        details.append({"field": "contentId", "reason": "IMAGE_REQUIRES_CONTENT_ONLY"})

    loc = parse_url(data.get("location"), "location", details)
    if is_blank(loc):
        details.append({"field": "location", "reason": "REQUIRED"})

    if details:
        raise validation_error(details)

    # 親の存在確認
    if kind == "REFERENCE":
        v_sql = visible_campaigns(actor)
        if not db.execute(f"SELECT 1 FROM ({v_sql}) WHERE campaign_id = ?", (camp_id,)).fetchone():  # nosec B608
            raise AppError(404, "NOT_FOUND")
    else:
        vc_sql = visible_contents(actor)
        if not db.execute(f"SELECT 1 FROM ({vc_sql}) WHERE content_id = ?", (cont_id,)).fetchone():  # nosec B608
            raise AppError(404, "NOT_FOUND")

    now = clock.now_db()
    with tx(db):
        cur = db.execute(
            """INSERT INTO attachment(campaign_id, content_id, kind, location, display_name, added_by, added_at)
               VALUES(?,?,?,?,?,?,?)""",
            (camp_id, cont_id, kind, loc, clean_str(data.get("displayName")), actor.user_id, now),
        )
        aid = cur.lastrowid

    return {
        "attachmentId": aid,
        "kind": kind,
        "location": loc,
        "displayName": clean_str(data.get("displayName")),
    }


def delete_attachment(db, actor, attachment_id):
    """EP-08: 添付解除。"""
    att = db.execute("SELECT * FROM attachment WHERE attachment_id = ?", (attachment_id,)).fetchone()
    if not att:
        raise AppError(404, "NOT_FOUND")

    # 親の閲覧権限チェック
    if att["campaign_id"]:
        v_sql = visible_campaigns(actor)
        if not db.execute(f"SELECT 1 FROM ({v_sql}) WHERE campaign_id = ?", (att["campaign_id"],)).fetchone():  # nosec B608
            raise AppError(404, "NOT_FOUND")
    elif att["content_id"]:
        vc_sql = visible_contents(actor)
        if not db.execute(f"SELECT 1 FROM ({vc_sql}) WHERE content_id = ?", (att["content_id"],)).fetchone():  # nosec B608
            raise AppError(404, "NOT_FOUND")

    with tx(db):
        db.execute("DELETE FROM attachment WHERE attachment_id = ?", (attachment_id,))

    return {"deleted": True}


# =====================================================================
# Content 詳細・更新・削除 (EP-10, EP-11, EP-12)
# =====================================================================

def get_content(db, actor, content_id, clock=None):
    """EP-10: Content 詳細。clock を渡すと警告コード（確認済みを除く）を付ける。"""
    vc_sql = visible_contents(actor)
    row = db.execute(
        f"""SELECT c.*, ch.channel_name, cv.body as latest_body, cv.version_no as latest_version_no,
                   camp.campaign_title, camp.purpose, camp.start_date as camp_start_date, camp.end_date as camp_end_date
            FROM ({vc_sql}) c
            JOIN channel ch ON ch.channel_code = c.channel_code
            JOIN campaign camp ON camp.campaign_id = c.campaign_id
            LEFT JOIN content_version cv ON cv.content_version_id = c.latest_version_id
            WHERE c.content_id = ?""", (content_id,)).fetchone()  # nosec B608
    if not row:
        raise AppError(404, "NOT_FOUND")

    cid = row["content_id"]
    reviewers = [
        rw["user_id"] for rw in db.execute("SELECT user_id FROM content_reviewer WHERE content_id = ?", (cid,)).fetchall()
    ]
    img_atts = db.execute(
        "SELECT attachment_id, location, display_name FROM attachment WHERE content_id = ? AND kind = 'IMAGE' ORDER BY attachment_id",
        (cid,)).fetchall()
    ref_atts = db.execute(
        "SELECT attachment_id, location, display_name FROM attachment WHERE campaign_id = ? AND kind = 'REFERENCE' ORDER BY attachment_id",
        (row["campaign_id"],)).fetchall()

    return {
        "contentId": cid,
        "campaignId": row["campaign_id"],
        "campaign": {
            "campaignId": row["campaign_id"],
            "campaignTitle": row["campaign_title"],
            "purpose": row["purpose"],
            "startDate": row["camp_start_date"],
            "endDate": row["camp_end_date"],
        },
        "channelCode": row["channel_code"],
        "channelName": row["channel_name"],
        "contentTitle": row["content_title"],
        "cta": row["cta"],
        "postingUrl": row["posting_url"],
        "status": row["status"],
        "ownerUserId": row["owner_user_id"],
        "latestVersionId": row["latest_version_id"],
        "latestVersionNo": row["latest_version_no"],
        "latestBody": row["latest_body"],
        "scheduledDate": row["scheduled_date"],
        "publishedDate": row["published_date"],
        "publishedUrl": row["published_url"],
        "reviewDueDate": row["review_due_date"],
        "expiresAt": row["expires_at"],
        "isActive": bool(row["is_active"]),
        "reflectionComment": row["reflection_comment"],
        "note": row["note"],
        "reviewerUserIds": reviewers,
        "imageAttachments": [{"attachmentId": a["attachment_id"], "location": a["location"], "displayName": a["display_name"]} for a in img_atts],
        "referenceAttachments": [{"attachmentId": a["attachment_id"], "location": a["location"], "displayName": a["display_name"]} for a in ref_atts],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "warningCodes": alerts.unacknowledged_codes(db, actor, clock, cid) if clock else [],
    }


def update_content(db, actor, clock, content_id, data):
    """EP-11: Content の編集可能項目の更新（CHANGE_LOG 追記）。"""
    vc_sql = visible_contents(actor)
    row = db.execute(f"SELECT * FROM ({vc_sql}) WHERE content_id = ?", (content_id,)).fetchone()  # nosec B608
    if not row:
        raise AppError(404, "NOT_FOUND")

    status = row["status"]
    # SR-30・SR-31: publishedDate, publishedUrl, reflectionComment は PUBLISHED のみ更新可能
    pub_only_fields = []
    if "publishedDate" in data and status != "PUBLISHED":
        pub_only_fields.append({"field": "publishedDate", "reason": "PUBLISHED_STATUS_REQUIRED"})
    if "publishedUrl" in data and status != "PUBLISHED":
        pub_only_fields.append({"field": "publishedUrl", "reason": "PUBLISHED_STATUS_REQUIRED"})
    if "reflectionComment" in data and status != "PUBLISHED":
        pub_only_fields.append({"field": "reflectionComment", "reason": "PUBLISHED_STATUS_REQUIRED"})
    if pub_only_fields:
        raise validation_error(pub_only_fields)

    existing = dict(row)
    c_fields = validate_content_fields(data, is_patch=True, existing=existing)

    if status == "PUBLISHED":  # SR-30: 訂正でも公開日・公開URLは必須（VR-04）。公開日は基準日以前（VR-03）
        pub_errors = []
        if "publishedDate" in data:
            if c_fields["published_date"] is None:
                pub_errors.append({"field": "publishedDate", "reason": "REQUIRED"})
            elif c_fields["published_date"] > clock.today().isoformat():
                pub_errors.append({"field": "publishedDate", "reason": "FUTURE_DATE"})
        if "publishedUrl" in data and c_fields["published_url"] is None:
            pub_errors.append({"field": "publishedUrl", "reason": "REQUIRED"})
        if pub_errors:
            raise validation_error(pub_errors)

    if "channelCode" in data and c_fields["channel_code"] != row["channel_code"]:
        _check_channel_enabled(db, c_fields["channel_code"])

    # 項目ごとの差分判定と CHANGE_LOG の記録
    # マッピング: JSON/フィールド名 -> (DB列名, CHANGE_LOG field_name)
    field_map = {
        "channel_code": "channel_code",
        "content_title": "content_title",
        "cta": "cta",
        "posting_url": "posting_url",
        "scheduled_date": "scheduled_date",
        "review_due_date": "review_due_date",
        "expires_at": "expires_at",
        "is_active": "is_active",
        "owner_user_id": "owner_user_id",
        "published_date": "published_date",
        "published_url": "published_url",
        "reflection_comment": "reflection_comment",
        "note": "note",
    }

    changes = []
    for db_col, log_field in field_map.items():
        if db_col in c_fields:
            new_val = c_fields[db_col]
            old_val = row[db_col]
            # None と空文字、boolとintなどの比較
            if new_val != old_val:
                changes.append((db_col, log_field, old_val, new_val))

    now = clock.now_db()
    with tx(db):
        if changes:
            set_clauses = [f"{db_col} = ?" for db_col, _, _, _ in changes]
            set_clauses.append("updated_at = ?")
            params = [new_val for _, _, _, new_val in changes] + [now, content_id]

            db.execute(f"UPDATE content SET {', '.join(set_clauses)} WHERE content_id = ?", params)  # nosec B608

            for _, log_field, old_val, new_val in changes:
                before_s = None if old_val is None else str(old_val)
                after_s = None if new_val is None else str(new_val)
                db.execute(
                    """INSERT INTO change_log(content_id, field_name, before_value, after_value, changed_by, changed_at)
                       VALUES(?,?,?,?,?,?)""",
                    (content_id, log_field, before_s, after_s, actor.user_id, now),
                )

    return get_content(db, actor, content_id, clock)


def delete_content(db, actor, content_id):
    """EP-12: 作成直後の Content の削除（PR-09、D-02）。"""
    vc_sql = visible_contents(actor)
    row = db.execute(f"SELECT * FROM ({vc_sql}) WHERE content_id = ?", (content_id,)).fetchone()  # nosec B608
    if not row:
        raise AppError(404, "NOT_FOUND")

    # PR-09 判定: status == 'DRAFT' かつ 版0件、Review0件、Performance0件
    v_cnt = db.execute("SELECT COUNT(*) FROM content_version WHERE content_id = ?", (content_id,)).fetchone()[0]
    r_cnt = db.execute("SELECT COUNT(*) FROM review WHERE content_id = ?", (content_id,)).fetchone()[0]
    p_cnt = db.execute("SELECT COUNT(*) FROM performance WHERE content_id = ?", (content_id,)).fetchone()[0]

    if row["status"] != "DRAFT" or v_cnt > 0 or r_cnt > 0 or p_cnt > 0:
        raise AppError(422, "CONTENT_NOT_DELETABLE", [{"field": "contentId", "reason": "NOT_FRESH_DRAFT"}])

    with tx(db):
        # 関連レコード削除
        db.execute("DELETE FROM status_history WHERE content_id = ?", (content_id,))
        db.execute("DELETE FROM change_log WHERE content_id = ?", (content_id,))
        db.execute("DELETE FROM content_reviewer WHERE content_id = ?", (content_id,))
        db.execute("DELETE FROM attachment WHERE content_id = ?", (content_id,))
        db.execute("DELETE FROM warning_ack WHERE content_id = ?", (content_id,))
        db.execute("DELETE FROM content WHERE content_id = ?", (content_id,))

    return {"deleted": True}
