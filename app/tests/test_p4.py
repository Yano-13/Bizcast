"""P4 テスト（警告・設定値。EP-25〜EP-27・EP-59・EP-60、WR-01〜WR-26、PR-53・PR-54）。基準日は 2026-12-01。"""
import datetime as dt
from typing import ClassVar

from bizcast.db import connect
from tests.test_p2 import TODAY, P2Base
from tests.test_p3 import FORM

D = dt.date.fromisoformat(TODAY)


def day(offset):
    return (D + dt.timedelta(days=offset)).isoformat()


class P4Base(P2Base):
    def sql(self, sql, *args):
        db = connect(self.cfg.db_path)
        try:
            db.execute(sql, args)
        finally:
            db.close()

    def setc(self, cid, **cols):
        sets = ", ".join(f"{k} = ?" for k in cols)
        self.sql(f"UPDATE content SET {sets} WHERE content_id = ?", *cols.values(), cid)  # nosec B608

    def set_end(self, cid, end_date):
        self.sql("UPDATE campaign SET end_date = ? WHERE campaign_id = (SELECT campaign_id FROM content WHERE content_id = ?)",
                 end_date, cid)

    def codes(self, cid, ack=False):
        status, res = self.req("GET", f"/contents/{cid}/warnings")
        self.assertEqual(status, 200)
        return [w["warningCode"] for w in res["data"] if ack or not w["acknowledged"]]

    def ack(self, cid, code):
        return self.req("PUT", f"/contents/{cid}/warnings/{code}/acknowledgement")


