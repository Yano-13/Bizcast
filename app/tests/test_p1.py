"""P1 テスト（マスタ・Campaign・Content・添付・画面・セキュリティ。DoD-1〜DoD-6）。"""
import datetime as dt
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from bizcast.app import create_app
from bizcast.clock import UTC, Clock
from bizcast.config import Config
from bizcast.db import connect
from bizcast.server import build_app_router, make_server

NOW = dt.datetime(2026, 12, 1, 10, 0, 0, tzinfo=UTC)


class P1TestBase(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.home = os.path.join(self._td.name, "home")
        self.bk = os.path.join(self._td.name, "bk")
        self.clock = Clock(lambda: NOW)
        self.cfg = Config(home=self.home, backup_dir=self.bk, port=0)
        self.app = create_app(self.cfg, self.clock)
        self.addCleanup(self.app.close)

        self.router = build_app_router(self.clock)
        self.server = make_server(self.app, self.router, port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

        def stop():
            self.server.shutdown()
            self.thread.join(timeout=5)
            self.server.server_close()

        self.addCleanup(stop)

    def req(self, method, path, body=None, content_type="application/json", host="127.0.0.1"):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = None
        headers = {"Host": host}
        if body is not None:
            headers["Origin"] = f"http://127.0.0.1:{self.port}"
            if content_type == "application/json":
                headers["Content-Type"] = "application/json"
                data = json.dumps(body).encode("utf-8")
            elif content_type == "application/x-www-form-urlencoded":
                headers["Content-Type"] = "application/x-www-form-urlencoded"
                data = urllib.parse.urlencode(body, doseq=True).encode("utf-8")

        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                raw = res.read().decode("utf-8")
                ct = res.headers.get("Content-Type", "")
                if "application/json" in ct:
                    return res.status, json.loads(raw)
                return res.status, raw
        except urllib.error.HTTPError as e:
            try:
                raw = e.read().decode("utf-8")
                try:
                    return e.code, json.loads(raw)
                except (ValueError, TypeError):
                    return e.code, raw
            finally:
                e.close()


class TestMasterEndpoints(P1TestBase):
    def test_channels_crud_and_metrics(self):
        # EP-50: GET /channels
        status, body = self.req("GET", "/channels")
        self.assertEqual(status, 200)
        channels = body["data"]
        self.assertGreaterEqual(len(channels), 7)
        slack = next(c for c in channels if c["channelCode"] == "SLACK")
        self.assertTrue(slack["isEnabled"])
        self.assertIn("LIKE", slack["metricCodes"])

        # EP-51: POST /channels (正常系)
        status, body = self.req("POST", "/channels", {
            "channelCode": "NOTE",
            "channelName": "note",
            "guidelineNote": "文字数制限なし",
            "metricCodes": ["LIKE", "COMMENT", "OTHER"],
        })
        self.assertEqual(status, 201)
        self.assertEqual(body["data"]["channelCode"], "NOTE")
        self.assertEqual(set(body["data"]["metricCodes"]), {"LIKE", "COMMENT", "OTHER"})

        # EP-51: 重複・形式不正の拒否 (422)
        status, _ = self.req("POST", "/channels", {"channelCode": "NOTE", "channelName": "note2"})
        self.assertEqual(status, 422)
        status, _ = self.req("POST", "/channels", {"channelCode": "invalid-code", "channelName": "x"})
        self.assertEqual(status, 422)

        # EP-52: PATCH /channels/{code}
        status, body = self.req("PATCH", "/channels/NOTE", {
            "channelName": "note(更新)",
            "isEnabled": False,
            "metricCodes": ["LIKE"],
        })
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["channelName"], "note(更新)")
        self.assertFalse(body["data"]["isEnabled"])
        self.assertEqual(body["data"]["metricCodes"], ["LIKE"])

        # 無効化されたチャネルが既定で一覧に出ないこと、includeDisabled=true で出ること
        status, body = self.req("GET", "/channels")
        self.assertFalse(any(c["channelCode"] == "NOTE" for c in body["data"]))
        status, body = self.req("GET", "/channels?includeDisabled=true")
        self.assertTrue(any(c["channelCode"] == "NOTE" for c in body["data"]))

        # 存在しないチャネルの更新は 404
        status, _ = self.req("PATCH", "/channels/UNKNOWN", {"channelName": "unknown"})
        self.assertEqual(status, 404)

    def test_target_audiences_crud(self):
        # EP-53: GET /target-audiences
        status, body = self.req("GET", "/target-audiences")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["data"]), 0)

        # EP-54: POST /target-audiences
        status, body = self.req("POST", "/target-audiences", {"name": "エンジニア"})
        self.assertEqual(status, 201)
        tid = body["data"]["targetAudienceId"]
        self.assertEqual(body["data"]["name"], "エンジニア")

        # 空名・重複は 422
        status, _ = self.req("POST", "/target-audiences", {"name": "   "})
        self.assertEqual(status, 422)
        status, _ = self.req("POST", "/target-audiences", {"name": "エンジニア"})
        self.assertEqual(status, 422)

        # EP-55: PATCH /target-audiences/{id}
        status, body = self.req("PATCH", f"/target-audiences/{tid}", {"name": "ITエンジニア", "isEnabled": False})
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["name"], "ITエンジニア")
        self.assertFalse(body["data"]["isEnabled"])

        status, _ = self.req("PATCH", "/target-audiences/9999", {"name": "x"})
        self.assertEqual(status, 404)

    def test_products_crud(self):
        # EP-56: GET /products
        status, body = self.req("GET", "/products")
        self.assertEqual(status, 200)

        # EP-57: POST /products
        status, body = self.req("POST", "/products", {"name": "クラウド基盤"})
        self.assertEqual(status, 201)
        pid = body["data"]["productId"]

        # 空名・重複 422
        status, _ = self.req("POST", "/products", {"name": ""})
        self.assertEqual(status, 422)
        status, _ = self.req("POST", "/products", {"name": "クラウド基盤"})
        self.assertEqual(status, 422)

        # EP-58: PATCH /products/{id}
        status, body = self.req("PATCH", f"/products/{pid}", {"name": "次世代クラウド基盤"})
        self.assertEqual(status, 200)
        self.assertEqual(body["data"]["name"], "次世代クラウド基盤")

        status, _ = self.req("PATCH", "/products/9999", {"name": "x"})
        self.assertEqual(status, 404)


