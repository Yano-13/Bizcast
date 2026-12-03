"""P5（カレンダー・検索・複製: EP-29, EP-35, EP-40, EP-41, SCN-05, SCN-07）のテスト。"""
import urllib.parse

from tests.test_p2 import P2Base


class P5Base(P2Base):
    def setUp(self):
        super().setUp()

        # マスタ・キャンペーン・コンテンツの作成
        _, res1 = self.req("POST", "/campaigns", {
            "campaignTitle": "秋の製品アップデート",
            "purpose": "新機能周知",
            "targetAudienceText": "既存顧客・情報システム部",
            "productServiceText": "Bizcast v2.0",
            "startDate": "2026-11-01",
            "endDate": "2026-11-30",
            "note": "重要施策",
            "referenceAttachments": [{"location": "https://example.com/ref1", "displayName": "参考資料1"}],
            "contents": [
                {
                    "channelCode": "SLACK",
                    "cta": "詳細はこちら",
                    "contentTitle": "Slack向け告知",
                    "scheduledDate": "2026-11-10",
                    "initialBody": "Slack用本文: 新機能公開！",
                },
                {
                    "channelCode": "LINKEDIN",
                    "cta": "登録する",
                    "contentTitle": "LinkedIn向け告知",
                    "scheduledDate": "2026-11-15",
                    "initialBody": "LinkedIn用本文: 業務効率化ツールのご紹介",
                },
            ],
        })
        self.camp1 = res1["data"]
        self.c_slack = self.camp1["contents"][0]["contentId"]
        self.c_linkedin = self.camp1["contents"][1]["contentId"]

        _, res2 = self.req("POST", "/campaigns", {
            "campaignTitle": "冬のイベント告知",
            "purpose": "セミナー集客",
            "targetAudienceText": "マーケティング担当者",
            "productServiceText": "Bizcast セミナー",
            "contents": [
                {
                    "channelCode": "CUSTOMER_MAIL",
                    "cta": "セミナーに申込む",
                    "contentTitle": "メール告知",
                    "initialBody": "セミナー開催のお知らせ",
                }
            ],
        })
        self.camp2 = res2["data"]
        self.c_mail = self.camp2["contents"][0]["contentId"]


class TestCalendar(P5Base):
    """EP-29 カレンダーのテスト。"""

    def test_calendar_date_range(self):
        """期間指定で予定日を持つコンテンツが取得できる。"""
        status, res = self.req("GET", "/calendar?from=2026-11-01&to=2026-11-30")
        self.assertEqual(status, 200)
        items = res["data"]
        cids = [r["contentId"] for r in items]
        self.assertIn(self.c_slack, cids)
        self.assertIn(self.c_linkedin, cids)
        self.assertNotIn(self.c_mail, cids)  # 予定日なし

        slack_item = next(r for r in items if r["contentId"] == self.c_slack)
        self.assertEqual(slack_item["scheduledDate"], "2026-11-10")
        self.assertEqual(slack_item["campaignEndDate"], "2026-11-30")
        self.assertEqual(slack_item["bodyPreview"], "Slack用本文: 新機能公開！")
        self.assertEqual(slack_item["latestVersionNo"], 1)

    def test_calendar_unscheduled_only(self):
        """unscheduledOnly=true で予定日なしのコンテンツのみ取得。"""
        status, res = self.req("GET", "/calendar?unscheduledOnly=true")
        self.assertEqual(status, 200)
        items = res["data"]
        cids = [r["contentId"] for r in items]
        self.assertIn(self.c_mail, cids)
        self.assertNotIn(self.c_slack, cids)
        self.assertNotIn(self.c_linkedin, cids)

    def test_calendar_filters(self):
        """Status やチャネルでの絞り込み。"""
        status, res = self.req("GET", "/calendar?from=2026-11-01&to=2026-11-30&channelCodes=SLACK")
        self.assertEqual(status, 200)
        items = res["data"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["contentId"], self.c_slack)

    def test_calendar_invalid_parameters(self):
        """期間なし・不正な日付・不正なStatusで 400 エラー。"""
        status, _ = self.req("GET", "/calendar")
        self.assertEqual(status, 400)

        status, _ = self.req("GET", "/calendar?from=2026-11-30&to=2026-11-01")
        self.assertEqual(status, 400)

        status, _ = self.req("GET", "/calendar?from=2026-11-01&to=2026-11-30&statusIn=UNKNOWN_STATUS")
        self.assertEqual(status, 400)