class TestJudgment(P4Base):
    def test_clean_content_has_no_warning(self):
        cid = self.make_content(initialBody="b")
        self.assertEqual(self.codes(cid), [])
        status, res = self.req("GET", "/warnings")
        self.assertEqual(status, 200)
        self.assertEqual(res["data"]["items"], [])
        self.assertEqual(res["data"]["counts"], {
            "CAMPAIGN_END_OVERDUE": 0, "PUBLISH_OVERDUE": 0, "EXPIRED_STILL_ACTIVE": 0,
            "CAMPAIGN_END_NEAR": 0, "OUTDATED": 0, "STALE": 0})

    def test_campaign_end_near_boundary_wr01(self):
        cid = self.make_content()
        for offset, expect in ((0, ["CAMPAIGN_END_NEAR"]), (7, ["CAMPAIGN_END_NEAR"]), (8, [])):
            self.set_end(cid, day(offset))
            self.assertEqual(self.codes(cid), expect, offset)

    def test_campaign_end_overdue_wr03_with_grace(self):
        cid = self.make_content()
        self.set_end(cid, day(-1))
        self.assertEqual(self.codes(cid), ["CAMPAIGN_END_OVERDUE"])  # ①は期限前のみ
        self.assertEqual(self.req("PATCH", "/settings", {"warnCampaignOverdueGraceDays": 2})[0], 200)
        self.assertEqual(self.codes(cid), [])  # 猶予内
        self.set_end(cid, day(-3))
        self.assertEqual(self.codes(cid), ["CAMPAIGN_END_OVERDUE"])

    def test_publish_overdue_wr02_with_grace(self):
        cid = self.make_content()
        self.setc(cid, scheduled_date=day(0))
        self.assertEqual(self.codes(cid), [])  # 当日は該当しない
        self.setc(cid, scheduled_date=day(-1))
        self.assertEqual(self.codes(cid), ["PUBLISH_OVERDUE"])
        self.req("PATCH", "/settings", {"warnPublishGraceDays": 2})
        self.assertEqual(self.codes(cid), [])
        self.setc(cid, scheduled_date=day(-3))
        self.assertEqual(self.codes(cid), ["PUBLISH_OVERDUE"])

    def test_published_is_excluded_from_1235(self):
        cid = self.make_content()
        self.to_published(cid)
        self.setc(cid, scheduled_date=day(-5), updated_at="2026-01-01T00:00:00+00:00")
        self.set_end(cid, day(-5))
        self.assertEqual(self.codes(cid), [])

    def test_expired_still_active_wr06_all_statuses(self):
        cid = self.make_content()
        self.setc(cid, expires_at=day(0))
        self.assertEqual(self.codes(cid), [])
        self.setc(cid, expires_at=day(-1))
        self.assertEqual(self.codes(cid), ["EXPIRED_STILL_ACTIVE"])
        pub = self.make_content()
        self.to_published(pub)
        self.setc(pub, expires_at=day(-1), published_date=day(0))
        self.assertEqual(self.codes(pub), ["EXPIRED_STILL_ACTIVE"])  # PUBLISHED でも対象

    def test_inactive_is_excluded_wr13(self):
        cid = self.make_content()
        self.setc(cid, scheduled_date=day(-3), expires_at=day(-3), updated_at="2026-01-01T00:00:00+00:00")
        self.set_end(cid, day(-3))
        self.assertEqual(len(self.codes(cid)), 4)  # ② ③ ⑥ ⑤
        self.assertEqual(self.req("PATCH", f"/contents/{cid}", {"isActive": False})[0], 200)
        self.assertEqual(self.codes(cid, ack=True), [])
        self.assertEqual(self.req("GET", "/warnings")[1]["meta"]["total"], 0)

    def test_stale_wr05_boundary_and_setting(self):
        cid = self.make_content()
        self.setc(cid, updated_at="2026-11-02T10:00:00+00:00")  # 29日
        self.assertEqual(self.codes(cid), [])
        self.setc(cid, updated_at="2026-11-01T10:00:00+00:00")  # 30日
        self.assertEqual(self.codes(cid), ["STALE"])
        self.req("PATCH", "/settings", {"warnStaleDays": 31})
        self.assertEqual(self.codes(cid), [])

    def test_outdated_ng_and_resolved_by_new_version_wr04a(self):
        cid = self.make_content(initialBody="v1")
        status, _ = self.req("POST", f"/contents/{cid}/reviews",
                             {"checks": [{"checkCode": "OUTDATED", "checkResult": "NG"}]})
        self.assertEqual(status, 201)
        self.assertEqual(self.codes(cid), ["OUTDATED"])
        _, res = self.req("GET", f"/contents/{cid}/warnings")
        self.assertEqual(res["data"][0]["detail"], {"reason": "REVIEW_OUTDATED_NG"})
        self.req("POST", f"/contents/{cid}/versions", {"body": "v2"})  # 最新版が変わると解消
        self.assertEqual(self.codes(cid), [])

    def test_outdated_ok_does_not_warn(self):
        cid = self.make_content(initialBody="v1")
        self.req("POST", f"/contents/{cid}/reviews", {"checks": [{"checkCode": "OUTDATED", "checkResult": "OK"}]})
        self.assertEqual(self.codes(cid), [])

    def test_outdated_published_without_expiry_wr04b(self):
        cid = self.make_content()
        self.to_published(cid)
        self.setc(cid, published_date=day(-179))
        self.assertEqual(self.codes(cid), [])
        self.setc(cid, published_date=day(-180))
        self.assertEqual(self.codes(cid), ["OUTDATED"])
        self.setc(cid, expires_at=day(30))  # 有効期限を設定すると解消
        self.assertEqual(self.codes(cid), [])

    def test_multiple_conditions_and_order_wr11_wr24(self):
        a = self.make_content()  # ③ と ②
        self.setc(a, scheduled_date=day(-2))
        self.set_end(a, day(-2))
        b = self.make_content()  # ⑥
        self.setc(b, expires_at=day(-1))
        c = self.make_content()  # ① 古い日付ほど先
        d = self.make_content()  # ② 日付が古い
        self.setc(d, scheduled_date=day(-9))
        self.set_end(c, day(3))  # make_content は毎回別の Campaign を作る
        status, res = self.req("GET", "/warnings")
        self.assertEqual(status, 200)
        got = [(i["warningCode"], i["contentId"]) for i in res["data"]["items"]]
        self.assertEqual(got, [
            ("CAMPAIGN_END_OVERDUE", a), ("PUBLISH_OVERDUE", d), ("PUBLISH_OVERDUE", a),
            ("EXPIRED_STILL_ACTIVE", b), ("CAMPAIGN_END_NEAR", c)])
        self.assertEqual(res["data"]["counts"]["PUBLISH_OVERDUE"], 2)
        self.assertEqual(res["meta"]["total"], 5)
        # 条件の絞り込み・ページング
        _, res = self.req("GET", "/warnings?warningCode=PUBLISH_OVERDUE&warningCode=OUTDATED")
        self.assertEqual({i["warningCode"] for i in res["data"]["items"]}, {"PUBLISH_OVERDUE"})
        self.assertEqual(res["data"]["counts"]["CAMPAIGN_END_NEAR"], 1)  # 件数は絞り込みの影響を受けない
        _, res = self.req("GET", "/warnings?limit=2&offset=1")
        self.assertEqual(len(res["data"]["items"]), 2)
        self.assertEqual(res["meta"], {"total": 5, "offset": 1, "limit": 2})

    def test_ep10_and_ep16_include_warnings(self):
        cid = self.make_content(initialBody="b")
        self.setc(cid, scheduled_date=day(-1))
        self.assertEqual(self.req("GET", f"/contents/{cid}")[1]["data"]["warningCodes"], ["PUBLISH_OVERDUE"])
        self.assertEqual(self.req("PATCH", f"/contents/{cid}", {"cta": "新CTA"})[1]["data"]["warningCodes"],
                         ["PUBLISH_OVERDUE"])
        self.ack(cid, "PUBLISH_OVERDUE")
        self.assertEqual(self.req("GET", f"/contents/{cid}")[1]["data"]["warningCodes"], [])
        # EP-16: 過去日で Scheduled にすると ② が返る（SR-16）。確認済みは含めない
        other = self.make_content()
        self.req("POST", f"/contents/{other}/versions", {"body": "本文"})
        self.req("PATCH", f"/contents/{other}", {"scheduledDate": day(-2)})
        status, res = self.transition(other, "DRAFT", "SCHEDULED")
        self.assertEqual(status, 200)
        self.assertEqual([w["warningCode"] for w in res["data"]["warnings"]], ["PUBLISH_OVERDUE"])
        self.assertEqual(res["data"]["warnings"][0]["detail"]["daysOverdue"], 2)


