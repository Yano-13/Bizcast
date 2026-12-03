"""P6 テスト（公開・実績。EP-45・EP-46、SR-05・SR-30・SR-31・SR-34、PR-39〜PR-41、SCN-08）。"""
import sqlite3

from bizcast.authz import resolve_actor
from bizcast.db import connect
from bizcast.performance import add_performance
from tests.test_p2 import TODAY, P2Base

FORM = "application/x-www-form-urlencoded"


class P6Base(P2Base):
    def published(self, **over):
        cid = self.make_content(**over)
        self.to_published(cid)
        return cid

    def perf(self, cid, body):
        return self.req("POST", f"/contents/{cid}/performances", body)


class TestPerformance(P6Base):
    def test_add_and_list_desc(self):
        cid = self.published()  # SLACK: LIKE, COMMENT, CLICK, OTHER
        db = connect(self.cfg.db_path)
        before = db.execute("SELECT updated_at FROM content WHERE content_id=?", (cid,)).fetchone()[0]
        db.close()

        # 既定は現在日時、source は MANUAL、記録者はサーバ設定
        status, res = self.perf(cid, {"values": [{"metricCode": "LIKE", "value": 12},
                                                 {"metricCode": "OTHER", "otherMetricName": " 保存数 ", "value": 3}]})
        self.assertEqual(status, 201)
        d = res["data"]
        self.assertEqual((d["source"], d["recordedBy"], d["fetchedAt"]), ("MANUAL", 1, "2026-12-01T10:00:00+00:00"))
        self.assertEqual(d["values"][1], {"metricCode": "OTHER", "otherMetricName": "保存数", "value": 3})
        # 過去日時（Q-27）。オフセット付きは UTC に正規化
        status, res = self.perf(cid, {"fetchedAt": "2026-12-01T18:00:00+09:00", "values": [{"metricCode": "CLICK", "value": 0}]})
        self.assertEqual((status, res["data"]["fetchedAt"]), (201, "2026-12-01T09:00:00+00:00"))
        status, _ = self.perf(cid, {"fetchedAt": "2026-11-01T00:00:00+00:00",
                                    "values": [{"metricCode": "COMMENT", "value": 1}]})
        self.assertEqual(status, 201)

        status, res = self.req("GET", f"/contents/{cid}/performances")
        self.assertEqual(status, 200)
        self.assertEqual(res["data"]["applicableMetricCodes"], ["LIKE", "COMMENT", "CLICK", "OTHER"])
        self.assertEqual([p["fetchedAt"] for p in res["data"]["performances"]],
                         ["2026-12-01T10:00:00+00:00", "2026-12-01T09:00:00+00:00", "2026-11-01T00:00:00+00:00"])
        self.assertEqual(res["meta"]["total"], 3)
        status, res = self.req("GET", f"/contents/{cid}/performances?limit=1&offset=2")
        self.assertEqual(len(res["data"]["performances"]), 1)

        # updated_at は更新しない（docs/02 §5.3）
        db = connect(self.cfg.db_path)
        after = db.execute("SELECT updated_at FROM content WHERE content_id=?", (cid,)).fetchone()[0]
        db.close()
        self.assertEqual(before, after)

    def test_requires_published_sr34(self):
        for prep in ("draft", "scheduled"):
            cid = self.make_content()
            if prep == "scheduled":
                self.to_scheduled(cid)
            status, res = self.perf(cid, {"values": [{"metricCode": "LIKE", "value": 1}]})
            self.assertEqual((status, res["error"]["code"]), (422, "NOT_PUBLISHED"))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM performance")[0][0], 0)
        # 取り消し（→ SCHEDULED）後は記録できない
        cid = self.published()
        self.transition(cid, "PUBLISHED", "SCHEDULED", reason="訂正")
        self.assertEqual(self.perf(cid, {"values": [{"metricCode": "LIKE", "value": 1}]})[0], 422)

    def test_validation(self):
        cid = self.published()
        ok = {"metricCode": "LIKE", "value": 1}
        bad = [
            {}, {"values": []}, {"values": "x"}, {"values": ["x"]},
            {"values": [{"metricCode": "BAD", "value": 1}]},
            {"values": [{"metricCode": "SHARE", "value": 1}]},          # SLACK に適用外
            {"values": [{"metricCode": "EMAIL_OPEN", "value": 1}]},     # 同上
            {"values": [ok, {"metricCode": "LIKE", "value": 2}]},       # 重複
            {"values": [{"metricCode": "LIKE", "value": -1}]},
            {"values": [{"metricCode": "LIKE", "value": 1.5}]},
            {"values": [{"metricCode": "LIKE", "value": "1"}]},
            {"values": [{"metricCode": "LIKE", "value": True}]},
            {"values": [{"metricCode": "LIKE", "value": 10**12 + 1}]},
            {"values": [{"metricCode": "OTHER", "value": 1}]},          # 指標名なし
            {"values": [{"metricCode": "OTHER", "otherMetricName": "  ", "value": 1}]},
            {"values": [{"metricCode": "OTHER", "otherMetricName": "x" * 101, "value": 1}]},
            {"values": [{"metricCode": "OTHER", "otherMetricName": 1, "value": 1}]},
            {"values": [ok], "fetchedAt": "bad"}, {"values": [ok], "fetchedAt": 5},
            {"values": [ok], "fetchedAt": "2026-11-01T00:00:00"},       # オフセットなし
            {"values": [ok], "fetchedAt": "2026-12-01T10:00:01+00:00"},  # 未来
        ]
        for body in bad:
            status, _ = self.perf(cid, body)
            self.assertEqual(status, 422, body)
        # 現在と同時刻は可
        self.assertEqual(self.perf(cid, {"values": [ok], "fetchedAt": "2026-12-01T10:00:00+00:00"})[0], 201)
        # 失敗では何も追記されない（取得回だけ残らない）
        self.assertEqual(self.rows("SELECT COUNT(*) FROM performance")[0][0], 1)
        self.assertEqual(self.req("POST", "/contents/99999/performances", {"values": [ok]})[0], 404)
        self.assertEqual(self.req("GET", "/contents/99999/performances")[0], 404)

    def test_metrics_follow_channel_settings(self):
        cid = self.published(channelCode="CUSTOMER_MAIL")
        self.assertEqual(self.perf(cid, {"values": [{"metricCode": "LIKE", "value": 1}]})[0], 422)
        self.assertEqual(self.perf(cid, {"values": [{"metricCode": "EMAIL_OPEN", "value": 5}]})[0], 201)
        _, res = self.req("GET", f"/contents/{cid}/performances")
        self.assertEqual(res["data"]["applicableMetricCodes"], ["CLICK", "EMAIL_OPEN", "CTA_CLICK", "OTHER"])

    def test_append_only_pr41(self):
        cid = self.published()
        self.perf(cid, {"values": [{"metricCode": "LIKE", "value": 1}]})
        for m in ("PUT", "PATCH", "DELETE"):
            self.assertEqual(self.req(m, f"/contents/{cid}/performances", {})[0], 400)
            self.assertEqual(self.req(m, f"/contents/{cid}/performances/1", {})[0], 404)
        db = connect(self.cfg.db_path)
        try:
            for sql in ("UPDATE performance SET source='API'", "DELETE FROM performance",
                        "UPDATE performance_value SET value=9", "DELETE FROM performance_value"):
                with self.assertRaises(sqlite3.DatabaseError):
                    db.execute(sql)
        finally:
            db.close()

    def test_atomic(self):
        cid = self.published()
        db = connect(self.cfg.db_path)
        try:
            db.execute("CREATE TEMP TRIGGER boom BEFORE INSERT ON performance_value "
                       "BEGIN SELECT RAISE(ABORT,'boom'); END")
            with self.assertRaises(sqlite3.DatabaseError):
                add_performance(db, resolve_actor(db), self.clock, cid,
                                {"values": [{"metricCode": "LIKE", "value": 1}]})
            self.assertEqual(db.execute("SELECT COUNT(*) FROM performance").fetchone()[0], 0)
        finally:
            db.close()


