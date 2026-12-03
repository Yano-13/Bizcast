"""バックアップ・復元・保守処理（HR-08、AU-05、Q-54、V-10、V-11）。"""
import os
import re
import shutil
import sqlite3

from .clock import from_db, to_db, years_ago
from .db import open_db, tx
from .errors import StartupError
from .fsutil import private_dir, private_file

RETENTION_YEARS = 5
DAILY_KEEP = 7  # Q-54: 日次7世代
PREMAINT_KEEP = 1  # Q-54: 保守前1世代
PRE_MIGRATE_KEEP = 1
_NAME = re.compile(r"(daily|premaint|premigrate)-(\d{8}T\d{6}Z)\.db")


def backup_to(db, dest):
    """SQLite のバックアップ機能で取得（0600）。一時ファイルに書いてから置換する（途中失敗で壊れた世代を残さない。
    同名（同一秒）の再取得は置き換える）。"""
    private_dir(os.path.dirname(os.path.abspath(dest)))
    tmp = dest + ".tmp"
    old = os.umask(0o077)
    try:
        if os.path.exists(tmp):
            os.remove(tmp)
        dst = sqlite3.connect(tmp)
        try:
            db.backup(dst)
        finally:
            dst.close()
        private_file(tmp)
        os.replace(tmp, dest)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    finally:
        os.umask(old)


def take_backup(db, backup_dir, kind, now):
    """kind: daily / premaint / premigrate。世代数を超えた古いものを削除する。"""
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    dest = os.path.join(backup_dir, f"{kind}-{stamp}.db")
    backup_to(db, dest)
    _prune(backup_dir, kind, {"daily": DAILY_KEEP, "premaint": PREMAINT_KEEP,
                              "premigrate": PRE_MIGRATE_KEEP}[kind])
    return dest


def _prune(backup_dir, kind, keep):
    names = sorted(n for n in os.listdir(backup_dir)
                   if (m := _NAME.fullmatch(n)) and m.group(1) == kind)
    for n in names[:-keep] if keep else names:
        os.remove(os.path.join(backup_dir, n))


def list_backups(backup_dir):
    if not os.path.isdir(backup_dir):
        return []
    return sorted(n for n in os.listdir(backup_dir) if _NAME.fullmatch(n))


def _last_run(db, job):
    r = db.execute("SELECT last_run_at FROM job_state WHERE job=?", (job,)).fetchone()
    return from_db(r[0]) if r else None


def _mark(db, job, now):
    db.execute("INSERT INTO job_state(job,last_run_at) VALUES(?,?) "
               "ON CONFLICT(job) DO UPDATE SET last_run_at=excluded.last_run_at", (job, to_db(now)))


def due(db, job, now):
    """起動時、または前回から24時間以上経過していれば実行する（D-08）。"""
    last = _last_run(db, job)
    return last is None or (now - last).total_seconds() >= 24 * 3600


def maintenance(db, log, backup_dir, clock):
    """HR-08: 記録日時から5年を超えた履歴を削除する。実行前に自動バックアップ（R-04）、1トランザクション、
    件数のみログ。失敗時は全体を戻し、保守中の状態も戻す（V-11）。"""
    now = clock.now()
    cutoff = to_db(years_ago(now, RETENTION_YEARS))
    take_backup(db, backup_dir, "premaint", now)
    counts = {}
    with tx(db):
        db.execute("UPDATE maint_state SET active=1, cutoff=? WHERE id=1", (cutoff,))
        q = db.execute
        counts["deleted_review_check"] = q(
            "DELETE FROM review_check WHERE review_id IN (SELECT review_id FROM review WHERE reviewed_at < ?)",
            (cutoff,)).rowcount
        counts["deleted_review"] = q("DELETE FROM review WHERE reviewed_at < ?", (cutoff,)).rowcount
        counts["deleted_status_history"] = q("DELETE FROM status_history WHERE changed_at < ?", (cutoff,)).rowcount
        counts["deleted_change_log"] = q("DELETE FROM change_log WHERE changed_at < ?", (cutoff,)).rowcount
        # (1) 最新版 (2) 残る REVIEW が参照する版 は削除しない
        counts["deleted_content_version"] = q(
            "DELETE FROM content_version WHERE saved_at < ?"
            " AND content_version_id NOT IN (SELECT latest_version_id FROM content WHERE latest_version_id IS NOT NULL)"
            " AND content_version_id NOT IN (SELECT target_version_id FROM review)", (cutoff,)).rowcount
        q("UPDATE maint_state SET active=0 WHERE id=1")
        _mark(db, "MAINTENANCE", now)
    log.info("maintenance", backup_taken=True, **counts)
    return counts


def daily_backup(db, log, backup_dir, clock):
    now = clock.now()
    take_backup(db, backup_dir, "daily", now)
    _mark(db, "BACKUP_DAILY", now)
    log.info("backup", backup_kind="daily", backup_taken=True)


def run_due_jobs(db, log, backup_dir, clock, force=False):
    """起動時（force=True）と日次に呼ぶ。バックアップを先に取り、次に保守処理（保守前の世代も別に取る）。"""
    now = clock.now()
    ran = []
    if force or due(db, "BACKUP_DAILY", now):
        daily_backup(db, log, backup_dir, clock)
        ran.append("BACKUP_DAILY")
    if force or due(db, "MAINTENANCE", now):
        maintenance(db, log, backup_dir, clock)
        ran.append("MAINTENANCE")
    return ran


def restore(backup_path, dest):
    """V-10: バックアップから復元する（既存ファイルは上書きしない）。復元後に整合性を確認する。"""
    if os.path.exists(dest):
        raise FileExistsError("destination exists")
    private_dir(os.path.dirname(os.path.abspath(dest)))
    old = os.umask(0o077)
    try:
        shutil.copyfile(backup_path, dest)
    finally:
        os.umask(old)
    private_file(dest)
    db = open_db(dest)
    try:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" \
                or db.execute("PRAGMA foreign_key_check").fetchall():
            raise StartupError("RESTORE_INTEGRITY_FAILED")
    except BaseException:
        db.close()
        raise
    return db
