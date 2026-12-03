"""検索・再利用画面の HTML 描画。"""
import html

from .ui import _layout

_CSS = """
.search-form { background: #ffffff; padding: 16px; border-radius: 6px; border: 1px solid #e2e8f0; margin-bottom: 20px; }
.form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; margin-bottom: 12px; }
.search-form .form-group { display: flex; flex-direction: column; gap: 4px; margin-bottom: 0; }
.search-form label { font-size: 12px; font-weight: bold; color: #475569; margin-bottom: 0; display: inline-block; }
.search-form select { width: auto; }
"""

STATUS_LABELS = {
    "DRAFT": "Draft",
    "CONTENT_REVIEW": "Review",
    "SCHEDULED": "Scheduled",
    "PUBLISHED": "Published",
}

PERIOD_TYPE_LABELS = {
    "SCHEDULED_DATE": "投稿予定日",
    "PUBLISHED_DATE": "公開日",
    "CAMPAIGN_PERIOD": "キャンペーン期間",
}

SORT_BY_LABELS = {
    "updatedAt": "更新日",
    "scheduledDate": "投稿予定日",
    "publishedDate": "公開日",
    "campaignTitle": "キャンペーン名",
}


def _esc(val) -> str:
    if val is None:
        return ""
    return html.escape(str(val))


