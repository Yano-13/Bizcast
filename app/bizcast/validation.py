"""入力検証ヘルパー（VR-01、VR-02、VR-06、VR-07、SR-15）。"""
import datetime as dt
import re
from urllib.parse import urlparse

from .errors import validation_error

_DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def clean_str(v):
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        return s if s else None
    return str(v)


def parse_date(v, field_name, details):
    if v is None:
        return None
    if not isinstance(v, str) or not _DATE_RX.match(v.strip()):
        details.append({"field": field_name, "reason": "INVALID_DATE_FORMAT"})
        return None
    try:
        d = dt.date.fromisoformat(v.strip())
        return d.isoformat()
    except ValueError:
        details.append({"field": field_name, "reason": "INVALID_DATE_VALUE"})
        return None


def parse_url(v, field_name, details):
    if v is None:
        return None
    if not isinstance(v, str):
        details.append({"field": field_name, "reason": "INVALID_URL"})
        return None
    s = v.strip()
    if not s:
        return None
    try:
        p = urlparse(s)
        if p.scheme in ("http", "https") and p.netloc:
            return s
        details.append({"field": field_name, "reason": "INVALID_URL"})
        return None
    except (ValueError, AttributeError):
        details.append({"field": field_name, "reason": "INVALID_URL"})
        return None


def validate_campaign_fields(data, is_patch=False, existing=None):
    """VR-01: Campaign の必須・形式・日付整合性検証。"""
    details = []

    # タイトル
    if "campaignTitle" in data or not is_patch:
        title = clean_str(data.get("campaignTitle"))
        if is_blank(title):
            details.append({"field": "campaignTitle", "reason": "REQUIRED"})
    else:
        title = existing["campaign_title"] if existing else None

    # 目的
    if "purpose" in data or not is_patch:
        purpose = clean_str(data.get("purpose"))
        if is_blank(purpose):
            details.append({"field": "purpose", "reason": "REQUIRED"})
    else:
        purpose = existing["purpose"] if existing else None

    # 対象者 (IDリスト または 自由記述テキスト の一方以上)
    t_ids = data.get("targetAudienceIds")
    t_text = clean_str(data.get("targetAudienceText")) if "targetAudienceText" in data else (
        existing["target_audience_text"] if existing else None
    )
    if "targetAudienceIds" not in data and is_patch and existing:
        t_ids = existing.get("target_audience_ids")

    has_target = bool(t_ids and len(t_ids) > 0) or bool(t_text)
    if ("targetAudienceIds" in data or "targetAudienceText" in data or not is_patch) and not has_target:
        details.append({"field": "targetAudience", "reason": "REQUIRED_EITHER_MASTER_OR_TEXT"})

    # 製品 (IDリスト または 自由記述テキスト の一方以上)
    p_ids = data.get("productIds")
    p_text = clean_str(data.get("productServiceText")) if "productServiceText" in data else (
        existing["product_service_text"] if existing else None
    )
    if "productIds" not in data and is_patch and existing:
        p_ids = existing.get("product_ids")

    has_prod = bool(p_ids and len(p_ids) > 0) or bool(p_text)
    if ("productIds" in data or "productServiceText" in data or not is_patch) and not has_prod:
        details.append({"field": "product", "reason": "REQUIRED_EITHER_MASTER_OR_TEXT"})

    # 日付
    s_date = None
    if "startDate" in data:
        s_date = parse_date(data.get("startDate"), "startDate", details) if data.get("startDate") is not None else None
    elif is_patch and existing:
        s_date = existing["start_date"]

    e_date = None
    if "endDate" in data:
        e_date = parse_date(data.get("endDate"), "endDate", details) if data.get("endDate") is not None else None
    elif is_patch and existing:
        e_date = existing["end_date"]

    if s_date and e_date and s_date > e_date:
        details.append({"field": "startDate", "reason": "START_AFTER_END"})

    if details:
        raise validation_error(details)

    return {
        "campaign_title": title,
        "purpose": purpose,
        "target_audience_ids": [int(x) for x in (t_ids or []) if str(x).isdigit()],
        "target_audience_text": t_text,
        "product_ids": [int(x) for x in (p_ids or []) if str(x).isdigit()],
        "product_service_text": p_text,
        "tone": clean_str(data.get("tone")) if "tone" in data else (existing["tone"] if existing else None),
        "required_info": clean_str(data.get("requiredInfo")) if "requiredInfo" in data else (
            existing["required_info"] if existing else None),
        "avoid_expressions": clean_str(data.get("avoidExpressions")) if "avoidExpressions" in data else (
            existing["avoid_expressions"] if existing else None),
        "start_date": s_date,
        "end_date": e_date,
        "note": clean_str(data.get("note")) if "note" in data else (existing["note"] if existing else None),
    }


