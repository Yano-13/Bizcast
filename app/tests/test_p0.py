"""P0 基盤テスト（docs/09 §6.1 の回帰観点。DoD-2・DoD-3・DoD-6）。"""
import datetime as dt
import json
import os
import socket
import sqlite3
import stat
import tempfile
import unittest
import urllib.error
import urllib.request

from bizcast import authz, maintenance
from bizcast.app import Scheduler, create_app
from bizcast.clock import UTC, Clock, from_db, to_db, years_ago
from bizcast.config import Config
from bizcast.db import APPEND_ONLY, SCHEMA_VERSION, connect, open_db, tx
from bizcast.errors import AppError, StartupError
from bizcast.oplog import OpsLog
from bizcast.server import build_router, make_server, ok

NOW = dt.datetime(2026, 11, 30, 8, 0, 0, tzinfo=UTC)


def read_text(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


class Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.home = os.path.join(self._td.name, "home")
        self.bk = os.path.join(self._td.name, "bk")
        self.clock = Clock(lambda: NOW)
        self.cfg = Config(home=self.home, backup_dir=self.bk, port=0)

    def make_app(self, clock=None):
        app = create_app(self.cfg, clock or self.clock)
        self.addCleanup(app.close)
        return app

    def db_file(self):
        db = open_db(os.path.join(self._td.name, "x.db"))
        self.addCleanup(db.close)
        return db


def add_user(db, now="2026-01-01T00:00:00+00:00"):
    db.execute("INSERT INTO app_user(display_name, created_at) VALUES('本人', ?)", (now,))
    return db.execute("SELECT user_id FROM app_user").fetchone()[0]


def seed_content(db, uid, status="DRAFT", at="2026-01-01T00:00:00+00:00"):
    db.execute("INSERT INTO campaign(campaign_title,purpose,created_by,created_at,updated_at) VALUES('c','p',?,?,?)",
               (uid, at, at))
    cur = db.execute("INSERT INTO content(campaign_id,channel_code,cta,status,owner_user_id,created_by,"
                     "created_at,updated_at) VALUES(1,'SLACK','go',?,?,?,?,?)", (status, uid, uid, at, at))
    return cur.lastrowid


def add_version(db, cid, uid, at, n=1):
    return db.execute("INSERT INTO content_version(content_id,version_no,body,origin,saved_by,saved_at)"
                      " VALUES(?,?, 'b','MANUAL_EDIT',?,?)", (cid, n, uid, at)).lastrowid


class TestClock(unittest.TestCase):
    def test_utc_storage_and_roundtrip(self):
        jst = dt.timezone(dt.timedelta(hours=9))
        s = to_db(dt.datetime(2026, 1, 1, 9, 0, tzinfo=jst))
        self.assertEqual(s, "2026-01-01T00:00:00+00:00")
        self.assertEqual(from_db(s), dt.datetime(2026, 1, 1, tzinfo=UTC))

    def test_naive_rejected(self):
        with self.assertRaises(ValueError):
            to_db(dt.datetime(2026, 1, 1))
        with self.assertRaises(ValueError):
            Clock(lambda: dt.datetime(2026, 1, 1)).now()

    def test_today_uses_local_date_not_utc(self):  # Q-17/Q-52
        jst = dt.timezone(dt.timedelta(hours=9))
        c = Clock(lambda: dt.datetime(2026, 1, 1, 20, 0, tzinfo=UTC), local_tz=jst)
        self.assertEqual(c.today(), dt.date(2026, 1, 2))
        self.assertEqual(c.now_db(), "2026-01-01T20:00:00+00:00")

    def test_today_follows_local_tz_but_storage_does_not(self):
        a = Clock(lambda: NOW, local_tz=dt.timezone(dt.timedelta(hours=-10)))
        b = Clock(lambda: NOW, local_tz=dt.timezone(dt.timedelta(hours=14)))
        self.assertEqual(a.now_db(), b.now_db())
        self.assertNotEqual(a.today(), b.today())

    def test_years_ago_leap_day(self):
        self.assertEqual(years_ago(dt.datetime(2028, 2, 29, tzinfo=UTC), 5), dt.datetime(2023, 2, 28, tzinfo=UTC))


class TestErrors(unittest.TestCase):
    def test_body_shape_and_generic_message(self):
        e = AppError(422, "VALIDATION_FAILED", [{"field": "cta", "reason": "REQUIRED"},
                                                {"field": "purpose", "reason": "REQUIRED"}])
        b = e.body()["error"]
        self.assertEqual(set(b), {"code", "message", "details"})
        self.assertEqual(len(b["details"]), 2)  # 不足項目は全件（SR-15）
        self.assertNotIn("Traceback", json.dumps(b))

    def test_unknown_status_falls_back_to_generic(self):
        self.assertEqual(AppError(418, "X").body()["error"]["message"],
                         AppError(500, "X").body()["error"]["message"])


class TestConfig(Base):
    def test_backup_dir_must_differ_from_home(self):
        with self.assertRaises(StartupError):
            Config(home=self.home, backup_dir=self.home, port=1).checked()

    def test_port_range(self):
        with self.assertRaises(StartupError):
            Config(home=self.home, backup_dir=self.bk, port=70000).checked()

    def test_no_host_setting(self):  # V-08: アドレスは設定で変えられない
        self.assertFalse(hasattr(self.cfg, "host"))
        with self.assertRaises(TypeError):
            Config(home="a", backup_dir="b", host="0.0.0.0")


class TestSchema(Base):
    def test_tables_and_version(self):
        db = self.db_file()
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        entities = {"app_user", "role", "membership", "share_grant", "channel", "channel_metric", "target_audience",
                    "product", "campaign", "campaign_target_audience", "campaign_product", "content",
                    "content_reviewer", "content_version", "review", "review_check", "status_history",
                    "change_log", "performance", "performance_value", "attachment", "warning_ack"}
        self.assertTrue(entities <= names)  # docs/02 の22エンティティ
        self.assertEqual(len(entities), 22)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
        self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_seeds_and_no_membership_rows(self):
        db = self.db_file()
        self.assertEqual(db.execute("SELECT COUNT(*) FROM channel").fetchone()[0], 7)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM membership").fetchone()[0], 0)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM share_grant").fetchone()[0], 0)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM channel_metric WHERE channel_code='SLACK'"
                                    " AND metric_code='EMAIL_OPEN'").fetchone()[0], 0)  # 適用外

    def test_permissions_and_wal(self):  # V-07・V-10
        db = self.db_file()
        p = os.path.join(self._td.name, "x.db")
        self.assertEqual(mode(p), 0o600)
        self.assertEqual(mode(os.path.dirname(p)) & 0o077, 0)
        self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_timestamp_must_be_utc_format(self):  # Q-52
        db = self.db_file()
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO app_user(display_name, created_at) VALUES('x','2026-01-01T00:00:00')")
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO app_user(display_name, created_at) VALUES('x','2026-01-01T09:00:00+09:00')")

    def test_blank_and_range_checks(self):
        db = self.db_file()
        uid = add_user(db)
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO campaign(campaign_title,purpose,created_by,created_at,updated_at)"
                       " VALUES('  ','p',?,?,?)", (uid,) + ("2026-01-01T00:00:00+00:00",) * 2)
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO campaign(campaign_title,purpose,start_date,end_date,created_by,created_at,"
                       "updated_at) VALUES('a','p','2026-02-01','2026-01-01',?,?,?)",
                       (uid,) + ("2026-01-01T00:00:00+00:00",) * 2)

    def test_attachment_exactly_one_owner(self):
        db = self.db_file()
        uid = add_user(db)
        cid = seed_content(db, uid)
        at = "2026-01-01T00:00:00+00:00"
        for camp, cont in ((None, None), (1, cid)):
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO attachment(campaign_id,content_id,kind,location,added_by,added_at)"
                           " VALUES(?,?, 'IMAGE','http://x',?,?)", (camp, cont, uid, at))
        db.execute("INSERT INTO attachment(campaign_id,kind,location,added_by,added_at)"
                   " VALUES(1,'REFERENCE','http://x',?,?)", (uid, at))

    def test_fk_enforced(self):
        db = self.db_file()
        uid = add_user(db)
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO content(campaign_id,channel_code,cta,status,owner_user_id,created_by,created_at,"
                       "updated_at) VALUES(999,'SLACK','c','DRAFT',?,?,?,?)",
                       (uid, uid) + ("2026-01-01T00:00:00+00:00",) * 2)


