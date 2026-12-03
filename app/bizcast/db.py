"""スキーマ・移行・追記のみトリガー（docs/02 §3、docs/09 §3.2）。

- 日時は UTC（`YYYY-MM-DDTHH:MM:SS+00:00`）。CHECK で形式を強制する（Q-52）
- 日付は `YYYY-MM-DD`
- 追記のみの制約は DB のトリガーで担保（V-02）。例外は保守処理と PR-09 の2つだけ
- バージョンは `PRAGMA user_version`。変更は MIGRATIONS に番号付きで追加する
"""
import contextlib
import os
import sqlite3

from .clock import DB_GLOB
from .errors import StartupError
from .fsutil import private_dir, private_file

DATE_GLOB = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"


def _ts(col):
    return f"{col} TEXT NOT NULL CHECK({col} GLOB '{DB_GLOB}')"


def _date(col):
    return f"{col} TEXT CHECK({col} IS NULL OR {col} GLOB '{DATE_GLOB}')"


def _tables():
    # DDL。定数（_ts/_date の列名と GLOB）だけを埋め込む。外部入力は入らない
    sql = f"""
CREATE TABLE app_user(
  user_id INTEGER PRIMARY KEY,
  display_name TEXT NOT NULL CHECK(length(trim(display_name)) > 0),
  {_ts('created_at')});
CREATE TABLE role(
  role_code TEXT PRIMARY KEY CHECK(role_code IN ('CREATOR','REVIEWER','ADMIN','VIEWER')),
  role_name TEXT NOT NULL);
CREATE TABLE membership(
  membership_id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES app_user(user_id),
  role_code TEXT NOT NULL REFERENCES role(role_code),
  {_ts('assigned_at')},
  UNIQUE(user_id, role_code));
CREATE TABLE share_grant(
  share_grant_id INTEGER PRIMARY KEY,
  campaign_id INTEGER NOT NULL REFERENCES campaign(campaign_id),
  user_id INTEGER NOT NULL REFERENCES app_user(user_id),
  granted_by INTEGER NOT NULL REFERENCES app_user(user_id),
  {_ts('granted_at')},
  UNIQUE(campaign_id, user_id));
CREATE TABLE channel(
  channel_code TEXT PRIMARY KEY CHECK(channel_code GLOB '[A-Z][A-Z0-9_]*'),
  channel_name TEXT NOT NULL CHECK(length(trim(channel_name)) > 0),
  guideline_note TEXT,
  is_enabled INTEGER NOT NULL DEFAULT 1 CHECK(is_enabled IN (0,1)));
CREATE TABLE channel_metric(
  channel_code TEXT NOT NULL REFERENCES channel(channel_code),
  metric_code TEXT NOT NULL CHECK(metric_code IN
    ('LIKE','COMMENT','SHARE','CLICK','IMPRESSION','EMAIL_OPEN','CTA_CLICK','OTHER')),
  PRIMARY KEY(channel_code, metric_code));
CREATE TABLE target_audience(
  target_audience_id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE CHECK(length(trim(name)) > 0),
  is_enabled INTEGER NOT NULL DEFAULT 1 CHECK(is_enabled IN (0,1)));
CREATE TABLE product(
  product_id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE CHECK(length(trim(name)) > 0),
  is_enabled INTEGER NOT NULL DEFAULT 1 CHECK(is_enabled IN (0,1)));
CREATE TABLE campaign(
  campaign_id INTEGER PRIMARY KEY,
  campaign_title TEXT NOT NULL CHECK(length(trim(campaign_title)) > 0),
  purpose TEXT NOT NULL CHECK(length(trim(purpose)) > 0),
  target_audience_text TEXT,
  product_service_text TEXT,
  tone TEXT, required_info TEXT, avoid_expressions TEXT,
  {_date('start_date')}, {_date('end_date')}, note TEXT,
  created_by INTEGER NOT NULL REFERENCES app_user(user_id),
  {_ts('created_at')}, {_ts('updated_at')},
  CHECK(start_date IS NULL OR end_date IS NULL OR start_date <= end_date));
CREATE TABLE campaign_target_audience(
  campaign_id INTEGER NOT NULL REFERENCES campaign(campaign_id),
  target_audience_id INTEGER NOT NULL REFERENCES target_audience(target_audience_id),
  PRIMARY KEY(campaign_id, target_audience_id));
CREATE TABLE campaign_product(
  campaign_id INTEGER NOT NULL REFERENCES campaign(campaign_id),
  product_id INTEGER NOT NULL REFERENCES product(product_id),
  PRIMARY KEY(campaign_id, product_id));
CREATE TABLE content(
  content_id INTEGER PRIMARY KEY,
  campaign_id INTEGER NOT NULL REFERENCES campaign(campaign_id),
  channel_code TEXT NOT NULL REFERENCES channel(channel_code),
  content_title TEXT,
  cta TEXT NOT NULL CHECK(length(trim(cta)) > 0),
  posting_url TEXT,
  status TEXT NOT NULL CHECK(status IN ('DRAFT','CONTENT_REVIEW','SCHEDULED','PUBLISHED')),
  owner_user_id INTEGER NOT NULL REFERENCES app_user(user_id),
  latest_version_id INTEGER REFERENCES content_version(content_version_id),
  {_date('scheduled_date')}, {_date('published_date')}, published_url TEXT,
  {_date('review_due_date')}, {_date('expires_at')},
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
  reflection_comment TEXT, note TEXT,
  created_by INTEGER NOT NULL REFERENCES app_user(user_id),
  {_ts('created_at')}, {_ts('updated_at')});
CREATE INDEX ix_content_channel_status ON content(channel_code, status);
CREATE INDEX ix_content_campaign ON content(campaign_id);
CREATE INDEX ix_content_owner_sched ON content(owner_user_id, scheduled_date);
CREATE TABLE content_reviewer(
  content_id INTEGER NOT NULL REFERENCES content(content_id),
  user_id INTEGER NOT NULL REFERENCES app_user(user_id),
  assigned_by INTEGER NOT NULL REFERENCES app_user(user_id),
  {_ts('assigned_at')},
  PRIMARY KEY(content_id, user_id));
CREATE TABLE content_version(
  content_version_id INTEGER PRIMARY KEY,
  content_id INTEGER NOT NULL REFERENCES content(content_id),
  version_no INTEGER NOT NULL CHECK(version_no >= 1),
  body TEXT NOT NULL CHECK(length(trim(body)) > 0),
  origin TEXT NOT NULL CHECK(origin IN ('AI_GENERATED','MANUAL_EDIT','COPIED')),
  saved_by INTEGER NOT NULL REFERENCES app_user(user_id),
  {_ts('saved_at')},
  UNIQUE(content_id, version_no));
CREATE TABLE review(
  review_id INTEGER PRIMARY KEY,
  content_id INTEGER NOT NULL REFERENCES content(content_id),
  target_version_id INTEGER NOT NULL REFERENCES content_version(content_version_id),
  recorded_by INTEGER NOT NULL REFERENCES app_user(user_id),
  {_ts('reviewed_at')},
  comment TEXT, revision_note TEXT,
  result TEXT CHECK(result IS NULL OR result IN ('APPROVED','REVISION_REQUESTED')));
CREATE TABLE review_check(
  review_check_id INTEGER PRIMARY KEY,
  review_id INTEGER NOT NULL REFERENCES review(review_id),
  check_code TEXT NOT NULL CHECK(check_code IN
    ('TARGET_AUDIENCE','CTA','DATE','URL','REQUIRED_INFO','CHANNEL_FIT','OUTDATED')),
  check_result TEXT NOT NULL DEFAULT 'NOT_CHECKED' CHECK(check_result IN ('OK','NG','NOT_CHECKED')),
  note TEXT,
  UNIQUE(review_id, check_code));
CREATE TABLE status_history(
  status_history_id INTEGER PRIMARY KEY,
  content_id INTEGER NOT NULL REFERENCES content(content_id),
  from_status TEXT, to_status TEXT NOT NULL,
  changed_by INTEGER NOT NULL REFERENCES app_user(user_id),
  {_ts('changed_at')}, reason TEXT);
CREATE TABLE change_log(
  change_log_id INTEGER PRIMARY KEY,
  campaign_id INTEGER REFERENCES campaign(campaign_id),
  content_id INTEGER REFERENCES content(content_id),
  field_name TEXT NOT NULL, before_value TEXT, after_value TEXT,
  changed_by INTEGER NOT NULL REFERENCES app_user(user_id),
  {_ts('changed_at')},
  CHECK(campaign_id IS NOT NULL OR content_id IS NOT NULL));
CREATE TABLE performance(
  performance_id INTEGER PRIMARY KEY,
  content_id INTEGER NOT NULL REFERENCES content(content_id),
  {_ts('fetched_at')},
  source TEXT NOT NULL CHECK(source IN ('MANUAL','API')),
  recorded_by INTEGER NOT NULL REFERENCES app_user(user_id));
CREATE TABLE performance_value(
  performance_value_id INTEGER PRIMARY KEY,
  performance_id INTEGER NOT NULL REFERENCES performance(performance_id),
  metric_code TEXT NOT NULL CHECK(metric_code IN
    ('LIKE','COMMENT','SHARE','CLICK','IMPRESSION','EMAIL_OPEN','CTA_CLICK','OTHER')),
  other_metric_name TEXT,
  value INTEGER NOT NULL CHECK(value >= 0),
  UNIQUE(performance_id, metric_code));
CREATE TABLE attachment(
  attachment_id INTEGER PRIMARY KEY,
  campaign_id INTEGER REFERENCES campaign(campaign_id),
  content_id INTEGER REFERENCES content(content_id),
  kind TEXT NOT NULL CHECK(kind IN ('IMAGE','REFERENCE')),
  location TEXT NOT NULL CHECK(length(trim(location)) > 0),
  display_name TEXT,
  added_by INTEGER NOT NULL REFERENCES app_user(user_id),
  {_ts('added_at')},
  CHECK((campaign_id IS NULL) <> (content_id IS NULL)));
CREATE TABLE warning_ack(
  content_id INTEGER NOT NULL REFERENCES content(content_id),
  user_id INTEGER NOT NULL REFERENCES app_user(user_id),
  warning_code TEXT NOT NULL CHECK(warning_code IN
    ('CAMPAIGN_END_NEAR','PUBLISH_OVERDUE','CAMPAIGN_END_OVERDUE','OUTDATED','STALE','EXPIRED_STILL_ACTIVE')),
  basis_value TEXT NOT NULL,
  {_ts('acknowledged_at')},
  PRIMARY KEY(content_id, user_id, warning_code));
CREATE TABLE setting(key TEXT PRIMARY KEY, value INTEGER NOT NULL CHECK(value >= 0));
-- 保守処理（HR-08）の実行中だけ active = 1。API は書き換えない
CREATE TABLE maint_state(
  id INTEGER PRIMARY KEY CHECK(id = 1),
  active INTEGER NOT NULL DEFAULT 0 CHECK(active IN (0,1)),
  cutoff TEXT NOT NULL DEFAULT '0000-01-01T00:00:00+00:00');
INSERT INTO maint_state(id) VALUES(1);
-- 初期のバックアップ・保守の実行記録（日次判定用）
CREATE TABLE job_state(
  job TEXT PRIMARY KEY CHECK(job IN ('MAINTENANCE','BACKUP_DAILY')),
  {_ts('last_run_at')});
"""  # nosec B608
    return sql


