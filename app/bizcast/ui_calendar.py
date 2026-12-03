"""カレンダー画面の HTML 描画。"""
import calendar
import datetime as dt
import html

from .ui import _layout

_CSS = """
.filter-box { background: #ffffff; padding: 12px; border-radius: 6px; border: 1px solid #e2e8f0; margin-bottom: 16px; }
.container { display: flex; gap: 20px; }
.cal-main { flex: 3; background: #ffffff; padding: 16px; border-radius: 6px; border: 1px solid #e2e8f0; }
.cal-side { flex: 1; background: #ffffff; padding: 16px; border-radius: 6px; border: 1px solid #e2e8f0; height: fit-content; }
.filter-box label { display: inline-block; margin: 0 8px 0 0; font-weight: normal; }
.filter-box select { width: auto; }
.cal-main th { text-align: center; padding: 4px; font-size: 12px; }
"""

STATUS_LABELS = {
    "DRAFT": "Draft",
    "CONTENT_REVIEW": "Review",
    "SCHEDULED": "Scheduled",
    "PUBLISHED": "Published",
}

STATUS_COLORS = {
    "DRAFT": "#e2e8f0",
    "CONTENT_REVIEW": "#fed7aa",
    "SCHEDULED": "#bbf7d0",
    "PUBLISHED": "#bfdbfe",
}


def _esc(val) -> str:
    if val is None:
        return ""
    return html.escape(str(val))


