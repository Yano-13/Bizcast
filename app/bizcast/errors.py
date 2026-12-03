"""共通のエラー型（docs/06 §0.3、D-04）。利用者には一般的な文言のみ返す。"""

MESSAGES = {
    400: "リクエストの形式が正しくありません。",
    403: "この操作は許可されていません。",
    404: "対象が見つかりません。",
    409: "他の操作と競合しました。最新の状態を確認してください。",
    422: "入力内容を確認してください。",
    500: "処理に失敗しました。時間をおいて再試行してください。",
}


class StartupError(Exception):
    """起動を拒否する（AZ-01、スキーマの不整合など）。"""


class AppError(Exception):
    """details は {"field": 項目名, "reason": 理由コード} の一覧（422 は不足項目を全件）。"""

    def __init__(self, status, code, details=()):
        super().__init__(code)
        self.status, self.code, self.details = status, code, list(details)

    def body(self):
        return {"error": {"code": self.code, "message": MESSAGES.get(self.status, MESSAGES[500]),
                          "details": [{"field": d["field"], "reason": d["reason"]} for d in self.details]}}


def validation_error(details, code="VALIDATION_FAILED"):
    return AppError(422, code, details)