APPEND_ONLY = ("content_version", "review", "review_check", "status_history",
               "change_log", "performance", "performance_value")

_MAINT = "(SELECT active FROM maint_state) = 1"
_CUTOFF = "(SELECT cutoff FROM maint_state)"


def _fresh(cid):
    """作成直後のContent（PR-09）: DRAFT かつ 版・Review・実績が0件"""
    # トリガー定義の一部。cid は呼び出し側の固定の列参照（'OLD.content_id'）で、外部入力は入らない
    return (f"EXISTS (SELECT 1 FROM content c WHERE c.content_id = {cid} AND c.status = 'DRAFT'"  # nosec B608
            " AND NOT EXISTS (SELECT 1 FROM content_version v WHERE v.content_id = c.content_id)"
            " AND NOT EXISTS (SELECT 1 FROM review r WHERE r.content_id = c.content_id)"
            " AND NOT EXISTS (SELECT 1 FROM performance p WHERE p.content_id = c.content_id))")


def _triggers():
    delete_allowed = {
        "content_version": f"{_MAINT} AND OLD.saved_at < {_CUTOFF}",
        "review": f"{_MAINT} AND OLD.reviewed_at < {_CUTOFF}",
        # トリガー定義には値をバインドできない。定数だけを連結している（外部入力は入らない）
        "review_check": (f"{_MAINT} AND EXISTS (SELECT 1 FROM review r WHERE r.review_id = OLD.review_id"  # nosec B608
                         f" AND r.reviewed_at < {_CUTOFF})"),
        "status_history": f"({_MAINT} AND OLD.changed_at < {_CUTOFF}) OR {_fresh('OLD.content_id')}",
        "change_log": f"({_MAINT} AND OLD.changed_at < {_CUTOFF}) OR {_fresh('OLD.content_id')}",
        "performance": "0",  # HR-08 の対象外
        "performance_value": "0",
    }
    out = []
    for t in APPEND_ONLY:
        out.append(f"CREATE TRIGGER {t}_no_update BEFORE UPDATE ON {t} "
                   "BEGIN SELECT RAISE(ABORT, 'append-only'); END;")
        out.append(f"CREATE TRIGGER {t}_no_delete BEFORE DELETE ON {t} "
                   f"WHEN NOT COALESCE({delete_allowed[t]}, 0) "
                   "BEGIN SELECT RAISE(ABORT, 'append-only'); END;")
    out.append("CREATE TRIGGER content_delete_fresh_only BEFORE DELETE ON content "
               f"WHEN NOT COALESCE({_fresh('OLD.content_id')}, 0) "
               "BEGIN SELECT RAISE(ABORT, 'content-not-deletable'); END;")
    return "\n".join(out)


