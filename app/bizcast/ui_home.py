"""SCN-01 ホーム／警告ダッシュボードと、警告に関する部品（P4。docs/04 §6、WR-20〜WR-26）。

- 画面は判定結果を表示するだけで、判定を保存しない（WR-11）
- 単独利用のため「自分の担当／すべて」の切り替えは出さない（0.3）
"""
import html

from .ui import _STATUS_BADGE, _error_panel, _layout

LABEL = {
    "CAMPAIGN_END_OVERDUE": ("③", "キャンペーン期限を過ぎている"),
    "PUBLISH_OVERDUE": ("②", "投稿予定日を過ぎている"),
    "EXPIRED_STILL_ACTIVE": ("⑥", "公開終了後も有効"),
    "CAMPAIGN_END_NEAR": ("①", "キャンペーン期限が近い"),
    "OUTDATED": ("④", "古い情報の可能性"),
    "STALE": ("⑤", "更新されていない"),
}
_HINT = {  # WR-23
    "CAMPAIGN_END_NEAR": "公開する／日付を更新する／無効にする",
    "PUBLISH_OVERDUE": "公開する／日付を更新する／無効にする",
    "CAMPAIGN_END_OVERDUE": "公開する／終了日を更新する／無効にする",
    "OUTDATED": "投稿文を保存し直す／有効期限を設定する／無効にする",
    "STALE": "内容を更新する／公開する／無効にする",
    "EXPIRED_STILL_ACTIVE": "無効にする／有効期限を更新する",
}
_DESC = {
    "CAMPAIGN_END_OVERDUE": "キャンペーンの終了日を過ぎても、まだ公開されていません",
    "PUBLISH_OVERDUE": "投稿予定日を過ぎても、公開済みになっていません",
    "EXPIRED_STILL_ACTIVE": "公開終了日を過ぎたのに、有効のままです",
    "CAMPAIGN_END_NEAR": "キャンペーンの終了が近いのに、まだ公開されていません",
    "OUTDATED": "レビューで古い情報と判断された、または公開後ずっと見直されていません",
    "STALE": "しばらく更新されていません",
}
_LEVEL = {  # 緊急度の色分け
    "CAMPAIGN_END_OVERDUE": "high", "PUBLISH_OVERDUE": "high", "EXPIRED_STILL_ACTIVE": "high",
    "CAMPAIGN_END_NEAR": "mid", "OUTDATED": "mid", "STALE": "low",
}
_CSS = """
.guide summary { cursor: pointer; font-weight: 600; font-size: 1.05rem; }
.guide ol { list-style: none; display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin: 14px 0 8px; }
.guide li { background: #f8fafc; border: 1px solid var(--border); border-radius: 8px; padding: 10px; font-size: 0.85rem; }
.guide li .step-no { display: inline-block; background: var(--primary); color: #fff; border-radius: 999px;
  width: 22px; height: 22px; text-align: center; font-weight: 700; font-size: 0.8rem; line-height: 22px; margin-right: 6px; }
.guide li .step-title { font-weight: 600; }
.guide li p { margin: 6px 0 8px; color: var(--muted); font-size: 0.8rem; }
.ai-lead { color: var(--muted); font-size: 0.9rem; margin-bottom: 12px; }
.ai-cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 12px; }
.ai-card { display: block; text-decoration: none; color: var(--text); border: 1px solid var(--border);
  border-left-width: 6px; border-radius: 8px; padding: 12px 14px; background: #fff; }
.ai-card:hover { box-shadow: 0 2px 8px rgba(0,0,0,0.12); }
.ai-high { border-left-color: #dc2626; background: #fef2f2; }
.ai-mid { border-left-color: #d97706; background: #fffbeb; }
.ai-low { border-left-color: #64748b; background: #f8fafc; }
.ai-card.zero { opacity: 0.55; }
.ai-card.active { outline: 3px solid var(--primary); }
.ai-top { display: flex; justify-content: space-between; align-items: baseline; }
.ai-name { font-weight: 700; font-size: 0.95rem; }
.ai-count { font-size: 1.8rem; font-weight: 700; line-height: 1; }
.ai-desc { display: block; font-size: 0.8rem; color: var(--muted); margin: 6px 0 4px; }
.ai-cta { display: block; font-size: 0.75rem; color: var(--primary); }
"""
BACK = {"home": "/", "home_all": "/?includeAcknowledged=true"}  # 確認後の戻り先（許可リスト）
SETTING_LABEL = {
    "warnCampaignEndDays": "キャンペーン期限が近い（①）: 終了日の何日前から",
    "warnPublishGraceDays": "投稿予定日を過ぎている（②）: 猶予日数",
    "warnCampaignOverdueGraceDays": "キャンペーン期限を過ぎている（③）: 猶予日数",
    "warnOutdatedPublishedDays": "古い情報の可能性（④）: 公開後の経過日数（有効期限なし）",
    "warnStaleDays": "更新されていない（⑤）: 最終更新からの日数",
}


