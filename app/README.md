# Bizcast（本実装）

標準ライブラリのみ（Python 3.13 以上）。依存の追加なし。設計は `../docs/09-implementation-plan.md`。

## 起動

```
cd app
python3 run_server.py [ポート]      # 既定 8765。127.0.0.1 のみで待ち受ける（変更不可）
```

- データ: `$BIZCAST_HOME`（既定 `~/.bizcast`）。DB は `app.db`、ログは `logs/`
- バックアップ: `$BIZCAST_BACKUP_DIR`（既定 `$BIZCAST_HOME/backups`。DB と別ディレクトリであること）。日次7世代＋保守前1世代＋移行前1世代
- 月次で `backups/` を外部ストレージへ手動コピーする（Q-54。保管5年を目安）

## テスト・検査（DoD-3・DoD-4）

```
python3 -W error::ResourceWarning -m unittest discover -s tests -t .
python3 -m venv /tmp/sa && /tmp/sa/bin/pip install -r requirements-dev.txt
/tmp/sa/bin/ruff check . && /tmp/sa/bin/bandit -q -r bizcast run_server.py
```

## 復元（V-10）

```
python3 -c "from bizcast.maintenance import restore; restore('<backupファイル>', '<新しいapp.dbのパス>').close()"
```

既存ファイルは上書きしない。復元後に `integrity_check` と `foreign_key_check` を自動で確認する。
復元した `app.db` を `$BIZCAST_HOME` に置いて起動すると、移行（必要なら）と保守処理が冪等に走る。