def render_calendar(
    items: list[dict],
    unscheduled_items: list[dict],
    year: int,
    month: int,
    channels: list[dict],
    campaigns: list[dict],
    filters: dict,
) -> str:
    """カレンダー画面 (月表示＋予定日未設定＋詳細)。"""
    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)

    cal = calendar.Calendar(firstweekday=0)  # 月曜始まり (Q-23)
    month_days = cal.monthdatescalendar(year, month)

    # 日付ごとのアイテムグループ化
    items_by_date: dict[str, list[dict]] = {}
    for it in items:
        sdate = it.get("scheduledDate")
        if sdate:
            items_by_date.setdefault(sdate, []).append(it)

    # キャンペーン期限マーカーの収集 (campaignEndDate があるもの)
    campaign_ends_by_date: dict[str, list[str]] = {}
    seen_camp_ends = set()
    for it in items:
        edate = it.get("campaignEndDate")
        ctitle = it.get("campaignTitle")
        cid = it.get("campaignId")
        if edate and ctitle and (cid, edate) not in seen_camp_ends:
            seen_camp_ends.add((cid, edate))
            campaign_ends_by_date.setdefault(edate, []).append(ctitle)

    # フィルタ選択肢用 HTML
    selected_status = set(filters.get("statusIn", []))
    selected_channels = set(filters.get("channelCodes", []))
    selected_campaign_id = filters.get("campaignId")
    with_warning = filters.get("withWarningOnly") is True
    exclude_inactive = filters.get("excludeInactive") is True

    status_options = "".join(
        f'<label style="margin-right:8px;"><input type="checkbox" name="statusIn" value="{k}" {"checked" if k in selected_status else ""}> {v}</label>'
        for k, v in STATUS_LABELS.items()
    )

    channel_options = '<option value="">すべてのチャネル</option>' + "".join(
        f'<option value="{_esc(c["channelCode"])}" {"selected" if c["channelCode"] in selected_channels else ""}>{_esc(c["channelName"])}</option>'
        for c in channels
    )

    campaign_options = '<option value="">すべてのキャンペーン</option>' + "".join(
        f'<option value="{c["campaignId"]}" {"selected" if str(c["campaignId"]) == str(selected_campaign_id) else ""}>{_esc(c["campaignTitle"])}</option>'
        for c in campaigns
    )

    # カレンダーグリッドの生成
    rows_html = []
    for week in month_days:
        cells_html = []
        for d in week:
            d_str = d.strftime("%Y-%m-%d")
            is_current_month = d.month == month
            day_num = d.day

            cell_bg = "#ffffff" if is_current_month else "#f8fafc"
            cell_text_color = "#1e293b" if is_current_month else "#94a3b8"

            day_items = items_by_date.get(d_str, [])
            day_ends = campaign_ends_by_date.get(d_str, [])

            items_markup = []
            for it in day_items:
                st = it["status"]
                bg = STATUS_COLORS.get(st, "#f1f5f9")
                warn_badge = ""
                if it.get("warningCodes"):
                    warn_badge = " <span style='color:#dc2626; font-weight:bold;'>⚠</span>"
                inactive_badge = ""
                if not it.get("isActive"):
                    inactive_badge = " <span style='color:#64748b; font-size:10px;'>[無効]</span>"

                pub_diff = ""
                if st == "PUBLISHED" and it.get("publishedDate") and it.get("publishedDate") != it.get("scheduledDate"):
                    pub_diff = f" <span style='font-size:10px; color:#2563eb;'>（公: {_esc(it['publishedDate'])}）</span>"

                items_markup.append(
                    f'<div style="background:{bg}; border:1px solid #cbd5e1; border-radius:3px; padding:2px 4px; margin-bottom:2px; font-size:11px; overflow:hidden; white-space:nowrap; text-overflow:ellipsis;">'
                    f'<a href="/ui/contents/{it["contentId"]}" style="text-decoration:none; color:#0f172a;" title="{_esc(it["campaignTitle"])} / {_esc(it["channelName"])}">'
                    f'<strong>[{_esc(it["channelName"])}]</strong> {_esc(it["campaignTitle"])}{warn_badge}{inactive_badge}{pub_diff}'
                    f'</a>'
                    f'</div>'
                )

            for ctitle in day_ends:
                items_markup.append(
                    f'<div style="background:#fef2f2; border:1px solid #fecaca; color:#b91c1c; border-radius:3px; padding:2px 4px; margin-bottom:2px; font-size:11px;">'
                    f'▼期限: {_esc(ctitle)}'
                    f'</div>'
                )

            cells_html.append(
                f'<td style="width:14.28%; height:90px; vertical-align:top; border:1px solid #e2e8f0; background:{cell_bg}; padding:4px;">'
                f'<div style="font-weight:bold; font-size:12px; color:{cell_text_color}; margin-bottom:2px;">{day_num}</div>'
                f'{"".join(items_markup)}'
                f'</td>'
            )
        rows_html.append(f'<tr>{"".join(cells_html)}</tr>')

    calendar_table = f"""
    <table style="width:100%; border-collapse:collapse; margin-top:12px; table-layout:fixed;">
        <thead>
            <tr style="background:#f1f5f9; text-align:center; font-size:12px; height:28px;">
                <th style="border:1px solid #e2e8f0;">月</th>
                <th style="border:1px solid #e2e8f0;">火</th>
                <th style="border:1px solid #e2e8f0;">水</th>
                <th style="border:1px solid #e2e8f0;">木</th>
                <th style="border:1px solid #e2e8f0;">金</th>
                <th style="border:1px solid #e2e8f0; color:#2563eb;">土</th>
                <th style="border:1px solid #e2e8f0; color:#dc2626;">日</th>
            </tr>
        </thead>
        <tbody>
            {"".join(rows_html)}
        </tbody>
    </table>
    """

    # 予定日未設定リスト
    unscheduled_markup = []
    if unscheduled_items:
        for uit in unscheduled_items:
            warn_badge = " ⚠" if uit.get("warningCodes") else ""
            unscheduled_markup.append(
                f'<li style="margin-bottom:6px; font-size:12px;">'
                f'<a href="/ui/contents/{uit["contentId"]}">'
                f'<strong>[{_esc(uit["channelName"])}]</strong> {_esc(uit["campaignTitle"])}'
                f'</a> ({STATUS_LABELS.get(uit["status"], uit["status"])}{warn_badge})'
                f'</li>'
            )
    else:
        unscheduled_markup.append('<p style="font-size:12px; color:#64748b;">予定日未設定のコンテンツはありません。</p>')

    now = dt.datetime.now()
    today_year, today_month = now.year, now.month

    content = f"""
<h1>カレンダー（Content Calendar）</h1>
<div class="notice">投稿予定日ごとにコンテンツを表示します。色は Status（下書き・レビュー・予定確定・公開済み）を表します。</div>
<form method="GET" action="/ui/calendar" class="filter-box">
    <input type="hidden" name="year" value="{year}">
    <input type="hidden" name="month" value="{month}">
    <div style="display:flex; flex-wrap:wrap; gap:12px; align-items:center;">
        <div>
            <strong>Status:</strong> {status_options}
        </div>
        <div>
            <select name="channelCodes">{channel_options}</select>
        </div>
        <div>
            <select name="campaignId">{campaign_options}</select>
        </div>
        <div>
            <label><input type="checkbox" name="withWarningOnly" value="true" {"checked" if with_warning else ""}> 警告ありのみ</label>
            <label style="margin-left:8px;"><input type="checkbox" name="excludeInactive" value="true" {"checked" if exclude_inactive else ""}> 無効を隠す</label>
        </div>
        <div>
            <button type="submit" class="btn btn-primary">絞り込み</button>
            <a href="/ui/calendar?year={year}&month={month}" class="btn btn-secondary">クリア</a>
        </div>
    </div>
</form>

<div class="container">
    <div class="cal-main">
        <div style="display:flex; justify-content:space-between; align-items:center;">
            <div>
                <a href="/ui/calendar?year={prev_year}&month={prev_month}" class="btn btn-secondary">◀ 前月</a>
                <span style="font-size:18px; font-weight:bold; margin:0 12px;">{year}年 {month}月</span>
                <a href="/ui/calendar?year={next_year}&month={next_month}" class="btn btn-secondary">次月 ▶</a>
            </div>
            <div>
                <a href="/ui/calendar?year={today_year}&month={today_month}" class="btn btn-secondary">今月</a>
            </div>
        </div>

        {calendar_table}
    </div>

    <div class="cal-side">
        <h3 style="margin-top:0; font-size:14px; border-bottom:1px solid #e2e8f0; padding-bottom:6px;">予定日未設定のコンテンツ ({len(unscheduled_items)}件)</h3>
        <ul style="padding-left:16px; margin:0;">
            {"".join(unscheduled_markup)}
        </ul>
    </div>
</div>

"""
    return _layout("カレンダー", content, "calendar", extra_css=_CSS, wide=True)