def _detail(i):
    d, code = i["detail"], i["warningCode"]
    if code == "CAMPAIGN_END_NEAR":
        return f"終了日 {d['endDate']}（残り{d['daysRemaining']}日）"
    if code == "CAMPAIGN_END_OVERDUE":
        return f"終了日 {d['endDate']}（{d['daysOverdue']}日超過）"
    if code == "PUBLISH_OVERDUE":
        return f"投稿予定日 {d['scheduledDate']}（{d['daysOverdue']}日超過）"
    if code == "STALE":
        return f"最終更新 {d['updatedAt'][:10]}（{d['daysSinceUpdate']}日経過）"
    if code == "EXPIRED_STILL_ACTIVE":
        return f"有効期限 {d['expiresAt']}（{d['daysOverdue']}日超過）"
    if d["reason"] == "REVIEW_OUTDATED_NG":
        return "レビューで「古い情報」がNG"
    return f"公開後 {d['daysSincePublished']}日、有効期限なし"


def _ack_form(i, back):
    if i["acknowledged"]:
        return '<span style="color:var(--muted); font-size:0.8rem;">確認済み</span>'
    return (f'<form method="POST" action="/ui/contents/{int(i["contentId"])}/warnings/{html.escape(i["warningCode"])}/ack"'
            ' style="display:inline;">'
            f'<input type="hidden" name="back" value="{back}">'
            '<button type="submit" class="btn btn-secondary btn-sm">確認済みにする</button></form>')


def warning_badges(codes):
    """SCN-06 のバッジ。確認済みは含めない（WR-22）。"""
    return "".join(
        f'<span class="badge" style="background:#fef3c7; color:#92400e; margin-right:4px;">'
        f'{LABEL[c][0]} {html.escape(LABEL[c][1])}</span>' for c in codes)


def warning_panel(items):
    """SCN-06 の警告パネル（EP-26。確認済みは淡色）。"""
    if not items:
        return ""
    rows = ""
    for i in items:
        mark, name = LABEL[i["warningCode"]]
        style = ' style="opacity:0.55;"' if i["acknowledged"] else ""
        rows += (f"<tr{style}><td>{mark} {html.escape(name)}</td><td>{html.escape(_detail(i))}</td>"
                 f"<td>{html.escape(_HINT[i['warningCode']])}</td><td>{_ack_form(i, 'detail')}</td></tr>")
    return f"""
    <div class="card">
      <h2>アクションアイテム</h2>
      <div class="notice">確認済みにしなくても業務は止まりません。日付などが変わると自動で未確認に戻ります。</div>
      <table>
        <thead><tr><th>条件</th><th>理由</th><th>解消の案内</th><th>操作</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>"""


