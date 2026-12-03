"""UX 改善（S1〜S6）のテスト。画面の統一・設計ID非表示・製品初期データ・下書き・日程編集。"""
import re

from bizcast.db import PRODUCT_SEEDS, SCHEMA_VERSION, connect, migrate
from bizcast.draft import DraftStore
from tests.test_p2 import P2Base

FORM = "application/x-www-form-urlencoded"
DESIGN_ID = re.compile(r"\b(SCN|SC|EP|SR|VR|RR|WR|PR|HR|OI)-\d")
BRIEF = {"campaignTitle": "UXテスト", "purpose": "目的", "targetAudienceText": "all", "productServiceText": "prod", "channelCode": "SLACK", "cta": "cta"}


def header_of(html):
    m = re.search(r"<header>(.*?)</header>", html, re.DOTALL)
    return re.sub(r'\s*class="active"|\s*aria-current="page"', "", m.group(1)) if m else None


class TestLayout(P2Base):
    PAGES = ("/", "/ui/calendar", "/ui/search", "/ui/briefs/new", "/ui/settings")

    def test_font_is_unified_and_header_is_identical(self):
        headers = set()
        for p in self.PAGES:
            status, html = self.req("GET", p)
            self.assertEqual(status, 200, p)
            self.assertIn("Hiragino Sans", html, p)
            self.assertNotIn("-apple-system", html, p)
            headers.add(re.sub(r"\s+", "", re.sub(r'class="[^"]*"', "", header_of(html) or "NONE")))
        self.assertNotIn("NONE", headers)
        self.assertEqual(len(headers), 1)

    def test_no_design_ids_on_screens(self):
        cid = self.make_content()
        pages = list(self.PAGES) + [
            f"/ui/contents/{cid}", f"/ui/contents/{cid}/edit", f"/ui/contents/{cid}/review",
            f"/ui/contents/{cid}/publish", "/ui/campaigns",
        ]
        for p in pages:
            status, html = self.req("GET", p)
            self.assertEqual(status, 200, p)
            self.assertIsNone(DESIGN_ID.search(re.sub(r"<script.*?</script>", "", html, flags=re.DOTALL)), p)

    def test_brief_labels(self):
        _, html = self.req("GET", "/ui/briefs/new")
        self.assertNotIn("Scheduled時に必須", html)
        self.assertIn("任意", html)


class TestHome(P2Base):
    def test_action_items_and_guide(self):
        _, html = self.req("GET", "/")
        self.assertIn("アクションアイテム", html)
        self.assertIn("ai-card", html)
        self.assertIn("<details", html)


class TestProductSeeds(P2Base):
    def test_seeded_and_selectable(self):
        rows = self.rows("SELECT name FROM product")
        self.assertGreaterEqual(len(rows), len(PRODUCT_SEEDS))
        _, html = self.req("GET", "/ui/briefs/new")
        self.assertIn("watsonx", html)
        self.assertIn('class="ms"', html)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM target_audience")[0][0], 0)

    def test_migration_idempotent_and_keeps_user_changes(self):
        db = connect(self.cfg.db_path)
        try:
            db.execute("UPDATE product SET is_enabled=0 WHERE name='watsonx'")
            db.execute("UPDATE product SET name='改名済み' WHERE name='Db2'")
            db.execute("PRAGMA user_version = 1")
            migrate(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(db.execute("SELECT is_enabled FROM product WHERE name='watsonx'").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM product WHERE name='watsonx'").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM product WHERE name='改名済み'").fetchone()[0], 1)
        finally:
            db.close()

    def test_register_on_the_fly(self):
        for path, key in (("/products", "productId"), ("/target-audiences", "targetAudienceId")):
            status, res = self.req("POST", path, {"name": "新規登録X"})
            self.assertEqual(status, 201, path)
            self.assertIn(key, res["data"])
            status, res = self.req("POST", path, {"name": "新規登録X"})
            self.assertEqual(status, 422)
            self.assertEqual(res["error"]["code"], "DUPLICATE_NAME")
            status, res = self.req("POST", path, {"name": "あ" * 101})
            self.assertEqual(status, 422)
            self.assertEqual(res["error"]["details"][0]["reason"], "TOO_LONG")