def render_search(
    items: list[dict],
    meta: dict,
    channels: list[dict],
    target_audiences: list[dict],
    products: list[dict],
    query_params: dict,
) -> str:
    """SCN-07 検索・再利用画面。"""
    sel_t_ids = set(query_params.get("targetAudienceIds", []))
    sel_p_ids = set(query_params.get("productIds", []))
    sel_channels = set(query_params.get("channelCodes", []))
    sel_status = set(query_params.get("statusIn", []))
    sel_period_type = query_params.get("periodType") or "SCHEDULED_DATE"
    sel_sort_by = query_params.get("sortBy") or "updatedAt"
    sel_order = query_params.get("order") or "desc"
    is_active_val = query_params.get("isActive") or "all"
    has_warning_val = query_params.get("hasWarning")

    # 対象者選択肢
    target_options = "".join(
        f'<option value="{t["targetAudienceId"]}" {"selected" if t["targetAudienceId"] in sel_t_ids else ""}>{_esc(t["name"])}</option>'
        for t in target_audiences
    )

    # 製品選択肢
    product_options = "".join(
        f'<option value="{p["productId"]}" {"selected" if p["productId"] in sel_p_ids else ""}>{_esc(p["name"])}</option>'
        for p in products
    )

    # チャネル選択肢
    channel_boxes = "".join(
        f'<label style="margin-right:8px;"><input type="checkbox" name="channelCodes" value="{_esc(c["channelCode"])}" {"checked" if c["channelCode"] in sel_channels else ""}> {_esc(c["channelName"])}</label>'
        for c in channels
    )

    # Status選択肢
    status_boxes = "".join(
        f'<label style="margin-right:8px;"><input type="checkbox" name="statusIn" value="{k}" {"checked" if k in sel_status else ""}> {v}</label>'
        for k, v in STATUS_LABELS.items()
    )

    # 期間種類
    period_type_options = "".join(
        f'<option value="{k}" {"selected" if k == sel_period_type else ""}>{v}</option>'
        for k, v in PERIOD_TYPE_LABELS.items()
    )

    # ソート順
    sort_by_options = "".join(
        f'<option value="{k}" {"selected" if k == sel_sort_by else ""}>{v}</option>'
        for k, v in SORT_BY_LABELS.items()
    )

    # 検索結果行の生成
    rows_markup = []
    if items:
        for it in items:
            st = it["status"]
            warn_badge = ""
            if it.get("warningCodes"):
                warn_badge = " <span style='background:#fef2f2; color:#dc2626; border:1px solid #fecaca; padding:2px 4px; border-radius:3px; font-size:11px;'>⚠ 警告あり</span>"
            inactive_badge = ""
            if not it.get("isActive"):
                inactive_badge = " <span style='background:#f1f5f9; color:#64748b; border:1px solid #cbd5e1; padding:2px 4px; border-radius:3px; font-size:11px;'>無効</span>"

            dates_info = []
            if it.get("scheduledDate"):
                dates_info.append(f"予定: {_esc(it['scheduledDate'])}")
            if it.get("publishedDate"):
                dates_info.append(f"公開: {_esc(it['publishedDate'])}")
            dates_str = " | ".join(dates_info) if dates_info else "-"

            # 実績サマリー
            perf_str = ""
            if it.get("performanceSummary"):
                p_sum = it["performanceSummary"]
                m_parts = [f"{_esc(k)}: {_esc(v)}" for k, v in p_sum.get("metrics", {}).items()]
                perf_str = f'<div style="font-size:12px; color:#2563eb; margin-top:4px;">📊 実績 ({_esc(p_sum.get("fetchedAt"))[:10]}): {" / ".join(m_parts)}</div>'

            preview_str = ""
            if it.get("bodyPreview"):
                preview_str = f'<div style="font-size:12px; color:#475569; margin-top:4px; background:#f8fafc; padding:6px; border-radius:4px;">{_esc(it["bodyPreview"])}</div>'

            title_display = f'<strong>{_esc(it["contentTitle"])}</strong> ' if it.get("contentTitle") else ""

            rows_markup.append(
                f'<div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:6px; padding:12px; margin-bottom:12px;">'
                f'<div style="display:flex; justify-content:space-between; align-items:flex-start;">'
                f'<div>'
                f'<span style="font-size:11px; background:#e0e7ff; color:#3730a3; padding:2px 6px; border-radius:4px; font-weight:bold;">{_esc(it["channelName"])}</span> '
                f'<span style="font-size:11px; background:#f1f5f9; color:#334155; padding:2px 6px; border-radius:4px;">{STATUS_LABELS.get(st, st)}</span> '
                f'{warn_badge} {inactive_badge}'
                f'<h4 style="margin:6px 0 2px 0; font-size:15px;">{title_display}<a href="/ui/contents/{it["contentId"]}" style="text-decoration:none; color:#0f172a;">{_esc(it["campaignTitle"])}</a></h4>'
                f'<div style="font-size:12px; color:#64748b;">{dates_str} | 更新: {_esc(it.get("updatedAt", ""))[:19]}</div>'
                f'{perf_str}'
                f'{preview_str}'
                f'</div>'
                f'<div style="display:flex; flex-direction:column; gap:6px; min-width:140px; text-align:right;">'
                f'<a href="/ui/contents/{it["contentId"]}" class="btn btn-secondary" style="text-align:center;">詳細を開く</a>'
                f'<a href="/ui/briefs/new?copyCampaignId={it["campaignId"]}&contentId={it["contentId"]}" class="btn btn-primary" style="text-align:center; font-size:11px;">Briefごと複製</a>'
                f'<a href="/ui/briefs/new?copyContentId={it["contentId"]}&campaignId={it["campaignId"]}" class="btn btn-secondary" style="text-align:center; font-size:11px;">投稿文のみ複製</a>'
                f'</div>'
                f'</div>'
                f'</div>'
            )
    else:
        rows_markup.append('<div style="background:#ffffff; padding:24px; border:1px solid #e2e8f0; border-radius:6px; text-align:center; color:#64748b;">条件に一致するコンテンツは見つかりませんでした。</div>')

    total_count = meta.get("total", 0)

    content = f"""
<h1>検索・再利用</h1>
<div class="notice">条件を組み合わせて過去のコンテンツを探せます。見つけたら「Briefごと複製」「投稿文のみ複製」で新しいBriefの下書きとして再利用できます（複製しても元は変わりません）。</div>
<form method="GET" action="/ui/search" class="search-form">
    <div class="form-grid">
        <div class="form-group">
            <label>対象者 (マスタ / 自由記述)</label>
            <div style="display:flex; gap:6px;">
                <select name="targetAudienceIds" style="flex:1;">
                    <option value="">選択なし</option>
                    {target_options}
                </select>
                <input type="text" name="targetAudienceText" placeholder="自由記述部分一致" value="{_esc(query_params.get('targetAudienceText', ''))}" style="flex:1;">
            </div>
        </div>

        <div class="form-group">
            <label>製品・サービス (マスタ / 自由記述)</label>
            <div style="display:flex; gap:6px;">
                <select name="productIds" style="flex:1;">
                    <option value="">選択なし</option>
                    {product_options}
                </select>
                <input type="text" name="productServiceText" placeholder="自由記述部分一致" value="{_esc(query_params.get('productServiceText', ''))}" style="flex:1;">
            </div>
        </div>

        <div class="form-group">
            <label>キャンペーン名</label>
            <input type="text" name="campaignTitle" placeholder="部分一致" value="{_esc(query_params.get('campaignTitle', ''))}">
        </div>

        <div class="form-group">
            <label>本文キーワード (最新版のみ)</label>
            <input type="text" name="keyword" placeholder="本文部分一致" value="{_esc(query_params.get('keyword', ''))}">
        </div>

        <div class="form-group" style="grid-column: 1 / -1;">
            <label>期間</label>
            <div style="display:flex; gap:8px; align-items:center;">
                <select name="periodType">
                    {period_type_options}
                </select>
                <input type="date" name="periodFrom" value="{_esc(query_params.get('periodFrom', ''))}">
                〜
                <input type="date" name="periodTo" value="{_esc(query_params.get('periodTo', ''))}">
            </div>
        </div>

        <div class="form-group" style="grid-column: 1 / -1;">
            <label>チャネル</label>
            <div>{channel_boxes}</div>
        </div>

        <div class="form-group" style="grid-column: 1 / -1;">
            <label>Status</label>
            <div>{status_boxes}</div>
        </div>

        <div class="form-group" style="grid-column: 1 / -1;">
            <label>補助条件・並び替え</label>
            <div style="display:flex; gap:16px; align-items:center; flex-wrap:wrap;">
                <div>
                    <label style="margin-right:4px;">状態:</label>
                    <label><input type="radio" name="isActive" value="all" {"checked" if is_active_val == "all" else ""}> すべて</label>
                    <label><input type="radio" name="isActive" value="true" {"checked" if is_active_val == "true" else ""}> 有効のみ</label>
                    <label><input type="radio" name="isActive" value="false" {"checked" if is_active_val == "false" else ""}> 無効のみ</label>
                </div>
                <div>
                    <label><input type="checkbox" name="hasWarning" value="true" {"checked" if has_warning_val in (True, 'true') else ""}> 警告ありのみ</label>
                </div>
                <div style="margin-left:auto;">
                    <label>並び順:</label>
                    <select name="sortBy">{sort_by_options}</select>
                    <select name="order">
                        <option value="desc" {"selected" if sel_order == "desc" else ""}>降順</option>
                        <option value="asc" {"selected" if sel_order == "asc" else ""}>昇順</option>
                    </select>
                </div>
            </div>
        </div>
    </div>

    <div style="display:flex; gap:12px; justify-content:flex-end;">
        <button type="submit" class="btn btn-primary" style="padding:8px 24px;">検索</button>
        <a href="/ui/search" class="btn btn-secondary">条件をクリア</a>
    </div>
</form>

<div style="margin-bottom:12px; font-weight:bold; color:#475569;">
    検索結果: {total_count} 件
</div>

<div>
    {"".join(rows_markup)}
</div>

"""
    return _layout("検索・再利用", content, "search", extra_css=_CSS)
