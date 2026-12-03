"""運用ログ（V-07、SC-10）。構造化（JSON Lines）・許可した項目のみ・90日以上保持・本人のみ読める権限。

本文・Brief・URL・氏名などは項目として受け付けない（許可リスト方式）。
"""
import json
import logging
import os
import re
from logging.handlers import TimedRotatingFileHandler

from .clock import Clock
from .fsutil import private_dir

RETENTION_DAYS = 400  # 90日の下限より長く保持する
ALLOWED_KEYS = {
    "route", "method", "status", "code", "duration_ms", "exc_type", "fields",
    "deleted_status_history", "deleted_change_log", "deleted_review_check",
    "deleted_review", "deleted_content_version", "backup_taken", "backup_kind",
    "schema_version", "rotated", "job",
}
_IDENT = re.compile(r"[A-Za-z0-9_\-]{1,64}")  # 識別子のみ。URL・空白・日本語は通らない
_ROUTE = re.compile(r"/[A-Za-z0-9_/{}\-]{0,64}")  # ルートの雛形のみ（実パス・クエリは通らない）
_SAFE_STR = {"route": _ROUTE}


class _Handler(TimedRotatingFileHandler):
    def _open(self):
        old = os.umask(0o077)
        try:
            return super()._open()
        finally:
            os.umask(old)

    def doRollover(self):
        super().doRollover()
        if os.path.exists(self.baseFilename):
            os.chmod(self.baseFilename, 0o600)


class OpsLog:
    def __init__(self, log_dir, clock=None):
        private_dir(log_dir)
        self.clock = clock or Clock()
        self.path = os.path.join(log_dir, "ops.log")
        self._logger = logging.Logger(f"bizcast.ops.{id(self)}", level=logging.DEBUG)  # noqa: LOG001  グローバル登録を避ける
        self.handler = _Handler(self.path, when="midnight", utc=True,
                                backupCount=RETENTION_DAYS, encoding="utf-8")
        self.handler.setFormatter(logging.Formatter("%(message)s"))
        self._logger.addHandler(self.handler)
        os.chmod(self.path, 0o600)

    def _emit(self, level, event, fields):
        rec = {"ts": self.clock.now_db(), "level": level, "event": event}
        for k, v in fields.items():
            if k not in ALLOWED_KEYS:
                continue
            if isinstance(v, bool | int) or (isinstance(v, str) and _SAFE_STR.get(k, _IDENT).fullmatch(v)):
                rec[k] = v
            elif isinstance(v, list | tuple) and all(isinstance(x, str) and _IDENT.fullmatch(x) for x in v):
                rec[k] = list(v)
        self._logger.log(getattr(logging, level), json.dumps(rec, sort_keys=True))

    def info(self, event, **f):
        self._emit("INFO", event, f)

    def warning(self, event, **f):
        self._emit("WARNING", event, f)

    def error(self, event, **f):
        self._emit("ERROR", event, f)

    def close(self):
        self.handler.close()
        self._logger.removeHandler(self.handler)