class TestAppendOnly(Base):  # V-02
    def setUp(self):
        super().setUp()
        self.db = self.db_file()
        self.uid = add_user(self.db)
        self.cid = seed_content(self.db, self.uid, "SCHEDULED")
        at = "2026-01-02T00:00:00+00:00"
        self.vid = add_version(self.db, self.cid, self.uid, at)
        self.rid = self.db.execute("INSERT INTO review(content_id,target_version_id,recorded_by,reviewed_at)"
                                   " VALUES(?,?,?,?)", (self.cid, self.vid, self.uid, at)).lastrowid
        self.db.execute("INSERT INTO review_check(review_id,check_code) VALUES(?, 'CTA')", (self.rid,))
        self.db.execute("INSERT INTO status_history(content_id,from_status,to_status,changed_by,changed_at)"
                        " VALUES(?, 'DRAFT','SCHEDULED',?,?)", (self.cid, self.uid, at))
        self.db.execute("INSERT INTO change_log(content_id,field_name,changed_by,changed_at) VALUES(?, 'cta',?,?)",
                        (self.cid, self.uid, at))
        pid = self.db.execute("INSERT INTO performance(content_id,fetched_at,source,recorded_by) VALUES(?,?,'MANUAL',?)",
                              (self.cid, at, self.uid)).lastrowid
        self.db.execute("INSERT INTO performance_value(performance_id,metric_code,value) VALUES(?, 'LIKE', 1)", (pid,))

    def test_update_and_delete_rejected_for_all_seven(self):
        sets = {"content_version": "body='x'", "review": "comment='x'", "review_check": "note='x'",
                "status_history": "reason='x'", "change_log": "after_value='x'",
                "performance": "source='API'", "performance_value": "value=2"}
        self.assertEqual(set(sets), set(APPEND_ONLY))
        for t, s in sets.items():
            with self.subTest(t=t, op="update"), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(f"UPDATE {t} SET {s}")
            with self.subTest(t=t, op="delete"), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(f"DELETE FROM {t}")

    def test_maintenance_flag_alone_cannot_delete_recent(self):
        self.db.execute("UPDATE maint_state SET active=1, cutoff='2000-01-01T00:00:00+00:00'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("DELETE FROM content_version")
        self.db.execute("UPDATE maint_state SET active=0")

    def test_performance_not_deletable_even_in_maintenance(self):
        self.db.execute("UPDATE maint_state SET active=1, cutoff='9999-01-01T00:00:00+00:00'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("DELETE FROM performance_value")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("DELETE FROM performance")
        self.db.execute("UPDATE maint_state SET active=0")

    def test_content_delete_only_when_fresh(self):  # PR-09
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("DELETE FROM content WHERE content_id=?", (self.cid,))
        c2 = self.db.execute("INSERT INTO content(campaign_id,channel_code,cta,status,owner_user_id,created_by,"
                             "created_at,updated_at) VALUES(1,'SLACK','c','DRAFT',?,?,?,?)",
                             (self.uid, self.uid) + ("2026-01-01T00:00:00+00:00",) * 2).lastrowid
        at = "2026-01-01T00:00:00+00:00"
        self.db.execute("INSERT INTO status_history(content_id,from_status,to_status,changed_by,changed_at)"
                        " VALUES(?,NULL,'DRAFT',?,?)", (c2, self.uid, at))
        self.db.execute("INSERT INTO change_log(content_id,field_name,changed_by,changed_at) VALUES(?,'cta',?,?)",
                        (c2, self.uid, at))
        with tx(self.db):  # 履歴も合わせて削除できる
            self.db.execute("DELETE FROM status_history WHERE content_id=?", (c2,))
            self.db.execute("DELETE FROM change_log WHERE content_id=?", (c2,))
            self.db.execute("DELETE FROM content WHERE content_id=?", (c2,))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM content WHERE content_id=?", (c2,)).fetchone()[0], 0)

    def test_content_with_version_not_deletable(self):
        c2 = seed_content_only(self.db, self.uid)
        add_version(self.db, c2, self.uid, "2026-01-02T00:00:00+00:00")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("DELETE FROM content WHERE content_id=?", (c2,))


def seed_content_only(db, uid):
    at = "2026-01-01T00:00:00+00:00"
    return db.execute("INSERT INTO content(campaign_id,channel_code,cta,status,owner_user_id,created_by,created_at,"
                      "updated_at) VALUES(1,'SLACK','c','DRAFT',?,?,?,?)", (uid, uid, at, at)).lastrowid


class TestTx(Base):  # V-03
    def test_rollback_on_error(self):
        db = self.db_file()
        with self.assertRaises(RuntimeError), tx(db):
            db.execute("INSERT INTO app_user(display_name, created_at) VALUES('a','2026-01-01T00:00:00+00:00')")
            raise RuntimeError("boom")
        self.assertEqual(db.execute("SELECT COUNT(*) FROM app_user").fetchone()[0], 0)
        self.assertFalse(db.in_transaction)

    def test_commit(self):
        db = self.db_file()
        with tx(db):
            add_user(db)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM app_user").fetchone()[0], 1)


class TestMigration(Base):
    def test_idempotent_reopen_keeps_data(self):
        p = os.path.join(self._td.name, "m.db")
        db = open_db(p)
        add_user(db)
        db.close()
        db = open_db(p)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM app_user").fetchone()[0], 1)

    def test_newer_schema_refused(self):
        p = os.path.join(self._td.name, "n.db")
        db = open_db(p)
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
        db.close()
        with self.assertRaises(StartupError):
            open_db(p)

    def test_failed_migration_rolls_back(self):
        from bizcast import db as dbm
        p = os.path.join(self._td.name, "f.db")
        old = dbm.MIGRATIONS
        dbm.MIGRATIONS = [(1, lambda: "CREATE TABLE t1(a); CREATE TABLE t1(a);")]
        try:
            with self.assertRaises(sqlite3.Error):
                open_db(p)
        finally:
            dbm.MIGRATIONS = old
        c = connect(p)
        self.addCleanup(c.close)
        self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 0)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0], 0)

    def test_backup_taken_before_applying_to_existing(self):
        from bizcast import db as dbm
        p = os.path.join(self._td.name, "e.db")
        open_db(p).close()
        called = []
        old = dbm.MIGRATIONS
        dbm.MIGRATIONS = old + [(SCHEMA_VERSION + 1, lambda: "CREATE TABLE extra(a);")]
        try:
            db = open_db(p, before_apply=lambda: called.append(1))
            self.addCleanup(db.close)
        finally:
            dbm.MIGRATIONS = old
        self.assertEqual(called, [1])
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION + 1)

    def test_no_backup_on_fresh_db(self):
        called = []
        db = open_db(os.path.join(self._td.name, "z.db"), before_apply=lambda: called.append(1))
        self.addCleanup(db.close)
        self.assertEqual(called, [])


