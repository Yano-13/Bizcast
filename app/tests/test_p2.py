"""P2 テスト（版・Status・履歴。EP-13〜EP-18、SR-02〜SR-16、VR-04、HR-10〜HR-12、D-03）。"""
import datetime as dt
import sqlite3

from bizcast.authz import resolve_actor
from bizcast.db import connect
from bizcast.lifecycle import change_status, save_version, timeline
from tests.test_p1 import NOW, P1TestBase

TODAY = NOW.date().isoformat()


class P2Base(P1TestBase):
    def make_content(self, **over):
        c = {"channelCode": "SLACK", "cta": "cta"}
        c.update(over)
        _, res = self.req("POST", "/campaigns", {
            "campaignTitle": "P2", "purpose": "p", "targetAudienceText": "all", "productServiceText": "prod",
            "contents": [c],
        })
        return res["data"]["contents"][0]["contentId"]

    def transition(self, cid, cur, target, **extra):
        body = {"expectedCurrentStatus": cur, "targetStatus": target, **extra}
        return self.req("POST", f"/contents/{cid}/status-transitions", body)

    def to_scheduled(self, cid):
        self.req("POST", f"/contents/{cid}/versions", {"body": "本文"})
        self.req("PATCH", f"/contents/{cid}", {"scheduledDate": "2026-12-20"})
        status, _ = self.transition(cid, "DRAFT", "SCHEDULED")
        self.assertEqual(status, 200)

    def to_published(self, cid):
        self.to_scheduled(cid)
        status, _ = self.transition(cid, "SCHEDULED", "PUBLISHED",
                                    publishedDate="2026-12-01", publishedUrl="https://example.com/p")
        self.assertEqual(status, 200)

    def rows(self, sql, *args):
        db = connect(self.cfg.db_path)
        try:
            return db.execute(sql, args).fetchall()
        finally:
            db.close()


class TestVersions(P2Base):
    def test_save_list_and_restore(self):
        cid = self.make_content(initialBody="v1本文")

        # EP-13: 保存（201、MANUAL_EDIT、連番、最新版）
        status, res = self.req("POST", f"/contents/{cid}/versions", {"body": "v2本文"})
        self.assertEqual(status, 201)
        self.assertEqual(res["data"]["versionNo"], 2)
        self.assertEqual(res["data"]["origin"], "MANUAL_EDIT")
        self.assertTrue(res["data"]["isLatest"])
        v2 = res["data"]["versionId"]

        # 最新版の指定は CHANGE_LOG に残さない（HR-10）
        self.assertEqual(self.rows("SELECT * FROM change_log WHERE content_id=?", cid), [])
        # updated_at 更新（SR 準拠）
        self.assertEqual(self.rows("SELECT updated_at FROM content WHERE content_id=?", cid)[0][0],
                         "2026-12-01T10:00:00+00:00")

        # EP-14: 一覧（新しい順・本文を含む）／1版
        status, res = self.req("GET", f"/contents/{cid}/versions")
        self.assertEqual(status, 200)
        self.assertEqual([v["versionNo"] for v in res["data"]], [2, 1])
        self.assertEqual(res["data"][1]["body"], "v1本文")
        self.assertFalse(res["data"][1]["isLatest"])
        v1 = res["data"][1]["versionId"]
        status, res = self.req("GET", f"/contents/{cid}/versions?versionId={v1}")
        self.assertEqual(res["data"]["body"], "v1本文")
        status, _ = self.req("GET", f"/contents/{cid}/versions?versionId=99999")
        self.assertEqual(status, 404)
        status, _ = self.req("GET", f"/contents/{cid}/versions?versionId=abc")
        self.assertEqual(status, 400)

        # EP-15: 復元（新しい版は作らず CHANGE_LOG に変更前後 HR-11）
        status, res = self.req("PUT", f"/contents/{cid}/latest-version", {"latestVersionId": v1})
        self.assertEqual(status, 200)
        self.assertEqual(res["data"]["latestVersionNo"], 1)
        log = self.rows("SELECT * FROM change_log WHERE content_id=? AND field_name='latest_version_id'", cid)
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]["before_value"], log[0]["after_value"]), (str(v2), str(v1)))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM content_version WHERE content_id=?", cid)[0][0], 2)

        # 同じ版への復元は記録しない（HR-03）
        self.req("PUT", f"/contents/{cid}/latest-version", {"latestVersionId": v1})
        self.assertEqual(len(self.rows("SELECT * FROM change_log WHERE content_id=?", cid)), 1)

    def test_validation_and_scope(self):
        cid = self.make_content()
        other = self.make_content()
        # 空白のみ・欠落は 422（VR-07）
        for body in ({"body": "   "}, {}, {"body": 1}):
            status, res = self.req("POST", f"/contents/{cid}/versions", body)
            self.assertEqual(status, 422)
            self.assertEqual(res["error"]["details"][0]["field"], "body")
        status, _ = self.req("POST", f"/contents/{cid}/versions", {"body": "x" * 50_001})
        self.assertEqual(status, 422)
        # 存在しない Content は 404
        status, _ = self.req("POST", "/contents/99999/versions", {"body": "x"})
        self.assertEqual(status, 404)

        # 他 Content の版は復元できない（422）
        _, res = self.req("POST", f"/contents/{other}/versions", {"body": "他"})
        other_vid = res["data"]["versionId"]
        status, _ = self.req("PUT", f"/contents/{cid}/latest-version", {"latestVersionId": other_vid})
        self.assertEqual(status, 422)
        for body in ({}, {"latestVersionId": "1"}, {"latestVersionId": True}):
            status, _ = self.req("PUT", f"/contents/{cid}/latest-version", body)
            self.assertEqual(status, 422)
        # 他 Content の版の取得は 404
        status, _ = self.req("GET", f"/contents/{cid}/versions?versionId={other_vid}")
        self.assertEqual(status, 404)

    def test_published_content_editable(self):
        """SR-21 注4: PUBLISHED でも新しい版を保存でき、公開時点の版は残る。"""
        cid = self.make_content()
        self.to_published(cid)
        status, _ = self.req("POST", f"/contents/{cid}/versions", {"body": "公開後の修正"})
        self.assertEqual(status, 201)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM content_version WHERE content_id=?", cid)[0][0], 2)


