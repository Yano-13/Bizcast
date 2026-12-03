"""P3 テスト（Review・Reviewer。EP-20〜EP-24、RR-01〜RR-11、PR-36〜PR-38、SR-33、HR-06、HR-16）。"""
import sqlite3

from bizcast.db import connect
from tests.test_p2 import P2Base

FORM = "application/x-www-form-urlencoded"


class TestRecordReview(P2Base):
    def test_record_and_list(self):
        cid = self.make_content(initialBody="v1")
        self.req("POST", f"/contents/{cid}/versions", {"body": "v2"})
        db = connect(self.cfg.db_path)
        db.execute("UPDATE content SET updated_at='2026-01-01T00:00:00+00:00' WHERE content_id=?", (cid,))
        db.close()

        status, res = self.req("POST", f"/contents/{cid}/reviews", {
            "comment": "  要修正  ", "revisionNote": "日付を直す", "result": "REVISION_REQUESTED",
            "checks": [{"checkCode": "DATE", "checkResult": "NG", "note": "予定日と不一致"},
                       {"checkCode": "CTA", "checkResult": "OK"}],
        })
        self.assertEqual(status, 201)
        d = res["data"]
        self.assertEqual((d["targetVersionNo"], d["isTargetLatest"]), (2, True))  # 既定は最新版（RR-05）
        self.assertEqual(d["comment"], "要修正")
        self.assertEqual(d["recordedBy"], 1)
        self.assertEqual(d["reviewedAt"], "2026-12-01T10:00:00+00:00")  # サーバが設定（RR-06）
        self.assertEqual([(c["checkCode"], c["checkResult"]) for c in d["checks"]],
                         [("DATE", "NG"), ("CTA", "OK")])

        # Status は変わらない（SR-11、RR-04）／updated_at は更新（HR-06）
        c = self.rows("SELECT status, updated_at FROM content WHERE content_id=?", cid)[0]
        self.assertEqual((c["status"], c["updated_at"]), ("DRAFT", "2026-12-01T10:00:00+00:00"))

        # 古い版を対象にした後続のレビュー → 一覧は降順、最新は isLatest（RR-08）
        _, vers = self.req("GET", f"/contents/{cid}/versions")
        v1 = vers["data"][1]["versionId"]
        status, res = self.req("POST", f"/contents/{cid}/reviews", {"targetVersionId": v1, "result": "APPROVED"})
        self.assertEqual((status, res["data"]["isTargetLatest"]), (201, False))
        status, res = self.req("GET", f"/contents/{cid}/reviews")
        self.assertEqual(status, 200)
        self.assertEqual(res["meta"]["total"], 2)
        self.assertEqual([r["isLatest"] for r in res["data"]], [True, False])  # 同時刻は reviewId 降順
        self.assertEqual(len(res["data"][1]["checks"]), 2)
        status, res = self.req("GET", f"/contents/{cid}/reviews?limit=1&offset=1")
        self.assertEqual((len(res["data"]), res["meta"]["total"]), (1, 2))

    def test_any_status_including_published_rr01(self):
        cid = self.make_content()
        self.to_published(cid)
        status, _ = self.req("POST", f"/contents/{cid}/reviews", {"comment": "公開後の確認"})
        self.assertEqual(status, 201)
        self.assertEqual(self.rows("SELECT status FROM content WHERE content_id=?", cid)[0][0], "PUBLISHED")

    def test_no_reviewer_needed_rr09_and_checks_optional_rr02(self):
        cid = self.make_content(initialBody="b")
        self.assertEqual(self.req("GET", f"/contents/{cid}/reviewers")[1]["data"], [])
        # 1観点も選ばずに保存できる（コメントのみ）
        status, res = self.req("POST", f"/contents/{cid}/reviews", {"comment": "ok", "checks": []})
        self.assertEqual((status, res["data"]["checks"]), (201, []))
        # NOT_CHECKED の明示だけでも「観点1件以上」として保存できる（RR-07）
        status, _ = self.req("POST", f"/contents/{cid}/reviews",
                             {"checks": [{"checkCode": "URL", "checkResult": "NOT_CHECKED"}]})
        self.assertEqual(status, 201)

    def test_validation(self):
        cid = self.make_content(initialBody="b")
        # RR-07: すべて空は 422
        for body in ({}, {"comment": "  ", "revisionNote": "", "result": "", "checks": []}):
            status, res = self.req("POST", f"/contents/{cid}/reviews", body)
            self.assertEqual((status, res["error"]["details"][0]["reason"]), (422, "AT_LEAST_ONE_REQUIRED"))
        bad = [
            {"comment": 1}, {"comment": "x" * 5001}, {"result": "MAYBE"}, {"checks": "x"}, {"checks": ["x"]},
            {"checks": [{"checkCode": "NOPE", "checkResult": "OK"}]},
            {"checks": [{"checkCode": "CTA", "checkResult": "GOOD"}]},
            {"checks": [{"checkCode": "CTA"}]},
            {"checks": [{"checkCode": "CTA", "checkResult": "OK", "note": 5}]},
            {"checks": [{"checkCode": "CTA", "checkResult": "OK", "note": "x" * 1001}]},
            {"comment": "a", "checks": [{"checkCode": "CTA", "checkResult": "OK"},
                                         {"checkCode": "CTA", "checkResult": "NG"}]},  # RR-03 重複
            {"comment": "a", "targetVersionId": "1"}, {"comment": "a", "targetVersionId": True},
            {"comment": "a", "targetVersionId": 99999},
        ]
        for body in bad:
            status, _ = self.req("POST", f"/contents/{cid}/reviews", body)
            self.assertEqual(status, 422, body)
        # 他 Content の版は対象にできない
        other = self.make_content(initialBody="他")
        ov = self.req("GET", f"/contents/{other}/versions")[1]["data"][0]["versionId"]
        status, res = self.req("POST", f"/contents/{cid}/reviews", {"comment": "a", "targetVersionId": ov})
        self.assertEqual((status, res["error"]["details"][0]["reason"]), (422, "NOT_A_VERSION_OF_CONTENT"))
        # 版がなければ対象版が決まらない
        empty = self.make_content()
        status, res = self.req("POST", f"/contents/{empty}/reviews", {"comment": "a"})
        self.assertEqual((status, res["error"]["details"][0]["field"]), (422, "targetVersionId"))
        # 存在しない Content は 404
        self.assertEqual(self.req("POST", "/contents/99999/reviews", {"comment": "a"})[0], 404)
        self.assertEqual(self.req("GET", "/contents/99999/reviews")[0], 404)
        # 失敗では何も追記されない
        self.assertEqual(self.rows("SELECT COUNT(*) FROM review")[0][0], 0)

    def test_append_only_pr38(self):
        cid = self.make_content(initialBody="b")
        self.req("POST", f"/contents/{cid}/reviews",
                 {"comment": "a", "checks": [{"checkCode": "CTA", "checkResult": "OK"}]})
        for m in ("PUT", "PATCH", "DELETE"):  # 更新・削除の EP は提供しない
            self.assertEqual(self.req(m, f"/contents/{cid}/reviews", {})[0], 400)
            self.assertEqual(self.req(m, f"/contents/{cid}/reviews/1", {})[0], 404)
        db = connect(self.cfg.db_path)
        try:
            for sql in ("UPDATE review SET comment='x'", "DELETE FROM review",
                        "UPDATE review_check SET note='x'", "DELETE FROM review_check"):
                with self.assertRaises(sqlite3.DatabaseError):
                    db.execute(sql)
        finally:
            db.close()

    def test_atomic_insert(self):
        """観点の挿入に失敗したら Review も updated_at も戻る（V-03）。"""
        from bizcast.authz import resolve_actor
        from bizcast.review import record_review
        cid = self.make_content(initialBody="b")
        db = connect(self.cfg.db_path)
        try:
            db.execute("CREATE TEMP TRIGGER boom BEFORE INSERT ON review_check "
                       "BEGIN SELECT RAISE(ABORT,'boom'); END")
            with self.assertRaises(sqlite3.DatabaseError):
                record_review(db, resolve_actor(db), self.clock, cid,
                              {"checks": [{"checkCode": "CTA", "checkResult": "OK"}]})
            self.assertEqual(db.execute("SELECT COUNT(*) FROM review").fetchone()[0], 0)
        finally:
            db.close()

    def test_review_makes_content_not_deletable_pr09(self):
        cid = self.make_content(initialBody="b")
        self.req("POST", f"/contents/{cid}/reviews", {"comment": "a"})
        status, res = self.req("DELETE", f"/contents/{cid}")
        self.assertEqual((status, res["error"]["code"]), (422, "CONTENT_NOT_DELETABLE"))


