"""アプリの組み立てと起動（AZ-01、OI-29、D-08）。"""
import threading
from dataclasses import dataclass

from . import authz, maintenance
from .clock import Clock
from .config import Config
from .db import connect, open_db, tx
from .fsutil import private_dir
from .oplog import OpsLog

SCHEDULER_INTERVAL_SEC = 3600


@dataclass
class App:
    config: Config
    db: object
    log: OpsLog
    clock: Clock
    actor: authz.Actor

    def close(self):
        self.db.close()
        self.log.close()


def create_app(config, clock=None):
    """DB を開き、移行（適用前にバックアップ）、利用者の自動作成、実行者の決定（USER が1件でなければ拒否）、
    起動時の保守処理を行う。"""
    clock = clock or Clock()
    private_dir(config.home)
    private_dir(config.backup_dir)
    log = OpsLog(config.log_dir, clock)
    db = None
    try:
        def pre_migrate():
            # 適用前の DB を別接続でバックアップ（0600）
            src = connect(config.db_path)
            try:
                maintenance.take_backup(src, config.backup_dir, "premigrate", clock.now())
            finally:
                src.close()

        db = open_db(config.db_path, before_apply=pre_migrate)
        with tx(db):
            authz.ensure_user(db, clock)
        actor = authz.resolve_actor(db)  # AZ-01
        maintenance.run_due_jobs(db, log, config.backup_dir, clock, force=True)
        log.info("startup", schema_version=db.execute("PRAGMA user_version").fetchone()[0])
        return App(config, db, log, clock, actor)
    except BaseException:
        if db is not None:
            db.close()
        log.close()
        raise


class Scheduler:
    """日次のバックアップと保守処理（D-08）。専用の接続を使い、リクエスト処理とは分ける。"""

    def __init__(self, config, log, clock, interval=SCHEDULER_INTERVAL_SEC):
        self.config, self.log, self.clock, self.interval = config, log, clock, interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="bizcast-scheduler", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=10)

    def tick(self):
        db = connect(self.config.db_path)
        try:
            return maintenance.run_due_jobs(db, self.log, self.config.backup_dir, self.clock)
        finally:
            db.close()

    def _run(self):
        while not self._stop.wait(self.interval):
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001  定期処理は止めない。詳細は残さず型名だけ
                self.log.error("job_failed", job="scheduler", exc_type=type(e).__name__)
