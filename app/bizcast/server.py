"""HTTP 基盤（V-08、D-04、D-07、P1〜P3・P6 EP 全件と画面）。127.0.0.1 のみで待ち受ける。

- ルートは雛形で登録し、ログにはルート雛形だけを出す（URL・ID・本文は出さない）
- リクエストごとに DB 接続を開く（D-07）。実行者はサーバが決める（AZ-03）
- エラーは docs/06 §0.3 の形式。想定外は 500 の一般文言のみ
- 書き込みは同一オリジンを要求する（DNS リバインディング・他サイトからの送信を防ぐ）
"""
import datetime as dt
import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import (
    alerts,
    authz,
    draft,
    lifecycle,
    performance,
    review,
    search_reuse,
    service,
    ui,
    ui_calendar,
    ui_home,
    ui_publish,
    ui_review,
    ui_search,
)
from .clock import Clock
from .config import LOOPBACK
from .db import connect
from .errors import AppError, validation_error

MAX_BODY = 1_000_000
MAX_LIMIT = 100
DEFAULT_LIMIT = 20
_PARAM = re.compile(r"\{\w+\}")
_ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


class Router:
    def __init__(self):
        self._routes = []  # (method, template, regex, handler)

    def add(self, method, template, handler):
        parts = re.split(r"(\{\w+\})", template)
        rx_parts = []
        for p in parts:
            if _PARAM.fullmatch(p):
                param_name = p[1:-1]
                rx_parts.append(f"(?P<{param_name}>[A-Za-z0-9_\\-]{{1,64}})")
            else:
                rx_parts.append(re.escape(p))
        rx = "".join(rx_parts)
        self._routes.append((method, template, re.compile(rx), handler))

    def match(self, method, path):
        """(handler, template, params)。パスは合うがメソッドが違う場合は 400（docs/06 に 405 の定義はない）。"""
        path_hit = False
        for m, tpl, rx, h in self._routes:
            mo = rx.fullmatch(path)
            if mo:
                path_hit = True
                if m == method:
                    params = {}
                    for k, v in mo.groupdict().items():
                        params[k] = int(v) if v.isdigit() else v
                    return h, tpl, params
        if path_hit:
            raise AppError(400, "METHOD_NOT_ALLOWED")
        raise AppError(404, "NOT_FOUND")


class Ctx:
    def __init__(self, db, actor, clock, params, query, body, log):
        self.db = db
        self.actor = actor
        self.clock = clock
        self.params = params
        self.query = query
        self.body = body or {}
        self.log = log

    def require(self, action, target=None):
        authz.require(self.db, self.actor, action, target, self.log)

    def paging(self):
        """docs/06 §0.4: limit 既定20・上限100、offset 既定0。範囲外は 400。"""
        def num(name, default, lo, hi):
            vals = self.query.get(name)
            if not vals:
                return default
            if len(vals) != 1 or not re.fullmatch(r"\d{1,9}", vals[0]) or not lo <= int(vals[0]) <= hi:
                raise AppError(400, "INVALID_PARAMETER", [{"field": name, "reason": "OUT_OF_RANGE"}])
            return int(vals[0])
        return num("limit", DEFAULT_LIMIT, 1, MAX_LIMIT), num("offset", 0, 0, 10**9)


def ok(data, meta=None, status=200):
    out = {"data": data}
    if meta is not None:
        out["meta"] = meta
    return status, out


def html_response(html_str, status=200):
    return status, ("html", html_str)


def redirect(location, status=303):
    return status, ("redirect", location)


# =====================================================================
# API / UI ルーティング構築
# =====================================================================

def build_router():
    """最小ルーター（ヘルスチェックのみ）。"""
    r = Router()
    r.add("GET", "/health", lambda ctx: ok({"ok": True}))
    return r