class TestReviewers(P2Base):
    def test_add_list_remove_with_change_log(self):
        cid = self.make_content()
        # EP-22: 本人を指定（201）。再指定は 200 で何も変えない
        status, res = self.req("POST", f"/contents/{cid}/reviewers", {"userId": 1})
        self.assertEqual((status, res["data"]["reviewerUserIds"]), (201, [1]))
        status, _ = self.req("POST", f"/contents/{cid}/reviewers", {"userId": 1})
        self.assertEqual(status, 200)
        # EP-24
        status, res = self.req("GET", f"/contents/{cid}/reviewers")
        self.assertEqual([r["userId"] for r in res["data"]], [1])
        # HR-16: 変更前後を記録（再指定は記録しない）
        logs = self.rows("SELECT before_value, after_value FROM change_log "
                         "WHERE content_id=? AND field_name='reviewers'", cid)
        self.assertEqual([tuple(x) for x in logs], [(None, "1")])
        # EP-23
        status, res = self.req("DELETE", f"/contents/{cid}/reviewers/1")
        self.assertEqual((status, res["data"]["reviewerUserIds"]), (200, []))
        logs = self.rows("SELECT before_value, after_value FROM change_log "
                         "WHERE content_id=? AND field_name='reviewers' ORDER BY change_log_id", cid)
        self.assertEqual([tuple(x) for x in logs], [(None, "1"), ("1", None)])
        self.assertEqual(self.req("DELETE", f"/contents/{cid}/reviewers/1")[0], 404)
        # Reviewer の変更は updated_at を更新しない（docs/02 §5.3）
        self.assertEqual(self.rows("SELECT updated_at FROM content WHERE content_id=?", cid)[0][0],
                         "2026-12-01T10:00:00+00:00")  # 作成時のまま（同一の固定時刻）

    def test_validation(self):
        cid = self.make_content()
        for body in ({}, {"userId": "1"}, {"userId": True}, {"userId": None}):
            self.assertEqual(self.req("POST", f"/contents/{cid}/reviewers", body)[0], 422)
        status, res = self.req("POST", f"/contents/{cid}/reviewers", {"userId": 999})
        self.assertEqual((status, res["error"]["details"][0]["reason"]), (422, "UNKNOWN_USER"))
        for m, p in (("POST", "reviewers"), ("GET", "reviewers"), ("DELETE", "reviewers/1")):
            self.assertEqual(self.req(m, f"/contents/99999/{p}", {} if m != "GET" else None)[0], 404)
        self.assertEqual(self.req("DELETE", f"/contents/{cid}/reviewers/abc.x")[0], 404)

    def test_initial_reviewers_from_ep01_visible(self):
        cid = self.make_content(reviewerUserIds=[1])
        self.assertEqual([r["userId"] for r in self.req("GET", f"/contents/{cid}/reviewers")[1]["data"]], [1])