def _guide():
    steps = [
        ("Briefを作る", "キャンペーンの目的・対象・製品・チャネルを入力します。", "/ui/briefs/new", "Briefを作る"),
        ("投稿文を書く", "コンテンツ詳細の「文面を編集」で投稿文を保存します。版として残ります。", "/ui/campaigns", "Campaign一覧へ"),
        ("レビューする（任意）", "チェック観点を選んでレビューを記録します。省略しても進められます。", "/ui/campaigns", "Campaign一覧へ"),
        ("予定を確定する", "投稿予定日を入れて「予定を確定する」（Scheduled）にします。", "/ui/calendar", "カレンダーを見る"),
        ("公開して実績を記録", "投稿したら「公開済み」にして、反応の数字と振り返りを残します。", "/ui/search", "過去の投稿を探す"),
    ]
    items = "".join(
        f'<li><span class="step-no">{n}</span><span class="step-title">{html.escape(t)}</span>'
        f'<p>{html.escape(d)}</p><a href="{u}" class="btn btn-secondary btn-sm">{html.escape(b)}</a></li>'
        for n, (t, d, u, b) in enumerate(steps, 1))
    return f"""
    <details class="card guide" open>
      <summary>はじめての方へ: Bizcast の使い方（5ステップ）</summary>
      <p class="ai-lead" style="margin-top:8px;">Bizcast は、SNS・メールなどの投稿を「作る → 確認する → 公開する → 振り返る」まで1か所で管理するアプリです。
        下のアクションアイテムは、期限や更新の抜けを自動で知らせます。</p>
      <ol>{items}</ol>
    </details>"""