class TestStatusTransitions(P2Base):
    def test_all_allowed_transitions(self):
        """SR-02〜SR-09: 許可された8遷移すべて。履歴1件追記・updated_at 更新（SR-13、SR-14）。"""
        cid = self.make_content()
        self.req("POST", f"/contents/{cid}/versions", {"body": "本文"})
        self.req("PATCH", f"/contents/{cid}", {"scheduledDate": "2026-12-20"})

        steps = [
            ("DRAFT", "CONTENT_REVIEW", {}),                      # SR-02
            ("CONTENT_REVIEW", "DRAFT", {"reason": "差し戻し"}),   # SR-06
            ("DRAFT", "SCHEDULED", {}),                            # SR-03
            ("SCHEDULED", "DRAFT", {}),                            # SR-07
            ("DRAFT", "CONTENT_REVIEW", {}),
            ("CONTENT_REVIEW", "SCHEDULED", {}),                   # SR-04
            ("SCHEDULED", "CONTENT_REVIEW", {}),                   # SR-08
            ("CONTENT_REVIEW", "SCHEDULED", {}),
            ("SCHEDULED", "PUBLISHED", {"publishedDate": "2026-12-01",
                                        "publishedUrl": "https://example.com/p"}),  # SR-05
            ("PUBLISHED", "SCHEDULED", {"reason": "誤操作の訂正"}),  # SR-09
        ]
        for cur, tgt, extra in steps:
            status, res = self.transition(cid, cur, tgt, **extra)
            self.assertEqual(status, 200, (cur, tgt, res))
            self.assertEqual(res["data"]["status"], tgt)
            self.assertEqual(res["data"]["warnings"], [])

        hist = self.rows("SELECT * FROM status_history WHERE content_id=? ORDER BY status_history_id", cid)
        self.assertEqual(len(hist), 1 + len(steps))
        self.assertEqual((hist[-1]["from_status"], hist[-1]["to_status"], hist[-1]["reason"]),
                         ("PUBLISHED", "SCHEDULED", "誤操作の訂正"))
        # SR-09: 公開日・公開URLは保持
        c = self.rows("SELECT * FROM content WHERE content_id=?", cid)[0]
        self.assertEqual((c["published_date"], c["published_url"]), ("2026-12-01", "https://example.com/p"))

    def test_disallowed_transitions_sr10(self):
        cid = self.make_content()
        for tgt in ("PUBLISHED", "DRAFT"):  # 直接公開・同一Status
            status, res = self.transition(cid, "DRAFT", tgt)
            self.assertEqual(status, 422)
            self.assertEqual(res["error"]["code"], "TRANSITION_NOT_ALLOWED")
        self.to_published(cid)
        for tgt in ("DRAFT", "CONTENT_REVIEW", "PUBLISHED"):
            status, _ = self.transition(cid, "PUBLISHED", tgt, reason="x")
            self.assertEqual(status, 422)

    def test_conflict_sr12_and_order(self):
        cid = self.make_content(initialBody="b")
        # 想定 Status 不一致は 409（遷移不可の判定より先: D-03(a)）
        status, res = self.transition(cid, "SCHEDULED", "PUBLISHED")
        self.assertEqual((status, res["error"]["code"]), (409, "STATUS_CONFLICT"))
        # 不正値は 400
        status, _ = self.req("POST", f"/contents/{cid}/status-transitions", {"targetStatus": "DRAFT"})
        self.assertEqual(status, 400)
        status, _ = self.transition(cid, "DRAFT", "UNKNOWN")
        self.assertEqual(status, 400)
        status, _ = self.req("POST", "/contents/99999/status-transitions",
                             {"expectedCurrentStatus": "DRAFT", "targetStatus": "SCHEDULED"})
        self.assertEqual(status, 404)
        # 拒否では何も変わらない
        self.assertEqual(self.rows("SELECT COUNT(*) FROM status_history WHERE content_id=?", cid)[0][0], 1)

    def test_required_fields_vr04_lists_all_missing(self):
        cid = self.make_content()  # 版なし・予定日なし
        status, res = self.transition(cid, "DRAFT", "CONTENT_REVIEW")
        self.assertEqual(status, 422)
        self.assertEqual([d["field"] for d in res["error"]["details"]], ["latestVersionId"])
        # SCHEDULED は最新版と予定日の両方を全件列挙（SR-15）
        status, res = self.transition(cid, "DRAFT", "SCHEDULED")
        self.assertEqual(status, 422)
        self.assertEqual({d["field"] for d in res["error"]["details"]}, {"latestVersionId", "scheduledDate"})

        # PUBLISHED は公開日・公開URLが必須
        cid2 = self.make_content()
        self.to_scheduled(cid2)
        status, res = self.transition(cid2, "SCHEDULED", "PUBLISHED")
        self.assertEqual(status, 422)
        self.assertEqual({d["field"] for d in res["error"]["details"]}, {"publishedDate", "publishedUrl"})
        status, res = self.transition(cid2, "SCHEDULED", "PUBLISHED",
                                      publishedDate="2026-12-02", publishedUrl="https://example.com/p")
        self.assertEqual((status, res["error"]["details"][0]["reason"]), (422, "FUTURE_DATE"))  # VR-03
        status, res = self.transition(cid2, "SCHEDULED", "PUBLISHED",
                                      publishedDate="bad", publishedUrl="not-a-url")
        self.assertEqual(status, 422)
        self.assertEqual({d["field"] for d in res["error"]["details"]}, {"publishedDate", "publishedUrl"})
        # 空白のみは値なし（VR-07）
        status, _ = self.transition(cid2, "SCHEDULED", "PUBLISHED", publishedDate=" ", publishedUrl=" ")
        self.assertEqual(status, 422)
        # 基準日当日は可（D-03(b): 遷移と同時に保存）
        status, _ = self.transition(cid2, "SCHEDULED", "PUBLISHED",
                                    publishedDate=TODAY, publishedUrl="https://example.com/p")
        self.assertEqual(status, 200)
        c = self.rows("SELECT * FROM content WHERE content_id=?", cid2)[0]
        self.assertEqual((c["published_date"], c["published_url"]), (TODAY, "https://example.com/p"))

    def test_published_fields_only_on_publish_and_reason_rules(self):
        cid = self.make_content(initialBody="b", scheduledDate="2026-12-20")
        status, res = self.transition(cid, "DRAFT", "SCHEDULED", publishedDate=TODAY)
        self.assertEqual((status, res["error"]["details"][0]["reason"]), (422, "NOT_APPLICABLE"))
        # reason は任意（SR-09 以外）。型不正・長すぎは 422
        status, _ = self.transition(cid, "DRAFT", "SCHEDULED", reason=123)
        self.assertEqual(status, 422)
        status, _ = self.transition(cid, "DRAFT", "SCHEDULED", reason="x" * 1001)
        self.assertEqual(status, 422)
        status, _ = self.transition(cid, "DRAFT", "SCHEDULED")
        self.assertEqual(status, 200)

        # SR-09: reason 必須
        self.transition(cid, "SCHEDULED", "PUBLISHED", publishedDate=TODAY, publishedUrl="https://example.com/a")
        for extra in ({}, {"reason": "  "}):
            status, res = self.transition(cid, "PUBLISHED", "SCHEDULED", **extra)
            self.assertEqual((status, res["error"]["details"][0]["field"]), (422, "reason"))
        status, _ = self.transition(cid, "PUBLISHED", "SCHEDULED", reason="訂正")
        self.assertEqual(status, 200)

        # 再公開で上書き → 訂正として CHANGE_LOG に残る（HR-07、HR-20）。同値なら残さない（HR-03）
        self.transition(cid, "SCHEDULED", "PUBLISHED", publishedDate="2026-11-30", publishedUrl="https://example.com/a")
        logs = self.rows("SELECT field_name, before_value, after_value FROM change_log "
                         "WHERE content_id=? ORDER BY change_log_id", cid)
        self.assertEqual([tuple(x) for x in logs], [("published_date", TODAY, "2026-11-30")])

    def test_past_scheduled_date_not_rejected_sr16(self):
        cid = self.make_content(initialBody="b", scheduledDate="2020-01-01")
        status, _ = self.transition(cid, "DRAFT", "SCHEDULED")
        self.assertEqual(status, 200)

    def test_updated_at_and_atomicity_sr13_sr14(self):
        cid = self.make_content(initialBody="b", scheduledDate="2026-12-20")
        db = connect(self.cfg.db_path)
        try:
            db.execute("UPDATE content SET updated_at='2026-01-01T00:00:00+00:00' WHERE content_id=?", (cid,))
            # 履歴の挿入を失敗させる一時トリガー: Status も戻る
            db.execute("CREATE TEMP TRIGGER boom BEFORE INSERT ON status_history "
                       "BEGIN SELECT RAISE(ABORT,'boom'); END")
            actor = resolve_actor(db)
            with self.assertRaises(sqlite3.DatabaseError):
                change_status(db, actor, self.clock, cid,
                              {"expectedCurrentStatus": "DRAFT", "targetStatus": "SCHEDULED"})
            self.assertEqual(db.execute("SELECT status, updated_at FROM content WHERE content_id=?",
                                        (cid,)).fetchone()[:], ("DRAFT", "2026-01-01T00:00:00+00:00"))
        finally:
            db.close()
        status, _ = self.transition(cid, "DRAFT", "SCHEDULED")
        self.assertEqual(status, 200)
        self.assertEqual(self.rows("SELECT updated_at FROM content WHERE content_id=?", cid)[0][0],
                         "2026-12-01T10:00:00+00:00")

    def test_save_version_atomicity(self):
        cid = self.make_content(initialBody="b")
        db = connect(self.cfg.db_path)
        try:
            db.execute("CREATE TEMP TRIGGER boom BEFORE UPDATE OF latest_version_id ON content "
                       "BEGIN SELECT RAISE(ABORT,'boom'); END")
            with self.assertRaises(sqlite3.DatabaseError):
                save_version(db, resolve_actor(db), self.clock, cid, {"body": "新"})
            self.assertEqual(db.execute("SELECT COUNT(*) FROM content_version WHERE content_id=?",
                                        (cid,)).fetchone()[0], 1)
        finally:
            db.close()