# 適用指標の初期値（docs/01〜06 に定義がないため P0 で決めた。マスタ更新 EP で変更できる。docs/09 に記録）
_METRICS = {
    "SLACK": ("LIKE", "COMMENT", "CLICK", "OTHER"),
    "TEAMS": ("LIKE", "COMMENT", "CLICK", "OTHER"),
    "LINKEDIN": ("LIKE", "COMMENT", "SHARE", "CLICK", "IMPRESSION", "CTA_CLICK", "OTHER"),
    "INTERNAL_MAIL": ("EMAIL_OPEN", "CLICK", "CTA_CLICK", "OTHER"),
    "CUSTOMER_MAIL": ("EMAIL_OPEN", "CLICK", "CTA_CLICK", "OTHER"),
    "INTERNAL_PORTAL": ("LIKE", "COMMENT", "CLICK", "IMPRESSION", "OTHER"),
    "EVENT_ANNOUNCE": ("SHARE", "CLICK", "IMPRESSION", "CTA_CLICK", "OTHER"),
}


def _seeds():
    s = [
        "INSERT INTO role VALUES ('CREATOR','作成者'),('REVIEWER','Reviewer'),('ADMIN','管理者'),('VIEWER','閲覧者');",
        ("INSERT INTO channel(channel_code, channel_name) VALUES"
         " ('SLACK','Slack'),('LINKEDIN','LinkedIn'),('INTERNAL_MAIL','社内メール'),"
         "('CUSTOMER_MAIL','顧客向けメール'),('INTERNAL_PORTAL','社内ポータル'),"
         "('EVENT_ANNOUNCE','イベント告知'),('TEAMS','Teams');"),
        ("INSERT INTO setting VALUES ('warn_campaign_end_days',7),('warn_publish_grace_days',0),"
         "('warn_campaign_overdue_grace_days',0),('warn_outdated_published_days',180),('warn_stale_days',30);"),
    ]
    for ch, ms in _METRICS.items():
        # 定数（_METRICS）だけから作る DDL/シード。外部入力は入らない
        s.append("INSERT INTO channel_metric VALUES " + ",".join(f"('{ch}','{m}')" for m in ms) + ";")  # nosec B608
    return "\n".join(s)