class TestAcknowledge(P4Base):
    def setUp(self):
        super().setUp()
        self.cid = self.make_content()
        self.setc(self.cid, scheduled_date=day(-1))

    def test_ack_without_body_and_visibility_wr22(self):
        status, res = self.ack(self.cid, "PUBLISH_OVERDUE")
        self.assertEqual(status, 200)
        self.assertEqual(res["data"]["acknowledgedAt"], "2026-12-01T10:00:00+00:00")
        self.assertEqual(self.rows("SELECT basis_value FROM warning_ack")[0][0], day(-1))  # 基準値はサーバが決める
        # 一覧・件数・バッジから外れる。includeAcknowledged で再表示
        _, res = self.req("GET", "/warnings")
        self.assertEqual((res["data"]["items"], res["data"]["counts"]["PUBLISH_OVERDUE"]), ([], 0))
        _, res = self.req("GET", "/warnings?includeAcknowledged=true")
        self.assertTrue(res["data"]["items"][0]["acknowledged"])
        self.assertEqual(res["data"]["counts"]["PUBLISH_OVERDUE"], 0)
        self.assertEqual(self.codes(self.cid), [])
        self.assertEqual(self.codes(self.cid, ack=True), ["PUBLISH_OVERDUE"])
        # 再実行は上書き（1件のまま）
        self.assertEqual(self.ack(self.cid, "PUBLISH_OVERDUE")[0], 200)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM warning_ack")[0][0], 1)
        # CHANGE_LOG の対象外（WR-26）
        self.assertEqual(self.rows("SELECT COUNT(*) FROM change_log WHERE content_id=?", self.cid)[0][0], 0)

    def test_basis_change_reverts_to_unacknowledged_wr25(self):
        self.ack(self.cid, "PUBLISH_OVERDUE")
        self.setc(self.cid, scheduled_date=day(-2))  # 基準値が変わる
        self.assertEqual(self.codes(self.cid), ["PUBLISH_OVERDUE"])

    def test_resolution_deletes_ack_and_recurrence_is_unacknowledged_wr25(self):
        self.ack(self.cid, "PUBLISH_OVERDUE")
        self.setc(self.cid, scheduled_date=day(5))  # 条件が解消
        self.assertEqual(self.codes(self.cid, ack=True), [])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM warning_ack")[0][0], 0)
        self.setc(self.cid, scheduled_date=day(-1))  # 同じ基準値で再発
        self.assertEqual(self.codes(self.cid), ["PUBLISH_OVERDUE"])

    def test_not_applicable_and_invalid_inputs(self):
        status, res = self.ack(self.cid, "STALE")
        self.assertEqual((status, res["error"]["code"]), (422, "WARNING_NOT_APPLICABLE"))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM warning_ack")[0][0], 0)
        self.assertEqual(self.ack(self.cid, "UNKNOWN")[0], 400)
        self.assertEqual(self.ack(99999, "STALE")[0], 404)
        self.assertEqual(self.req("GET", "/contents/99999/warnings")[0], 404)
        for q in ("warningCode=X", "includeAcknowledged=yes", "scope=team", "scope=mine&scope=all", "limit=0"):
            self.assertEqual(self.req("GET", "/warnings?" + q)[0], 400, q)
        for q in ("scope=mine", "scope=all", "includeAcknowledged=false"):
            self.assertEqual(self.req("GET", "/warnings?" + q)[0], 200, q)

    def test_ack_with_empty_json_body(self):
        status, _ = self.req("PUT", f"/contents/{self.cid}/warnings/PUBLISH_OVERDUE/acknowledgement", {})
        self.assertEqual(status, 200)