class TestAuthz(Base):  # V-01、AZ-01〜AZ-03
    def test_user_auto_created_once_across_restarts(self):
        for _ in range(3):
            app = create_app(self.cfg, self.clock)
            app.close()
        db = connect(self.cfg.db_path)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM app_user").fetchone()[0], 1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM membership").fetchone()[0], 0)

    def test_two_users_refuses_startup(self):  # AZ-01（トリガーを外して2件にした状態）
        create_app(self.cfg, self.clock).close()
        db = connect(self.cfg.db_path)
        db.execute("DROP TRIGGER app_user_single")
        db.execute("INSERT INTO app_user(display_name, created_at) VALUES('他人','2026-01-01T00:00:00+00:00')")
        db.close()
        with self.assertRaises(StartupError):
            create_app(self.cfg, self.clock)

    def test_second_user_blocked_by_db(self):  # AZ-02
        db = self.db_file()
        add_user(db)
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO app_user(display_name, created_at) VALUES('他人','2026-01-01T00:00:00+00:00')")

    def test_no_user_creation_path_in_code(self):  # AZ-02: INSERT INTO app_user は schema 以外では authz のみ
        root = os.path.join(os.path.dirname(__file__), "..", "bizcast")
        hits = []
        for f in os.listdir(root):
            if f.endswith(".py") and "INSERT INTO app_user" in read_text(os.path.join(root, f)):
                hits.append(f)
        self.assertEqual(hits, ["authz.py"])

    def test_can_fails_closed(self):
        db = self.db_file()
        uid = add_user(db)
        actor = authz.Actor(uid)
        self.assertTrue(authz.can(db, actor, "any"))
        self.assertFalse(authz.can(db, authz.Actor(uid + 1), "any"))  # 実行者が唯一の利用者でない
        self.assertFalse(authz.can(db, None, "any"))
        db.execute("DROP TRIGGER app_user_single")
        db.execute("INSERT INTO app_user(display_name, created_at) VALUES('他人','2026-01-01T00:00:00+00:00')")
        self.assertFalse(authz.can(db, actor, "any"))  # 2人以上なら拒否
        with self.assertRaises(AppError) as cm:
            authz.require(db, actor, "any")
        self.assertEqual(cm.exception.status, 403)

    def test_visible_scope_is_whole_table_through_single_entry(self):
        self.assertIn("campaign", authz.visible_campaigns(authz.Actor(1)))
        self.assertIn("content", authz.visible_contents(authz.Actor(1)))

    def test_actor_not_taken_from_request(self):  # AZ-03
        app = self.make_app()
        srv = make_server(app)
        self.addCleanup(srv.server_close)
        self.assertEqual(app.actor, authz.resolve_actor(app.db))