class TestPublishedFields(P6Base):
    """SR-30・SR-31: 公開日・公開URLの訂正と振り返り（EP-11）。"""

    def test_correction_rules(self):
        cid = self.published()
        status, _ = self.req("PATCH", f"/contents/{cid}", {"publishedDate": "2026-11-20", "publishedUrl": "https://example.com/new"})
        self.assertEqual(status, 200)
        logs = self.rows("SELECT field_name FROM change_log WHERE content_id=? AND field_name LIKE 'published_%'", cid)
        self.assertEqual({r[0] for r in logs}, {"published_date", "published_url"})  # HR-07
        for body in ({"publishedDate": None}, {"publishedDate": ""}, {"publishedUrl": None}, {"publishedUrl": ""},
                     {"publishedDate": "2026-12-02"}, {"publishedUrl": "not a url"}):
            status, _ = self.req("PATCH", f"/contents/{cid}", body)
            self.assertEqual(status, 422, body)
        status, _ = self.req("PATCH", f"/contents/{cid}", {"publishedDate": TODAY})  # 基準日当日は可
        self.assertEqual(status, 200)

    def test_reflection_only_when_published_sr31(self):
        draft = self.make_content()
        self.assertEqual(self.req("PATCH", f"/contents/{draft}", {"reflectionComment": "x"})[0], 422)
        cid = self.published()
        self.assertEqual(self.req("PATCH", f"/contents/{cid}", {"reflectionComment": "次回は短く"})[0], 200)
        _, res = self.req("GET", f"/contents/{cid}")
        self.assertEqual(res["data"]["reflectionComment"], "次回は短く")