class TestSettings(P4Base):
    KEYS: ClassVar[dict] = {"warnCampaignEndDays": 7, "warnPublishGraceDays": 0, "warnCampaignOverdueGraceDays": 0,
            "warnOutdatedPublishedDays": 180, "warnStaleDays": 30}

    def test_defaults_and_partial_update_ep59_ep60(self):
        status, res = self.req("GET", "/settings")
        self.assertEqual((status, res["data"]), (200, self.KEYS))
        status, res = self.req("PATCH", "/settings", {"warnCampaignEndDays": 14})
        self.assertEqual((status, res["data"]), (200, {**self.KEYS, "warnCampaignEndDays": 14}))
        self.assertEqual(self.req("GET", "/settings")[1]["data"]["warnCampaignEndDays"], 14)
        cid = self.make_content()
        self.set_end(cid, day(14))
        self.assertEqual(self.codes(cid), ["CAMPAIGN_END_NEAR"])  # 設定値が判定に反映される（WR-10）

    def test_range_boundaries(self):
        ranges = {"warnCampaignEndDays": (1, 90), "warnPublishGraceDays": (0, 30),
                  "warnCampaignOverdueGraceDays": (0, 30), "warnOutdatedPublishedDays": (30, 730),
                  "warnStaleDays": (1, 365)}
        for key, (lo, hi) in ranges.items():
            for v in (lo, hi):
                self.assertEqual(self.req("PATCH", "/settings", {key: v})[0], 200, (key, v))
            for v in (lo - 1, hi + 1):
                status, res = self.req("PATCH", "/settings", {key: v})
                self.assertEqual(status, 422, (key, v))
                self.assertEqual(res["error"]["details"], [{"field": key, "reason": "OUT_OF_RANGE"}])

    def test_invalid_type_unknown_and_empty_are_422_without_partial_update(self):
        for body in ({"warnStaleDays": "30"}, {"warnStaleDays": 1.5}, {"warnStaleDays": True},
                     {"warnStaleDays": None}, {"nope": 1}, {}):
            self.assertEqual(self.req("PATCH", "/settings", body)[0], 422, body)
        # 一部だけ不正な場合は何も更新しない
        status, _ = self.req("PATCH", "/settings", {"warnStaleDays": 10, "warnCampaignEndDays": 0})
        self.assertEqual(status, 422)
        self.assertEqual(self.req("GET", "/settings")[1]["data"], self.KEYS)

    def test_settings_not_in_change_log(self):
        self.req("PATCH", "/settings", {"warnStaleDays": 10})
        self.assertEqual(self.rows("SELECT COUNT(*) FROM change_log")[0][0], 0)