class TestOpsLog(Base):  # V-07、SC-10、DoD-6
    def test_structured_allowlist_no_secrets(self):
        log = OpsLog(os.path.join(self._td.name, "logs"), self.clock)
        log.info("request", route="/contents/{id}", method="GET", status=200,
                 body="秘密の本文", url="https://x.example/?token=abc", name="山田太郎",
                 code="https://evil.example", exc_type="ValueError")
        log.close()
        line = read_text(log.path).strip()
        rec = json.loads(line)
        self.assertEqual(rec["route"], "/contents/{id}")
        for banned in ("秘密", "token", "山田", "evil", "body", "url", "name"):
            self.assertNotIn(banned, line)
        self.assertNotIn("code", rec)  # URL を含む値は落ちる
        self.assertEqual(rec["ts"], "2026-11-30T08:00:00+00:00")

    def test_route_with_concrete_path_dropped(self):
        log = OpsLog(os.path.join(self._td.name, "logs"), self.clock)
        log.info("r", route="/contents/12?q=日本語")
        log.close()
        self.assertNotIn("route", json.loads(read_text(log.path)))

    def test_permissions_and_retention(self):
        log = OpsLog(os.path.join(self._td.name, "logs"), self.clock)
        self.addCleanup(log.close)
        self.assertEqual(mode(log.path), 0o600)
        self.assertEqual(mode(os.path.dirname(log.path)), 0o700)
        self.assertGreaterEqual(log.handler.backupCount, 90)