def build_app_router(clock=None):
    """P1・P2 EP 全件と画面を含むルーター。"""
    clock = clock or Clock()
    r = build_router()
    drafts = draft.DraftStore()  # 新規Briefの下書き。プロセスのメモリだけ（アプリ終了で消える）

    # ---- P1 マスタ系 (EP-50〜EP-58) ----
    r.add("GET", "/channels", lambda ctx: ok(
        service.list_channels(ctx.db, include_disabled="true" in ctx.query.get("includeDisabled", []))
    ))
    r.add("POST", "/channels", lambda ctx: ok(
        service.create_channel(
            ctx.db,
            ctx.body.get("channelCode"),
            ctx.body.get("channelName"),
            ctx.body.get("guidelineNote"),
            ctx.body.get("metricCodes"),
        ),
        status=201,
    ))
    r.add("PATCH", "/channels/{channelCode}", lambda ctx: ok(
        service.update_channel(
            ctx.db,
            ctx.params["channelCode"],
            ctx.body.get("channelName"),
            ctx.body.get("guidelineNote"),
            ctx.body.get("metricCodes"),
            ctx.body.get("isEnabled"),
        )
    ))

    r.add("GET", "/target-audiences", lambda ctx: ok(service.list_target_audiences(ctx.db)))
    r.add("POST", "/target-audiences", lambda ctx: ok(
        service.create_target_audience(ctx.db, ctx.body.get("name")),
        status=201,
    ))
    r.add("PATCH", "/target-audiences/{targetAudienceId}", lambda ctx: ok(
        service.update_target_audience(
            ctx.db,
            ctx.params["targetAudienceId"],
            ctx.body.get("name"),
            ctx.body.get("isEnabled"),
        )
    ))

    r.add("GET", "/products", lambda ctx: ok(service.list_products(ctx.db)))
    r.add("POST", "/products", lambda ctx: ok(
        service.create_product(ctx.db, ctx.body.get("name")),
        status=201,
    ))
    r.add("PATCH", "/products/{productId}", lambda ctx: ok(
        service.update_product(
            ctx.db,
            ctx.params["productId"],
            ctx.body.get("name"),
            ctx.body.get("isEnabled"),
        )
    ))

    # ---- P1 Campaign・Brief (EP-01〜EP-06) ----
    r.add("POST", "/campaigns", lambda ctx: ok(
        service.create_campaign(ctx.db, ctx.actor, ctx.clock, ctx.body),
        status=201,
    ))

    def _handle_list_campaigns(ctx):
        limit, offset = ctx.paging()
        items, meta = service.list_campaigns(ctx.db, ctx.actor, limit=limit, offset=offset)
        return ok(items, meta=meta)

    r.add("GET", "/campaigns", _handle_list_campaigns)
    r.add("GET", "/campaigns/{campaignId}", lambda ctx: ok(
        service.get_campaign(ctx.db, ctx.actor, ctx.params["campaignId"])
    ))
    r.add("PATCH", "/campaigns/{campaignId}", lambda ctx: ok(
        service.update_campaign(ctx.db, ctx.actor, ctx.clock, ctx.params["campaignId"], ctx.body)
    ))
    r.add("POST", "/campaigns/{campaignId}/contents", lambda ctx: ok(
        service.add_content_to_campaign(ctx.db, ctx.actor, ctx.clock, ctx.params["campaignId"], ctx.body),
        status=201,
    ))
    r.add("GET", "/campaigns/{campaignId}/contents", lambda ctx: ok(
        service.list_campaign_contents(ctx.db, ctx.actor, ctx.params["campaignId"])
    ))

    # ---- P1 添付 (EP-07, EP-08) ----
    r.add("POST", "/attachments", lambda ctx: ok(
        service.add_attachment(ctx.db, ctx.actor, ctx.clock, ctx.body),
        status=201,
    ))
    r.add("DELETE", "/attachments/{attachmentId}", lambda ctx: ok(
        service.delete_attachment(ctx.db, ctx.actor, ctx.params["attachmentId"])
    ))

    # ---- P1 Content (EP-10, EP-11, EP-12) ----
    r.add("GET", "/contents/{contentId}", lambda ctx: ok(
        service.get_content(ctx.db, ctx.actor, ctx.params["contentId"], ctx.clock)
    ))
    r.add("PATCH", "/contents/{contentId}", lambda ctx: ok(
        service.update_content(ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.body)
    ))
    r.add("DELETE", "/contents/{contentId}", lambda ctx: ok(
        service.delete_content(ctx.db, ctx.actor, ctx.params["contentId"])
    ))

    # ---- P2 版・Status・履歴 (EP-13〜EP-18) ----
    def _version_id_param(ctx):
        vals = ctx.query.get("versionId")
        if not vals:
            return None
        if len(vals) != 1 or not re.fullmatch(r"\d{1,9}", vals[0]):
            raise AppError(400, "INVALID_PARAMETER", [{"field": "versionId", "reason": "INVALID"}])
        return int(vals[0])

    r.add("POST", "/contents/{contentId}/versions", lambda ctx: ok(
        lifecycle.save_version(ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.body, ctx.log),
        status=201,
    ))
    r.add("GET", "/contents/{contentId}/versions", lambda ctx: ok(
        lifecycle.list_versions(ctx.db, ctx.actor, ctx.params["contentId"], _version_id_param(ctx))
    ))
    r.add("PUT", "/contents/{contentId}/latest-version", lambda ctx: ok(
        lifecycle.restore_version(ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.body, ctx.log)
    ))
    r.add("POST", "/contents/{contentId}/status-transitions", lambda ctx: ok(
        lifecycle.change_status(ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.body, ctx.log)
    ))

    def _handle_status_history(ctx):
        limit, offset = ctx.paging()
        items, meta = lifecycle.list_status_history(ctx.db, ctx.actor, ctx.params["contentId"], limit, offset)
        return ok(items, meta=meta)

    def _handle_change_log(ctx):
        limit, offset = ctx.paging()
        names = ctx.query.get("fieldName")
        if names and (len(names) != 1 or not re.fullmatch(r"[a-z_]{1,64}", names[0])):
            raise AppError(400, "INVALID_PARAMETER", [{"field": "fieldName", "reason": "INVALID"}])
        items, meta = lifecycle.list_change_log(
            ctx.db, ctx.actor, ctx.params["contentId"], names[0] if names else None, limit, offset)
        return ok(items, meta=meta)

    r.add("GET", "/contents/{contentId}/status-transitions", _handle_status_history)
    r.add("GET", "/contents/{contentId}/change-log", _handle_change_log)

    # ---- P3 Review・Reviewer (EP-20〜EP-24) ----
    r.add("POST", "/contents/{contentId}/reviews", lambda ctx: ok(
        review.record_review(ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.body, ctx.log),
        status=201,
    ))

    def _handle_list_reviews(ctx):
        limit, offset = ctx.paging()
        items, meta = review.list_reviews(ctx.db, ctx.actor, ctx.params["contentId"], limit, offset)
        return ok(items, meta=meta)

    def _handle_add_reviewer(ctx):
        data, created = review.add_reviewer(
            ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.body, ctx.log)
        return ok(data, status=201 if created else 200)

    r.add("GET", "/contents/{contentId}/reviews", _handle_list_reviews)
    r.add("POST", "/contents/{contentId}/reviewers", _handle_add_reviewer)
    r.add("DELETE", "/contents/{contentId}/reviewers/{userId}", lambda ctx: ok(
        review.remove_reviewer(ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.params["userId"], ctx.log)
    ))
    r.add("GET", "/contents/{contentId}/reviewers", lambda ctx: ok(
        review.list_reviewers(ctx.db, ctx.actor, ctx.params["contentId"])
    ))

    # ---- P6 実績 (EP-45, EP-46) ----
    r.add("POST", "/contents/{contentId}/performances", lambda ctx: ok(
        performance.add_performance(ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.body, ctx.log),
        status=201,
    ))

    def _handle_list_performances(ctx):
        limit, offset = ctx.paging()
        data, meta = performance.list_performances(ctx.db, ctx.actor, ctx.params["contentId"], limit, offset)
        return ok(data, meta=meta)

    r.add("GET", "/contents/{contentId}/performances", _handle_list_performances)

    # ---- P4 警告・設定値 (EP-25〜EP-27, EP-59, EP-60) ----
    def _warning_query(ctx):
        codes = ctx.query.get("warningCode", [])
        if any(c not in alerts.WARNING_ORDER for c in codes):
            raise AppError(400, "INVALID_PARAMETER", [{"field": "warningCode", "reason": "INVALID"}])
        flags = {}
        for name, allowed in (("includeAcknowledged", ("true", "false")), ("scope", ("mine", "all"))):
            vals = ctx.query.get(name)
            if vals and (len(vals) != 1 or vals[0] not in allowed):
                raise AppError(400, "INVALID_PARAMETER", [{"field": name, "reason": "INVALID"}])
            flags[name] = vals[0] if vals else None
        return codes, flags["includeAcknowledged"] == "true"

    def _handle_list_warnings(ctx):
        limit, offset = ctx.paging()
        codes, include = _warning_query(ctx)
        data, meta = alerts.list_warnings(ctx.db, ctx.actor, ctx.clock, codes, include, limit, offset, ctx.log)
        return ok(data, meta=meta)

    r.add("GET", "/warnings", _handle_list_warnings)
    r.add("GET", "/contents/{contentId}/warnings", lambda ctx: ok(
        alerts.content_warnings(ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.log)
    ))
    r.add("PUT", "/contents/{contentId}/warnings/{warningCode}/acknowledgement", lambda ctx: ok(
        alerts.acknowledge(ctx.db, ctx.actor, ctx.clock, ctx.params["contentId"], ctx.params["warningCode"], ctx.log)
    ))
    r.add("GET", "/settings", lambda ctx: ok(alerts.get_settings(ctx.db, ctx.actor, ctx.log)))
    r.add("PATCH", "/settings", lambda ctx: ok(alerts.update_settings(ctx.db, ctx.actor, ctx.body, ctx.log)))

    # ---- P5 カレンダー・検索・複製 (EP-29, EP-35, EP-40, EP-41) ----
    def _handle_calendar(ctx):
        params = {}
        for k in ("from", "to", "campaignId", "ownerUserId", "withWarningOnly", "excludeInactive", "unscheduledOnly"):
            vals = ctx.query.get(k)
            if vals:
                params[k] = vals[0]
        st = ctx.query.get("statusIn")
        if st:
            params["statusIn"] = st[0] if len(st) == 1 else st
        ch = ctx.query.get("channelCodes")
        if ch:
            params["channelCodes"] = ch[0] if len(ch) == 1 else ch
        data = search_reuse.list_calendar_contents(ctx.db, ctx.actor, ctx.clock, params)
        return ok(data)

    r.add("GET", "/calendar", _handle_calendar)

    def _handle_search(ctx):
        limit, offset = ctx.paging()
        params = {}
        for k in (
            "targetAudienceText", "productServiceText", "campaignTitle",
            "periodType", "periodFrom", "periodTo", "keyword",
            "isActive", "hasWarning", "sortBy", "order",
        ):
            vals = ctx.query.get(k)
            if vals:
                params[k] = vals[0]
        for list_k in ("targetAudienceIds", "productIds", "channelCodes", "ownerUserIds", "statusIn"):
            vals = ctx.query.get(list_k)
            if vals:
                params[list_k] = vals[0] if len(vals) == 1 else vals
        items, meta = search_reuse.search_contents(ctx.db, ctx.actor, ctx.clock, params, limit, offset)
        return ok(items, meta=meta)

    r.add("GET", "/search", _handle_search)

    def _handle_copy_draft_campaign(ctx):
        cid = ctx.params["campaignId"]
        c_ids = ctx.query.get("contentIds")
        c_ids_val = c_ids[0] if c_ids else None
        data = search_reuse.copy_draft_campaign(ctx.db, ctx.actor, cid, c_ids_val)
        return ok(data)

    r.add("GET", "/campaigns/{campaignId}/copy-draft", _handle_copy_draft_campaign)
    r.add("GET", "/contents/{contentId}/copy-draft", lambda ctx: ok(
        search_reuse.copy_draft_content(ctx.db, ctx.actor, ctx.params["contentId"])
    ))

    # ---- UI 画面 (SCN-01, SCN-02, SCN-09, SCN-11, SCN-06, SCN-03 [P2], SCN-05 [P5], SCN-07 [P5]) ----

    def _ui_home(ctx):
        codes, include = _warning_query(ctx)
        data, _ = alerts.list_warnings(ctx.db, ctx.actor, ctx.clock, codes, include, MAX_LIMIT, 0, ctx.log)
        summary = alerts.home_summary(ctx.db, ctx.actor, ctx.clock)
        return html_response(ui_home.render_home(data, summary, codes, include))

    r.add("GET", "/", _ui_home)
    def _ui_brief_new(ctx):
        copy_data = None
        copy_camp_id = ctx.query.get("copyCampaignId")
        copy_cont_id = ctx.query.get("copyContentId")
        if copy_camp_id and copy_camp_id[0].isdigit():
            c_id = ctx.query.get("contentId")
            c_ids = [int(c_id[0])] if c_id and c_id[0].isdigit() else None
            try:
                copy_data = search_reuse.copy_draft_campaign(ctx.db, ctx.actor, int(copy_camp_id[0]), c_ids)
            except AppError:
                pass
        elif copy_cont_id and copy_cont_id[0].isdigit():
            try:
                copy_data = search_reuse.copy_draft_content(ctx.db, ctx.actor, int(copy_cont_id[0]))
            except AppError:
                pass

        saved = drafts.get()
        form, notice_html, has_draft = None, "", False
        if saved and (copy_data is None or ctx.query.get("restoreDraft") == ["1"]):
            form, copy_data = saved, None
            notice_html = '<div class="notice">保存済みの下書きを復元しました。「下書きを破棄」で最初からやり直せます。</div>'
        elif saved:
            has_draft = True

        return html_response(
            ui.render_brief_new(
                service.list_channels(ctx.db),
                service.list_target_audiences(ctx.db),
                service.list_products(ctx.db),
                copy_data=copy_data, form=form, notice_html=notice_html, has_draft=has_draft,
            )
        )

    r.add("GET", "/ui/briefs/new", _ui_brief_new)

    def _ui_draft_put(ctx):
        drafts.put(ctx.body)
        return ok({"saved": True})

    def _ui_draft_delete(ctx):
        drafts.clear()
        return ok({"cleared": True})

    r.add("PUT", "/ui/briefs/draft", _ui_draft_put)
    r.add("DELETE", "/ui/briefs/draft", _ui_draft_delete)

    def _ui_create_brief(ctx):
        body = ctx.body
        t_ids = [int(x) for x in body.get("targetAudienceIds", []) if str(x).isdigit()]
        p_ids = [int(x) for x in body.get("productIds", []) if str(x).isdigit()]
        refs = []
        if body.get("referenceUrl"):
            refs.append({"location": body.get("referenceUrl"), "displayName": "参考資料"})

        contents = [{
            "channelCode": body.get("channelCode"),
            "cta": body.get("cta"),
            "contentTitle": body.get("contentTitle") or None,
            "postingUrl": body.get("postingUrl") or None,
            "scheduledDate": body.get("scheduledDate") or None,
            "expiresAt": body.get("expiresAt") or None,
            "initialBody": body.get("initialBody") or None,
        }]

        req_data = {
            "campaignTitle": body.get("campaignTitle"),
            "purpose": body.get("purpose"),
            "targetAudienceIds": t_ids,
            "targetAudienceText": body.get("targetAudienceText") or None,
            "productIds": p_ids,
            "productServiceText": body.get("productServiceText") or None,
            "startDate": body.get("startDate") or None,
            "endDate": body.get("endDate") or None,
            "tone": body.get("tone") or None,
            "requiredInfo": body.get("requiredInfo") or None,
            "avoidExpressions": body.get("avoidExpressions") or None,
            "note": body.get("note") or None,
            "referenceAttachments": refs,
            "contents": contents,
        }

        try:
            res = service.create_campaign(ctx.db, ctx.actor, ctx.clock, req_data)
        except AppError as e:
            return html_response(
                ui.render_brief_new(
                    service.list_channels(ctx.db),
                    service.list_target_audiences(ctx.db),
                    service.list_products(ctx.db),
                    error=e.code,
                    form=draft.sanitize(body, strict=False),  # 入力を残して再表示する
                ),
                status=422,
            )
        drafts.clear()  # 保存できたら下書きは不要
        return redirect(f"/ui/campaigns/{res['campaignId']}")

    r.add("POST", "/ui/briefs", _ui_create_brief)

    def _ui_list_campaigns(ctx):
        items, meta = service.list_campaigns(ctx.db, ctx.actor, limit=100, offset=0)
        return html_response(ui.render_campaign_list(items, meta))

    r.add("GET", "/ui/campaigns", _ui_list_campaigns)

    def _ui_campaign_detail(ctx):
        cid = ctx.params["campaignId"]
        camp = service.get_campaign(ctx.db, ctx.actor, cid)
        contents = service.list_campaign_contents(ctx.db, ctx.actor, cid)
        return html_response(ui.render_campaign_detail(camp, contents))

    r.add("GET", "/ui/campaigns/{campaignId}", _ui_campaign_detail)

    def _ui_content_detail(ctx, error=None, status=200, form=None):
        cid = ctx.params["contentId"]
        cont = service.get_content(ctx.db, ctx.actor, cid, ctx.clock)
        return html_response(ui.render_content_detail(
            cont,
            transitions=lifecycle.allowed_targets(cont["status"]),
            timeline=lifecycle.timeline(ctx.db, ctx.actor, cid),
            error=error,
            today=ctx.clock.today().isoformat(),
            latest_review_result=review.latest_review_result(ctx.db, cid),
            badges_html=ui_home.warning_badges(cont["warningCodes"]),
            warnings_html=ui_home.warning_panel(alerts.content_warnings(ctx.db, ctx.actor, ctx.clock, cid, ctx.log)),
            form=form,
        ), status=status)

    r.add("GET", "/ui/contents/{contentId}", _ui_content_detail)

    _FIELD_KEYS = ("scheduledDate", "expiresAt", "reviewDueDate", "postingUrl", "cta", "note")

    def _ui_update_fields(ctx):
        """コンテンツ詳細の日程・基本情報の編集。更新は EP-11 と同じ service.update_content を通る。"""
        cid = ctx.params["contentId"]
        form = {k: ctx.body.get(k) for k in _FIELD_KEYS if isinstance(ctx.body.get(k), str)}
        data = {k: (v if k == "cta" else (v.strip() or None)) for k, v in form.items()}
        try:
            cont = service.get_content(ctx.db, ctx.actor, cid, ctx.clock)
            if cont["status"] == "SCHEDULED" and "scheduledDate" in data and data["scheduledDate"] is None:
                raise validation_error([{"field": "scheduledDate", "reason": "REQUIRED"}])
            service.update_content(ctx.db, ctx.actor, ctx.clock, cid, data)
        except AppError as e:
            if e.status != 422:
                raise
            return _ui_content_detail(ctx, error=e, status=422, form=form)
        return redirect(f"/ui/contents/{cid}")

    r.add("POST", "/ui/contents/{contentId}/fields", _ui_update_fields)

    def _ui_ack_warning(ctx):
        cid, code = ctx.params["contentId"], ctx.params["warningCode"]
        try:
            alerts.acknowledge(ctx.db, ctx.actor, ctx.clock, cid, code, ctx.log)
        except AppError as e:
            if e.code != "WARNING_NOT_APPLICABLE":  # 条件が解消済みなら、そのまま戻す
                raise
        back = ctx.body.get("back")
        return redirect(ui_home.BACK.get(back, f"/ui/contents/{cid}") if isinstance(back, str) else f"/ui/contents/{cid}")

    r.add("POST", "/ui/contents/{contentId}/warnings/{warningCode}/ack", _ui_ack_warning)

    def _ui_content_edit(ctx, error=None, status=200, draft=None):
        cid = ctx.params["contentId"]
        cont = service.get_content(ctx.db, ctx.actor, cid, ctx.clock)
        versions = lifecycle.list_versions(ctx.db, ctx.actor, cid)
        return html_response(ui.render_content_edit(
            cont, versions, error=error, draft=draft,
            reviewed_version_no=review.reviewed_latest_version_no(ctx.db, cid),
        ), status=status)

    r.add("GET", "/ui/contents/{contentId}/edit", _ui_content_edit)

    def _ui_save_version(ctx):
        cid = ctx.params["contentId"]
        try:
            lifecycle.save_version(ctx.db, ctx.actor, ctx.clock, cid, ctx.body, ctx.log)
        except AppError as e:
            if e.status != 422:
                raise
            return _ui_content_edit(ctx, error=e, status=422, draft=ctx.body.get("body"))
        return redirect(f"/ui/contents/{cid}/edit")

    r.add("POST", "/ui/contents/{contentId}/versions", _ui_save_version)

    def _ui_restore_version(ctx):
        cid = ctx.params["contentId"]
        vid = ctx.body.get("latestVersionId")
        data = {"latestVersionId": int(vid) if isinstance(vid, str) and vid.isdigit() else None}
        try:
            lifecycle.restore_version(ctx.db, ctx.actor, ctx.clock, cid, data, ctx.log)
        except AppError as e:
            if e.status != 422:
                raise
            return _ui_content_edit(ctx, error=e, status=422)
        return redirect(f"/ui/contents/{cid}/edit")

    r.add("POST", "/ui/contents/{contentId}/latest-version", _ui_restore_version)

    def _ui_change_status(ctx):
        cid = ctx.params["contentId"]
        data = {k: ctx.body.get(k) for k in
                ("expectedCurrentStatus", "targetStatus", "reason", "publishedDate", "publishedUrl")}
        try:
            lifecycle.change_status(ctx.db, ctx.actor, ctx.clock, cid, data, ctx.log)
        except AppError as e:
            if e.status not in (409, 422):
                raise
            return _ui_content_detail(ctx, error=e, status=e.status)
        return redirect(f"/ui/contents/{cid}")

    r.add("POST", "/ui/contents/{contentId}/status", _ui_change_status)

    def _ui_review(ctx, error=None, status=200, form=None):
        cid = ctx.params["contentId"]
        cont = service.get_content(ctx.db, ctx.actor, cid, ctx.clock)
        camp = service.get_campaign(ctx.db, ctx.actor, cont["campaignId"])
        channel_note = next((ch["guidelineNote"] for ch in service.list_channels(ctx.db, include_disabled=True)
                             if ch["channelCode"] == cont["channelCode"]), None)
        versions = lifecycle.list_versions(ctx.db, ctx.actor, cid)
        vals = ctx.query.get("versionId")
        if vals:
            if len(vals) != 1 or not re.fullmatch(r"\d{1,9}", vals[0]):
                raise AppError(400, "INVALID_PARAMETER", [{"field": "versionId", "reason": "INVALID"}])
            version = lifecycle.list_versions(ctx.db, ctx.actor, cid, int(vals[0]))
        else:  # RR-05: 既定は最新版
            version = next((v for v in versions if v["isLatest"]), None)
        reviews, _ = review.list_reviews(ctx.db, ctx.actor, cid, limit=MAX_LIMIT)
        return html_response(ui_review.render_review(
            cont, camp, channel_note, version, versions, reviews,
            transitions=lifecycle.allowed_targets(cont["status"]), error=error, form=form,
            latest_review_result=review.latest_review_result(ctx.db, cid),
        ), status=status)

    r.add("GET", "/ui/contents/{contentId}/review", _ui_review)

    def _ui_record_review(ctx):
        cid = ctx.params["contentId"]
        b = ctx.body
        tv = b.get("targetVersionId")
        checks, form_checks = [], {}
        for code in review.CHECK_CODES:
            val = b.get(f"check_{code}")
            if val:  # 空は「選択なし」＝作成しない（RR-03）
                checks.append({"checkCode": code, "checkResult": val, "note": b.get(f"note_{code}")})
                form_checks[code] = {"checkResult": val, "note": b.get(f"note_{code}") or ""}
        data = {
            "targetVersionId": int(tv) if isinstance(tv, str) and tv.isdigit() else tv,
            "comment": b.get("comment"), "revisionNote": b.get("revisionNote"),
            "result": b.get("result"), "checks": checks,
        }
        try:
            review.record_review(ctx.db, ctx.actor, ctx.clock, cid, data, ctx.log)
        except AppError as e:
            if e.status != 422:
                raise
            form = {"comment": b.get("comment"), "revisionNote": b.get("revisionNote"),
                    "result": b.get("result") or "", "checks": form_checks}
            return _ui_review(ctx, error=e, status=422, form=form)
        return redirect(f"/ui/contents/{cid}/review")

    r.add("POST", "/ui/contents/{contentId}/reviews", _ui_record_review)

    def _ui_publish(ctx, error=None, status=200, form=None):
        cid = ctx.params["contentId"]
        cont = service.get_content(ctx.db, ctx.actor, cid, ctx.clock)
        camp = service.get_campaign(ctx.db, ctx.actor, cont["campaignId"])
        perf, _ = performance.list_performances(ctx.db, ctx.actor, cid, limit=MAX_LIMIT)
        versions = lifecycle.list_versions(ctx.db, ctx.actor, cid)
        latest = next((v for v in versions if v["isLatest"]), None)
        return html_response(ui_publish.render_publish(
            cont, camp["campaignTitle"], perf, latest, ctx.clock.today().isoformat(), error=error, form=form,
        ), status=status)

    r.add("GET", "/ui/contents/{contentId}/publish", _ui_publish)

    def _ui_publish_action(run):
        """POST の共通処理。422・409 は SCN-08 に入力を残して再表示する。"""
        def handler(ctx):
            cid = ctx.params["contentId"]
            try:
                run(ctx, cid)
            except AppError as e:
                if e.status not in (409, 422):
                    raise
                form = {k: v for k, v in ctx.body.items() if isinstance(v, str)}
                return _ui_publish(ctx, error=e, status=e.status, form=form)
            return redirect(f"/ui/contents/{cid}/publish")
        return handler

    def _do_publish(ctx, cid):  # SR-05
        data = {"expectedCurrentStatus": "SCHEDULED", "targetStatus": "PUBLISHED",
                "publishedDate": ctx.body.get("publishedDate"), "publishedUrl": ctx.body.get("publishedUrl")}
        lifecycle.change_status(ctx.db, ctx.actor, ctx.clock, cid, data, ctx.log)

    def _do_correct(ctx, cid):  # SR-30
        data = {"publishedDate": ctx.body.get("publishedDate"), "publishedUrl": ctx.body.get("publishedUrl")}
        service.update_content(ctx.db, ctx.actor, ctx.clock, cid, data)

    def _do_reflection(ctx, cid):  # SR-31
        service.update_content(ctx.db, ctx.actor, ctx.clock, cid, {"reflectionComment": ctx.body.get("reflectionComment")})

    def _do_performance(ctx, cid):
        b = ctx.body
        values = []
        for code in performance.METRIC_CODES:
            raw = b.get(f"metric_{code}")
            if isinstance(raw, str) and raw.strip():  # 空欄は「入力なし」
                raw = raw.strip()
                v = {"metricCode": code, "value": int(raw) if re.fullmatch(r"\d{1,13}", raw) else raw}
                if code == "OTHER":
                    v["otherMetricName"] = b.get("otherMetricName")
                values.append(v)
        fetched = b.get("fetchedAt")
        if isinstance(fetched, str) and fetched.strip():
            try:  # ブラウザの datetime-local はオフセットなし。端末のローカル時刻として扱う（Q-52）
                fetched = dt.datetime.fromisoformat(fetched.strip()).astimezone().isoformat()
            except ValueError:
                pass  # そのまま渡し、検証で 422 にする
        else:
            fetched = None
        performance.add_performance(ctx.db, ctx.actor, ctx.clock, cid, {"fetchedAt": fetched, "values": values}, ctx.log)

    r.add("POST", "/ui/contents/{contentId}/publish", _ui_publish_action(_do_publish))
    r.add("POST", "/ui/contents/{contentId}/published-info", _ui_publish_action(_do_correct))
    r.add("POST", "/ui/contents/{contentId}/reflection", _ui_publish_action(_do_reflection))
    r.add("POST", "/ui/contents/{contentId}/performances", _ui_publish_action(_do_performance))

    def _ui_settings(ctx, values=None, error=None, msg=None, status=200):
        card = ui_home.alert_settings_card(
            values or alerts.get_settings(ctx.db, ctx.actor, ctx.log), alerts.RANGES, error, msg)
        return html_response(
            ui.render_settings(
                service.list_channels(ctx.db, include_disabled=True),
                service.list_target_audiences(ctx.db, include_disabled=True),
                service.list_products(ctx.db, include_disabled=True),
                extra_html=card,
            ), status=status)

    r.add("GET", "/ui/settings", _ui_settings)

    def _ui_alert_settings(ctx):
        data = {}
        for name in ui_home.SETTING_LABEL:
            raw = ctx.body.get(name)
            if isinstance(raw, str) and raw.strip():
                raw = raw.strip()
                data[name] = int(raw) if re.fullmatch(r"\d{1,9}", raw) else raw
        try:
            alerts.update_settings(ctx.db, ctx.actor, data, ctx.log)
        except AppError as e:
            if e.status != 422:
                raise
            current = alerts.get_settings(ctx.db, ctx.actor, ctx.log)
            current.update({k: ctx.body.get(k, "") for k in data})  # 入力を残す
            return _ui_settings(ctx, values=current, error=e, status=422)
        return redirect("/ui/settings")

    r.add("POST", "/ui/alert-settings", _ui_alert_settings)

    def _ui_create_ta(ctx):
        name = ctx.body.get("name")
        if name:
            service.create_target_audience(ctx.db, name)
        return redirect("/ui/settings")

    r.add("POST", "/ui/target-audiences", _ui_create_ta)

    def _ui_create_product(ctx):
        name = ctx.body.get("name")
        if name:
            service.create_product(ctx.db, name)
        return redirect("/ui/settings")

    r.add("POST", "/ui/products", _ui_create_product)

    def _ui_calendar(ctx):
        now = ctx.clock.today()
        year_val = ctx.query.get("year")
        month_val = ctx.query.get("month")
        year = int(year_val[0]) if year_val and year_val[0].isdigit() else now.year
        month = int(month_val[0]) if month_val and month_val[0].isdigit() and 1 <= int(month_val[0]) <= 12 else now.month

        # 月の開始日・終了日を計算
        start_date = dt.date(year, month, 1)
        next_m_year, next_m_month = (year + 1, 1) if month == 12 else (year, month + 1)
        end_date = dt.date(next_m_year, next_m_month, 1) - dt.timedelta(days=1)

        cal_params = {
            "from": start_date.isoformat(),
            "to": end_date.isoformat(),
        }
        st = ctx.query.get("statusIn")
        if st:
            cal_params["statusIn"] = st[0] if len(st) == 1 else st
        ch = ctx.query.get("channelCodes")
        if ch:
            cal_params["channelCodes"] = ch[0] if len(ch) == 1 else ch
        camp_id = ctx.query.get("campaignId")
        if camp_id and camp_id[0]:
            cal_params["campaignId"] = camp_id[0]
        if ctx.query.get("withWarningOnly") == ["true"]:
            cal_params["withWarningOnly"] = True
        if ctx.query.get("excludeInactive") == ["true"]:
            cal_params["excludeInactive"] = True

        items = search_reuse.list_calendar_contents(ctx.db, ctx.actor, ctx.clock, cal_params)
        unscheduled_items = search_reuse.list_calendar_contents(ctx.db, ctx.actor, ctx.clock, {"unscheduledOnly": True})

        channels = service.list_channels(ctx.db, include_disabled=True)
        campaigns_res, _ = service.list_campaigns(ctx.db, ctx.actor, limit=100, offset=0)

        filters = {
            "statusIn": st if isinstance(st, list) else ([st] if st else []),
            "channelCodes": ch if isinstance(ch, list) else ([ch] if ch else []),
            "campaignId": camp_id[0] if camp_id else None,
            "withWarningOnly": cal_params.get("withWarningOnly"),
            "excludeInactive": cal_params.get("excludeInactive"),
        }

        return html_response(
            ui_calendar.render_calendar(
                items=items,
                unscheduled_items=unscheduled_items,
                year=year,
                month=month,
                channels=channels,
                campaigns=campaigns_res,
                filters=filters,
            )
        )

    r.add("GET", "/ui/calendar", _ui_calendar)

    def _ui_search(ctx):
        _limit, _offset = ctx.paging()
        params = {}
        for k in (
            "targetAudienceText", "productServiceText", "campaignTitle",
            "periodType", "periodFrom", "periodTo", "keyword",
            "isActive", "hasWarning", "sortBy", "order",
        ):
            vals = ctx.query.get(k)
            if vals:
                params[k] = vals[0]
        for list_k in ("targetAudienceIds", "productIds", "channelCodes", "ownerUserIds", "statusIn"):
            vals = ctx.query.get(list_k)
            if vals:
                params[list_k] = vals[0] if len(vals) == 1 else vals

        items, meta = search_reuse.search_contents(ctx.db, ctx.actor, ctx.clock, params, limit=100, offset=0)

        channels = service.list_channels(ctx.db, include_disabled=True)
        target_audiences = service.list_target_audiences(ctx.db, include_disabled=True)
        products = service.list_products(ctx.db, include_disabled=True)

        return html_response(
            ui_search.render_search(
                items=items,
                meta=meta,
                channels=channels,
                target_audiences=target_audiences,
                products=products,
                query_params=params,
            )
        )

    r.add("GET", "/ui/search", _ui_search)

    return r