class TestSearch(P5Base):
    """EP-35 検索のテスト。"""

    def test_search_by_keyword(self):
        """最新版本文キーワードで部分一致検索できる。"""
        kw = urllib.parse.quote("新機能")
        status, res = self.req("GET", f"/search?keyword={kw}")
        self.assertEqual(status, 200)
        self.assertEqual(res["meta"]["total"], 1)
        self.assertEqual(res["data"][0]["contentId"], self.c_slack)

    def test_search_like_escaping(self):
        """%, _, \\ を含むキーワードがエスケープされて安全に検索できる (V-05)。"""
        # 特殊文字を含む版を作成
        self.req("POST", f"/contents/{self.c_slack}/versions", {"body": "割引率 100%_OFF です\\お得！"})
        kw = urllib.parse.quote("100%_OFF")
        status, res = self.req("GET", f"/search?keyword={kw}")
        self.assertEqual(status, 200)
        self.assertEqual(res["meta"]["total"], 1)
        self.assertEqual(res["data"][0]["contentId"], self.c_slack)

    def test_search_by_campaign_title_and_text(self):
        """キャンペーン名・自由記述テキストでの検索。"""
        t = urllib.parse.quote("秋の製品")
        aud = urllib.parse.quote("情報システム")
        status, res = self.req("GET", f"/search?campaignTitle={t}&targetAudienceText={aud}")
        self.assertEqual(status, 200)
        self.assertEqual(res["meta"]["total"], 2)

    def test_search_by_period_type(self):
        """期間の種類（SCHEDULED_DATE, CAMPAIGN_PERIOD）に応じた検索。"""
        status, res = self.req("GET", "/search?periodType=SCHEDULED_DATE&periodFrom=2026-11-09&periodTo=2026-11-11")
        self.assertEqual(status, 200)
        self.assertEqual(res["meta"]["total"], 1)
        self.assertEqual(res["data"][0]["contentId"], self.c_slack)

        status, res_camp = self.req("GET", "/search?periodType=CAMPAIGN_PERIOD&periodFrom=2026-11-15&periodTo=2026-11-20")
        self.assertEqual(status, 200)
        self.assertEqual(res_camp["meta"]["total"], 2)

    def test_search_performance_summary(self):
        """PUBLISHED コンテンツの実績サマリーが含まれる。"""
        # Slack コンテンツを公開まで遷移
        self.to_published(self.c_slack)
        st_p, _ = self.req("POST", f"/contents/{self.c_slack}/performances", {
            "fetchedAt": "2026-11-11T12:00:00+00:00",
            "values": [{"metricCode": "CLICK", "value": 42}],
        })
        self.assertEqual(st_p, 201)

        status, res = self.req("GET", "/search?channelCodes=SLACK")
        self.assertEqual(status, 200)
        items = res["data"]
        self.assertEqual(len(items), 1)
        perf = items[0]["performanceSummary"]
        self.assertIsNotNone(perf)
        self.assertEqual(perf["metrics"]["CLICK"], 42)

    def test_search_sorting_and_paging(self):
        """ソート順とページング。"""
        status, res = self.req("GET", "/search?sortBy=scheduledDate&order=asc&limit=1&offset=0")
        self.assertEqual(status, 200)
        self.assertEqual(res["meta"]["limit"], 1)
        self.assertEqual(res["meta"]["offset"], 0)
        self.assertEqual(len(res["data"]), 1)