class TestBackupRestore(Base):  # V-10
    def populate(self, db):
        uid = add_user(db)
        cid = seed_content(db, uid, "SCHEDULED")
        add_version(db, cid, uid, "2026-01-02T00:00:00+00:00")
        return cid

    def test_backup_restore_roundtrip_and_still_append_only(self):
        db = self.db_file()
        self.populate(db)
        dest = maintenance.take_backup(db, self.bk, "daily", NOW)
        self.assertEqual(mode(dest), 0o600)
        self.assertEqual(mode(self.bk), 0o700)
        out = os.path.join(self._td.name, "restored", "app.db")
        r = maintenance.restore(dest, out)
        self.addCleanup(r.close)
        for t in ("app_user", "campaign", "content", "content_version"):
            self.assertEqual(r.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0],
                             db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
        with self.assertRaises(sqlite3.IntegrityError):
            r.execute("DELETE FROM content_version")
        self.assertEqual(mode(out), 0o600)

    def test_restore_does_not_overwrite(self):
        db = self.db_file()
        self.populate(db)
        dest = maintenance.take_backup(db, self.bk, "daily", NOW)
        existing = os.path.join(self._td.name, "keep.db")
        open(existing, "w").close()
        with self.assertRaises(FileExistsError):
            maintenance.restore(dest, existing)

    def test_restore_rejects_corrupt(self):
        bad = os.path.join(self._td.name, "bad.db")
        with open(bad, "wb") as f:
            f.write(b"not a database" * 100)
        with self.assertRaises(sqlite3.DatabaseError):
            maintenance.restore(bad, os.path.join(self._td.name, "r2.db"))

    def test_same_second_backup_replaces_and_leaves_no_tmp(self):
        db = self.db_file()
        self.populate(db)
        maintenance.take_backup(db, self.bk, "daily", NOW)
        maintenance.take_backup(db, self.bk, "daily", NOW)
        self.assertEqual(len(maintenance.list_backups(self.bk)), 1)
        self.assertEqual([n for n in os.listdir(self.bk) if n.endswith(".tmp")], [])

    def test_generations_daily7_premaint1(self):  # Q-54
        db = self.db_file()
        self.populate(db)
        for i in range(10):
            maintenance.take_backup(db, self.bk, "daily", NOW + dt.timedelta(days=i))
        for i in range(3):
            maintenance.take_backup(db, self.bk, "premaint", NOW + dt.timedelta(days=i))
        names = maintenance.list_backups(self.bk)
        self.assertEqual(len([n for n in names if n.startswith("daily")]), 7)
        self.assertEqual(len([n for n in names if n.startswith("premaint")]), 1)
        newest = (NOW + dt.timedelta(days=9)).strftime("%Y%m%dT%H%M%SZ")
        self.assertIn(f"daily-{newest}.db", names)  # 古い方が消える

    def test_unrelated_files_are_not_pruned(self):
        db = self.db_file()
        self.populate(db)
        os.makedirs(self.bk, exist_ok=True)
        keep = os.path.join(self.bk, "memo.txt")
        open(keep, "w").close()
        for i in range(9):
            maintenance.take_backup(db, self.bk, "daily", NOW + dt.timedelta(days=i))
        self.assertTrue(os.path.exists(keep))


