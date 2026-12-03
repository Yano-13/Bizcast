# Bizcast - コンテンツ発信計画管理アプリケーション

1つの Brief（発信の目的・対象・伝えたいこと）から、Slack・LinkedIn・メールなど複数チャネルの投稿を計画し、文面の作成からレビュー、公開、実績の記録までを1人で管理するためのローカル Web アプリケーション

> 個人プロジェクトです。IBM の公式成果物ではありません。

## 機能

- ✅ **Brief から複数チャネルへ**: 1つの Campaign の下に、チャネルごとの Content（投稿）を作成
- ✅ **文面の版管理**: 版を保存し、過去の版を復元。履歴は追記のみで削除できない
- ✅ **Status 管理**: Draft・Content Review・Scheduled・Published の遷移を、許可された8通りだけに制限
- ✅ **レビュー記録**: 7観点のチェックと、コメント・修正内容を追記のみで記録
- ✅ **警告**: 予定日超過・期限切れなど6条件をホームに表示（確認済みにも対応）
- ✅ **公開・実績**: 公開日・掲載URLの記録と、チャネルごとの指標（いいね・クリックなど）の時系列記録
- ✅ **カレンダー・検索**: 月表示のカレンダーと、7軸＋本文キーワードの検索。Brief ごと／投稿文のみの複製
- ✅ **端末内で完結**: `127.0.0.1` のみで待ち受け。外部通信なし

## 技術スタック

- Python 3.13 以上（**標準ライブラリのみ**。実行時の依存パッケージなし）
- SQLite（WAL、追記のみのトリガー、`PRAGMA user_version` による移行）
- サーバ側 HTML 描画（フレームワークなし。検索付き選択と下書き保存のみ、小さなインライン JS を使用）
- 開発時のみ: ruff、bandit（`app/requirements-dev.txt`）

## 必要な環境

- Python 3.13 以上
- macOS / Linux（macOS で動作確認）

※ DB サーバーや API キーは不要です。

## 🚀 セットアップ手順

### 1. リポジトリのクローン

```bash
git clone https://github.com/Yano-13/bizcast.git
cd bizcast
```

### 2. アプリケーションの起動

```bash
cd app
python3 run_server.py          # 既定ポート 8765
# python3 run_server.py 9000   # ポートを指定する場合
```

起動すると `listening on 127.0.0.1:8765` と表示されます。

### 3. アプリケーションにアクセス

- **画面**: http://127.0.0.1:8765/

### 4. データの保存先

初回起動時に `~/.bizcast/` が自動作成されます。

| 項目 | 場所 | 変更方法 |
|------|------|----------|
| DB | `~/.bizcast/app.db` | 環境変数 `BIZCAST_HOME` |
| ログ | `~/.bizcast/logs/` | 同上 |
| バックアップ | `~/.bizcast/backups/` | 環境変数 `BIZCAST_BACKUP_DIR`（DB と別ディレクトリ） |

> **バックアップについて**
> 日次7世代＋保守前1世代＋移行前1世代を自動で保持します。外部ストレージへのコピーは手動です。

## Bizcast の使い方

### 1. 新規 Brief の作成

1. メニューの「新規Brief」を開く
2. Campaign のタイトル・目的・対象者・製品などを入力（`[必須]`・`[任意]` の表記あり）
3. 投稿するチャネルを選択して保存すると、チャネルごとの Content が作られます

> 入力途中の内容はブラウザを閉じても復元できます（サーバのメモリにだけ保持し、終了で消えます）。

### 2. 文面の作成とレビュー

1. Content 詳細から「文面を編集」で本文を保存（版として残ります）
2. 「Reviewを記録」で観点ごとのチェックとコメントを追記
3. Status を Draft → Content Review → Scheduled の順に進める（Draft から Scheduled への直接遷移も可。不足項目があるときは一覧で表示）

### 3. 公開と実績の記録

1. 「公開・実績」で公開日と掲載URLを記録し、Published にする
2. 取得した指標を、取得日時つきで追記（チャネルに適用される指標のみ入力可）
3. 振り返りコメントを記入

### 4. 日々の確認

