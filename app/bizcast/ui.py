"""サーバサイドHTML画面描画（SCN-02、SCN-09、SCN-11、SCN-06、SCN-03 [P2]）。

- ブラウザ側JSライブラリへの依存なし。標準HTML+CSSで構成
- 必須・任意の明確な表記（docs/04 §0.4）
- 不足項目パネル、認証情報注意書き（SC-02）
- グローバルナビゲーション（SCN-01〜SCN-11）
"""
import html

from . import ui_widgets

# 全画面で使う日本語用フォント（OS 標準。外部フォントは読み込まない）
FONT_STACK = ('"Hiragino Sans", "Hiragino Kaku Gothic ProN", "Yu Gothic UI", "Yu Gothic", '
              '"Noto Sans JP", "Noto Sans CJK JP", Meiryo, sans-serif')


def _layout(title, content, current_nav="", extra_css="", wide=False):
    nav_items = [
        ("/", "ホーム", "home"),
        ("/ui/calendar", "カレンダー", "calendar"),
        ("/ui/search", "検索・再利用", "search"),
        ("/ui/briefs/new", "新規Brief", "brief"),
        ("/ui/campaigns", "Campaign一覧", "campaigns"),
        ("/ui/settings", "設定", "settings"),
    ]
    nav_html = "".join(
        f'<a href="{url}" class="nav-item{" active" if key == current_nav else ""}">{label}</a>'
        for url, label, key in nav_items
    )
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)} - Bizcast</title>
  <style>
    :root {{
      --bg: #f8fafc;
      --card-bg: #ffffff;
      --border: #e2e8f0;
      --text: #1e293b;
      --muted: #64748b;
      --primary: #2563eb;
      --primary-hover: #1d4ed8;
      --danger: #dc2626;
      --success: #16a34a;
      --warning: #d97706;
      --tag-bg: #f1f5f9;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body, button, input, select, textarea, code, pre, kbd, samp {{
      font-family: {FONT_STACK};
    }}
    body {{
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding-bottom: 60px;
    }}
    header {{
      background: #0f172a;
      color: #f8fafc;
      padding: 12px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 1px solid #334155;
    }}
    .brand {{ font-size: 1.25rem; font-weight: bold; color: #38bdf8; text-decoration: none; }}
    nav {{ display: flex; gap: 12px; }}
    .nav-item {{
      color: #94a3b8;
      text-decoration: none;
      padding: 6px 12px;
      border-radius: 6px;
      font-size: 0.9rem;
      transition: all 0.2s;
    }}
    .nav-item:hover, .nav-item.active {{ color: #ffffff; background: #1e293b; }}
    main {{ max-width: 1000px; margin: 24px auto; padding: 0 16px; }}
    main.wide {{ max-width: 1280px; }}
    h1 {{ font-size: 1.5rem; margin-bottom: 16px; }}
    h2 {{ font-size: 1.25rem; margin: 20px 0 12px; }}
    h3 {{ font-size: 1.1rem; margin: 16px 0 8px; }}
    .card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 20px;
      margin-bottom: 20px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 4px;
      font-size: 0.75rem;
      font-weight: 600;
    }}
    .badge-draft {{ background: #e2e8f0; color: #475569; }}
    .badge-review {{ background: #fef3c7; color: #92400e; }}
    .badge-scheduled {{ background: #dbeafe; color: #1e40af; }}
    .badge-published {{ background: #dcfce7; color: #166534; }}
    .badge-req {{ background: #fee2e2; color: #991b1b; }}
    .badge-opt {{ background: #f1f5f9; color: #475569; }}
    .badge-either {{ background: #ffedd5; color: #9a3412; }}
    .badge-status {{ background: #ede9fe; color: #5b21b6; }}
    .form-group {{ margin-bottom: 16px; }}
    label {{ display: block; font-weight: 500; margin-bottom: 6px; font-size: 0.9rem; }}
    input[type="text"], input[type="date"], select, textarea {{
      width: 100%;
      padding: 8px 12px;
      border: 1px solid var(--border);
      border-radius: 6px;
      font-size: 0.95rem;
      background: #ffffff;
    }}
    textarea {{ min-height: 80px; resize: vertical; }}
    .btn {{
      display: inline-block;
      padding: 8px 16px;
      border-radius: 6px;
      font-weight: 500;
      font-size: 0.9rem;
      cursor: pointer;
      text-decoration: none;
      border: 1px solid transparent;
      transition: background 0.15s;
    }}
    .btn-primary {{ background: var(--primary); color: #ffffff; }}
    .btn-primary:hover {{ background: var(--primary-hover); }}
    .btn-secondary {{ background: #e2e8f0; color: var(--text); }}
    .btn-secondary:hover {{ background: #cbd5e1; }}
    .btn-danger {{ background: var(--danger); color: #ffffff; }}
    .btn-sm {{ padding: 4px 10px; font-size: 0.8rem; }}
    .notice {{
      background: #f8fafc;
      border-left: 4px solid #38bdf8;
      padding: 10px 14px;
      font-size: 0.85rem;
      color: #334155;
      margin-bottom: 16px;
    }}
    .notice-security {{
      background: #fffbeb;
      border-left: 4px solid #f59e0b;
      padding: 8px 12px;
      font-size: 0.8rem;
      color: #78350f;
      margin-top: 4px;
    }}
    .error-panel {{
      background: #fef2f2;
      border: 1px solid #f87171;
      border-radius: 6px;
      padding: 12px 16px;
      margin-bottom: 20px;
      color: #991b1b;
    }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid var(--border); text-align: left; font-size: 0.9rem; }}
    th {{ background: #f8fafc; font-weight: 600; color: var(--muted); }}
    .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
    .checkbox-group {{ display: flex; flex-wrap: wrap; gap: 12px; margin-top: 6px; }}
    .hint {{ font-size: 0.8rem; color: var(--muted); margin-top: 4px; }}
    .checkbox-label {{ display: flex; align-items: center; gap: 6px; font-weight: normal; cursor: pointer; }}
    {extra_css}
  </style>
</head>
<body>
  <header>
    <a href="/" class="brand">Bizcast</a>
    <nav>{nav_html}</nav>
  </header>
  <main{' class="wide"' if wide else ''}>
    {content}
  </main>
</body>
</html>"""


def render_brief_new(channels, target_audiences, products, error=None, copy_data=None, form=None,
                     notice_html="", has_draft=False):
    """新規Brief入力。form は入力値（下書きの復元・入力エラー時の再表示）で、複製の初期値より優先する。"""
    camp_copy = (copy_data or {}).get("campaign", {})
    cont_copy = ((copy_data or {}).get("contents", []) or [{}])[0] if copy_data else (copy_data or {}).get("content", {})
    ref_url = ""
    if camp_copy.get("referenceAttachments"):
        ref_url = camp_copy["referenceAttachments"][0].get("location", "")

    base = {
        "campaignTitle": camp_copy.get("campaignTitle") or "", "purpose": camp_copy.get("purpose") or "",
        "targetAudienceText": camp_copy.get("targetAudienceText") or "",
        "productServiceText": camp_copy.get("productServiceText") or "",
        "tone": camp_copy.get("tone") or "", "requiredInfo": camp_copy.get("requiredInfo") or "",
        "avoidExpressions": camp_copy.get("avoidExpressions") or "", "referenceUrl": ref_url,
        "note": camp_copy.get("note") or "", "channelCode": cont_copy.get("channelCode") or "",
        "cta": cont_copy.get("cta") or "", "contentTitle": cont_copy.get("contentTitle") or "",
        "postingUrl": cont_copy.get("postingUrl") or "", "initialBody": cont_copy.get("initialBody") or "",
        "startDate": "", "endDate": "", "scheduledDate": "", "expiresAt": "",
        "targetAudienceIds": [str(i) for i in camp_copy.get("targetAudienceIds", [])],
        "productIds": [str(i) for i in camp_copy.get("productIds", [])],
    }
    base.update(form or {})

    def v(name):
        return html.escape(base.get(name) or "")

    sel_ta_ids = {int(x) for x in base["targetAudienceIds"] if str(x).isdigit()}
    sel_p_ids = {int(x) for x in base["productIds"] if str(x).isdigit()}
    sel_ch_code = base["channelCode"]

    ch_options = "".join(
        f'<option value="{html.escape(c["channelCode"])}" {"selected" if c["channelCode"] == sel_ch_code else ""}>{html.escape(c["channelName"])}</option>'
        for c in channels if c["isEnabled"]
    )
    ta_select = ui_widgets.multiselect(
        "targetAudienceIds", "/target-audiences", "ターゲット層",
        [(t["targetAudienceId"], t["name"]) for t in target_audiences if t["isEnabled"]], sel_ta_ids,
        "ターゲット層を検索して選択（例: 情報システム部門）")
    p_select = ui_widgets.multiselect(
        "productIds", "/products", "製品・サービス・施策",
        [(p["productId"], p["name"]) for p in products if p["isEnabled"]], sel_p_ids,
        "製品・サービス・施策を検索して選択（例: watsonx）")

    err_html = f'<div class="error-panel"><strong>入力内容を確認してください:</strong><br>{html.escape(str(error))}</div>' if error else ""
    draft_link = ""
    if has_draft:
        draft_link = ('<div class="notice">保存済みの下書きがあります。 '
                      '<a href="/ui/briefs/new?restoreDraft=1">下書きを復元する</a>（いま表示している複製の初期値は使われなくなります）</div>')

    content = f"""
    <h1>新規Brief入力</h1>
    {err_html}{notice_html}{draft_link}
    <div class="notice">
      Brief共通項目と、展開するチャネルごとのContentを1画面で入力して一括作成します。<br>
      <span class="badge badge-req">[必須]</span> 入力しないと保存できません ／
      <span class="badge badge-either">[いずれか必須]</span> 選択か自由記述のどちらか一方を入力 ／
      <span class="badge badge-opt">[任意]</span> 空欄でも保存できます
    </div>
    <div class="draft-bar notice">
      <span id="draft-status">入力内容は自動保存されます。ほかの画面を見て戻っても残ります（アプリを終了すると消えます）。</span>
      <button type="button" id="draft-discard" class="btn btn-secondary btn-sm">下書きを破棄</button>
    </div>

    <form method="POST" action="/ui/briefs" id="brief-form">
      <div class="card">
        <h2>1. Brief共通項目</h2>

        <div class="form-group">
          <label>キャンペーン名 <span class="badge badge-req">[必須]</span></label>
          <input type="text" name="campaignTitle" placeholder="例: 2026年夏 製品リニューアル告知" value="{v('campaignTitle')}" required>
        </div>

        <div class="form-group">
          <label>目的 <span class="badge badge-req">[必須]</span></label>
          <textarea name="purpose" placeholder="例: 新機能の認知拡大とトライアル申込みの獲得" required>{v('purpose')}</textarea>
        </div>

        <div class="form-group">
          <label>ターゲット層 <span class="badge badge-either">[いずれか必須]</span></label>
          {ta_select}
          <input type="text" name="targetAudienceText" placeholder="自由記述（マスタにない場合）" value="{v('targetAudienceText')}">
        </div>

        <div class="form-group">
          <label>製品・サービス・施策 <span class="badge badge-either">[いずれか必須]</span></label>
          {p_select}
          <input type="text" name="productServiceText" placeholder="自由記述（マスタにない場合）" value="{v('productServiceText')}">
        </div>

        <div class="grid">
          <div class="form-group">
            <label>開始日 <span class="badge badge-opt">[任意]</span></label>
            <input type="date" name="startDate" value="{v('startDate')}">
          </div>
          <div class="form-group">
            <label>終了日 <span class="badge badge-opt">[任意]</span></label>
            <input type="date" name="endDate" value="{v('endDate')}">
          </div>
        </div>

        <div class="grid">
          <div class="form-group">
            <label>トーン・文体 <span class="badge badge-opt">[任意]</span></label>
            <input type="text" name="tone" placeholder="例: 専門的かつ親しみやすい" value="{v('tone')}">
          </div>
          <div class="form-group">
            <label>必須情報 <span class="badge badge-opt">[任意]</span></label>
            <input type="text" name="requiredInfo" placeholder="例: 開催日時・URL" value="{v('requiredInfo')}">
          </div>
        </div>

        <div class="form-group">
          <label>避ける表現 <span class="badge badge-opt">[任意]</span></label>
          <input type="text" name="avoidExpressions" placeholder="例: 最強、業界初" value="{v('avoidExpressions')}">
        </div>

        <div class="form-group">
          <label>参考資料URL <span class="badge badge-opt">[任意]</span></label>
          <input type="text" name="referenceUrl" placeholder="https://..." value="{v('referenceUrl')}">
          <div class="notice-security">※ パスワード・APIキー・トークン付きURLは入力しないでください</div>
        </div>

        <div class="form-group">
          <label>備考 <span class="badge badge-opt">[任意]</span></label>
          <textarea name="note" placeholder="補足事項など">{v('note')}</textarea>
          <div class="notice-security">※ 認証情報や機密情報は入力しないでください</div>
        </div>
      </div>

      <div class="card">
        <h2>2. チャネル別 Content</h2>
        <div class="notice">
          展開するチャネルを選び、CTAを入力してください。
        </div>

        <div class="grid">
          <div class="form-group">
            <label>チャネル <span class="badge badge-req">[必須]</span></label>
            <select name="channelCode" required>
              {ch_options}
            </select>
          </div>
          <div class="form-group">
            <label>CTA (行動喚起) <span class="badge badge-req">[必須]</span></label>
            <input type="text" name="cta" placeholder="例: 詳細はこちらからご覧ください" value="{v('cta')}" required>
          </div>
        </div>

        <div class="grid">
          <div class="form-group">
            <label>コンテンツ個別タイトル <span class="badge badge-opt">[任意]</span></label>
            <input type="text" name="contentTitle" placeholder="未入力時はキャンペーン名+チャネル名" value="{v('contentTitle')}">
          </div>
          <div class="form-group">
            <label>掲載URL <span class="badge badge-opt">[任意]</span></label>
            <input type="text" name="postingUrl" placeholder="https://..." value="{v('postingUrl')}">
            <div class="notice-security">※ トークン付きURLは入力しないでください</div>
          </div>
        </div>

        <div class="grid">
          <div class="form-group">
            <label>投稿予定日 <span class="badge badge-opt">[任意]</span></label>
            <input type="date" name="scheduledDate" value="{v('scheduledDate')}">
            <div class="hint">決まっていなければ空欄で保存できます。「予定を確定（Scheduled）」にするときには必要で、あとからコンテンツ詳細で設定できます。</div>
          </div>
          <div class="form-group">
            <label>公開終了日 (有効期限) <span class="badge badge-opt">[任意]</span></label>
            <input type="date" name="expiresAt" value="{v('expiresAt')}">
          </div>
        </div>

        <div class="form-group">
          <label>初期投稿本文 (1版目) <span class="badge badge-opt">[任意]</span></label>
          <textarea name="initialBody" placeholder="初期の投稿文案があれば入力">{v('initialBody')}</textarea>
        </div>
      </div>

      <div style="text-align: right; margin-top: 16px;">
        <button type="submit" class="btn btn-primary" style="padding: 10px 24px; font-size: 1rem;">Briefを保存して作成</button>
      </div>
    </form>
    <script>{ui_widgets.MULTISELECT_JS}{ui_widgets.DRAFT_JS}</script>
    """
    return _layout("新規Brief入力", content, "brief", extra_css=ui_widgets.WIDGET_CSS)


def render_campaign_list(campaigns, meta):
    rows_html = ""
    for c in campaigns:
        ta_str = ", ".join(t["name"] for t in c["targetAudiences"]) or c["targetAudienceText"] or "-"
        p_str = ", ".join(p["name"] for p in c["products"]) or c["productServiceText"] or "-"
        period = f"{c['startDate'] or ''} 〜 {c['endDate'] or ''}" if (c['startDate'] or c['endDate']) else "-"
        rows_html += f"""
        <tr>
          <td><a href="/ui/campaigns/{c['campaignId']}" style="font-weight:600; color:var(--primary); text-decoration:none;">{html.escape(c['campaignTitle'])}</a></td>
          <td>{html.escape(c['purpose'])}</td>
          <td>{html.escape(ta_str)}</td>
          <td>{html.escape(p_str)}</td>
          <td>{period}</td>
          <td>{c['contentCount']} 件</td>
          <td><a href="/ui/campaigns/{c['campaignId']}" class="btn btn-secondary btn-sm">詳細</a></td>
        </tr>
        """
    if not campaigns:
        rows_html = '<tr><td colspan="7" style="text-align:center; color:var(--muted); padding:24px;">Campaignが登録されていません。</td></tr>'

    content = f"""
    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;">
      <h1>Campaign一覧</h1>
      <a href="/ui/briefs/new" class="btn btn-primary">+ 新規Brief作成</a>
    </div>

    <div class="card">
      <table>
        <thead>
          <tr>
            <th>タイトル</th>
            <th>目的</th>
            <th>対象者</th>
            <th>製品</th>
            <th>期間</th>
            <th>Content数</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          {rows_html}
        </tbody>
      </table>
    </div>
    """
    return _layout("Campaign一覧", content, "campaigns")


def render_campaign_detail(camp, contents):
    ta_str = ", ".join(t["name"] for t in camp["targetAudiences"]) or camp["targetAudienceText"] or "-"
    p_str = ", ".join(p["name"] for p in camp["products"]) or camp["productServiceText"] or "-"

    refs_html = "".join(
        f'<li><a href="{html.escape(r["location"])}" target="_blank" rel="noopener">{html.escape(r["displayName"] or r["location"])}</a></li>'
        for r in camp["referenceAttachments"]
    ) or '<span style="color:var(--muted);">なし</span>'

    contents_rows = ""
    for c in contents:
        status_badge = {
            "DRAFT": '<span class="badge badge-draft">Draft</span>',
            "CONTENT_REVIEW": '<span class="badge badge-review">Content Review</span>',
            "SCHEDULED": '<span class="badge badge-scheduled">Scheduled</span>',
            "PUBLISHED": '<span class="badge badge-published">Published</span>',
        }.get(c["status"], c["status"])

        contents_rows += f"""
        <tr>
          <td>{c['contentId']}</td>
          <td><strong>{html.escape(c['channelName'])}</strong></td>
          <td>{status_badge}</td>
          <td>{html.escape(c['contentTitle'] or (camp['campaignTitle'] + ' - ' + c['channelName']))}</td>
          <td>{html.escape(c['cta'])}</td>
          <td>{c['scheduledDate'] or '-'}</td>
          <td>
            <a href="/ui/contents/{c['contentId']}" class="btn btn-secondary btn-sm">Content詳細</a>
          </td>
        </tr>
        """
    if not contents:
        contents_rows = '<tr><td colspan="7" style="text-align:center; color:var(--muted);">配下Contentはありません</td></tr>'

    content = f"""
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
      <h1>Campaign詳細</h1>
      <div>
        <a href="/ui/campaigns" class="btn btn-secondary">一覧へ戻る</a>
      </div>
    </div>

    <div class="card">
      <h2>Brief 共通情報</h2>
      <table>
        <tr><th style="width:160px;">キャンペーン名</th><td><strong>{html.escape(camp['campaignTitle'])}</strong></td></tr>
        <tr><th>目的</th><td>{html.escape(camp['purpose'])}</td></tr>
        <tr><th>対象者</th><td>{html.escape(ta_str)}</td></tr>
        <tr><th>製品・サービス</th><td>{html.escape(p_str)}</td></tr>
        <tr><th>期間</th><td>{camp['startDate'] or ''} 〜 {camp['endDate'] or ''}</td></tr>
        <tr><th>トーン</th><td>{html.escape(camp['tone'] or '-')}</td></tr>
        <tr><th>必須情報</th><td>{html.escape(camp['requiredInfo'] or '-')}</td></tr>
        <tr><th>避ける表現</th><td>{html.escape(camp['avoidExpressions'] or '-')}</td></tr>
        <tr><th>参考資料</th><td><ul>{refs_html}</ul></td></tr>
        <tr><th>備考</th><td>{html.escape(camp['note'] or '-')}</td></tr>
      </table>
    </div>

    <div class="card">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
        <h2>配下 Content 一覧 ({len(contents)}件)</h2>
      </div>
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>チャネル</th>
            <th>Status</th>
            <th>タイトル</th>
            <th>CTA</th>
            <th>予定日</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          {contents_rows}
        </tbody>
      </table>
    </div>
    """
    return _layout(f"Campaign: {camp['campaignTitle']}", content, "campaigns")


_STATUS_BADGE = {
    "DRAFT": '<span class="badge badge-draft">Draft</span>',
    "CONTENT_REVIEW": '<span class="badge badge-review">Content Review</span>',
    "SCHEDULED": '<span class="badge badge-scheduled">Scheduled</span>',
    "PUBLISHED": '<span class="badge badge-published">Published</span>',
}
_ORIGIN_LABEL = {"AI_GENERATED": "AI生成", "MANUAL_EDIT": "手動編集", "COPIED": "複製"}
# docs/04 §2.3 の操作名
_TRANSITION_LABEL = {
    ("DRAFT", "CONTENT_REVIEW"): "レビューに出す",
    ("DRAFT", "SCHEDULED"): "予定を確定する",
    ("CONTENT_REVIEW", "SCHEDULED"): "予定を確定する",
    ("CONTENT_REVIEW", "DRAFT"): "差し戻す",
    ("SCHEDULED", "PUBLISHED"): "公開済みにする",
    ("SCHEDULED", "DRAFT"): "下書きに戻す",
    ("SCHEDULED", "CONTENT_REVIEW"): "再レビューに出す",
    ("PUBLISHED", "SCHEDULED"): "公開を取り消す",
}
_RESULT_LABEL = {"APPROVED": "承認", "REVISION_REQUESTED": "修正依頼"}
_FIELD_LABEL = {
    "latestVersionId": "投稿文（最新版）", "scheduledDate": "投稿予定日", "publishedDate": "公開日",
    "publishedUrl": "公開URL", "reason": "理由", "body": "投稿文", "targetStatus": "遷移先",
    "expectedCurrentStatus": "現在のStatus", "targetVersionId": "対象版", "comment": "コメント",
    "revisionNote": "修正内容", "result": "結果", "checks": "チェックリスト", "review": "Review",
    "warningCode": "警告", "settings": "設定値", "cta": "CTA", "postingUrl": "掲載URL",
    "expiresAt": "有効期限", "reviewDueDate": "レビュー期限", "note": "備考",
    "warnCampaignEndDays": "キャンペーン期限が近い（日数）", "warnPublishGraceDays": "投稿予定日の猶予日数",
    "warnCampaignOverdueGraceDays": "キャンペーン期限の猶予日数", "warnOutdatedPublishedDays": "公開後の経過日数",
    "warnStaleDays": "更新なしの日数",
    "fetchedAt": "取得日時", "values": "指標の値", "status": "Status", "reflectionComment": "振り返り",
}
_REASON_LABEL = {
    "REQUIRED": "入力が必要です", "INVALID_DATE_FORMAT": "日付の形式が正しくありません",
    "INVALID_DATE_VALUE": "存在しない日付です", "INVALID_URL": "URLの形式が正しくありません",
    "FUTURE_DATE": "公開日は今日以前にしてください", "TOO_LONG": "長すぎます",
    "NOT_ALLOWED": "この遷移はできません", "NOT_APPLICABLE": "この遷移では入力できません",
    "NOT_A_VERSION_OF_CONTENT": "このContentの版ではありません",
    "AT_LEAST_ONE_REQUIRED": "コメント・修正内容・結果・観点のいずれか1つ以上を入力してください",
    "INVALID_RESULT": "選択肢から選んでください",
    "NOT_PUBLISHED": "公開済み（Published）のコンテンツにだけ記録できます",
    "INVALID_DATETIME": "日時の形式が正しくありません", "FUTURE_DATETIME": "未来の日時は指定できません",
    "METRIC_NOT_APPLICABLE": "このチャネルでは取得しない指標です", "DUPLICATE_METRIC": "同じ指標が重複しています",
    "INVALID_VALUE": "0以上の整数で入力してください", "INVALID_METRIC": "指標が正しくありません",
    "OUT_OF_RANGE": "許容範囲外です", "INVALID_TYPE": "整数で入力してください", "UNKNOWN_FIELD": "未知の項目です",
}
_ERROR_LABEL = {
    "STATUS_CONFLICT": "他の操作で状態が変わりました。再読み込みしてください。",
    "TRANSITION_NOT_ALLOWED": "この遷移は許可されていません。",
}


def _error_panel(err):
    """AppError を不足項目パネルにする（SR-15）。内部情報は出さない。"""
    if err is None:
        return ""
    head = _ERROR_LABEL.get(err.code, "入力内容を確認してください。")
    items = "".join(
        f'<li>{html.escape(_FIELD_LABEL.get(d["field"], d["field"]))}: '
        f'{html.escape(_REASON_LABEL.get(d["reason"], "確認してください"))}</li>'
        for d in err.details)
    return f'<div class="error-panel"><strong>{html.escape(head)}</strong><ul>{items}</ul></div>'


def _status_panel(c, transitions, today, latest_review_result=None):
    """docs/04 §8.4。許可された遷移のみ表示する（SR-10）。画面は確認の注意を文で示す（SR-16、SR-09）。"""
    if not transitions:
        return ""
    cur = c["status"]
    forms = ""
    for t in transitions:
        extra, notices, extra_notice = "", [], ""
        if t == "PUBLISHED":
            extra = (
                '<div class="grid"><div class="form-group"><label>公開日 <span class="badge badge-req">[必須]</span></label>'
                '<input type="date" name="publishedDate" required></div>'
                '<div class="form-group"><label>公開URL <span class="badge badge-req">[必須]</span></label>'
                '<input type="text" name="publishedUrl" placeholder="https://..." required>'
                '<div class="notice-security">※ トークン付きURLは入力しないでください</div></div></div>')
        if t == "SCHEDULED" and cur == "PUBLISHED":
            extra = ('<div class="form-group"><label>理由 <span class="badge badge-req">[必須]</span></label>'
                     '<input type="text" name="reason" required></div>')
            notices.append("公開日・公開URLは保持され、再公開時に上書きされます。")
        elif t == "SCHEDULED":
            if not c["scheduledDate"]:
                extra_notice = '<div class="notice">投稿予定日が未設定です。先に <a href="#edit-fields">「日程・基本情報を編集」</a> で設定してください。</div>'
            if c["scheduledDate"] and c["scheduledDate"] < today:  # SR-16
                notices.append("投稿予定日が過去です。保存直後から警告②の対象になります。")
            if cur == "CONTENT_REVIEW" and latest_review_result == "REVISION_REQUESTED":  # SR-04、RR-04
                notices.append("最新のレビューは修正依頼のままです。")
        if not extra:
            extra = ('<div class="form-group"><label>理由 <span class="badge badge-opt">[任意]</span></label>'
                     '<input type="text" name="reason"></div>')
        label = _TRANSITION_LABEL.get((cur, t), t)
        notice_html = extra_notice + "".join(f'<div class="notice">{html.escape(n)}</div>' for n in notices)
        forms += f"""
        <form method="POST" action="/ui/contents/{c['contentId']}/status" style="border-top:1px solid var(--border); padding-top:12px; margin-top:12px;">
          <input type="hidden" name="expectedCurrentStatus" value="{html.escape(cur)}">
          <input type="hidden" name="targetStatus" value="{html.escape(t)}">
          {notice_html}{extra}
          <button type="submit" class="btn btn-primary btn-sm">{html.escape(label)}（→ {html.escape(t)}）</button>
        </form>"""
    return f"""
    <div class="card">
      <h2>Status変更</h2>
      <div class="notice">Status＝進み具合です。Draft（下書き）→ Content Review（レビュー中）→ Scheduled（投稿予定を確定）→ Published（公開済み）。変更すると変更履歴が1件追加されます。</div>
      {forms}
    </div>"""


def _timeline_card(items):
    """docs/04 §8.5。編集・削除の操作は出さない（HR-01）。Brief共通項目の変更は対象外（HR-19）。"""
    rows = ""
    for i in items:
        if i["kind"] == "STATUS":
            what = f"Status: {i['from'] or '（作成）'} → {i['to']}" + (f"（理由: {i['reason']}）" if i["reason"] else "")
            kind = "ステータス"
        elif i["kind"] == "VERSION":
            what = f"投稿文を保存: 版{i['versionNo']}（{_ORIGIN_LABEL.get(i['origin'], i['origin'])}）"
            kind = "投稿文"
        elif i["kind"] == "REVIEW":
            what = f"Review記録: 版{i['versionNo']}（{_RESULT_LABEL.get(i['result'], '—')}）"
            kind = "Review"
        else:
            what = f"{i['field']}: {i['before'] if i['before'] is not None else '-'} → {i['after'] if i['after'] is not None else '-'}"
            kind = "項目変更"
        rows += f"<tr><td>{html.escape(i['at'])}</td><td>{kind}</td><td>{html.escape(what)}</td></tr>"
    if not rows:
        rows = '<tr><td colspan="3" style="color:var(--muted);">履歴はありません</td></tr>'
    return f"""
    <div class="card">
      <h2>変更履歴</h2>
      <div class="notice">Brief共通項目（Campaign）の変更は履歴の対象外です。履歴は追記のみで、編集・削除できません。</div>
      <table>
        <thead><tr><th>日時（UTC）</th><th>種類</th><th>内容</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>"""


def render_content_edit(c, versions, error=None, draft=None, reviewed_version_no=None):
    """SCN-03 文面編集（生成ボタン・追加指示欄は設けない: Q-50）。"""
    cid = c["contentId"]
    latest_body = draft if draft is not None else (c["latestBody"] or "")
    published_note = (
        '<div class="notice">公開済みです。変更は履歴に残ります。新しい版は追記され、公開時点の文面は過去版として残ります。</div>'
        if c["status"] == "PUBLISHED" else "")
    rows = ""
    for v in versions:
        mark = "最新" if v["isLatest"] else ""
        restore = "" if v["isLatest"] else (
            f'<form method="POST" action="/ui/contents/{cid}/latest-version" style="display:inline;">'
            f'<input type="hidden" name="latestVersionId" value="{v["versionId"]}">'
            '<button type="submit" class="btn btn-secondary btn-sm">この版を最新版にする</button></form>')
        rows += (
            f'<tr><td>版{v["versionNo"]} <span class="badge badge-status">{mark}</span></td>'
            f'<td>{html.escape(_ORIGIN_LABEL.get(v["origin"], v["origin"]))}</td><td>{html.escape(v["savedAt"])}</td>'
            f'<td>{restore}</td></tr>'
            f'<tr><td colspan="4"><div style="white-space:pre-wrap; background:#f8fafc; border:1px solid var(--border);'
            f' border-radius:6px; padding:8px;">{html.escape(v["body"])}</div></td></tr>')
    if not rows:
        rows = '<tr><td colspan="4" style="color:var(--muted);">版はまだありません</td></tr>'
    restore_note = ""
    if versions and any(v["isLatest"] for v in versions):
        restore_note = ('<div class="notice">保存・復元すると最新版が変わります。'
                        '観点「古い情報」のNGに基づく警告④(a)は、最新版が変わると解消します。</div>')
    if reviewed_version_no is not None:  # RR-05（拒否しない）
        restore_note += (f'<div class="notice">Review済みの版（版{reviewed_version_no}）から最新版が変わります。</div>')

    content = f"""
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
      <h1>文面編集</h1>
      <a href="/ui/contents/{cid}" class="btn btn-secondary">コンテンツ詳細へ戻る</a>
    </div>
    {_error_panel(error)}
    <div class="card">
      <h2>{html.escape(c['contentTitle'] or (c['campaign']['campaignTitle'] + ' - ' + c['channelName']))}
        {_STATUS_BADGE.get(c['status'], '')}</h2>
      {published_note}{restore_note}
      <form method="POST" action="/ui/contents/{cid}/versions">
        <div class="form-group">
          <label>投稿文（現在: 版{c['latestVersionNo'] or 0}） <span class="badge badge-req">[必須]</span></label>
          <textarea name="body" style="min-height:200px;" required>{html.escape(latest_body)}</textarea>
          <div class="notice-security">※ パスワード・APIキー・トークン付きURLは入力しないでください</div>
        </div>
        <button type="submit" class="btn btn-primary">新しい版として保存</button>
      </form>
    </div>
    <div class="card">
      <h2>版の一覧</h2>
      <table>
        <thead><tr><th>版</th><th>由来</th><th>保存日時（UTC）</th><th>操作</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>
    """
    return _layout("文面編集", content, "campaigns")


def _edit_card(c, form):
    """日程・基本情報の編集カード（SR-23・SR-25・SR-26・SR-29）。公開日・公開URLの訂正は公開・実績画面で行う。"""
    form = form or {}

    def v(key, existing):
        return html.escape(form.get(key, existing or ""))

    if c["status"] == "PUBLISHED":
        note = ('<div class="notice">公開済みでも編集できます。変更は変更履歴に残ります。'
                f'公開日・公開URLの訂正は <a href="/ui/contents/{c["contentId"]}/publish">公開・実績</a> から行います。</div>')
    elif c["status"] == "SCHEDULED":
        note = '<div class="notice">予定を確定済みのため、投稿予定日は空にできません。変更は変更履歴に残ります。</div>'
    else:
        note = '<div class="notice">投稿予定日は、「予定を確定する（Scheduled）」にするときに必要です。ここで設定してから Status を変更してください。</div>'
    return f"""
    <div class="card" id="edit-fields">
      <h2>日程・基本情報を編集</h2>
      {note}
      <form method="POST" action="/ui/contents/{c['contentId']}/fields">
        <div class="grid">
          <div class="form-group">
            <label>投稿予定日 <span class="badge badge-opt">[任意]</span></label>
            <input type="date" name="scheduledDate" value="{v('scheduledDate', c['scheduledDate'])}">
            <div class="hint">空欄にすると未設定に戻ります（予定確定中は空にできません）。</div>
          </div>
          <div class="form-group">
            <label>有効期限（公開終了日） <span class="badge badge-opt">[任意]</span></label>
            <input type="date" name="expiresAt" value="{v('expiresAt', c['expiresAt'])}">
          </div>
        </div>
        <div class="grid">
          <div class="form-group">
            <label>レビュー期限 <span class="badge badge-opt">[任意]</span></label>
            <input type="date" name="reviewDueDate" value="{v('reviewDueDate', c['reviewDueDate'])}">
          </div>
          <div class="form-group">
            <label>掲載URL <span class="badge badge-opt">[任意]</span></label>
            <input type="text" name="postingUrl" placeholder="https://..." value="{v('postingUrl', c['postingUrl'])}">
            <div class="notice-security">※ トークン付きURLは入力しないでください</div>
          </div>
        </div>
        <div class="form-group">
          <label>CTA（行動喚起） <span class="badge badge-req">[必須]</span></label>
          <input type="text" name="cta" value="{v('cta', c['cta'])}" required>
        </div>
        <div class="form-group">
          <label>備考 <span class="badge badge-opt">[任意]</span></label>
          <textarea name="note">{v('note', c['note'])}</textarea>
          <div class="notice-security">※ 認証情報や機密情報は入力しないでください</div>
        </div>
        <button type="submit" class="btn btn-primary">変更を保存</button>
      </form>
    </div>"""


def render_content_detail(c, transitions=(), timeline=(), error=None, today="", latest_review_result=None,
                          badges_html="", warnings_html="", form=None):
    status_badge = _STATUS_BADGE.get(c["status"], c["status"])

    active_badge = '<span class="badge" style="background:#dcfce7; color:#166534;">有効</span>' if c["isActive"] else '<span class="badge" style="background:#fee2e2; color:#991b1b;">無効</span>'

    img_html = "".join(
        f'<li><a href="{html.escape(a["location"])}" target="_blank" rel="noopener">{html.escape(a["displayName"] or a["location"])}</a></li>'
        for a in c["imageAttachments"]
    ) or '<span style="color:var(--muted);">なし</span>'

    body_display = html.escape(c["latestBody"] or "（投稿文未保存）")

    content = f"""
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
      <h1>コンテンツ詳細</h1>
      <div>
        <a href="/ui/contents/{c['contentId']}/edit" class="btn btn-primary">文面を編集</a>
        <a href="/ui/contents/{c['contentId']}/review" class="btn btn-secondary">Reviewを記録</a>
        <a href="/ui/contents/{c['contentId']}/publish" class="btn btn-secondary">公開・実績</a>
        <a href="/ui/campaigns/{c['campaignId']}" class="btn btn-secondary">Campaignへ戻る</a>
      </div>
    </div>
    {_error_panel(error)}

    <div class="card">
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <h2>{html.escape(c['contentTitle'] or (c['campaign']['campaignTitle'] + ' - ' + c['channelName']))}</h2>
        <div>
          {status_badge} {active_badge}
        </div>
      </div>
      <p style="color:var(--muted); font-size:0.9rem; margin-top:4px;">
        所属Campaign: <a href="/ui/campaigns/{c['campaignId']}">{html.escape(c['campaign']['campaignTitle'])}</a> | チャネル: {html.escape(c['channelName'])}
      </p>
      <p style="margin-top:8px;">{badges_html}</p>

      <table style="margin-top:16px;">
        <tr><th style="width:160px;">CTA</th><td>{html.escape(c['cta'])}</td></tr>
        <tr><th>掲載URL</th><td>{html.escape(c['postingUrl'] or '-')}</td></tr>
        <tr><th>投稿予定日</th><td>{c['scheduledDate'] or '-'}</td></tr>
        <tr><th>公開日</th><td>{c['publishedDate'] or '-'}</td></tr>
        <tr><th>公開URL</th><td>{html.escape(c['publishedUrl'] or '-')}</td></tr>
        <tr><th>レビュー期限</th><td>{c['reviewDueDate'] or '-'}</td></tr>
        <tr><th>有効期限</th><td>{c['expiresAt'] or '-'}</td></tr>
        <tr><th>画像添付</th><td><ul>{img_html}</ul></td></tr>
        <tr><th>備考</th><td>{html.escape(c['note'] or '-')}</td></tr>
      </table>
    </div>

    <div class="card">
      <h2>最新の投稿文 (Version {c['latestVersionNo'] or 0})</h2>
      <div style="background:#f8fafc; border:1px solid var(--border); border-radius:6px; padding:16px; white-space:pre-wrap; margin-top:8px;">
{body_display}
      </div>
    </div>
    {warnings_html}
    {_edit_card(c, form)}
    {_status_panel(c, transitions, today, latest_review_result)}
    {_timeline_card(timeline)}
    """
    return _layout("コンテンツ詳細", content, "campaigns")


def render_settings(channels, target_audiences, products, msg=None, extra_html=""):
    msg_html = f'<div class="notice" style="border-color:#16a34a; background:#f0fdf4; color:#166534;">{html.escape(msg)}</div>' if msg else ""

    ch_rows = ""
    for ch in channels:
        st = '<span class="badge" style="background:#dcfce7; color:#166534;">有効</span>' if ch["isEnabled"] else '<span class="badge" style="background:#fee2e2; color:#991b1b;">停止</span>'
        metrics = ", ".join(ch["metricCodes"]) or "-"
        ch_rows += f"""
        <tr>
          <td><code>{ch['channelCode']}</code></td>
          <td>{html.escape(ch['channelName'])}</td>
          <td>{st}</td>
          <td><small>{metrics}</small></td>
        </tr>
        """

    ta_rows = ""
    for ta in target_audiences:
        st = '<span class="badge" style="background:#dcfce7; color:#166534;">有効</span>' if ta["isEnabled"] else '<span class="badge" style="background:#fee2e2; color:#991b1b;">停止</span>'
        ta_rows += f"""
        <tr>
          <td>{ta['targetAudienceId']}</td>
          <td>{html.escape(ta['name'])}</td>
          <td>{st}</td>
        </tr>
        """

    p_rows = ""
    for pr in products:
        st = '<span class="badge" style="background:#dcfce7; color:#166534;">有効</span>' if pr["isEnabled"] else '<span class="badge" style="background:#fee2e2; color:#991b1b;">停止</span>'
        p_rows += f"""
        <tr>
          <td>{pr['productId']}</td>
          <td>{html.escape(pr['name'])}</td>
          <td>{st}</td>
        </tr>
        """

    content = f"""
    <h1>設定・マスタ管理</h1>
    {msg_html}

    <div class="card">
      <h2>チャネルマスタ</h2>
      <table>
        <thead>
          <tr><th>コード</th><th>名称</th><th>状態</th><th>適用指標</th></tr>
        </thead>
        <tbody>{ch_rows}</tbody>
      </table>
    </div>

    <div class="grid">
      <div class="card">
        <h2>対象者マスタ</h2>
        <form method="POST" action="/ui/target-audiences" style="display:flex; gap:8px; margin-bottom:12px;">
          <input type="text" name="name" placeholder="新しい対象者名称" required style="flex:1;">
          <button type="submit" class="btn btn-primary btn-sm">追加</button>
        </form>
        <table>
          <thead>
            <tr><th>ID</th><th>名称</th><th>状態</th></tr>
          </thead>
          <tbody>{ta_rows}</tbody>
        </table>
      </div>

      <div class="card">
        <h2>製品・サービスマスタ</h2>
        <form method="POST" action="/ui/products" style="display:flex; gap:8px; margin-bottom:12px;">
          <input type="text" name="name" placeholder="新しい製品名称" required style="flex:1;">
          <button type="submit" class="btn btn-primary btn-sm">追加</button>
        </form>
        <table>
          <thead>
            <tr><th>ID</th><th>名称</th><th>状態</th></tr>
          </thead>
          <tbody>{p_rows}</tbody>
        </table>
      </div>
    </div>
    {extra_html}
    """
    return _layout("マスタ設定", content, "settings")