class TestMaintenance(Base):  # V-11、HR-08
    def setUp(self):
        super().setUp()
        self.db = self.db_file()
        self.log = OpsLog(os.path.join(self._td.name, "logs"), self.clock)
        self.addCleanup(self.log.close)
        self.uid = add_user(self.db)
        self.cid = seed_content(self.db, self.uid, "SCHEDULED")
        self.cutoff = years_ago(NOW, 5)

    def hist(self, at):
        self.db.execute("INSERT INTO status_history(content_id,from_status,to_status,changed_by,changed_at)"
                        " VALUES(?,'DRAFT','SCHEDULED',?,?)", (self.cid, self.uid, to_db(at)))

    def count(self, t):
        return self.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]

    def test_boundary_exactly_5y_kept_one_second_before_deleted(self):
        self.hist(self.cutoff)
        self.hist(self.cutoff - dt.timedelta(seconds=1))
        self.hist(self.cutoff + dt.timedelta(seconds=1))
        r = maintenance.maintenance(self.db, self.log, self.bk, self.clock)
        self.assertEqual(r["deleted_status_history"], 1)
        self.assertEqual(self.count("status_history"), 2)
        self.assertEqual(self.db.execute("SELECT active FROM maint_state").fetchone()[0], 0)

    def test_keeps_latest_and_referenced_versions(self):
        old = to_db(self.cutoff - dt.timedelta(days=1))
        v_old = add_version(self.db, self.cid, self.uid, old, 1)
        v_ref = add_version(self.db, self.cid, self.uid, old, 2)
        v_latest = add_version(self.db, self.cid, self.uid, old, 3)
        v_del = add_version(self.db, self.cid, self.uid, old, 4)
        self.db.execute("UPDATE content SET latest_version_id=? WHERE content_id=?", (v_latest, self.cid))
        self.db.execute("INSERT INTO review(content_id,target_version_id,recorded_by,reviewed_at) VALUES(?,?,?,?)",
                        (self.cid, v_ref, self.uid, to_db(NOW)))  # 新しい Review が参照
        r = maintenance.maintenance(self.db, self.log, self.bk, self.clock)
        left = {x[0] for x in self.db.execute("SELECT content_version_id FROM content_version")}
        self.assertEqual(left, {v_ref, v_latest})
        self.assertEqual(r["deleted_content_version"], 2)
        self.assertNotIn(v_old, left)
        self.assertNotIn(v_del, left)

    def test_old_review_and_checks_deleted_together(self):
        old = to_db(self.cutoff - dt.timedelta(days=1))
        v = add_version(self.db, self.cid, self.uid, to_db(NOW))
        rid = self.db.execute("INSERT INTO review(content_id,target_version_id,recorded_by,reviewed_at)"
                              " VALUES(?,?,?,?)", (self.cid, v, self.uid, old)).lastrowid
        self.db.execute("INSERT INTO review_check(review_id,check_code) VALUES(?, 'CTA')", (rid,))
        r = maintenance.maintenance(self.db, self.log, self.bk, self.clock)
        self.assertEqual((r["deleted_review"], r["deleted_review_check"]), (1, 1))
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_performance_never_deleted(self):
        pid = self.db.execute("INSERT INTO performance(content_id,fetched_at,source,recorded_by) VALUES(?,?,'MANUAL',?)",
                              (self.cid, to_db(self.cutoff - dt.timedelta(days=400)), self.uid)).lastrowid
        self.db.execute("INSERT INTO performance_value(performance_id,metric_code,value) VALUES(?, 'LIKE', 1)", (pid,))
        maintenance.maintenance(self.db, self.log, self.bk, self.clock)
        self.assertEqual((self.count("performance"), self.count("performance_value")), (1, 1))

    def test_backup_taken_first_and_contains_deleted_rows(self):
        self.hist(self.cutoff - dt.timedelta(days=1))
        maintenance.maintenance(self.db, self.log, self.bk, self.clock)
        names = [n for n in maintenance.list_backups(self.bk) if n.startswith("premaint")]
        self.assertEqual(len(names), 1)
        b = sqlite3.connect(os.path.join(self.bk, names[0]))
        try:
            self.assertEqual(b.execute("SELECT COUNT(*) FROM status_history").fetchone()[0], 1)
        finally:
            b.close()

    def test_failure_rolls_back_everything_and_flag(self):
        self.hist(self.cutoff - dt.timedelta(days=1))
        self.db.execute("CREATE TEMP TRIGGER boom BEFORE DELETE ON change_log BEGIN SELECT RAISE(ABORT,'boom'); END")
        self.db.execute("INSERT INTO change_log(content_id,field_name,changed_by,changed_at) VALUES(?,'cta',?,?)",
                        (self.cid, self.uid, to_db(self.cutoff - dt.timedelta(days=1))))
        with self.assertRaises(sqlite3.IntegrityError):
            maintenance.maintenance(self.db, self.log, self.bk, self.clock)
        self.assertEqual((self.count("status_history"), self.count("change_log")), (1, 1))
        self.assertEqual(self.db.execute("SELECT active FROM maint_state").fetchone()[0], 0)
        self.assertFalse(self.db.in_transaction)

    def test_log_has_counts_only(self):
        self.hist(self.cutoff - dt.timedelta(days=1))
        maintenance.maintenance(self.db, self.log, self.bk, self.clock)
        rec = json.loads(read_text(self.log.path).splitlines()[-1])
        self.assertEqual(rec["deleted_status_history"], 1)
        self.assertEqual(set(rec) - {"ts", "level", "event"},
                         {"backup_taken", "deleted_review_check", "deleted_review", "deleted_status_history",
                          "deleted_change_log", "deleted_content_version"})

    def test_idempotent(self):
        self.hist(self.cutoff - dt.timedelta(days=1))
        maintenance.maintenance(self.db, self.log, self.bk, self.clock)
        r = maintenance.maintenance(self.db, self.log, self.bk, self.clock)
        self.assertEqual(sum(r.values()), 0)

    def test_after_restore_still_idempotent(self):  # V-10
        self.hist(self.cutoff - dt.timedelta(days=1))
        dest = maintenance.take_backup(self.db, self.bk, "daily", NOW)
        r = maintenance.restore(dest, os.path.join(self._td.name, "r", "a.db"))
        self.addCleanup(r.close)
        maintenance.maintenance(r, self.log, self.bk, self.clock)
        self.assertEqual(sum(maintenance.maintenance(r, self.log, self.bk, self.clock).values()), 0)

    def test_utc_comparison_independent_of_local_tz(self):  # D-06
        self.hist(self.cutoff - dt.timedelta(seconds=1))
        c = Clock(lambda: NOW, local_tz=dt.timezone(dt.timedelta(hours=-12)))
        r = maintenance.maintenance(self.db, self.log, self.bk, c)
        self.assertEqual(r["deleted_status_history"], 1)

    def test_due_logic(self):  # D-08
        self.assertTrue(maintenance.due(self.db, "MAINTENANCE", NOW))
        maintenance.run_due_jobs(self.db, self.log, self.bk, self.clock)
        self.assertEqual(maintenance.run_due_jobs(self.db, self.log, self.bk, self.clock), [])
        later = Clock(lambda: NOW + dt.timedelta(hours=23))
        self.assertEqual(maintenance.run_due_jobs(self.db, self.log, self.bk, later), [])
        later = Clock(lambda: NOW + dt.timedelta(hours=24))
        self.assertEqual(maintenance.run_due_jobs(self.db, self.log, self.bk, later),
                         ["BACKUP_DAILY", "MAINTENANCE"])
        self.assertEqual(maintenance.run_due_jobs(self.db, self.log, self.bk, later, force=True),
                         ["BACKUP_DAILY", "MAINTENANCE"])


