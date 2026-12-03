"""設定。待ち受けアドレスは固定で、設定では変えられない（V-08、AU-02）。"""
import os
from dataclasses import dataclass

from .errors import StartupError

LOOPBACK = "127.0.0.1"
DEFAULT_PORT = 8765


@dataclass(frozen=True)
class Config:
    home: str
    backup_dir: str
    port: int = DEFAULT_PORT

    @property
    def db_path(self):
        return os.path.join(self.home, "app.db")

    @property
    def log_dir(self):
        return os.path.join(self.home, "logs")

    @staticmethod
    def from_env(port=None):
        home = os.path.abspath(os.environ.get("BIZCAST_HOME") or os.path.expanduser("~/.bizcast"))
        backup = os.path.abspath(os.environ.get("BIZCAST_BACKUP_DIR") or os.path.join(home, "backups"))
        return Config(home=home, backup_dir=backup, port=DEFAULT_PORT if port is None else port).checked()

    def checked(self):
        if not 0 <= self.port <= 65535:
            raise StartupError("INVALID_PORT")
        # Q-54: バックアップは DB と別のディレクトリに置く
        if os.path.realpath(self.backup_dir) == os.path.realpath(self.home):
            raise StartupError("BACKUP_DIR_MUST_DIFFER")
        return self