class TestCopyDraft(P5Base):
    """EP-40, EP-41 複製のテスト。"""

    def test_copy_draft_campaign(self):
        """Briefごと複製の初期値取得（保存しない）。"""
        status, res = self.req("GET", f"/campaigns/{self.camp1['campaignId']}/copy-draft")
        self.assertEqual(status, 200)
        camp = res["data"]["campaign"]
        contents = res["data"]["contents"]

        self.assertEqual(camp["campaignTitle"], "秋の製品アップデート")
        self.assertEqual(camp["purpose"], "新機能周知")
        self.assertEqual(camp["targetAudienceText"], "既存顧客・情報システム部")
        self.assertEqual(camp["referenceAttachments"][0]["location"], "https://example.com/ref1")
        self.assertNotIn("startDate", camp)  # 初期化される項目は含まない
        self.assertNotIn("endDate", camp)

        self.assertEqual(len(contents), 2)
        slack_c = next(c for c in contents if c["channelCode"] == "SLACK")
        self.assertEqual(slack_c["cta"], "詳細はこちら")
        self.assertEqual(slack_c["contentTitle"], "Slack向け告知")
        self.assertEqual(slack_c["initialBody"], "Slack用本文: 新機能公開！")
        self.assertTrue(slack_c["channelEnabled"])

        # 選択した Content のみ
        status, res_partial = self.req(
            "GET", f"/campaigns/{self.camp1['campaignId']}/copy-draft?contentIds={self.c_slack}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(res_partial["data"]["contents"]), 1)
        self.assertEqual(res_partial["data"]["contents"][0]["channelCode"], "SLACK")

    def test_copy_draft_content(self):
        """投稿文のみ複製の初期値取得（保存しない）。"""
        status, res = self.req("GET", f"/contents/{self.c_linkedin}/copy-draft")
        self.assertEqual(status, 200)
        cont = res["data"]["content"]
        self.assertEqual(cont["channelCode"], "LINKEDIN")
        self.assertEqual(cont["cta"], "登録する")
        self.assertEqual(cont["initialBody"], "LinkedIn用本文: 業務効率化ツールのご紹介")
        self.assertTrue(cont["channelEnabled"])

    def test_copy_draft_not_found(self):
        """存在しないIDで 404。"""
        status, _ = self.req("GET", "/campaigns/99999/copy-draft")
        self.assertEqual(status, 404)

        status, _ = self.req("GET", "/contents/99999/copy-draft")
        self.assertEqual(status, 404)


class TestP5Screens(P5Base):
    """画面（SCN-05, SCN-07, 複製連携）のテスト。"""

    def test_ui_calendar_screen(self):
        """GET /ui/calendar 画面。"""
        status, body = self.req("GET", "/ui/calendar?year=2026&month=11", content_type="text/html")
        self.assertEqual(status, 200)
        self.assertIn("Content Calendar", body)
        self.assertIn("秋の製品アップデート", body)

    def test_ui_search_screen(self):
        """GET /ui/search 画面。"""
        t = urllib.parse.quote("秋の製品")
        status, body = self.req("GET", f"/ui/search?campaignTitle={t}", content_type="text/html")
        self.assertEqual(status, 200)
        self.assertIn("検索・再利用", body)
        self.assertIn("秋の製品アップデート", body)
        self.assertIn("Briefごと複製", body)

    def test_ui_brief_new_with_copy(self):
        """GET /ui/briefs/new?copyCampaignId=... で複製初期値がセットされる。"""
        status, body = self.req("GET", f"/ui/briefs/new?copyCampaignId={self.camp1['campaignId']}", content_type="text/html")
        self.assertEqual(status, 200)
        self.assertIn("秋の製品アップデート", body)
        self.assertIn("新機能周知", body)
        self.assertIn("Slack用本文: 新機能公開！", body)
