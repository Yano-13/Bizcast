"""時刻（Q-52、D-06）。保存は UTC（+00:00 固定）。警告の基準日だけ端末のローカル日付（Q-17）。"""
import datetime as dt

UTC = dt.UTC
# DB の CHECK と同じ形式。固定長のため文字列比較が時刻順になる
DB_GLOB = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]+00:00"


def to_db(d):
    """aware な日時を UTC の保存形式にする。オフセットなしは受け付けない。"""
    if d.tzinfo is None:
        raise ValueError("naive datetime is not allowed")
    return d.astimezone(UTC).isoformat(timespec="seconds")


def from_db(s):
    return dt.datetime.fromisoformat(s)


def years_ago(d, years):
    try:
        return d.replace(year=d.year - years)
    except ValueError:  # 2/29
        return d.replace(year=d.year - years, day=28)


class Clock:
    def __init__(self, now_fn=None, local_tz=None):
        self._now = now_fn or (lambda: dt.datetime.now(UTC))
        self._tz = local_tz  # None なら端末のローカル

    def now(self):
        n = self._now()
        if n.tzinfo is None:
            raise ValueError("clock must return an aware datetime")
        return n.astimezone(UTC)

    def now_db(self):
        return to_db(self.now())

    def today(self):
        """警告の基準日（端末のローカル日付）。"""
        return self.now().astimezone(self._tz).date()

    def local_date(self, d):
        """aware な日時を、基準日と同じ（端末のローカル）日付にする。"""
        return d.astimezone(self._tz).date()
