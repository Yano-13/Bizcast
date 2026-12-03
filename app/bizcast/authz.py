"""認可の入口と閲覧範囲（docs/09 §3.4、PR-12、SC-06）。

個人利用では「全許可」になるだけで、EP は必ずここを通る。複数人利用の再開時は、このモジュールの中身だけを
PR-20〜PR-54 のマトリクスと閲覧範囲に置き換える（EP は変えない）。
"""
from dataclasses import dataclass

from .errors import AppError, StartupError


@dataclass(frozen=True)
class Actor:
    user_id: int


def resolve_actor(db):
    """AZ-01/AZ-03: DB の唯一の USER を実行者にする。1件でなければ起動を拒否（フェイルクローズ）。"""
    rows = db.execute("SELECT user_id FROM app_user ORDER BY user_id").fetchall()
    if len(rows) != 1:
        raise StartupError("SINGLE_USER_REQUIRED")
    return Actor(rows[0]["user_id"])


def ensure_user(db, clock, display_name="本人"):
    """OI-29: 初回起動時に USER を1件だけ自動作成する。既にあれば何もしない。AZ-02: これ以外に作成経路はない。"""
    if db.execute("SELECT COUNT(*) FROM app_user").fetchone()[0] == 0:
        db.execute("INSERT INTO app_user(display_name, created_at) VALUES(?,?)",
                   (display_name, clock.now_db()))


def can(db, actor, action, target=None):
    """実行者が唯一の利用者なら許可。それ以外は拒否（フェイルクローズ）。"""
    rows = db.execute("SELECT user_id FROM app_user").fetchall()
    return len(rows) == 1 and rows[0]["user_id"] == getattr(actor, "user_id", None)


def require(db, actor, action, target=None, log=None):
    if not can(db, actor, action, target):
        if log:
            log.warning("forbidden", code="FORBIDDEN")
        raise AppError(403, "FORBIDDEN")


# 閲覧範囲の述語。SQL の FROM 句に差し込む（呼び出しの入口を1か所にする。SC-06）。個人利用は全件。
def visible_campaigns(actor):
    return "SELECT * FROM campaign"


def visible_contents(actor):
    return "SELECT * FROM content"