class TestHistoryEndpoints(P2Base):
    def test_status_history_and_change_log(self):
        cid = self.make_content(initialBody="b", scheduledDate="2026-12-20")
        self.transition(cid, "DRAFT", "SCHEDULED")
        self.req("PATCH", f"/contents/{cid}", {"cta": "new", "note": "memo"})

        # EP-17
        status, res = self.req("GET", f"/contents/{cid}/status-transitions")
        self.assertEqual(status, 200)
        self.assertEqual(res["meta"], {"total": 2, "offset": 0, "limit": 20})
        self.assertEqual([(h["fromStatus"], h["toStatus"]) for h in res["data"]],
                         [(None, "DRAFT"), ("DRAFT", "SCHEDULED")])
        self.assertEqual(res["data"][0]["changedAt"], "2026-12-01T10:00:00+00:00")
        # ページング
        status, res = self.req("GET", f"/contents/{cid}/status-transitions?limit=1&offset=1")
        self.assertEqual((len(res["data"]), res["meta"]["total"]), (1, 2))
        status, _ = self.req("GET", f"/contents/{cid}/status-transitions?limit=101")
        self.assertEqual(status, 400)

        # EP-18 と fieldName 絞り込み
        status, res = self.req("GET", f"/contents/{cid}/change-log")
        self.assertEqual({r["fieldName"] for r in res["data"]}, {"cta", "note"})
        status, res = self.req("GET", f"/contents/{cid}/change-log?fieldName=cta")
        self.assertEqual([(r["beforeValue"], r["afterValue"]) for r in res["data"]], [("cta", "new")])
        status, res = self.req("GET", f"/contents/{cid}/change-log?fieldName=nothing")
        self.assertEqual((res["data"], res["meta"]["total"]), ([], 0))
        # SQL 文字列の無害化（形式不正は 400）
        status, _ = self.req("GET", f"/contents/{cid}/change-log?fieldName=cta'%20OR%201=1--")
        self.assertEqual(status, 400)

        # 存在しない Content は 404
        for p in ("status-transitions", "change-log"):
            status, _ = self.req("GET", f"/contents/99999/{p}")
            self.assertEqual(status, 404)

    def test_history_is_append_only_via_api(self):
        """EP に更新・削除がない（HR-01）。"""
        cid = self.make_content()
        for m in ("PUT", "PATCH", "DELETE"):
            status, _ = self.req(m, f"/contents/{cid}/status-transitions", {})
            self.assertEqual(status, 400)
            status, _ = self.req(m, f"/contents/{cid}/change-log", {})
            self.assertEqual(status, 400)