def _single_user_trigger():
    # AZ-02: 利用者を2人目以降に追加できない（構造的に防ぐ）。複数人利用の再開時は移行で外す
    return ("CREATE TRIGGER app_user_single BEFORE INSERT ON app_user "
            "WHEN (SELECT COUNT(*) FROM app_user) >= 1 "
            "BEGIN SELECT RAISE(ABORT, 'single-user'); END;")


def _m1():
    return _tables() + _triggers() + _single_user_trigger() + _seeds()


# 製品マスタの初期データ（IBM 公式製品ページ https://www.ibm.com/jp-ja/products の掲載製品。実行時は外部通信しない）
PRODUCT_SEEDS = (
    "IBM Bob（AIコーディング・エージェント）", "watsonx", "watsonx.ai", "watsonx Orchestrate", "watsonx.data",
    "watsonx.governance", "watsonx Assistant", "Watson Studio", "Speech to Text", "Text to Speech",
    "SPSS Statistics", "SPSS", "SPSS Amos（構造方程式モデリング）", "Cognos Analytics", "Planning Analytics",
    "Cloud Pak for Data", "Db2", "DataStax", "API Connect", "WebSphere Application Server",
    "Maximo Application Suite", "Instana", "Turbonomic", "Aspera", "NS1 Connect", "MaaS360",
    "Blueworks Live", "Trusteer", "IBM z17",
)