class TestCampaignAndContentEndpoints(P1TestBase):
    def test_create_campaign_and_contents_success(self):
        # マスタ準備
        _, ta = self.req("POST", "/target-audiences", {"name": "情シス部門"})
        _, pr = self.req("POST", "/products", {"name": "セキュリティツール"})

        # EP-01: POST /campaigns
        req_data = {
            "campaignTitle": "秋のセキュリティ強化月間",
            "purpose": "社内セキュリティ意識の向上",
            "targetAudienceIds": [ta["data"]["targetAudienceId"]],
            "productIds": [pr["data"]["productId"]],
            "startDate": "2026-10-01",
            "endDate": "2026-10-31",
            "tone": "注意喚起・フォーマル",
            "requiredInfo": "社内ポータルURL",
            "avoidExpressions": "絶対、100%",
            "note": "年次定例キャンペーン",
            "referenceAttachments": [
                {"location": "https://example.com/sec-guide.pdf", "displayName": "ガイドライン"}
            ],
            "contents": [
                {
                    "channelCode": "SLACK",
                    "cta": "ポータルを確認してください",
                    "contentTitle": "Slack向け告知",
                    "scheduledDate": "2026-10-05",
                    "initialBody": "全社セキュリティ月間が始まります。各自パスワード点検をお願いします。",
                },
                {
                    "channelCode": "INTERNAL_MAIL",
                    "cta": "メール内のリンクから受講してください",
                    "scheduledDate": "2026-10-06",
                },
            ],
        }
        status, body = self.req("POST", "/campaigns", req_data)
        self.assertEqual(status, 201)
        cid = body["data"]["campaignId"]
        contents = body["data"]["contents"]
        self.assertEqual(len(contents), 2)
        self.assertEqual(contents[0]["channelCode"], "SLACK")
        self.assertEqual(contents[0]["status"], "DRAFT")
        self.assertEqual(contents[1]["channelCode"], "INTERNAL_MAIL")

        # DB内の検証: STATUS_HISTORY に DRAFT 作成が記録されていること (SR-01)
        db = connect(self.cfg.db_path)
        try:
            sh_rows = db.execute("SELECT * FROM status_history WHERE content_id = ?", (contents[0]["contentId"],)).fetchall()
            self.assertEqual(len(sh_rows), 1)
            self.assertIsNone(sh_rows[0]["from_status"])
            self.assertEqual(sh_rows[0]["to_status"], "DRAFT")

            # initialBody により version 1 が作成され latest_version_id がセットされていること
            c_row = db.execute("SELECT * FROM content WHERE content_id = ?", (contents[0]["contentId"],)).fetchone()
            self.assertIsNotNone(c_row["latest_version_id"])
            v_row = db.execute("SELECT * FROM content_version WHERE content_version_id = ?", (c_row["latest_version_id"],)).fetchone()
            self.assertEqual(v_row["version_no"], 1)
            self.assertEqual(v_row["origin"], "MANUAL_EDIT")
        finally:
            db.close()

        # EP-02: GET /campaigns
        status, list_body = self.req("GET", "/campaigns")
        self.assertEqual(status, 200)
        self.assertEqual(list_body["meta"]["total"], 1)
        self.assertEqual(list_body["data"][0]["campaignTitle"], "秋のセキュリティ強化月間")
        self.assertEqual(list_body["data"][0]["contentCount"], 2)

        # EP-03: GET /campaigns/{id}
        status, detail_body = self.req("GET", f"/campaigns/{cid}")
        self.assertEqual(status, 200)
        c_detail = detail_body["data"]
        self.assertEqual(c_detail["campaignTitle"], "秋のセキュリティ強化月間")
        self.assertEqual(len(c_detail["targetAudiences"]), 1)
        self.assertEqual(len(c_detail["products"]), 1)
        self.assertEqual(len(c_detail["referenceAttachments"]), 1)
        self.assertEqual(c_detail["contentCounts"]["draft"], 2)

        # EP-04: PATCH /campaigns/{id}
        status, patch_body = self.req("PATCH", f"/campaigns/{cid}", {
            "campaignTitle": "秋のセキュリティ強化月間(更新)",
            "endDate": "2026-11-15",
        })
        self.assertEqual(status, 200)
        self.assertEqual(patch_body["data"]["campaignTitle"], "秋のセキュリティ強化月間(更新)")
        self.assertEqual(patch_body["data"]["endDate"], "2026-11-15")

        # EP-05: POST /campaigns/{id}/contents (Content追加)
        status, _add_body = self.req("POST", f"/campaigns/{cid}/contents", {
            "channelCode": "INTERNAL_PORTAL",
            "cta": "トップページをチェック",
        })
        self.assertEqual(status, 201)

        # EP-06: GET /campaigns/{id}/contents
        status, contents_body = self.req("GET", f"/campaigns/{cid}/contents")
        self.assertEqual(status, 200)
        self.assertEqual(len(contents_body["data"]), 3)

        # EP-10: GET /contents/{id}
        status, cont_body = self.req("GET", f"/contents/{contents[0]['contentId']}")
        self.assertEqual(status, 200)
        c_item = cont_body["data"]
        self.assertEqual(c_item["channelCode"], "SLACK")
        self.assertEqual(c_item["status"], "DRAFT")
        self.assertIn("全社セキュリティ月間", c_item["latestBody"])
        self.assertEqual(c_item["campaign"]["campaignTitle"], "秋のセキュリティ強化月間(更新)")

    def test_campaign_validation_rules(self):
        # VR-01: タイトル不足 422
        status, _ = self.req("POST", "/campaigns", {
            "purpose": "p", "targetAudienceText": "all", "productServiceText": "prod",
            "contents": [{"channelCode": "SLACK", "cta": "cta"}],
        })
        self.assertEqual(status, 422)

        # VR-01: 目的不足 422
        status, _ = self.req("POST", "/campaigns", {
            "campaignTitle": "t", "targetAudienceText": "all", "productServiceText": "prod",
            "contents": [{"channelCode": "SLACK", "cta": "cta"}],
        })
        self.assertEqual(status, 422)

        # VR-01: 対象者なし（IDもテキストも空） 422
        status, _ = self.req("POST", "/campaigns", {
            "campaignTitle": "t", "purpose": "p", "productServiceText": "prod",
            "contents": [{"channelCode": "SLACK", "cta": "cta"}],
        })
        self.assertEqual(status, 422)

        # VR-01: 製品なし（IDもテキストも空） 422
        status, _ = self.req("POST", "/campaigns", {
            "campaignTitle": "t", "purpose": "p", "targetAudienceText": "all",
            "contents": [{"channelCode": "SLACK", "cta": "cta"}],
        })
        self.assertEqual(status, 422)

        # VR-01: startDate > endDate 422
        status, _ = self.req("POST", "/campaigns", {
            "campaignTitle": "t", "purpose": "p", "targetAudienceText": "all", "productServiceText": "prod",
            "startDate": "2026-10-10", "endDate": "2026-10-01",
            "contents": [{"channelCode": "SLACK", "cta": "cta"}],
        })
        self.assertEqual(status, 422)

        # VR-02: Content 0件 422
        status, _ = self.req("POST", "/campaigns", {
            "campaignTitle": "t", "purpose": "p", "targetAudienceText": "all", "productServiceText": "prod",
            "contents": [],
        })
        self.assertEqual(status, 422)

        # VR-02: CTAなし 422
        status, _ = self.req("POST", "/campaigns", {
            "campaignTitle": "t", "purpose": "p", "targetAudienceText": "all", "productServiceText": "prod",
            "contents": [{"channelCode": "SLACK", "cta": "  "}],
        })
        self.assertEqual(status, 422)

        # 存在しない/無効チャネル 422
        status, _ = self.req("POST", "/campaigns", {
            "campaignTitle": "t", "purpose": "p", "targetAudienceText": "all", "productServiceText": "prod",
            "contents": [{"channelCode": "INVALID_CH", "cta": "cta"}],
        })
        self.assertEqual(status, 422)

    def test_attachment_endpoints(self):
        # Campaign + Content 作成
        _, c_res = self.req("POST", "/campaigns", {
            "campaignTitle": "添付テスト", "purpose": "p", "targetAudienceText": "all", "productServiceText": "prod",
            "contents": [{"channelCode": "SLACK", "cta": "cta"}],
        })
        camp_id = c_res["data"]["campaignId"]
        cont_id = c_res["data"]["contents"][0]["contentId"]

        # EP-07: REFERENCE 添付 (Campaign)
        status, ref_res = self.req("POST", "/attachments", {
            "kind": "REFERENCE",
            "campaignId": camp_id,
            "location": "https://example.com/reference.pdf",
            "displayName": "参考仕様書",
        })
        self.assertEqual(status, 201)
        ref_id = ref_res["data"]["attachmentId"]

        # EP-07: IMAGE 添付 (Content)
        status, img_res = self.req("POST", "/attachments", {
            "kind": "IMAGE",
            "contentId": cont_id,
            "location": "https://example.com/image.png",
            "displayName": "バナー画像",
        })
        self.assertEqual(status, 201)
        img_id = img_res["data"]["attachmentId"]

        # 不正URLは 422 (VR-06)
        status, _ = self.req("POST", "/attachments", {
            "kind": "REFERENCE",
            "campaignId": camp_id,
            "location": "not-a-url",
        })
        self.assertEqual(status, 422)

        # 不正な親の組み合わせ (REFERENCE に contentId) -> 422
        status, _ = self.req("POST", "/attachments", {
            "kind": "REFERENCE",
            "contentId": cont_id,
            "location": "https://example.com/a.pdf",
        })
        self.assertEqual(status, 422)

        # EP-08: DELETE /attachments/{id}
        status, _ = self.req("DELETE", f"/attachments/{ref_id}")
        self.assertEqual(status, 200)

        # 削除後は 404
        status, _ = self.req("DELETE", f"/attachments/{ref_id}")
        self.assertEqual(status, 404)

        # IMAGE も削除できる
        status, _ = self.req("DELETE", f"/attachments/{img_id}")
        self.assertEqual(status, 200)

    def test_content_patch_and_changelog(self):
        # Campaign + Content 作成
        _, c_res = self.req("POST", "/campaigns", {
            "campaignTitle": "更新テスト", "purpose": "p", "targetAudienceText": "all", "productServiceText": "prod",
            "contents": [{"channelCode": "SLACK", "cta": "cta_old", "scheduledDate": "2026-11-01"}],
        })
        cont_id = c_res["data"]["contents"][0]["contentId"]

        # EP-11: PATCH /contents/{id} (cta と scheduledDate を更新)
        status, patch_res = self.req("PATCH", f"/contents/{cont_id}", {
            "cta": "cta_new",
            "scheduledDate": "2026-11-10",
            "postingUrl": "https://example.com/post/1",
        })
        self.assertEqual(status, 200)
        self.assertEqual(patch_res["data"]["cta"], "cta_new")
        self.assertEqual(patch_res["data"]["scheduledDate"], "2026-11-10")

        # CHANGE_LOG の確認 (HR-03/HR-14/HR-20)
        db = connect(self.cfg.db_path)
        try:
            logs = db.execute("SELECT * FROM change_log WHERE content_id = ? ORDER BY change_log_id", (cont_id,)).fetchall()
            log_fields = [l["field_name"] for l in logs]
            self.assertIn("cta", log_fields)
            self.assertIn("scheduled_date", log_fields)
            self.assertIn("posting_url", log_fields)

            # 同じ値で再度更新しても CHANGE_LOG が増えないこと (HR-03)
            log_cnt_before = len(logs)
        finally:
            db.close()

        status, _ = self.req("PATCH", f"/contents/{cont_id}", {"cta": "cta_new"})
        self.assertEqual(status, 200)

        db = connect(self.cfg.db_path)
        try:
            log_cnt_after = db.execute("SELECT COUNT(*) FROM change_log WHERE content_id = ?", (cont_id,)).fetchone()[0]
            self.assertEqual(log_cnt_before, log_cnt_after)
        finally:
            db.close()

        # SR-30・SR-31: DRAFT の Content に publishedDate / publishedUrl / reflectionComment を送ると 422
        status, _ = self.req("PATCH", f"/contents/{cont_id}", {"publishedDate": "2026-11-10"})
        self.assertEqual(status, 422)
        status, _ = self.req("PATCH", f"/contents/{cont_id}", {"reflectionComment": "振り返り"})
        self.assertEqual(status, 422)

    def test_content_delete_pr09_and_d02(self):
        # 作成直後の Content (DRAFT, 版0, Review0, 実績0)
        _, c_res = self.req("POST", "/campaigns", {
            "campaignTitle": "削除テスト", "purpose": "p", "targetAudienceText": "all", "productServiceText": "prod",
            "contents": [
                {"channelCode": "SLACK", "cta": "cta1"},
                {"channelCode": "LINKEDIN", "cta": "cta2", "initialBody": "版あり"},
            ],
        })
        fresh_id = c_res["data"]["contents"][0]["contentId"]
        has_version_id = c_res["data"]["contents"][1]["contentId"]

        # EP-12: 作成直後の Content は削除成功 (PR-09)
        status, del_res = self.req("DELETE", f"/contents/{fresh_id}")
        self.assertEqual(status, 200)
        self.assertTrue(del_res["data"]["deleted"])

        # 削除後は取得できない (404)
        status, _ = self.req("GET", f"/contents/{fresh_id}")
        self.assertEqual(status, 404)

        # 版が存在する Content は削除拒否 (422: D-02)
        status, err_res = self.req("DELETE", f"/contents/{has_version_id}")
        self.assertEqual(status, 422)
        self.assertEqual(err_res["error"]["code"], "CONTENT_NOT_DELETABLE")