class TestP2UI(P2Base):
    def test_content_detail_shows_status_panel_and_timeline(self):
        cid = self.make_content(initialBody="UI本文", scheduledDate="2026-12-20")
        status, body = self.req("GET", f"/ui/contents/{cid}")
        self.assertEqual(status, 200)
        self.assertIn("Status変更", body)
        self.assertIn("レビューに出す", body)
        self.assertIn("予定を確定する", body)
        self.assertNotIn("公開済みにする", body)  # 許可されない遷移は表示しない（SR-10）
        self.assertIn("変更履歴", body)
        self.assertIn("対象外", body)  # HR-19 の説明

        # フォームからの遷移 → 303、履歴に反映
        status, _ = self.req("POST", f"/ui/contents/{cid}/status", {
            "expectedCurrentStatus": "DRAFT", "targetStatus": "SCHEDULED", "reason": ""},
            content_type="application/x-www-form-urlencoded")
        self.assertIn(status, (200, 303))
        status, body = self.req("GET", f"/ui/contents/{cid}")
        self.assertIn("DRAFT → SCHEDULED", body)
        self.assertIn("公開済みにする", body)
        self.assertIn("下書きに戻す", body)

    def test_ui_status_errors_show_panel(self):
        cid = self.make_content()  # 版なし
        status, body = self.req("POST", f"/ui/contents/{cid}/status", {
            "expectedCurrentStatus": "DRAFT", "targetStatus": "CONTENT_REVIEW"},
            content_type="application/x-www-form-urlencoded")
        self.assertEqual(status, 422)
        self.assertIn("投稿文（最新版）", body)  # 不足項目パネル（SR-15）
        status, body = self.req("POST", f"/ui/contents/{cid}/status", {
            "expectedCurrentStatus": "PUBLISHED", "targetStatus": "SCHEDULED", "reason": "x"},
            content_type="application/x-www-form-urlencoded")
        self.assertEqual(status, 409)
        self.assertIn("他の操作で状態が変わりました", body)
        self.assertNotIn("Traceback", body)

    def test_ui_past_scheduled_notice_sr16(self):
        cid = self.make_content(initialBody="b", scheduledDate="2020-01-01")
        _, body = self.req("GET", f"/ui/contents/{cid}")
        self.assertIn("投稿予定日が過去です", body)

    def test_edit_screen_save_and_restore(self):
        cid = self.make_content(initialBody="初版")
        status, body = self.req("GET", f"/ui/contents/{cid}/edit")
        self.assertEqual(status, 200)
        self.assertIn("文面編集", body)
        self.assertIn("[必須]", body)
        self.assertIn("パスワード・APIキー", body)
        self.assertNotIn("生成", body)  # Q-50: 生成ボタン・追加指示欄は設けない

        status, _ = self.req("POST", f"/ui/contents/{cid}/versions", {"body": "改訂<b>版</b>"},
                             content_type="application/x-www-form-urlencoded")
        self.assertIn(status, (200, 303))
        status, body = self.req("GET", f"/ui/contents/{cid}/edit")
        self.assertIn("版2", body)
        self.assertIn("改訂&lt;b&gt;版&lt;/b&gt;", body)  # エスケープ
        self.assertNotIn("<b>版</b>", body)
        self.assertIn("この版を最新版にする", body)

        # 空本文は 422 でエラー表示、入力は保持
        status, body = self.req("POST", f"/ui/contents/{cid}/versions", {"body": "  "},
                                content_type="application/x-www-form-urlencoded")
        self.assertEqual(status, 422)
        self.assertIn("入力内容を確認してください", body)

        # 復元
        _, vers = self.req("GET", f"/contents/{cid}/versions")
        v1 = vers["data"][1]["versionId"]
        status, _ = self.req("POST", f"/ui/contents/{cid}/latest-version", {"latestVersionId": str(v1)},
                             content_type="application/x-www-form-urlencoded")
        self.assertIn(status, (200, 303))
        _, vers = self.req("GET", f"/contents/{cid}/versions")
        self.assertTrue(vers["data"][1]["isLatest"])
        status, _ = self.req("POST", f"/ui/contents/{cid}/latest-version", {"latestVersionId": "x"},
                             content_type="application/x-www-form-urlencoded")
        self.assertEqual(status, 422)

    def test_published_edit_notice(self):
        cid = self.make_content()
        self.to_published(cid)
        _, body = self.req("GET", f"/ui/contents/{cid}/edit")
        self.assertIn("公開済みです。変更は履歴に残ります", body)


