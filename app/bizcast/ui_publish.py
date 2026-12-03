"""SCN-08 公開・実績（docs/04 §10）。A 公開記録、B 実績、C 振り返り。

- 実績は追記のみ。編集・削除の操作は出さない（PR-41）
- 指標の入力欄はチャネルに適用されるものだけ（OI-13）
- 記録者の表示は単独利用のため出さない（§0.3）
"""
import html

from .ui import _ORIGIN_LABEL, _STATUS_BADGE, _error_panel, _layout

_METRIC_LABEL = {
    "LIKE": "いいね数", "COMMENT": "コメント数", "SHARE": "シェア数", "CLICK": "クリック数",
    "IMPRESSION": "インプレッション", "EMAIL_OPEN": "メール開封数", "CTA_CLICK": "CTAクリック数", "OTHER": "その他",
}


def _e(v):
    return html.escape("" if v is None else str(v))


def _section_a(c, today, latest_version, form):
    cid = c["contentId"]
    status = c["status"]
    ver = f"版{latest_version['versionNo']}（最新）" if latest_version else "版なし"
    if status == "SCHEDULED":
        return f"""
      <h2>A. 公開を記録する</h2>
      <form method="POST" action="/ui/contents/{cid}/publish">
        <input type="hidden" name="expectedCurrentStatus" value="SCHEDULED">
        <div class="grid">
          <div class="form-group"><label>公開日 <span class="badge badge-req">[必須]</span></label>
            <input type="date" name="publishedDate" value="{_e(form.get('publishedDate', today))}" max="{_e(today)}" required>
            <div class="notice">今日以前の日付のみ保存できます。</div></div>
          <div class="form-group"><label>公開URL <span class="badge badge-req">[必須]</span></label>
            <input type="text" name="publishedUrl" value="{_e(form.get('publishedUrl'))}" placeholder="https://..." required>
            <div class="notice">掲載URL（投稿文中のリンク）とは別のURLです。</div>
            <div class="notice-security">※ トークン付きURLは入力しないでください</div></div>
        </div>
        <div class="notice">公開時点の文面: {_e(ver)}。公開後に文面を変更すると新しい版になり、公開時点の文面は過去版に残ります。</div>
        <button type="submit" class="btn btn-primary">公開済みにする</button>
      </form>"""
    if status == "PUBLISHED":
        return f"""
      <h2>A. 公開記録</h2>
      <div>公開日: <strong>{_e(c['publishedDate'])}</strong> / 公開URL: <strong>{_e(c['publishedUrl'])}</strong></div>
      <form method="POST" action="/ui/contents/{cid}/published-info" style="margin-top:12px;">
        <div class="notice">訂正できます。訂正は変更履歴に残ります。</div>
        <div class="grid">
          <div class="form-group"><label>公開日 <span class="badge badge-req">[必須]</span></label>
            <input type="date" name="publishedDate" value="{_e(form.get('publishedDate', c['publishedDate']))}" max="{_e(today)}" required></div>
          <div class="form-group"><label>公開URL <span class="badge badge-req">[必須]</span></label>
            <input type="text" name="publishedUrl" value="{_e(form.get('publishedUrl', c['publishedUrl']))}" required></div>
        </div>
        <button type="submit" class="btn btn-secondary">訂正する</button>
      </form>
      <div class="notice" style="margin-top:12px;">誤って公開済みにしたときの取り消し（→ Scheduled）は、コンテンツ詳細から理由を添えて行います。</div>"""
    return ('<h2>A. 公開を記録する</h2>'
            '<div class="notice">公開記録は Scheduled にしてから行えます。</div>')