class TestReviewUI(P2Base):
    def test_screen_shows_seven_checks_and_basis(self):
        cid = self.make_content(initialBody="UI本文", scheduledDate="2026-12-20")
        status, body = self.req("GET", f"/ui/contents/{cid}/review")
        self.assertEqual(status, 200)
        for label in ("対象者が明確か", "CTAが明確か", "日付や期限が正しく記載されているか", "URLが設定されているか",
                      "必須情報が含まれているか", "チャネルに適した長さ・トーンか", "古い情報・期限切れ情報が含まれていないか"):
            self.assertIn(label, body)
        self.assertIn("拠り所", body)
        self.assertIn("警告④", body)  # 観点7の注記
        self.assertIn("UI本文", body)
        self.assertIn("[任意]", body)
        self.assertNotIn("すべてOK", body)  # Q-24
        self.assertIn("追記のみ", body)
        self.assertEqual(body.count(" checked"), 8)  # 初期は7観点と結果のすべてが「選択なし」

    def test_save_from_form_and_history(self):
        cid = self.make_content(initialBody="本文<script>")
        status, _ = self.req("POST", f"/ui/contents/{cid}/reviews", {
            "targetVersionId": "1", "check_CTA": "OK", "note_CTA": "", "check_DATE": "NG", "note_DATE": "要確認<b>",
            "check_URL": "", "comment": "メモ", "revisionNote": "", "result": "REVISION_REQUESTED"},
            content_type=FORM)
        self.assertIn(status, (200, 303))
        _, body = self.req("GET", f"/ui/contents/{cid}/review")
        self.assertIn("修正依頼", body)
        self.assertIn("OK 1 / NG 1 / 未確認 0", body)
        self.assertIn("要確認&lt;b&gt;", body)
        self.assertIn("&lt;script&gt;", body)
        self.assertNotIn("<script>", body)
        self.assertIn("最新", body)
        # 選択なしの観点は作成しない（RR-03）
        self.assertEqual(self.rows("SELECT COUNT(*) FROM review_check")[0][0], 2)
        # 履歴タブ相当に Review が統合される
        _, detail = self.req("GET", f"/ui/contents/{cid}")
        self.assertIn("Review記録: 版1（修正依頼）", detail)

    def test_empty_form_422_keeps_input(self):
        cid = self.make_content(initialBody="b")
        status, body = self.req("POST", f"/ui/contents/{cid}/reviews", {
            "targetVersionId": "1", "comment": " ", "result": ""}, content_type=FORM)
        self.assertEqual(status, 422)
        self.assertIn("いずれか1つ以上", body)
        status, body = self.req("POST", f"/ui/contents/{cid}/reviews", {
            "targetVersionId": "1", "comment": " ", "check_CTA": "BAD"}, content_type=FORM)
        self.assertEqual(status, 422)

    def test_old_version_notice_and_no_version(self):
        cid = self.make_content(initialBody="古い")
        self.req("POST", f"/contents/{cid}/versions", {"body": "新しい"})
        v1 = self.req("GET", f"/contents/{cid}/versions")[1]["data"][1]["versionId"]
        _, body = self.req("GET", f"/ui/contents/{cid}/review?versionId={v1}")
        self.assertIn("最新版ではありません", body)
        self.assertEqual(self.req("GET", f"/ui/contents/{cid}/review?versionId=x")[0], 400)
        self.assertEqual(self.req("GET", f"/ui/contents/{cid}/review?versionId=99999")[0], 404)
        empty = self.make_content()
        _, body = self.req("GET", f"/ui/contents/{empty}/review")
        self.assertIn("投稿文の版がありません", body)
        self.assertNotIn("Reviewを保存", body)

    def test_rr04_confirmations_and_proposal(self):
        cid = self.make_content(initialBody="b", scheduledDate="2026-12-20")
        self.transition(cid, "DRAFT", "CONTENT_REVIEW")
        self.req("POST", f"/contents/{cid}/reviews", {"result": "REVISION_REQUESTED"})
        _, review_page = self.req("GET", f"/ui/contents/{cid}/review")
        self.assertIn("差し戻しますか？", review_page)
        _, detail = self.req("GET", f"/ui/contents/{cid}")
        self.assertIn("最新のレビューは修正依頼のままです", detail)  # SR-04
        # 拒否はしない
        self.assertEqual(self.transition(cid, "CONTENT_REVIEW", "SCHEDULED")[0], 200)
        # 承認が最新ならメッセージなし
        cid2 = self.make_content(initialBody="b", scheduledDate="2026-12-20")
        self.transition(cid2, "DRAFT", "CONTENT_REVIEW")
        self.req("POST", f"/contents/{cid2}/reviews", {"result": "APPROVED"})
        self.assertNotIn("修正依頼のまま", self.req("GET", f"/ui/contents/{cid2}")[1])

    def test_rr05_notice_on_edit_screen(self):
        cid = self.make_content(initialBody="b")
        self.assertNotIn("Review済みの版", self.req("GET", f"/ui/contents/{cid}/edit")[1])
        self.req("POST", f"/contents/{cid}/reviews", {"comment": "a"})
        self.assertIn("Review済みの版（版1）から最新版が変わります", self.req("GET", f"/ui/contents/{cid}/edit")[1])


class TestP3Security(P2Base):
    def test_logs_and_errors_have_no_review_text(self):
        cid = self.make_content(initialBody="b")
        self.req("POST", f"/contents/{cid}/reviews", {"comment": "極秘コメント", "revisionNote": "極秘修正",
                                                      "checks": [{"checkCode": "CTA", "checkResult": "NG",
                                                                  "note": "極秘補足"}]})
        _, res = self.req("POST", f"/contents/{cid}/reviews", {"comment": "極秘2", "result": "BAD"})
        self.assertEqual(set(res["error"]), {"code", "message", "details"})
        with open(self.app.log.path, encoding="utf-8") as f:
            text = f.read()
        for s in ("極秘コメント", "極秘修正", "極秘補足", "極秘2"):
            self.assertNotIn(s, text)
        self.assertIn("/contents/{contentId}/reviews", text)
