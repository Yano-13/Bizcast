"""SCN-04 Review 画面（docs/04 §5）。

- 7観点は任意・初期は「選択なし」。「すべてOK」ボタンは置かない（Q-24）
- 記録の編集・削除の操作は出さない（PR-38、RR-08）。記録者は単独利用のため出さない（§0.3）
"""
import html

from .review import CHECK_CODES
from .ui import (
    _ORIGIN_LABEL,
    _RESULT_LABEL,
    _STATUS_BADGE,
    _TRANSITION_LABEL,
    _error_panel,
    _layout,
)

_CHECK_LABEL = {
    "TARGET_AUDIENCE": "対象者が明確か",
    "CTA": "CTAが明確か",
    "DATE": "日付や期限が正しく記載されているか",
    "URL": "URLが設定されているか",
    "REQUIRED_INFO": "必須情報が含まれているか",
    "CHANNEL_FIT": "チャネルに適した長さ・トーンか",
    "OUTDATED": "古い情報・期限切れ情報が含まれていないか",
}
_CHECK_RESULT_LABEL = {"OK": "OK", "NG": "NG", "NOT_CHECKED": "未確認"}


def _e(v):
    return html.escape("" if v is None else str(v))


def _basis(code, c, camp, channel_note, body):
    """確認の拠り所（docs/04 §5.3）。"""
    if code == "TARGET_AUDIENCE":
        names = [t["name"] for t in camp["targetAudiences"]] + ([camp["targetAudienceText"]] if camp["targetAudienceText"] else [])
        return " / ".join(names)
    if code == "CTA":
        return c["cta"]
    if code == "DATE":
        return f"投稿予定日 {c['scheduledDate'] or '-'} / 期間 {camp['startDate'] or '-'}〜{camp['endDate'] or '-'} / 有効期限 {c['expiresAt'] or '-'}"
    if code == "URL":
        return c["postingUrl"] or "未設定"
    if code == "REQUIRED_INFO":
        return f"必須情報: {camp['requiredInfo'] or '-'} / 使用禁止表現: {camp['avoidExpressions'] or '-'}"
    if code == "CHANNEL_FIT":
        return f"目安: {channel_note or '-'} / トーン: {camp['tone'] or '-'} / 文字数 {len(body or '')}"
    return f"有効期限 {c['expiresAt'] or '-'} / キャンペーン終了日 {camp['endDate'] or '-'}"  # OUTDATED


def _review_rows(reviews):
    rows = ""
    for r in reviews:
        counts = {"OK": 0, "NG": 0, "NOT_CHECKED": 0}
        for ch in r["checks"]:
            counts[ch["checkResult"]] += 1
        summary = f"OK {counts['OK']} / NG {counts['NG']} / 未確認 {counts['NOT_CHECKED']}"
        ver = f"版{r['targetVersionNo']}" + ("" if r["isTargetLatest"] else "（古い版）")  # RR-05
        latest = ' <span class="badge badge-status">最新</span>' if r["isLatest"] else ""  # RR-08
        detail = "".join(
            f"<li>{_e(_CHECK_LABEL[ch['checkCode']])}: {_e(_CHECK_RESULT_LABEL[ch['checkResult']])}"
            + (f"（{_e(ch['note'])}）" if ch["note"] else "") + "</li>" for ch in r["checks"])
        rows += (
            f"<tr><td>{_e(r['reviewedAt'])}{latest}</td><td>{ver}</td>"
            f"<td>{_e(_RESULT_LABEL.get(r['result'], '—'))}</td>"
            f"<td>{_e(r['comment'])}</td><td>{_e(r['revisionNote'])}</td><td>{summary}"
            f"{'<ul>' + detail + '</ul>' if detail else ''}</td></tr>")
    return rows or '<tr><td colspan="6" style="color:var(--muted);">レビューはまだありません</td></tr>'