- **ホーム**: 警告の条件別件数、今後7日の投稿予定、進行中の件数
- **カレンダー**: 月表示で予定日を確認
- **検索・再利用**: 過去の投稿を検索し、Brief ごと／投稿文のみ複製して新しい Brief に引き継ぐ

## テスト・検査

```bash
cd app
python3 -W error::ResourceWarning -m unittest discover -s tests -t .

python3 -m venv /tmp/sa && /tmp/sa/bin/pip install -r requirements-dev.txt
/tmp/sa/bin/ruff check . && /tmp/sa/bin/bandit -q -r bizcast run_server.py
```

## 開発

### プロジェクト構造

```
bizcast/
├── app/
│   ├── run_server.py        # 起動スクリプト
│   ├── bizcast/
│   │   ├── server.py        # HTTP 基盤・ルーティング
│   │   ├── authz.py         # 認可の入口（can・visible_*）
│   │   ├── service.py       # Campaign・Content・マスタ
│   │   ├── lifecycle.py     # 版・Status 遷移・履歴
│   │   ├── review.py        # Review
│   │   ├── performance.py   # 実績
│   │   ├── alerts.py        # 警告・設定値
│   │   ├── search_reuse.py  # カレンダー・検索・複製
│   │   ├── db.py            # スキーマ・移行・トリガー
│   │   ├── maintenance.py   # バックアップ・復元・保守
│   │   └── ui*.py           # 画面の HTML 描画
│   ├── tests/               # 自動テスト
│   └── README.md            # 実装側の手順（復元など）
└── docs/                    # 設計書（要件・データモデル・業務ルール・画面・API・実装計画）
```

### 設計書

| ファイル | 内容 |
|----------|------|
| [docs/01](docs/01-requirements-usecases.md) | 要件・ユースケース |
| [docs/02](docs/02-data-model.md) | データモデル（22エンティティ） |
| [docs/03](docs/03-business-rules.md) | 業務ルール |
| [docs/04](docs/04-screens.md) | 画面 |
| [docs/05](docs/05-ai-generation.md) | AI 生成の設計（本実装では提供しない） |
| [docs/06](docs/06-api.md) | API（本実装は 42 件） |
| [docs/07](docs/07-traceability-and-next-steps.md) | トレーサビリティ |
| [docs/08](docs/08-technology-selection.md) | 技術選定 |
| [docs/09](docs/09-implementation-plan.md) | 実装計画と実施結果 |

> 設計書は開発時の記録のため、`poc/`（検証用コード）や要件書の元ファイルなど、このリポジトリに含まれないものへの言及があります。

## セキュリティ

- `127.0.0.1` のみで待ち受け（引数で変更不可）。`Host` ヘッダーの許可リストで DNS リバインディングを防止
- 認証なしの単独利用が前提。DB に利用者が2人以上いる場合は起動を拒否
- 書き込みは `Origin` と `Content-Type` を検査。リクエスト本文は 1 MB まで
- SQL はパラメータ化クエリのみ。画面の出力はエスケープ
- ログは許可リスト方式で、本文・URL・氏名を出力しない
- DB・ログ・バックアップは本人のみ読み書き可（0600／0700）
- 認証情報や機密情報は入力しないでください

## トラブルシューティング

### ポートが使用中

```bash
python3 run_server.py 9000
```

### 起動時に利用者が2人以上と表示される

認証なしの単独利用のみを対象としているため起動を拒否します。DB（`~/.bizcast/app.db`）を確認してください。

### DB を初期化したい

アプリを停止し、`~/.bizcast/` を退避または削除して再起動します。

### バックアップから復元したい

`app/README.md` の「復元」を参照してください。

## 今後の拡張予定

- [ ] AI による文面生成（設計は docs/05。外部サービスの条件を満たす場合のみ）
- [ ] 複数人利用（認証は SAML または OpenID Connect の導入とセット）
- [ ] 前の版との比較表示

## ライセンス

MIT

## 作成者

Mio Yano

## 関連リンク

- [SQLite](https://www.sqlite.org/) - データベース
- [Python](https://www.python.org/) - 実装言語
- [ruff](https://docs.astral.sh/ruff/) / [bandit](https://bandit.readthedocs.io/) - 静的解析