class TestPublishUI(P6Base):
    def test_screen_by_status(self):
        draft = self.make_content(initialBody="b", scheduledDate="2026-12-20")
        _, body = self.req("GET", f"/ui/contents/{draft}/publish")
        self.assertIn("公開記録は Scheduled にしてから行えます", body)
        self.assertIn("公開後（Published）に入力できます", body)
        self.assertNotIn("実績を追加", body)
        self.assertNotIn("振り返りを保存", body)

        self.transition(draft, "DRAFT", "SCHEDULED")
        _, body = self.req("GET", f"/ui/contents/{draft}/publish")
        self.assertIn("公開済みにする", body)
        self.assertIn(f'value="{TODAY}"', body)  # 公開日の既定は今日
        self.assertIn("掲載URL（投稿文中のリンク）とは別のURLです", body)
        self.assertIn("公開時点の文面: 版1（最新）", body)

    def test_publish_flow_and_errors(self):
        cid = self.make_content(initialBody="b", scheduledDate="2026-12-20")
        self.transition(cid, "DRAFT", "SCHEDULED")
        status, body = self.req("POST", f"/ui/contents/{cid}/publish", {
            "publishedDate": "2026-12-02", "publishedUrl": "https://example.com/p"}, content_type=FORM)
        self.assertEqual(status, 422)
        self.assertIn("公開日は今日以前にしてください", body)
        self.assertIn("https://example.com/p", body)  # 入力を保持
        status, _ = self.req("POST", f"/ui/contents/{cid}/publish", {
            "publishedDate": TODAY, "publishedUrl": "https://example.com/p"}, content_type=FORM)
        self.assertIn(status, (200, 303))
        self.assertEqual(self.rows("SELECT status FROM content WHERE content_id=?", cid)[0][0], "PUBLISHED")
        # すでに公開済みなら 409
        status, body = self.req("POST", f"/ui/contents/{cid}/publish", {
            "publishedDate": TODAY, "publishedUrl": "https://example.com/p"}, content_type=FORM)
        self.assertEqual(status, 409)
        self.assertIn("他の操作で状態が変わりました", body)

    def test_published_sections_correction_reflection_performance(self):
        cid = self.published()
        _, body = self.req("GET", f"/ui/contents/{cid}/publish")
        for s in ("訂正する", "振り返りを保存", "実績を追加", "いいね数", "コメント数", "クリック数", "その他"):
            self.assertIn(s, body)
        self.assertNotIn("シェア数", body)  # チャネルに適用外の指標は出さない（OI-13）
        self.assertNotIn("メール開封数", body)

        # 訂正
        status, _ = self.req("POST", f"/ui/contents/{cid}/published-info", {
            "publishedDate": "2026-11-30", "publishedUrl": "https://example.com/new"}, content_type=FORM)
        self.assertIn(status, (200, 303))
        status, body = self.req("POST", f"/ui/contents/{cid}/published-info", {
            "publishedDate": "", "publishedUrl": "https://example.com/new"}, content_type=FORM)
        self.assertEqual(status, 422)
        # 振り返り
        status, _ = self.req("POST", f"/ui/contents/{cid}/reflection", {"reflectionComment": "<b>反応良好</b>"},
                             content_type=FORM)
        self.assertIn(status, (200, 303))
        _, body = self.req("GET", f"/ui/contents/{cid}/publish")
        self.assertIn("&lt;b&gt;反応良好&lt;/b&gt;", body)
        self.assertNotIn("<b>反応良好</b>", body)

        # 実績: 空欄は入力なし、OTHER は指標名つき
        status, _ = self.req("POST", f"/ui/contents/{cid}/performances", {
            "fetchedAt": "", "metric_LIKE": "24", "metric_COMMENT": "", "metric_CLICK": "64",
            "metric_OTHER": "7", "otherMetricName": "保存数"}, content_type=FORM)
        self.assertIn(status, (200, 303))
        _, body = self.req("GET", f"/ui/contents/{cid}/publish")
        for s in ("<td>24</td>", "<td>64</td>", "保存数: 7", "<td>-</td>"):
            self.assertIn(s, body)
        # 過去日時（ブラウザの datetime-local。端末のローカル時刻として扱う）
        status, _ = self.req("POST", f"/ui/contents/{cid}/performances", {
            "fetchedAt": "2026-11-15T09:30", "metric_LIKE": "5"}, content_type=FORM)
        self.assertIn(status, (200, 303))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM performance")[0][0], 2)
        # 検証エラー: 1件も入力なし／未来／不正値。入力は保持
        status, body = self.req("POST", f"/ui/contents/{cid}/performances", {"fetchedAt": ""}, content_type=FORM)
        self.assertEqual(status, 422)
        self.assertIn("指標の値", body)
        status, _ = self.req("POST", f"/ui/contents/{cid}/performances", {
            "fetchedAt": "2999-01-01T00:00", "metric_LIKE": "1"}, content_type=FORM)
        self.assertEqual(status, 422)
        status, body = self.req("POST", f"/ui/contents/{cid}/performances", {
            "metric_LIKE": "abc"}, content_type=FORM)
        self.assertEqual(status, 422)
        self.assertIn('value="abc"', body)
        status, _ = self.req("POST", f"/ui/contents/{cid}/performances", {
            "fetchedAt": "garbage", "metric_LIKE": "1"}, content_type=FORM)
        self.assertEqual(status, 422)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM performance")[0][0], 2)

    def test_performance_rejected_when_not_published_on_ui(self):
        cid = self.make_content(initialBody="b")
        status, body = self.req("POST", f"/ui/contents/{cid}/performances", {"metric_LIKE": "1"}, content_type=FORM)
        self.assertEqual(status, 422)
        self.assertIn("公開済み（Published）のコンテンツにだけ記録できます", body)

    def test_detail_links_to_screen(self):
        cid = self.make_content()
        _, body = self.req("GET", f"/ui/contents/{cid}")
        self.assertIn(f"/ui/contents/{cid}/publish", body)


class TestP6Security(P6Base):
    def test_logs_do_not_contain_values(self):
        cid = self.published()
        self.perf(cid, {"values": [{"metricCode": "OTHER", "otherMetricName": "極秘指標", "value": 987654321}]})
        self.req("PATCH", f"/contents/{cid}", {"reflectionComment": "極秘の振り返り"})
        _, res = self.perf(cid, {"values": []})
        self.assertEqual(set(res["error"]), {"code", "message", "details"})
        with open(self.app.log.path, encoding="utf-8") as f:
            text = f.read()
        for s in ("極秘指標", "987654321", "極秘の振り返り"):
            self.assertNotIn(s, text)
        self.assertIn("/contents/{contentId}/performances", text)