def _perf_table(perf, metrics):
    head = "".join(f"<th>{_e(_METRIC_LABEL[m])}</th>" for m in metrics)
    rows = ""
    for p in perf:
        by = {v["metricCode"]: v for v in p["values"]}
        cells = ""
        for m in metrics:
            v = by.get(m)
            if v is None:
                cells += "<td>-</td>"
            else:
                label = f"{_e(v['otherMetricName'])}: " if m == "OTHER" else ""
                cells += f"<td>{label}{v['value']}</td>"
        rows += f"<tr><td>{_e(p['fetchedAt'])}</td>{cells}</tr>"
    if not rows:
        rows = f'<tr><td colspan="{len(metrics) + 1}" style="color:var(--muted);">実績はまだありません</td></tr>'
    return f"<table><thead><tr><th>取得日時（UTC）</th>{head}</tr></thead><tbody>{rows}</tbody></table>"


def _section_b(c, perf_data, form):
    cid = c["contentId"]
    metrics = perf_data["applicableMetricCodes"]
    table = _perf_table(perf_data["performances"], metrics)
    if c["status"] != "PUBLISHED":
        return f'<h2>B. 実績</h2><div class="notice">公開後（Published）に入力できます。</div>{table}'
    inputs = ""
    for m in metrics:
        extra = ""
        if m == "OTHER":
            extra = (f'<input type="text" name="otherMetricName" value="{_e(form.get("otherMetricName"))}"'
                     ' placeholder="指標名（必須）">')
        inputs += (f'<div class="form-group"><label>{_e(_METRIC_LABEL[m])} <span class="badge badge-opt">[任意]</span></label>'
                   f'<input type="number" name="metric_{m}" min="0" step="1" value="{_e(form.get("metric_" + m))}">{extra}</div>')
    return f"""
      <h2>B. 実績の追加</h2>
      <form method="POST" action="/ui/contents/{cid}/performances">
        <div class="form-group"><label>取得日時 <span class="badge badge-opt">[空欄なら現在日時]</span></label>
          <input type="datetime-local" name="fetchedAt" value="{_e(form.get('fetchedAt'))}"></div>
        <div class="grid">{inputs}</div>
        <div class="notice">このチャネルで取得できる指標だけを表示しています。1件も入力のない取得回は保存できません。</div>
        <div class="notice">記録は追記のみで、編集・削除できません（誤りは新しい取得回で補います）。</div>
        <button type="submit" class="btn btn-primary">実績を追加</button>
      </form>
      <h2 style="margin-top:16px;">履歴</h2>
      {table}"""


def _section_c(c, form):
    if c["status"] != "PUBLISHED":
        return '<h2>C. 振り返り</h2><div class="notice">公開後に入力できます。</div>'
    return f"""
      <h2>C. 振り返り</h2>
      <form method="POST" action="/ui/contents/{c['contentId']}/reflection">
        <div class="form-group"><label>振り返りコメント <span class="badge badge-opt">[任意]</span></label>
          <textarea name="reflectionComment">{_e(form.get('reflectionComment', c['reflectionComment']))}</textarea>
          <div class="notice-security">※ パスワード・APIキー・トークン付きURLは入力しないでください</div></div>
        <div class="notice">上書きで更新します。変更は変更履歴に残ります。</div>
        <button type="submit" class="btn btn-secondary">振り返りを保存</button>
      </form>"""


def render_publish(c, camp_title, perf_data, latest_version, today, error=None, form=None):
    form = form or {}
    cid = c["contentId"]
    title = c["contentTitle"] or f"{camp_title} - {c['channelName']}"
    if latest_version:
        origin = _ORIGIN_LABEL.get(latest_version["origin"], latest_version["origin"])
        latest = f"版{latest_version['versionNo']}（{origin}）"
    else:
        latest = "なし"
    content = f"""
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
      <h1>公開・実績</h1>
      <a href="/ui/contents/{cid}" class="btn btn-secondary">コンテンツ詳細へ戻る</a>
    </div>
    {_error_panel(error)}
    <div class="card"><h2>{_e(title)} {_STATUS_BADGE.get(c['status'], '')}</h2>
      <div style="font-size:0.85rem; color:var(--muted);">最新版: {_e(latest)}</div></div>
    <div class="card">{_section_a(c, today, latest_version, form)}</div>
    <div class="card">{_section_b(c, perf_data, form)}</div>
    <div class="card">{_section_c(c, form)}</div>
    """
    return _layout("公開・実績", content, "campaigns")