class TestP2Security(P2Base):
    def test_logs_do_not_contain_body_or_reason(self):
        cid = self.make_content(initialBody="b", scheduledDate="2026-12-20")
        secret = "極秘本文 https://secret.example.com/token=abc"
        self.req("POST", f"/contents/{cid}/versions", {"body": secret})
        self.transition(cid, "DRAFT", "SCHEDULED", reason="極秘理由")
        self.transition(cid, "SCHEDULED", "PUBLISHED", publishedDate=TODAY,
                        publishedUrl="https://secret.example.com/pub")
        self.transition(cid, "SCHEDULED", "DRAFT")  # 409（想定違い）
        with open(self.app.log.path, encoding="utf-8") as f:
            text = f.read()
        for s in ("極秘本文", "極秘理由", "secret.example.com", "token=abc"):
            self.assertNotIn(s, text)
        self.assertIn("/contents/{contentId}/status-transitions", text)

    def test_error_responses_have_no_internal_info(self):
        cid = self.make_content()
        _, res = self.transition(cid, "DRAFT", "PUBLISHED")
        self.assertEqual(set(res["error"]), {"code", "message", "details"})
        self.assertNotIn("Traceback", str(res))

    def test_write_requires_origin_and_json(self):
        cid = self.make_content()
        status, _ = self.req("POST", f"/contents/{cid}/versions", {"body": "x"}, host="127.0.0.1")
        self.assertEqual(status, 201)
        status, _ = self.req("GET", f"/contents/{cid}/versions", host="evil.com")
        self.assertEqual(status, 400)


class TestTimeline(P2Base):
    def test_timeline_merges_sources_newest_first(self):
        cid = self.make_content(initialBody="b", scheduledDate="2026-12-20")
        self.transition(cid, "DRAFT", "SCHEDULED")
        self.req("PATCH", f"/contents/{cid}", {"cta": "c2"})
        db = connect(self.cfg.db_path)
        try:
            items = timeline(db, resolve_actor(db), cid)
        finally:
            db.close()
        self.assertEqual({i["kind"] for i in items}, {"STATUS", "VERSION", "CHANGE"})
        ats = [i["at"] for i in items]
        self.assertEqual(ats, sorted(ats, reverse=True))
        self.assertEqual(dt.datetime.fromisoformat(ats[0]), NOW)