def render_review(c, camp, channel_note, version, versions, reviews, transitions=(),
                  error=None, form=None, latest_review_result=None):
    """version: 対象版（None のとき版なし）。form: 再表示用の入力値（422 時）。"""
    cid = c["contentId"]
    form = form or {}
    title = c["contentTitle"] or f"{camp['campaignTitle']} - {c['channelName']}"

    if version is None:
        body_html = ('<div class="notice">投稿文の版がありません。先に文面を保存してください（Reviewは対象版が必要です）。</div>'
                     f'<a href="/ui/contents/{cid}/edit" class="btn btn-primary">文面を編集</a>')
        target_input = ""
    else:
        stale = "" if version["isLatest"] else '<div class="notice">最新版ではありません。</div>'  # RR-05
        opts = "".join(
            f'<option value="{v["versionId"]}"{" selected" if v["versionId"] == version["versionId"] else ""}>'
            f'版{v["versionNo"]}{"（最新）" if v["isLatest"] else ""}</option>' for v in versions)
        body_html = (
            f'<form method="GET" action="/ui/contents/{cid}/review" style="margin-bottom:8px;">'
            f'<label>対象版 <select name="versionId">{opts}</select></label> '
            '<button type="submit" class="btn btn-secondary btn-sm">切り替え</button></form>'
            f'{stale}'
            f'<div style="font-size:0.85rem; color:var(--muted);">版{version["versionNo"]} / '
            f'{_e(_ORIGIN_LABEL.get(version["origin"], version["origin"]))} / {_e(version["savedAt"])}</div>'
            f'<div style="white-space:pre-wrap; background:#f8fafc; border:1px solid var(--border);'
            f' border-radius:6px; padding:12px; margin-top:6px;">{_e(version["body"])}</div>')
        target_input = f'<input type="hidden" name="targetVersionId" value="{version["versionId"]}">'

    checks = form.get("checks", {})
    check_rows = ""
    for code in CHECK_CODES:
        sel = checks.get(code, {}).get("checkResult", "")
        note = checks.get(code, {}).get("note", "")
        radios = "".join(
            f'<label class="checkbox-label"><input type="radio" name="check_{code}" value="{val}"'
            f'{" checked" if sel == val else ""}> {label}</label>'
            for val, label in (("", "選択なし"), ("OK", "OK"), ("NG", "NG"), ("NOT_CHECKED", "未確認")))
        warn = ('<div class="notice-security">※ NGにすると、警告④（古い情報の可能性）の対象になります</div>'
                if code == "OUTDATED" else "")
        check_rows += (
            f'<div class="form-group" style="border-top:1px solid var(--border); padding-top:8px;">'
            f'<strong>{_e(_CHECK_LABEL[code])}</strong>'
            f'<div style="font-size:0.85rem; color:var(--muted);">拠り所: {_e(_basis(code, c, camp, channel_note, c["latestBody"]))}</div>'
            f'<div class="checkbox-group">{radios}</div>'
            f'<input type="text" name="note_{code}" value="{_e(note)}" placeholder="補足（任意）">{warn}</div>')

    result_radios = "".join(
        f'<label class="checkbox-label"><input type="radio" name="result" value="{val}"'
        f'{" checked" if form.get("result", "") == val else ""}> {label}</label>'
        for val, label in (("", "選択なし"), ("APPROVED", "承認"), ("REVISION_REQUESTED", "修正依頼")))

    next_ops = "".join(
        f'<li>{_e(_TRANSITION_LABEL.get((c["status"], t), t))}（→ {_e(t)}）</li>' for t in transitions)
    propose = ""
    if c["status"] == "CONTENT_REVIEW" and latest_review_result == "REVISION_REQUESTED":  # RR-04（自動では差し戻さない）
        propose = '<div class="notice">最新のレビューは修正依頼です。差し戻しますか？（自動では差し戻されません）</div>'
    next_html = (f'<div class="card"><h2>次の操作</h2>{propose}<ul>{next_ops}</ul>'
                 f'<a href="/ui/contents/{cid}" class="btn btn-secondary">Status変更へ</a></div>'
                 if transitions else "")

    form_html = ""
    if version is not None:
        form_html = f"""
      <form method="POST" action="/ui/contents/{cid}/reviews">
        {target_input}
        <h2>チェックリスト（すべて任意）</h2>
        {check_rows}
        <div class="form-group"><label>コメント <span class="badge badge-opt">[任意]</span></label>
          <textarea name="comment">{_e(form.get("comment"))}</textarea></div>
        <div class="form-group"><label>修正内容 <span class="badge badge-opt">[任意]</span></label>
          <textarea name="revisionNote">{_e(form.get("revisionNote"))}</textarea>
          <div class="notice">Reviewerが行った・求めた修正の内容を文章で残します。差分は自動入力されません。</div></div>
        <div class="form-group"><label>結果 <span class="badge badge-opt">[任意]</span></label>
          <div class="checkbox-group">{result_radios}</div></div>
        <div class="notice-security">※ パスワード・APIキー・トークン付きURLは入力しないでください</div>
        <div class="notice">保存してもStatusは変わりません。記録は追記のみで、編集・削除できません（訂正は新しいレビューを追加）。</div>
        <button type="submit" class="btn btn-primary">Reviewを保存</button>
      </form>"""

    content = f"""
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
      <h1>Review</h1>
      <a href="/ui/contents/{cid}" class="btn btn-secondary">コンテンツ詳細へ戻る</a>
    </div>
    {_error_panel(error)}
    <div class="card">
      <h2>{_e(title)} {_STATUS_BADGE.get(c["status"], "")}</h2>
      <div style="font-size:0.85rem; color:var(--muted);">レビュー期限: {_e(c["reviewDueDate"] or "未設定")}（表示のみ）</div>
      {body_html}
    </div>
    <div class="card">{form_html}</div>
    {next_html}
    <div class="card">
      <h2>過去のレビュー</h2>
      <table>
        <thead><tr><th>日時（UTC）</th><th>対象版</th><th>結果</th><th>コメント</th><th>修正内容</th><th>観点</th></tr></thead>
        <tbody>{_review_rows(reviews)}</tbody>
      </table>
    </div>
    """
    return _layout("Review", content, "campaigns")