class TestUIAndSecurity(P1TestBase):
    def test_ui_screens_render_html(self):
        # SCN-01 /
        status, body = self.req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Bizcast", body)

        # SCN-02 /ui/briefs/new
        status, body = self.req("GET", "/ui/briefs/new")
        self.assertEqual(status, 200)
        self.assertIn("新規Brief入力", body)
        self.assertIn("[必須]", body)

        # SCN-11 /ui/settings
        status, body = self.req("GET", "/ui/settings")
        self.assertEqual(status, 200)
        self.assertIn("設定・マスタ管理", body)

        # HTML Form による Brief 作成 (POST /ui/briefs -> 303 Redirect)
        form_data = {
            "campaignTitle": "UI作成キャンペーン",
            "purpose": "UIテスト用",
            "targetAudienceText": "一般ユーザー",
            "productServiceText": "Webアプリ",
            "channelCode": "SLACK",
            "cta": "クリックして確認",
            "initialBody": "UIから作成された本文",
        }
        status, _ = self.req("POST", "/ui/briefs", form_data, content_type="application/x-www-form-urlencoded")
        self.assertIn(status, (200, 303))

        # SCN-09 /ui/campaigns
        status, body = self.req("GET", "/ui/campaigns")
        self.assertEqual(status, 200)
        self.assertIn("UI作成キャンペーン", body)

    def test_security_and_ops_log_sanitization(self):
        # 1. Host検証 (DNS リバインディング対策)
        status, _ = self.req("GET", "/health", host="evil.com")
        self.assertEqual(status, 400)

        # 2. ログに機密・本文・URL・氏名が出ないこと (DoD-6)
        secret_body = "機密情報や個人名や秘密URL https://secret.example.com"
        self.req("POST", "/campaigns", {
            "campaignTitle": "機密タイトル",
            "purpose": "機密目的",
            "targetAudienceText": "山田太郎",
            "productServiceText": "秘密製品",
            "contents": [{"channelCode": "SLACK", "cta": "cta", "initialBody": secret_body}],
        })

        log_path = self.app.log.path
        with open(log_path, encoding="utf-8") as f:
            log_text = f.read()

        self.assertNotIn("山田太郎", log_text)
        self.assertNotIn("https://secret.example.com", log_text)
        self.assertNotIn("機密タイトル", log_text)
        self.assertNotIn("秘密製品", log_text)
        self.assertNotIn(secret_body, log_text)
