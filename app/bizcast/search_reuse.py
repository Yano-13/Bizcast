"""検索・カレンダー・複製（P5: EP-29, EP-35, EP-40, EP-41）。

- カレンダー (EP-29): 期間・Status・チャネル・警告・予定日未設定の絞り込み
- 検索 (EP-35): 7軸＋本文の横断検索、実績サマリーの添付、LIKEエスケープ
- 複製 (EP-40, EP-41): 初期値の取得（保存はせずEP-01/EP-05にそのまま渡せる形式）
- すべて authz.visible_contents / authz.visible_campaigns を通る（PR-52, SC-06）
"""
import re

from . import alerts
from .authz import visible_campaigns, visible_contents
from .errors import AppError

VALID_STATUSES = {"DRAFT", "CONTENT_REVIEW", "SCHEDULED", "PUBLISHED"}
VALID_PERIOD_TYPES = {"SCHEDULED_DATE", "PUBLISHED_DATE", "CAMPAIGN_PERIOD"}
VALID_SORT_BY = {"updatedAt", "scheduledDate", "publishedDate", "campaignTitle"}
VALID_ORDERS = {"asc", "desc"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _escape_like(s: str) -> str:
    """LIKE 検索用に %, _, \\ をエスケープする（V-05）。"""
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _validate_date(val: str, field_name: str) -> str:
    if not isinstance(val, str) or not DATE_RE.match(val):
        raise AppError(400, "INVALID_PARAMETER", [{"field": field_name, "reason": "INVALID_DATE"}])
    return val


def list_calendar_contents(db, actor, clock, params: dict):
    """EP-29: カレンダー用 Content 一覧を取得する。"""
    unscheduled_only = params.get("unscheduledOnly") is True or params.get("unscheduledOnly") == "true"
    from_date = params.get("from")
    to_date = params.get("to")

    if not unscheduled_only:
        if not from_date or not to_date:
            raise AppError(400, "INVALID_PARAMETER", [
                {"field": "from", "reason": "REQUIRED_UNLESS_UNSCHEDULED"},
                {"field": "to", "reason": "REQUIRED_UNLESS_UNSCHEDULED"},
            ])
        from_date = _validate_date(from_date, "from")
        to_date = _validate_date(to_date, "to")
        if from_date > to_date:
            raise AppError(400, "INVALID_PARAMETER", [{"field": "from", "reason": "FROM_AFTER_TO"}])

    status_in = params.get("statusIn")
    if status_in:
        if isinstance(status_in, str):
            status_in = [s.strip() for s in status_in.split(",") if s.strip()]
        for st in status_in:
            if st not in VALID_STATUSES:
                raise AppError(400, "INVALID_PARAMETER", [{"field": "statusIn", "reason": "INVALID_STATUS"}])

    channel_codes = params.get("channelCodes")
    if channel_codes and isinstance(channel_codes, str):
        channel_codes = [c.strip() for c in channel_codes.split(",") if c.strip()]

    campaign_id = params.get("campaignId")
    if campaign_id is not None:
        try:
            campaign_id = int(campaign_id)
        except (ValueError, TypeError):
            raise AppError(400, "INVALID_PARAMETER", [{"field": "campaignId", "reason": "INVALID"}])

    exclude_inactive = params.get("excludeInactive") is True or params.get("excludeInactive") == "true"
    with_warning_only = params.get("withWarningOnly") is True or params.get("withWarningOnly") == "true"

    where = []
    args = []

    if unscheduled_only:
        where.append("c.scheduled_date IS NULL")
    else:
        where.append("c.scheduled_date >= ? AND c.scheduled_date <= ?")
        args.extend([from_date, to_date])

    if status_in:
        placeholders = ",".join("?" for _ in status_in)
        where.append(f"c.status IN ({placeholders})")
        args.extend(status_in)

    if channel_codes:
        placeholders = ",".join("?" for _ in channel_codes)
        where.append(f"c.channel_code IN ({placeholders})")
        args.extend(channel_codes)

    if campaign_id is not None:
        where.append("c.campaign_id = ?")
        args.append(campaign_id)

    if exclude_inactive:
        where.append("c.is_active = 1")

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    order_sql = "ORDER BY c.scheduled_date ASC, c.content_id ASC" if not unscheduled_only else "ORDER BY c.updated_at DESC, c.content_id ASC"

    vis_sql = visible_contents(actor)
    sql = f"""
    SELECT
        c.content_id,
        c.campaign_id,
        camp.campaign_title,
        c.channel_code,
        ch.channel_name,
        c.status,
        c.is_active,
        c.scheduled_date,
        c.published_date,
        camp.end_date AS campaign_end_date,
        c.owner_user_id,
        u.display_name AS owner_display_name,
        c.cta,
        c.published_url,
        v.version_no AS latest_version_no,
        v.body AS latest_body
    FROM ({vis_sql}) c
    JOIN campaign camp ON c.campaign_id = camp.campaign_id
    JOIN channel ch ON c.channel_code = ch.channel_code
    LEFT JOIN app_user u ON c.owner_user_id = u.user_id
    LEFT JOIN content_version v ON c.latest_version_id = v.content_version_id
    {where_sql}
    {order_sql}
    """  # nosec B608

    rows = db.execute(sql, args).fetchall()

    results = []
    for r in rows:
        cid = r["content_id"]
        # Reviewer IDs
        rev_rows = db.execute(
            "SELECT user_id FROM content_reviewer WHERE content_id = ? ORDER BY user_id ASC", (cid,)
        ).fetchall()
        reviewer_ids = [rr["user_id"] for rr in rev_rows]

        # 警告コード計算
        warn_list = alerts.content_warnings(db, actor, clock, cid)
        warning_codes = [w["warningCode"] for w in warn_list]

        if with_warning_only and not warning_codes:
            continue

        body_preview = None
        if r["latest_body"]:
            body_preview = r["latest_body"][:200]

        results.append({
            "contentId": r["content_id"],
            "campaignId": r["campaign_id"],
            "campaignTitle": r["campaign_title"],
            "channelCode": r["channel_code"],
            "channelName": r["channel_name"],
            "status": r["status"],
            "isActive": bool(r["is_active"]),
            "scheduledDate": r["scheduled_date"],
            "publishedDate": r["published_date"],
            "campaignEndDate": r["campaign_end_date"],
            "ownerUserId": r["owner_user_id"],
            "ownerDisplayName": r["owner_display_name"],
            "reviewerUserIds": reviewer_ids,
            "latestVersionNo": r["latest_version_no"],
            "bodyPreview": body_preview,
            "cta": r["cta"],
            "publishedUrl": r["published_url"],
            "warningCodes": warning_codes,
        })

    return results


def search_contents(db, actor, clock, params: dict, limit: int = 20, offset: int = 0):
    """EP-35: 7軸＋本文の横断検索。"""
    where = []
    args = []

    # 1. 対象者（選択値 OR 自由記述）
    t_ids = params.get("targetAudienceIds")
    t_text = params.get("targetAudienceText")
    if t_ids and isinstance(t_ids, str):
        t_ids = [int(x.strip()) for x in t_ids.split(",") if x.strip().isdigit()]
    elif isinstance(t_ids, int):
        t_ids = [t_ids]

    t_conds = []
    if t_ids:
        ph = ",".join("?" for _ in t_ids)
        t_conds.append(f"camp.campaign_id IN (SELECT campaign_id FROM campaign_target_audience WHERE target_audience_id IN ({ph}))")  # nosec B608
        args.extend(t_ids)
    if t_text:
        t_conds.append("camp.target_audience_text LIKE ? ESCAPE '\\'")
        args.append(f"%{_escape_like(t_text)}%")
    if t_conds:
        where.append("(" + " OR ".join(t_conds) + ")")

    # 2. 製品（選択値 OR 自由記述）
    p_ids = params.get("productIds")
    p_text = params.get("productServiceText")
    if p_ids and isinstance(p_ids, str):
        p_ids = [int(x.strip()) for x in p_ids.split(",") if x.strip().isdigit()]
    elif isinstance(p_ids, int):
        p_ids = [p_ids]

    p_conds = []
    if p_ids:
        ph = ",".join("?" for _ in p_ids)
        p_conds.append(f"camp.campaign_id IN (SELECT campaign_id FROM campaign_product WHERE product_id IN ({ph}))")  # nosec B608
        args.extend(p_ids)
    if p_text:
        p_conds.append("camp.product_service_text LIKE ? ESCAPE '\\'")
        args.append(f"%{_escape_like(p_text)}%")
    if p_conds:
        where.append("(" + " OR ".join(p_conds) + ")")

    # 3. キャンペーン名
    camp_title = params.get("campaignTitle")
    if camp_title:
        where.append("camp.campaign_title LIKE ? ESCAPE '\\'")
        args.append(f"%{_escape_like(camp_title)}%")

    # 4. チャネル
    channel_codes = params.get("channelCodes")
    if channel_codes:
        if isinstance(channel_codes, str):
            channel_codes = [c.strip() for c in channel_codes.split(",") if c.strip()]
        ph = ",".join("?" for _ in channel_codes)
        where.append(f"c.channel_code IN ({ph})")
        args.extend(channel_codes)

    # 5. 期間
    p_type = params.get("periodType") or "SCHEDULED_DATE"
    if p_type not in VALID_PERIOD_TYPES:
        raise AppError(400, "INVALID_PARAMETER", [{"field": "periodType", "reason": "INVALID_PERIOD_TYPE"}])
    p_from = params.get("periodFrom")
    p_to = params.get("periodTo")
    if p_from:
        _validate_date(p_from, "periodFrom")
    if p_to:
        _validate_date(p_to, "periodTo")

    if p_type == "SCHEDULED_DATE":
        if p_from:
            where.append("c.scheduled_date >= ?")
            args.append(p_from)
        if p_to:
            where.append("c.scheduled_date <= ?")
            args.append(p_to)
    elif p_type == "PUBLISHED_DATE":
        if p_from:
            where.append("c.published_date >= ?")
            args.append(p_from)
        if p_to:
            where.append("c.published_date <= ?")
            args.append(p_to)
    elif p_type == "CAMPAIGN_PERIOD":
        if p_from:
            where.append("camp.end_date >= ?")
            args.append(p_from)
        if p_to:
            where.append("camp.start_date <= ?")
            args.append(p_to)

    # 6. 担当者
    owner_ids = params.get("ownerUserIds")
    if owner_ids:
        if isinstance(owner_ids, str):
            owner_ids = [int(x.strip()) for x in owner_ids.split(",") if x.strip().isdigit()]
        elif isinstance(owner_ids, int):
            owner_ids = [owner_ids]
        ph = ",".join("?" for _ in owner_ids)
        where.append(f"c.owner_user_id IN ({ph})")
        args.extend(owner_ids)

    # 7. Status
    status_in = params.get("statusIn")
    if status_in:
        if isinstance(status_in, str):
            status_in = [s.strip() for s in status_in.split(",") if s.strip()]
        for st in status_in:
            if st not in VALID_STATUSES:
                raise AppError(400, "INVALID_PARAMETER", [{"field": "statusIn", "reason": "INVALID_STATUS"}])
        ph = ",".join("?" for _ in status_in)
        where.append(f"c.status IN ({ph})")
        args.extend(status_in)

    # 8. キーワード（最新版の本文）
    keyword = params.get("keyword")
    if keyword:
        where.append("v.body LIKE ? ESCAPE '\\'")
        args.append(f"%{_escape_like(keyword)}%")

    # 9. 有効・無効
    is_active_param = params.get("isActive")
    if is_active_param in (True, "true"):
        where.append("c.is_active = 1")
    elif is_active_param in (False, "false"):
        where.append("c.is_active = 0")

    # 並べ替え
    sort_by = params.get("sortBy") or "updatedAt"
    if sort_by not in VALID_SORT_BY:
        raise AppError(400, "INVALID_PARAMETER", [{"field": "sortBy", "reason": "INVALID_SORT_BY"}])
    order = (params.get("order") or "desc").lower()
    if order not in VALID_ORDERS:
        raise AppError(400, "INVALID_PARAMETER", [{"field": "order", "reason": "INVALID_ORDER"}])

    sort_col_map = {
        "updatedAt": "c.updated_at",
        "scheduledDate": "c.scheduled_date",
        "publishedDate": "c.published_date",
        "campaignTitle": "camp.campaign_title",
    }
    col = sort_col_map[sort_by]
    direction = "ASC" if order == "asc" else "DESC"

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    has_warning = params.get("hasWarning")
    if has_warning is not None and isinstance(has_warning, str):
        has_warning = has_warning.lower() in ("true", "1")

    vis_sql = visible_contents(actor)
    sql = f"""
    SELECT
        c.content_id,
        c.campaign_id,
        camp.campaign_title,
        c.content_title,
        c.channel_code,
        ch.channel_name,
        c.status,
        c.is_active,
        c.scheduled_date,
        c.published_date,
        c.updated_at,
        c.owner_user_id,
        u.display_name AS owner_display_name,
        v.body AS latest_body
    FROM ({vis_sql}) c
    JOIN campaign camp ON c.campaign_id = camp.campaign_id
    JOIN channel ch ON c.channel_code = ch.channel_code
    LEFT JOIN app_user u ON c.owner_user_id = u.user_id
    LEFT JOIN content_version v ON c.latest_version_id = v.content_version_id
    {where_sql}
    ORDER BY {col} {direction}, c.content_id DESC
    """  # nosec B608

    rows = db.execute(sql, args).fetchall()

    filtered_items = []
    for r in rows:
        cid = r["content_id"]
        warn_list = alerts.content_warnings(db, actor, clock, cid)
        warning_codes = [w["warningCode"] for w in warn_list]

        if has_warning is True and not warning_codes:
            continue
        if has_warning is False and warning_codes:
            continue

        body_preview = None
        if r["latest_body"]:
            body_preview = r["latest_body"][:200]

        # 実績サマリー（PUBLISHED のみ）
        perf_summary = None
        if r["status"] == "PUBLISHED":
            p_row = db.execute(
                "SELECT performance_id, fetched_at FROM performance WHERE content_id = ? ORDER BY fetched_at DESC LIMIT 1",
                (cid,),
            ).fetchone()
            if p_row:
                v_rows = db.execute(
                    "SELECT metric_code, other_metric_name, value FROM performance_value WHERE performance_id = ?",
                    (p_row["performance_id"],),
                ).fetchall()
                metrics = {}
                for vr in v_rows:
                    m_key = vr["other_metric_name"] if vr["metric_code"] == "OTHER" else vr["metric_code"]
                    metrics[m_key] = vr["value"]
                perf_summary = {
                    "fetchedAt": p_row["fetched_at"],
                    "metrics": metrics,
                }

        filtered_items.append({
            "contentId": r["content_id"],
            "campaignId": r["campaign_id"],
            "campaignTitle": r["campaign_title"],
            "contentTitle": r["content_title"],
            "channelCode": r["channel_code"],
            "channelName": r["channel_name"],
            "status": r["status"],
            "isActive": bool(r["is_active"]),
            "scheduledDate": r["scheduled_date"],
            "publishedDate": r["published_date"],
            "updatedAt": r["updated_at"],
            "ownerUserId": r["owner_user_id"],
            "ownerDisplayName": r["owner_display_name"],
            "bodyPreview": body_preview,
            "warningCodes": warning_codes,
            "performanceSummary": perf_summary,
        })

    total = len(filtered_items)
    paged_items = filtered_items[offset : offset + limit]

    return paged_items, {"total": total, "limit": limit, "offset": offset}


def copy_draft_campaign(db, actor, campaign_id: int, content_ids=None):
    """EP-40: Briefごと複製の初期値を取得する（保存はしない）。"""
    vis_camp = visible_campaigns(actor)
    camp = db.execute(
        f"SELECT * FROM ({vis_camp}) WHERE campaign_id = ?", (campaign_id,)  # nosec B608
    ).fetchone()
    if not camp:
        raise AppError(404, "NOT_FOUND")

    # 対象者マスタID
    t_rows = db.execute(
        "SELECT target_audience_id FROM campaign_target_audience WHERE campaign_id = ? ORDER BY target_audience_id ASC",
        (campaign_id,),
    ).fetchall()
    target_audience_ids = [r["target_audience_id"] for r in t_rows]

    # 製品マスタID
    p_rows = db.execute(
        "SELECT product_id FROM campaign_product WHERE campaign_id = ? ORDER BY product_id ASC",
        (campaign_id,),
    ).fetchall()
    product_ids = [r["product_id"] for r in p_rows]

    # 参考資料（ATTACHMENT WHERE kind = 'REFERENCE'）
    ref_rows = db.execute(
        "SELECT location, display_name FROM attachment WHERE campaign_id = ? AND kind = 'REFERENCE' ORDER BY attachment_id ASC",
        (campaign_id,),
    ).fetchall()
    reference_attachments = [{"location": r["location"], "displayName": r["display_name"]} for r in ref_rows]

    campaign_data = {
        "campaignTitle": camp["campaign_title"],
        "purpose": camp["purpose"],
        "targetAudienceIds": target_audience_ids,
        "targetAudienceText": camp["target_audience_text"],
        "productIds": product_ids,
        "productServiceText": camp["product_service_text"],
        "tone": camp["tone"],
        "requiredInfo": camp["required_info"],
        "avoidExpressions": camp["avoid_expressions"],
        "note": camp["note"],
        "referenceAttachments": reference_attachments,
    }

    # 配下 Content
    vis_cont = visible_contents(actor)
    if content_ids:
        if isinstance(content_ids, str):
            content_ids = [int(x.strip()) for x in content_ids.split(",") if x.strip().isdigit()]
        ph = ",".join("?" for _ in content_ids)
        c_sql = f"""
        SELECT c.*, ch.is_enabled, v.body AS latest_body
        FROM ({vis_cont}) c
        JOIN channel ch ON c.channel_code = ch.channel_code
        LEFT JOIN content_version v ON c.latest_version_id = v.content_version_id
        WHERE c.campaign_id = ? AND c.content_id IN ({ph})
        ORDER BY c.content_id ASC
        """  # nosec B608
        c_rows = db.execute(c_sql, [campaign_id, *content_ids]).fetchall()
    else:
        c_sql = f"""
        SELECT c.*, ch.is_enabled, v.body AS latest_body
        FROM ({vis_cont}) c
        JOIN channel ch ON c.channel_code = ch.channel_code
        LEFT JOIN content_version v ON c.latest_version_id = v.content_version_id
        WHERE c.campaign_id = ?
        ORDER BY c.content_id ASC
        """  # nosec B608
        c_rows = db.execute(c_sql, (campaign_id,)).fetchall()

    contents_data = []
    for cr in c_rows:
        contents_data.append({
            "channelCode": cr["channel_code"],
            "channelEnabled": bool(cr["is_enabled"]),
            "cta": cr["cta"],
            "postingUrl": cr["posting_url"],
            "contentTitle": cr["content_title"],
            "initialBody": cr["latest_body"],
        })

    return {
        "campaign": campaign_data,
        "contents": contents_data,
    }


def copy_draft_content(db, actor, content_id: int):
    """EP-41: 投稿文のみ複製の初期値を取得する（保存はしない）。"""
    vis_cont = visible_contents(actor)
    c_sql = f"""
    SELECT c.*, ch.is_enabled, v.body AS latest_body
    FROM ({vis_cont}) c
    JOIN channel ch ON c.channel_code = ch.channel_code
    LEFT JOIN content_version v ON c.latest_version_id = v.content_version_id
    WHERE c.content_id = ?
    """  # nosec B608
    cr = db.execute(c_sql, (content_id,)).fetchone()
    if not cr:
        raise AppError(404, "NOT_FOUND")

    return {
        "content": {
            "channelCode": cr["channel_code"],
            "channelEnabled": bool(cr["is_enabled"]),
            "cta": cr["cta"],
            "postingUrl": cr["posting_url"],
            "contentTitle": cr["content_title"],
            "initialBody": cr["latest_body"],
        }
    }