def render_home(warnings, summary, selected=None, include_ack=False):
    counts, items = warnings["counts"], warnings["items"]
    selected = selected or []
    links = ""
    for code, (mark, name) in LABEL.items():
        qs = f"?warningCode={code}" + ("&includeAcknowledged=true" if include_ack else "")
        cls = f"ai-card ai-{_LEVEL[code]}" + (" active" if code in selected else "") + (" zero" if not counts[code] else "")
        links += (f'<a href="/{qs}" class="{cls}">'
                  f'<span class="ai-top"><span class="ai-name">{mark} {html.escape(name)}</span>'
                  f'<span class="ai-count">{counts[code]}</span></span>'
                  f'<span class="ai-desc">{html.escape(_DESC[code])}</span>'
                  f'<span class="ai-cta">{"絞り込み中（もう一度押すと同じ表示）" if code in selected else "クリックで下の一覧を絞り込み →"}</span></a>')
    toggle = ("/" + (f"?warningCode={selected[0]}" if len(selected) == 1 else "")
              if include_ack else
              "/?includeAcknowledged=true" + (f"&warningCode={selected[0]}" if len(selected) == 1 else ""))
    toggle_label = "確認済みを隠す" if include_ack else "確認済みを表示"
    back = "home_all" if include_ack else "home"

    rows = ""
    for i in items:
        mark, name = LABEL[i["warningCode"]]
        style = ' style="opacity:0.55;"' if i["acknowledged"] else ""
        title = i["contentTitle"] or f"{i['campaignTitle']} - {i['channelCode']}"
        rows += (
            f'<tr{style}><td>{mark} {html.escape(name)}</td>'
            f'<td>{html.escape(title)} {_STATUS_BADGE.get(i["status"], "")}<br>'
            f'<small style="color:var(--muted);">{html.escape(i["campaignTitle"])} / {html.escape(i["channelCode"])}'
            f' ／ {html.escape(_detail(i))}</small><br>'
            f'<small style="color:var(--muted);">解消: {html.escape(_HINT[i["warningCode"]])}</small></td>'
            f'<td>{_ack_form(i, back)} <a href="/ui/contents/{int(i["contentId"])}" class="btn btn-secondary btn-sm">詳細を開く</a></td></tr>')
    if not rows:
        rows = '<tr><td colspan="3" style="color:var(--muted); text-align:center;">警告はありません（対応が必要なコンテンツはありません）</td></tr>'

    up = "".join(
        f'<tr><td>{html.escape(u["scheduled_date"])}</td><td>{html.escape(u["channel_code"])} {_STATUS_BADGE.get(u["status"], "")}</td>'
        f'<td><a href="/ui/contents/{int(u["content_id"])}">{html.escape(u["content_title"] or u["campaign_title"])}</a></td></tr>'
        for u in summary["upcoming"]) or '<tr><td colspan="3" style="color:var(--muted);">予定はありません</td></tr>'
    n = summary["inProgress"]
    recent = "".join(
        f'<li><a href="/ui/contents/{int(r["content_id"])}">{html.escape(r["content_title"] or r["campaign_title"])}</a>'
        f' {_STATUS_BADGE.get(r["status"], "")}</li>' for r in summary["recent"]) or '<li style="color:var(--muted);">なし</li>'

    content = f"""
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
      <h1>ホーム</h1>
      <a href="/ui/briefs/new" class="btn btn-primary">新しいBriefを作る</a>
    </div>
    {_guide()}
    <div class="card">
      <h2 style="margin-top:0;">アクションアイテム</h2>
      <p class="ai-lead">期限切れ・更新漏れなど、対応が必要なコンテンツを自動で見つけて知らせます。
        カードを押すと、下の一覧をその種類だけに絞り込みます。</p>
      <div class="ai-cards">{links}</div>
      <p style="margin-bottom:8px;"><a href="{toggle}">{toggle_label}</a>
        {' ／ <a href="/">絞り込みを解除</a>' if selected else ''}</p>
      <div class="notice">一覧の「詳細を開く」から該当コンテンツを直します。直す時間がないものは「確認済みにする」で一覧から外せます（任意。押さなくても業務は止まりません）。
        期限・予定日・有効期限・最新版・更新日が変わると、自動で未確認に戻ります。</div>
      <table>
        <thead><tr><th>対応が必要な理由</th><th>コンテンツ</th><th>操作</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>
    <div class="grid">
      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <h2>今後7日の投稿予定</h2>
          <a href="/ui/calendar" class="btn btn-secondary btn-sm">カレンダーを開く</a>
        </div>
        <table><tbody>{up}</tbody></table>
      </div>
      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <h2>進行中の作業</h2>
          <a href="/ui/search?statusIn=DRAFT,CONTENT_REVIEW,SCHEDULED" class="btn btn-secondary btn-sm">一覧で見る</a>
        </div>
        <p>Draft {n['DRAFT']} ／ Content Review {n['CONTENT_REVIEW']} ／ Scheduled {n['SCHEDULED']}</p>
        <h3>最近更新</h3>
        <ul style="padding-left:20px;">{recent}</ul>
      </div>
    </div>
    """
    return _layout("ホーム", content, "home", extra_css=_CSS)


def alert_settings_card(values, ranges, error=None, msg=None):
    """SCN-11 の警告設定値（EP-59・60）。values / ranges は camelCase キー。"""
    msg_html = (f'<div class="notice" style="border-color:#16a34a; background:#f0fdf4; color:#166534;">'
                f'{html.escape(msg)}</div>' if msg else "")
    rows = ""
    for key, label in SETTING_LABEL.items():
        lo, hi = ranges[key]
        rows += (f'<div class="form-group"><label>{html.escape(label)} <span class="badge badge-opt">{lo}〜{hi}</span></label>'
                 f'<input type="text" name="{key}" value="{html.escape(str(values[key]))}" inputmode="numeric" required></div>')
    return f"""
    <div class="card">
      <h2>アクションアイテムの設定値</h2>
      {msg_html}{_error_panel(error)}
      <form method="POST" action="/ui/alert-settings">
        {rows}
        <button type="submit" class="btn btn-primary btn-sm">設定値を保存</button>
      </form>
    </div>"""