# =====================================================================
# HTTP サーバ本体
# =====================================================================

def make_server(app, router=None, port=None, host=LOOPBACK):
    if host != LOOPBACK:
        raise ValueError("bind address must be 127.0.0.1")
    router = router or build_app_router(app.clock)
    log, config, clock = app.log, app.config, app.clock

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "Bizcast"
        sys_version = ""

        def _send(self, status, payload, headers=None):
            headers = headers or {}
            if isinstance(payload, tuple) and payload[0] == "html":
                data = payload[1].encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
            elif isinstance(payload, tuple) and payload[0] == "redirect":
                data = b""
                self.send_response(status)
                self.send_header("Location", payload[1])
            else:
                data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")

            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if data:
                self.wfile.write(data)

        def _check_host(self):
            """DNS リバインディング対策: Host は 127.0.0.1 / localhost のみ。"""
            h = (self.headers.get("Host") or "").rsplit(":", 1)
            if h[0] not in _ALLOWED_HOSTS:
                raise AppError(400, "INVALID_HOST")

        def _read_body(self):
            if self.command not in ("POST", "PUT", "PATCH", "DELETE"):
                return None
            origin = self.headers.get("Origin")
            if origin is not None and urlsplit(origin).hostname not in _ALLOWED_HOSTS:
                raise AppError(403, "FORBIDDEN")
            n = self.headers.get("Content-Length")
            if not n or n == "0":  # 本文なしの PUT（EP-27）
                return None
            if not n.isdigit() or int(n) > MAX_BODY:
                self.close_connection = True
                raise AppError(400, "INVALID_BODY")
            raw = self.rfile.read(int(n))
            ct = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()

            if ct == "application/json":
                try:
                    body = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    raise AppError(400, "INVALID_JSON")
                if not isinstance(body, dict):
                    raise AppError(400, "INVALID_JSON")
                return body
            elif ct == "application/x-www-form-urlencoded":
                try:
                    parsed = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
                    body = {}
                    for k, vs in parsed.items():
                        if k in ("targetAudienceIds", "productIds", "metricCodes"):
                            body[k] = vs
                        else:
                            body[k] = vs[0] if len(vs) == 1 else vs
                    return body
                except (ValueError, UnicodeDecodeError):
                    raise AppError(400, "INVALID_FORM_DATA")
            else:
                raise AppError(400, "INVALID_CONTENT_TYPE")

        def _handle(self):
            t0 = time.monotonic()
            route, status, code = "/unmatched", 500, None
            try:
                self._check_host()
                u = urlsplit(self.path)
                handler, route, params = router.match(self.command, u.path)
                body = self._read_body()
                db = connect(config.db_path)  # D-07: リクエストごとに接続
                try:
                    ctx = Ctx(db, app.actor, clock, params, parse_qs(u.query, max_num_fields=20), body, log)
                    ctx.require("access")  # PR-12: 全リクエストで入口を通る
                    status, payload = handler(ctx)
                finally:
                    db.close()
                self._send(status, payload)
            except AppError as e:
                status, code = e.status, e.code
                self._send(status, e.body())
            except Exception as e:  # noqa: BLE001  最上位。詳細は返さず型名だけ残す
                status, code = 500, "INTERNAL_ERROR"
                log.error("request", route=route, method=self.command, status=500, exc_type=type(e).__name__)
                self._send(500, AppError(500, "INTERNAL_ERROR").body())
            finally:
                fields = {
                    "route": route, "method": self.command, "status": status,
                    "duration_ms": int((time.monotonic() - t0) * 1000),
                }
                if code and status != 500:
                    log.warning("request", code=code, **fields)
                elif status < 400:
                    log.info("request", **fields)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer((host, config.port if port is None else port), Handler)
    srv.daemon_threads = True
    return srv