def validate_content_fields(data, is_patch=False, existing=None):
    """VR-02: Content の作成・更新時の検証。"""
    details = []

    # チャネル
    if "channelCode" in data or not is_patch:
        ch = clean_str(data.get("channelCode"))
        if is_blank(ch):
            details.append({"field": "channelCode", "reason": "REQUIRED"})
    else:
        ch = existing["channel_code"] if existing else None

    # CTA
    if "cta" in data or not is_patch:
        cta = clean_str(data.get("cta"))
        if is_blank(cta):
            details.append({"field": "cta", "reason": "REQUIRED"})
    else:
        cta = existing["cta"] if existing else None

    # postingUrl (VR-06)
    posting_url = None
    if "postingUrl" in data:
        if data.get("postingUrl") is not None:
            posting_url = parse_url(data.get("postingUrl"), "postingUrl", details)
    elif is_patch and existing:
        posting_url = existing["posting_url"]

    # 日付類
    s_date = None
    if "scheduledDate" in data:
        if data.get("scheduledDate") is not None:
            s_date = parse_date(data.get("scheduledDate"), "scheduledDate", details)
    elif is_patch and existing:
        s_date = existing["scheduled_date"]

    exp_date = None
    if "expiresAt" in data:
        if data.get("expiresAt") is not None:
            exp_date = parse_date(data.get("expiresAt"), "expiresAt", details)
    elif is_patch and existing:
        exp_date = existing["expires_at"]

    rev_due = None
    if "reviewDueDate" in data:
        if data.get("reviewDueDate") is not None:
            rev_due = parse_date(data.get("reviewDueDate"), "reviewDueDate", details)
    elif is_patch and existing:
        rev_due = existing["review_due_date"]

    # publishedDate, publishedUrl
    pub_date = None
    if "publishedDate" in data:
        if data.get("publishedDate") is not None:
            pub_date = parse_date(data.get("publishedDate"), "publishedDate", details)
    elif is_patch and existing:
        pub_date = existing["published_date"]

    pub_url = None
    if "publishedUrl" in data:
        if data.get("publishedUrl") is not None:
            pub_url = parse_url(data.get("publishedUrl"), "publishedUrl", details)
    elif is_patch and existing:
        pub_url = existing["published_url"]

    # initialBodyOrigin
    origin = data.get("initialBodyOrigin", "MANUAL_EDIT")
    if origin not in ("MANUAL_EDIT", "COPIED"):
        origin = "MANUAL_EDIT"

    if details:
        raise validation_error(details)

    return {
        "channel_code": ch,
        "cta": cta,
        "content_title": clean_str(data.get("contentTitle")) if "contentTitle" in data else (
            existing["content_title"] if existing else None),
        "posting_url": posting_url,
        "scheduled_date": s_date,
        "expires_at": exp_date,
        "review_due_date": rev_due,
        "published_date": pub_date,
        "published_url": pub_url,
        "reflection_comment": clean_str(data.get("reflectionComment")) if "reflectionComment" in data else (
            existing["reflection_comment"] if existing else None),
        "note": clean_str(data.get("note")) if "note" in data else (existing["note"] if existing else None),
        "owner_user_id": data.get("ownerUserId") if "ownerUserId" in data else (
            existing["owner_user_id"] if existing else None),
        "is_active": data.get("isActive") if "isActive" in data else (
            existing["is_active"] if existing else 1),
        "reviewer_user_ids": [int(x) for x in data.get("reviewerUserIds", []) if str(x).isdigit()],
        "initial_body": clean_str(data.get("initialBody")),
        "initial_body_origin": origin,
    }