class TestUI(P4Base):
    def test_home_empty_and_summary(self):
        status, body = self.req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("警告はありません", body)
        self.assertIn("新しいBriefを作る", body)
        cid = self.make_content()
        self.req("POST", f"/contents/{cid}/versions", {"body": "b"})
        self.req("PATCH", f"/contents/{cid}", {"scheduledDate": day(3)})
        _, body = self.req("GET", "/")
        self.assertIn(day(3), body)  # 今後7日の投稿予定
        self.assertIn("Draft 1", body)

    def test_home_lists_warnings_and_ack_form(self):
        cid = self.make_content()
        self.setc(cid, scheduled_date=day(-1))
        _, body = self.req("GET", "/")
        self.assertIn("投稿予定日を過ぎている", body)
        self.assertIn(f"/ui/contents/{cid}/warnings/PUBLISH_OVERDUE/ack", body)
        self.assertIn("解消:", body)
        self.assertIn("確認済みを表示", body)
        status, body = self.req("POST", f"/ui/contents/{cid}/warnings/PUBLISH_OVERDUE/ack", {"back": "home"}, FORM)
        self.assertEqual(status, 200)  # 303 を追従してホームを表示
        self.assertIn("警告はありません", body)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM warning_ack")[0][0], 1)
        _, body = self.req("GET", "/?includeAcknowledged=true")
        self.assertIn("確認済み", body)
        self.assertIn("確認済みを隠す", body)
        _, body = self.req("GET", "/?warningCode=STALE")
        self.assertIn("絞り込みを解除", body)
        self.assertEqual(self.req("GET", "/?warningCode=BAD")[0], 400)

    def test_ack_form_ignores_unknown_back_and_resolved_condition(self):
        cid = self.make_content()
        self.setc(cid, scheduled_date=day(-1))
        status, body = self.req("POST", f"/ui/contents/{cid}/warnings/PUBLISH_OVERDUE/ack",
                                {"back": "https://evil.example"}, FORM)
        self.assertEqual(status, 200)
        self.assertIn("コンテンツ詳細", body)  # 許可リスト外は詳細へ戻す
        # 既に解消した条件の確認は黙って戻る
        status, _ = self.req("POST", f"/ui/contents/{cid}/warnings/STALE/ack", {"back": "detail"}, FORM)
        self.assertEqual(status, 200)

    def test_detail_shows_badge_and_panel(self):
        cid = self.make_content()
        self.setc(cid, scheduled_date=day(-1))
        _, body = self.req("GET", f"/ui/contents/{cid}")
        self.assertIn("② 投稿予定日を過ぎている", body)
        self.assertIn("確認済みにする", body)
        self.req("POST", f"/ui/contents/{cid}/warnings/PUBLISH_OVERDUE/ack", {"back": "detail"}, FORM)
        _, body = self.req("GET", f"/ui/contents/{cid}")
        self.assertNotIn('class="badge" style="background:#fef3c7', body)  # バッジは未確認だけ
        self.assertIn("opacity:0.55", body)  # パネルには淡色で残る

    def test_settings_form(self):
        _, body = self.req("GET", "/ui/settings")
        self.assertIn("アクションアイテムの設定値", body)
        self.assertIn('name="warnStaleDays" value="30"', body)
        form = {"warnCampaignEndDays": "10", "warnPublishGraceDays": "1", "warnCampaignOverdueGraceDays": "2",
                "warnOutdatedPublishedDays": "200", "warnStaleDays": "40"}
        status, _ = self.req("POST", "/ui/alert-settings", form, FORM)
        self.assertEqual(status, 200)
        self.assertEqual(self.req("GET", "/settings")[1]["data"]["warnOutdatedPublishedDays"], 200)
        # 範囲外・非数は 422 で入力を残す。保存はしない
        status, body = self.req("POST", "/ui/alert-settings", {**form, "warnStaleDays": "999"}, FORM)
        self.assertEqual(status, 422)
        self.assertIn("許容範囲外です", body)
        self.assertIn('name="warnStaleDays" value="999"', body)
        status, body = self.req("POST", "/ui/alert-settings", {**form, "warnStaleDays": "abc"}, FORM)
        self.assertEqual(status, 422)
        self.assertIn("整数で入力してください", body)
        self.assertEqual(self.req("GET", "/settings")[1]["data"]["warnStaleDays"], 40)

    def test_logs_have_no_content_values(self):
        _, res = self.req("POST", "/campaigns", {
            "campaignTitle": "機密警告タイトル", "purpose": "p", "targetAudienceText": "山田花子",
            "productServiceText": "prod", "endDate": day(-2),
            "contents": [{"channelCode": "SLACK", "cta": "cta"}]})
        cid = res["data"]["contents"][0]["contentId"]
        self.req("GET", "/warnings")
        self.req("GET", "/")
        self.ack(cid, "CAMPAIGN_END_OVERDUE")
        self.req("PATCH", "/settings", {"warnOutdatedPublishedDays": 713})
        with open(self.app.log.path, encoding="utf-8") as f:
            text = f.read()
        for secret in ("機密警告タイトル", "山田花子", day(-2), "713", "CAMPAIGN_END_OVERDUE"):
            self.assertNotIn(secret, text)