def _m2():
    # 既存の同名は変更しない（利用者が停止・改名したものも上書きしない）。定数だけから作るシード
    rows = ",".join("('" + n.replace("'", "''") + "')" for n in PRODUCT_SEEDS)
    return f"INSERT OR IGNORE INTO product(name) VALUES {rows};"  # nosec B608


# (番号, SQL を返す関数)。番号は連番。既存の移行は書き換えない
MIGRATIONS = [(1, _m1), (2, _m2)]
SCHEMA_VERSION = MIGRATIONS[-1][0]


def connect(path):
    """接続を開く。ファイル 0600、ディレクトリ 0700、WAL、外部キー有効（AU-03、V-07、V-10）。"""
    if path == ":memory:":
        db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    else:
        private_dir(os.path.dirname(os.path.abspath(path)))
        old = os.umask(0o077)
        try:
            db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        finally:
            os.umask(old)
        private_file(path)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA busy_timeout = 5000")
        if path != ":memory:":
            db.execute("PRAGMA journal_mode = WAL")
    except BaseException:  # 破損ファイルなどで失敗したら接続を閉じる
        db.close()
        raise
    return db


def migrate(db, before_apply=None):
    """未適用の移行を順に適用する。1件ごとに1トランザクション。失敗時はその件を戻す。

    既存データがある（version > 0）場合は、適用前に before_apply() を呼ぶ（バックアップ。docs/09 §3.2）。
    DB のバージョンがコードより新しい場合は起動を拒否する。
    """
    cur = db.execute("PRAGMA user_version").fetchone()[0]
    if cur > SCHEMA_VERSION:
        raise StartupError("SCHEMA_TOO_NEW")
    pending = [(n, fn) for n, fn in MIGRATIONS if n > cur]
    if cur > 0 and pending and before_apply:
        before_apply()
    for n, fn in pending:
        # executescript は保留中のトランザクションを暗黙にコミットするため、BEGIN から COMMIT まで1回で渡す
        try:
            db.executescript(f"BEGIN IMMEDIATE;{fn()}\nPRAGMA user_version = {int(n)};COMMIT;")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise


def open_db(path, before_apply=None):
    db = connect(path)
    try:
        migrate(db, before_apply)
    except BaseException:
        db.close()
        raise
    return db


@contextlib.contextmanager
def tx(db):
    """書き込みトランザクション。例外時は全体を戻す（原子性。V-03）。"""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
    except BaseException:
        db.execute("ROLLBACK")
        raise
    else:
        db.execute("COMMIT")