class TestDraft(P2Base):
    def test_put_restore_delete(self):
        status, _ = self.req("PUT", "/ui/briefs/draft", {"campaignTitle": "下書きタイトル", "productIds": ["1", "2"]})
        self.assertEqual(status, 200)
        _, html = self.req("GET", "/ui/briefs/new")
        self.assertIn("下書きタイトル", html)
        self.assertIn("下書きを復元しました", html)
        status, _ = self.req("DELETE", "/ui/briefs/draft", {})
        self.assertEqual(status, 200)
        _, html = self.req("GET", "/ui/briefs/new")
        self.assertNotIn("下書きタイトル", html)
        self.assertNotIn("下書きを復元しました", html)

    def test_invalid_input(self):
        for bad in ({"campaignTitle": 1}, {"campaignTitle": "a" * 2001}, {"productIds": "x"},
                    {"productIds": ["1", 2]}, {"productIds": ["a"]}, ["x"]):
            status, _ = self.req("PUT", "/ui/briefs/draft", bad)
            self.assertEqual(status, 400, bad)
        status, _ = self.req("PUT", "/ui/briefs/draft", {"unknown": "x", "campaignTitle": "ok"})
        self.assertEqual(status, 200)
        s = DraftStore()
        s.put({"unknown": "x", "campaignTitle": "t"})
        self.assertEqual(s.get(), {"campaignTitle": "t"})

    def test_cleared_after_create_and_kept_on_error(self):
        self.req("PUT", "/ui/briefs/draft", {"campaignTitle": "保持テスト", "purpose": "p"})
        status, html = self.req("POST", "/ui/briefs", {"campaignTitle": "保持テスト", "channelCode": "SLACK"}, FORM)
        self.assertEqual(status, 422)
        self.assertIn("保持テスト", html)
        _, html = self.req("GET", "/ui/briefs/new")
        self.assertIn("下書きを復元しました", html)
        status, _ = self.req("POST", "/ui/briefs", BRIEF, FORM)
        self.assertEqual(status, 200)  # urlopen がリダイレクトを辿る
        _, html = self.req("GET", "/ui/briefs/new")
        self.assertNotIn("下書きを復元しました", html)

    def test_copy_and_draft_offers_restore_link(self):
        cid = self.make_content()
        self.req("PUT", "/ui/briefs/draft", {"campaignTitle": "下書きだけ"})
        _, html = self.req("GET", f"/ui/briefs/new?copyContentId={cid}")
        self.assertIn("restoreDraft=1", html)
        self.assertNotIn("下書きを復元しました", html)
        _, html = self.req("GET", f"/ui/briefs/new?copyContentId={cid}&restoreDraft=1")
        self.assertIn("下書きを復元しました", html)

    def test_memory_only(self):
        self.req("PUT", "/ui/briefs/draft", {"campaignTitle": "ログ秘匿テスト文字列"})
        with open(self.app.log.path, encoding="utf-8") as f:
            self.assertNotIn("ログ秘匿テスト文字列", f.read())
        self.assertEqual(DraftStore().get(), None)


class TestEditFields(P2Base):
    def test_update_schedule_then_transition(self):
        cid = self.make_content()
        self.req("POST", f"/contents/{cid}/versions", {"body": "本文"})
        _, html = self.req("GET", f"/ui/contents/{cid}")
        self.assertIn("edit-fields", html)
        self.assertIn('href="#edit-fields"', html)
        status, _ = self.req("POST", f"/ui/contents/{cid}/fields", {
            "scheduledDate": "2026-12-20", "expiresAt": "", "reviewDueDate": "", "postingUrl": "", "cta": "cta", "note": "",
        }, FORM)
        self.assertEqual(status, 200)
        self.assertEqual(self.rows("SELECT scheduled_date FROM content WHERE content_id=?", cid)[0][0], "2026-12-20")
        self.assertTrue(self.rows("SELECT * FROM change_log WHERE content_id=?", cid))
        status, _ = self.transition(cid, "DRAFT", "SCHEDULED")
        self.assertEqual(status, 200)

    def test_invalid_date_keeps_input(self):
        cid = self.make_content()
        status, html = self.req("POST", f"/ui/contents/{cid}/fields", {
            "scheduledDate": "2026-13-99", "cta": "保持するCTA",
        }, FORM)
        self.assertEqual(status, 422)
        self.assertIn("2026-13-99", html)
        self.assertIn("保持するCTA", html)

    def test_cannot_clear_scheduled_date_when_scheduled(self):
        cid = self.make_content()
        self.to_scheduled(cid)
        status, _ = self.req("POST", f"/ui/contents/{cid}/fields", {"scheduledDate": "", "cta": "cta"}, FORM)
        self.assertEqual(status, 422)
        self.assertEqual(self.rows("SELECT scheduled_date FROM content WHERE content_id=?", cid)[0][0], "2026-12-20")