class TestStartup(Base):
    def test_startup_runs_jobs_and_logs(self):
        app = self.make_app()
        names = maintenance.list_backups(self.bk)
        self.assertTrue(any(n.startswith("daily") for n in names))
        self.assertTrue(any(n.startswith("premaint") for n in names))
        self.assertEqual(mode(self.home), 0o700)
        self.assertEqual(mode(self.bk), 0o700)
        self.assertEqual(mode(self.cfg.db_path), 0o600)
        self.assertIn("startup", read_text(app.log.path))

    def test_premigrate_backup_on_existing_db(self):
        from bizcast import db as dbm
        create_app(self.cfg, self.clock).close()
        old = dbm.MIGRATIONS
        dbm.MIGRATIONS = old + [(SCHEMA_VERSION + 1, lambda: "CREATE TABLE extra2(a);")]
        try:
            app = create_app(self.cfg, self.clock)
            self.addCleanup(app.close)
        finally:
            dbm.MIGRATIONS = old
        self.assertTrue(any(n.startswith("premigrate") for n in maintenance.list_backups(self.bk)))

    def test_scheduler_tick_uses_own_connection(self):
        app = self.make_app()
        later = Clock(lambda: NOW + dt.timedelta(days=1))
        s = Scheduler(self.cfg, app.log, later)
        self.assertEqual(s.tick(), ["BACKUP_DAILY", "MAINTENANCE"])
        self.assertEqual(s.tick(), [])

    def test_scheduler_start_stop(self):
        app = self.make_app()
        s = Scheduler(self.cfg, app.log, self.clock, interval=0.01)
        s.start()
        s.stop()
        self.assertFalse(s._thread.is_alive())

    def test_failed_startup_closes_resources(self):  # DoD-3
        create_app(self.cfg, self.clock).close()
        db = connect(self.cfg.db_path)
        db.execute("DROP TRIGGER app_user_single")
        db.execute("INSERT INTO app_user(display_name, created_at) VALUES('他人','2026-01-01T00:00:00+00:00')")
        db.close()
        with self.assertRaises(StartupError):
            create_app(self.cfg, self.clock)


class TestHttp(Base):  # V-08、D-04、D-07
    def start(self, router=None):
        app = self.make_app()
        srv = make_server(app, router or build_router())
        import threading
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()

        def stop():
            srv.shutdown()
            t.join(5)
            srv.server_close()
        self.addCleanup(stop)
        self.base = f"http://127.0.0.1:{srv.server_address[1]}"
        return app, srv

    def call(self, method, path, body=None, headers=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        h = {"Content-Type": "application/json"} if data is not None else {}
        h.update(headers or {})
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read()), r.headers
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read()), e.headers
            finally:
                e.close()

    def test_binds_loopback_only(self):
        app, srv = self.start()
        self.assertEqual(srv.server_address[0], "127.0.0.1")
        for host in ("0.0.0.0", "", "::", "localhost"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                make_server(app, host=host)

    def test_not_reachable_on_lan_address(self):
        _, srv = self.start()
        try:
            lan = socket.gethostbyname(socket.gethostname())
        except OSError:
            self.skipTest("no lan address")
        if lan.startswith("127."):
            self.skipTest("no lan address")
        s = socket.socket()
        s.settimeout(2)
        try:
            self.assertNotEqual(s.connect_ex((lan, srv.server_address[1])), 0)
        finally:
            s.close()

    def test_health_and_headers(self):
        self.start()
        st, body, h = self.call("GET", "/health")
        self.assertEqual((st, body), (200, {"data": {"ok": True}}))
        self.assertEqual(h["Cache-Control"], "no-store")
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("Python", h.get("Server", ""))

    def test_error_shapes(self):
        self.start()
        for method, path, exp in (("GET", "/nope", 404), ("POST", "/health", 400)):
            st, body, _ = self.call(method, path, body={} if method == "POST" else None)
            self.assertEqual(st, exp)
            self.assertEqual(set(body["error"]), {"code", "message", "details"})

    def test_host_header_allowlist(self):
        self.start()
        st, body, _ = self.call("GET", "/health", headers={"Host": "evil.example"})
        self.assertEqual((st, body["error"]["code"]), (400, "INVALID_HOST"))

    def test_cross_origin_write_rejected(self):
        r = build_router()
        r.add("POST", "/echo", lambda ctx: ok(ctx.body))
        self.start(r)
        st, _, _ = self.call("POST", "/echo", {"a": 1}, headers={"Origin": "https://evil.example"})
        self.assertEqual(st, 403)
        st, body, _ = self.call("POST", "/echo", {"a": 1}, headers={"Origin": "http://127.0.0.1:1"})
        self.assertEqual((st, body["data"]), (200, {"a": 1}))

    def test_body_validation(self):
        r = build_router()
        r.add("POST", "/echo", lambda ctx: ok(ctx.body))
        self.start(r)
        self.assertEqual(self.call("POST", "/echo", raw=b"{bad")[0], 400)
        self.assertEqual(self.call("POST", "/echo", raw=b"[1]")[0], 400)
        self.assertEqual(self.call("POST", "/echo", raw=b"{}", headers={"Content-Type": "text/plain"})[0], 400)
        import http.client  # 宣言サイズだけで拒否する（本文は送らない）
        c = http.client.HTTPConnection("127.0.0.1", int(self.base.rsplit(":", 1)[1]), timeout=5)
        try:
            c.putrequest("POST", "/echo")
            c.putheader("Content-Type", "application/json")
            c.putheader("Content-Length", "1000001")
            c.endheaders()
            resp = c.getresponse()
            self.assertEqual(resp.status, 400)
            resp.read()
        finally:
            c.close()

    def test_500_is_generic_and_logged_without_detail(self):  # SC-10
        r = build_router()

        def boom(ctx):
            raise RuntimeError("SECRET-DETAIL https://x.example/?token=1")
        r.add("GET", "/boom", boom)
        app, _ = self.start(r)
        st, body, _ = self.call("GET", "/boom")
        self.assertEqual((st, body["error"]["code"]), (500, "INTERNAL_ERROR"))
        self.assertNotIn("SECRET", json.dumps(body))
        log = read_text(app.log.path)
        self.assertNotIn("SECRET", log)
        self.assertNotIn("token", log)
        self.assertIn("RuntimeError", log)

    def test_unmatched_request_logged_without_path(self):
        app, _ = self.start()
        self.call("GET", "/nope/12345?secret=abc")
        rec = json.loads(read_text(app.log.path).splitlines()[-1])
        self.assertEqual((rec["route"], rec["status"], rec["code"]), ("/unmatched", 404, "NOT_FOUND"))
        self.assertNotIn("12345", json.dumps(rec))
        self.assertNotIn("secret", json.dumps(rec))

    def test_log_has_route_template_not_path(self):
        r = build_router()
        r.add("GET", "/contents/{id}", lambda ctx: ok({"id": ctx.params["id"]}))
        app, _ = self.start(r)
        st, body, _ = self.call("GET", "/contents/123?q=%E7%A7%98%E5%AF%86")
        self.assertEqual((st, body["data"]), (200, {"id": 123}))
        log = read_text(app.log.path)
        self.assertIn("/contents/{id}", log)
        for banned in ("123", "q=", "秘密", "%E7"):
            self.assertNotIn(banned, log)

    def test_request_passes_authz_every_time(self):  # PR-12
        self.start()
        self.assertEqual(self.call("GET", "/health")[0], 200)
        db = connect(self.cfg.db_path)
        db.execute("DROP TRIGGER app_user_single")
        db.execute("INSERT INTO app_user(display_name, created_at) VALUES('他人','2026-01-01T00:00:00+00:00')")
        db.close()
        st, body, _ = self.call("GET", "/health")  # 稼働中に2人目が現れたらフェイルクローズ
        self.assertEqual((st, body["error"]["code"]), (403, "FORBIDDEN"))

    def test_paging_limits(self):
        r = build_router()
        r.add("GET", "/p", lambda ctx: ok(list(ctx.paging())))
        self.start(r)
        self.assertEqual(self.call("GET", "/p")[1]["data"], [20, 0])
        self.assertEqual(self.call("GET", "/p?limit=100&offset=5")[1]["data"], [100, 5])
        for q in ("limit=101", "limit=0", "offset=-1", "limit=abc", "limit=1&limit=2"):
            with self.subTest(q=q):
                st, body, _ = self.call("GET", "/p?" + q)
                self.assertEqual(st, 400)
                self.assertEqual(body["error"]["code"], "INVALID_PARAMETER")

    def test_new_connection_per_request(self):  # D-07
        seen = []
        r = build_router()
        r.add("GET", "/c", lambda ctx: (seen.append(ctx.db), ok(1))[1])
        self.start(r)
        self.call("GET", "/c")
        self.call("GET", "/c")
        self.assertEqual(len(seen), 2)
        self.assertIsNot(seen[0], seen[1])
        for db in seen:  # リクエスト後は閉じている
            with self.assertRaises(sqlite3.ProgrammingError):
                db.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
