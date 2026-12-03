# 02. データモデル設計

- 対象アプリ: **Bizcast**（旧仮名: Content Campaign Assistant）
- 入力: [`docs/01-requirements-usecases.md`](01-requirements-usecases.md)（0章 利用モデル / 2章 データ項目対応表 / 4章 未決事項 / 5章 用語集）、要件書 9章・7章・11章
- 方針: 技術非依存の論理設計。特定DB・Power Platform・SharePointの用語は使わない
- 表記:
  - 確定: 0章・4章で「確定」とされた事項
  - 確定: 要件に記載がなく本書で置いた案も、すべて確定とした。ユーザー確認済みの事項は「確定」とする（[確認結果](#9-ユーザー確認事項の回答結果)）
  - 項目名は英語の論理名（snake_case）で統一する。日本語の表示名は説明列に示す
- 必須/任意: **必須** = 保存時に必ず値を持つ / **任意** = 空でよい / **条件付き** = Statusなど別の状態に応じて必須

---

## 1. エンティティの確定

### 1.1 エンティティ一覧

| エンティティ | 役割 | 区分 | 根拠 |
|--------------|------|------|------|
| CAMPAIGN | Brief共通項目を持つ施策単位 | 確定（OI-01） | 1 : N |
| CONTENT | チャネル別のコンテンツ。Status・日付・Review・実績の持ち主 | 確定（OI-02, OI-04） | Content 1件 = チャネル1件 |
| CONTENT_VERSION | 投稿文の版 | 確定（OI-05） | 版ごとに別レコード |
| REVIEW | レビュー記録（1回のレビュー） | 確定（OI-30） | 記録者・日時・コメント・修正内容 |
| REVIEW_CHECK | レビュー観点（6.3の7項目）の結果 | 確定（OI-22）。個人利用で全項目省略可は確定 | 観点の結果を残す場合のみ使用 |
| STATUS_HISTORY | ステータス変更履歴 | 7章の要件 | 変更者・日時・変更前後 |
| CHANGE_LOG | 汎用の変更履歴 | 11章の要件 | 投稿予定日などの項目変更 |
| PERFORMANCE | 実績の取得1回分 | 確定（OI-13） | 取得日時ごとの時系列 |
| PERFORMANCE_VALUE | 実績の指標値 | 確定（OI-13の形式） | 指標ごとに1行。チャネル差に対応 |
| ATTACHMENT | 画像・参考資料 | 確定（OI-14） | URL参照で保持 |
| CHANNEL | 投稿チャネルのマスタ | 確定（OI-15） | 種別の管理 |
| CHANNEL_METRIC | チャネルごとに取得可能な指標 | 確定（OI-13） | 適用外の指標を定義 |
| USER | 利用者 | 確定（OI-29） | 個人でもチームでも同じ構造 |
| ROLE | ロールのマスタ | 確定（OI-29） | 11章の4ロール |
| MEMBERSHIP | 利用者へのロール割り当て | 確定（OI-29） | チーム利用時のみ行を持つ |
| SHARE_GRANT | 共有範囲 | 確定（OI-31） | メンバー追加時のみ使用。単位は Campaign（確定） |
| CONTENT_REVIEWER | ContentとReviewerの対応 | 確定（OI-08） | Contentごとに複数名を指定可 |
| TARGET_AUDIENCE | 対象者のマスタ | 確定（OI-23） | 選択式を基本とする |
| PRODUCT | 製品・サービス・施策のマスタ | 確定（OI-23） | 選択式を基本とする |
| CAMPAIGN_TARGET_AUDIENCE | Campaignが選んだ対象者 | 確定（OI-23） | 複数選択 |
| CAMPAIGN_PRODUCT | Campaignが選んだ製品・サービス・施策 | 確定（OI-23） | 複数選択 |
| WARNING_ACK | 警告の確認済み（利用者ごと） | 確定（OI-20・Q-11） | 条件ごと・利用者ごとに保持。個人利用では本人の1件のみ |

### 1.2 Brief専用エンティティを置くか（判断: CAMPAIGNに統合）

- **判断**: Brief専用のエンティティは置かず、Brief共通項目はCAMPAIGNが持つ。
- **理由**:
  1. OI-01で「Briefの共通項目はCampaignが持つ」と確定しており、Briefを別エンティティにすると二重管理になる
  2. Briefは1施策に1つ（1 : 1）で、Campaignと同じ単位で増減するため分ける必然がない
  3. チャネル固有のBrief項目（CTA・掲載URL・画像）はCONTENTが持つ。Briefを分けると「どの項目がどこにあるか」が複雑になる
  4. 「Briefを複製して再利用する」（8.8）は、CAMPAIGNの共通項目を複製する操作として表現できる
- **影響**: 6.1の「Brief入力」は、CAMPAIGN（共通項目）とCONTENT（チャネル項目）の2エンティティへの入力として画面で束ねる（画面設計はサブタスク4）。

### 1.3 その他のエンティティの判断

- **STATUS_HISTORY と CHANGE_LOG を分ける**: 7章はステータス変更の「変更前後」を必須で持つため、専用の形にする。投稿予定日などの汎用項目は CHANGE_LOG に集約する。
- **REVIEW と REVIEW_CHECK を分ける**: 1回のレビューに対して観点の結果が複数あるため、1 : N で持つ。観点結果の保存形式は OI-22（確定、サブタスク3・4で確定）。個人利用では全項目を省略できる（確定）。
- **PERFORMANCE と PERFORMANCE_VALUE を分ける**: 指標がチャネルごとに異なり、将来のAPI取得でも指標が増えるため、指標を列にせず行で持つ（OI-13）。
- **USER / ROLE / MEMBERSHIP**: 個人利用では USER が1件、MEMBERSHIP は0件でよい（全操作可。OI-29）。チームでは MEMBERSHIP で1人に複数ロールを割り当てられる。
- **WARNING_ACK**: 警告は派生値（保存しない）のため、「確認済み」は警告そのものではなく「Content × 警告条件 × 利用者」に対する確認の記録として持つ。確認時点の基準値を保存し、期限・予定日の変更や条件の解消後の再発で自動的に未確認へ戻す判定に使う。
- **Membership と共有範囲の分離**: MEMBERSHIP は「ロール」、SHARE_GRANT は「どの施策を誰に見せるか」で、役割が異なるため分ける。

---

## 2. ER図

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : has
    ROLE ||--o{ MEMBERSHIP : assigned
    USER ||--o{ CAMPAIGN : creates
    CAMPAIGN ||--o{ SHARE_GRANT : shared_with
    USER ||--o{ SHARE_GRANT : shared_to
    CAMPAIGN ||--o{ CONTENT : contains
    CHANNEL ||--o{ CONTENT : used_in
    CHANNEL ||--o{ CHANNEL_METRIC : supports
    USER ||--o{ CONTENT : owns
    CONTENT ||--o{ CONTENT_REVIEWER : assigns
    USER ||--o{ CONTENT_REVIEWER : reviews
    CAMPAIGN ||--o{ CAMPAIGN_TARGET_AUDIENCE : selects
    TARGET_AUDIENCE ||--o{ CAMPAIGN_TARGET_AUDIENCE : chosen_in
    CAMPAIGN ||--o{ CAMPAIGN_PRODUCT : selects
    PRODUCT ||--o{ CAMPAIGN_PRODUCT : chosen_in
    CONTENT ||--o{ CONTENT_VERSION : has
    CONTENT_VERSION ||--o{ REVIEW : target_of
    CONTENT ||--o{ REVIEW : receives
    USER ||--o{ REVIEW : records
    REVIEW ||--o{ REVIEW_CHECK : checks
    CONTENT ||--o{ STATUS_HISTORY : logs
    USER ||--o{ STATUS_HISTORY : changes
    CONTENT ||--o{ PERFORMANCE : measured
    PERFORMANCE ||--o{ PERFORMANCE_VALUE : has
    CAMPAIGN ||--o{ ATTACHMENT : references
    CONTENT ||--o{ ATTACHMENT : uses
    CAMPAIGN ||--o{ CHANGE_LOG : logs
    CONTENT ||--o{ CHANGE_LOG : logs
    USER ||--o{ CHANGE_LOG : changes
    USER ||--o{ CONTENT_VERSION : saves
    USER ||--o{ PERFORMANCE : records
    CONTENT ||--o{ WARNING_ACK : acknowledged
    USER ||--o{ WARNING_ACK : acknowledges

    USER {
        string user_id PK
        string display_name
        datetime created_at
    }
    ROLE {
        enum role_code PK
        string role_name
    }
    MEMBERSHIP {
        string membership_id PK
        string user_id FK
        enum role_code FK
        datetime assigned_at
    }
    CAMPAIGN {
        string campaign_id PK
        string campaign_title
        text purpose
        string target_audience_text
        string product_service_text
        string tone
        text required_info
        text avoid_expressions
        date start_date
        date end_date
        text note
        string created_by FK
        datetime created_at
        datetime updated_at
    }
    SHARE_GRANT {
        string share_grant_id PK
        string campaign_id FK
        string user_id FK
        string granted_by FK
        datetime granted_at
    }
    CONTENT_REVIEWER {
        string content_id PK, FK
        string user_id PK, FK
        string assigned_by FK
        datetime assigned_at
    }
    TARGET_AUDIENCE {
        string target_audience_id PK
        string name
        boolean is_enabled
    }
    PRODUCT {
        string product_id PK
        string name
        boolean is_enabled
    }
    CAMPAIGN_TARGET_AUDIENCE {
        string campaign_id PK, FK
        string target_audience_id PK, FK
    }
    CAMPAIGN_PRODUCT {
        string campaign_id PK, FK
        string product_id PK, FK
    }
    CHANNEL {
        string channel_code PK
        string channel_name
        text guideline_note
        boolean is_enabled
    }
    CHANNEL_METRIC {
        string channel_code PK, FK
        enum metric_code PK
    }
    CONTENT {
        string content_id PK
        string campaign_id FK
        string channel_code FK
        string content_title
        string cta
        url posting_url
        enum status
        string owner_user_id FK
        string latest_version_id FK
        date scheduled_date
        date published_date
        url published_url
        date review_due_date
        date expires_at
        boolean is_active
        text reflection_comment
        text note
        string created_by FK
        datetime created_at
        datetime updated_at
    }
    CONTENT_VERSION {
        string content_version_id PK
        string content_id FK
        int version_no
        text body
        enum origin
        string saved_by FK
        datetime saved_at
    }
    REVIEW {
        string review_id PK
        string content_id FK
        string target_version_id FK
        string recorded_by FK
        datetime reviewed_at
        text comment
        text revision_note
        enum result
    }
    REVIEW_CHECK {
        string review_check_id PK
        string review_id FK
        enum check_code
        enum check_result
        text note
    }
    STATUS_HISTORY {
        string status_history_id PK
        string content_id FK
        enum from_status
        enum to_status
        string changed_by FK
        datetime changed_at
        text reason
    }
    CHANGE_LOG {
        string change_log_id PK
        string campaign_id FK
        string content_id FK
        string field_name
        text before_value
        text after_value
        string changed_by FK
        datetime changed_at
    }
    PERFORMANCE {
        string performance_id PK
        string content_id FK
        datetime fetched_at
        enum source
        string recorded_by FK
    }
    PERFORMANCE_VALUE {
        string performance_value_id PK
        string performance_id FK
        enum metric_code
        string other_metric_name
        int value
    }
    WARNING_ACK {
        string content_id PK, FK
        string user_id PK, FK
        enum warning_code PK
        string basis_value
        datetime acknowledged_at
    }
    ATTACHMENT {
        string attachment_id PK
        string campaign_id FK
        string content_id FK
        enum kind
        url location
        string display_name
        string added_by FK
        datetime added_at
    }
```

- `CONTENT.latest_version_id` は CONTENT_VERSION への参照（最新版の指定）。図では省略し、項目定義で示す。
- `CHANGE_LOG` は対象により `campaign_id` または `content_id` のいずれかを必ず持つ。

---

## 3. 項目定義

### 3.1 USER（利用者）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| user_id | 識別子 | 必須 | 主キー | — | |
| display_name | 文字列 | 必須 | 表示名。Owner・Reviewer・記録者の表示に使う | Owner / Reviewer | ログインなしの個人利用でも、本人の1件を必ず持つ |
| created_at | 日時 | 必須 | 登録日時 | — | |

### 3.2 ROLE（ロールマスタ）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| role_code | 列挙 | 必須 | 主キー。CREATOR（作成者）/ REVIEWER / ADMIN（管理者）/ VIEWER（閲覧者） | 11章 | 4件固定。追加は想定しない |
| role_name | 文字列 | 必須 | 表示名（作成者 / Reviewer / 管理者 / 閲覧者） | 11章 | |

### 3.3 MEMBERSHIP（ロール割り当て）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| membership_id | 識別子 | 必須 | 主キー | — | |
| user_id | 参照（USER） | 必須 | 対象の利用者 | — | |
| role_code | 参照（ROLE） | 必須 | 割り当てるロール。1人に複数ロールを割り当て可 | 11章 | 個人利用（利用者が1人）では行を作らなくてよい（OI-29） |
| assigned_at | 日時 | 必須 | 割り当て日時 | — | |

> 「利用者が1人のとき全操作可」は、MEMBERSHIPが無い（または本人のみ）状態として判定する。判定ルールはサブタスク3で定義する。

### 3.4 CHANNEL（チャネルマスタ）【確定: OI-15】

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| channel_code | 識別子 | 必須 | 主キー（例: SLACK / LINKEDIN / INTERNAL_MAIL / CUSTOMER_MAIL / INTERNAL_PORTAL / EVENT_ANNOUNCE / TEAMS） | 投稿チャネル | 初期値は6.2の6例＋Teams（5章） |
| channel_name | 文字列 | 必須 | 表示名 | 投稿チャネル | |
| guideline_note | 文章 | 任意 | 文字量・トーンの目安 | — | 6.2「チャネルに合わせて調整」の定義元。定義者は未決 |
| is_enabled | 真偽 | 必須 | 利用中かどうか。停止時も既存Contentは残す | — | 既定は有効 |

### 3.5 CHANNEL_METRIC（チャネル別の取得指標）【確定: OI-13】

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| channel_code | 参照（CHANNEL） | 必須 | 対象チャネル | 投稿チャネル | 主キーの一部 |
| metric_code | 列挙 | 必須 | 指標（LIKE / COMMENT / SHARE / CLICK / IMPRESSION / EMAIL_OPEN / CTA_CLICK / OTHER） | 実績情報 | 主キーの一部。OTHERは6.5の「その他」 |

> 適用外の指標（例: Slackのメール開封数）は、このマスタに無い組み合わせとして扱い、PERFORMANCE_VALUEを作らない。
> 拡張（API自動取得）では、取得可能な指標をこのマスタと照合して取得する想定。

### 3.6 CAMPAIGN（施策・Brief共通項目）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| campaign_id | 識別子 | 必須 | 主キー。採番方式は技術選定時に決める | Campaign ID | |
| campaign_title | 文字列 | 必須 | キャンペーン名 | キャンペーンタイトル / 6.4「キャンペーン名」 | タイトルの扱いは[OI-21](01-requirements-usecases.md#4-未決事項リスト)確定 |
| purpose | 文章 | 必須 | 投稿の目的 | 目的 / 6.1 | 6.1に任意の記載なし |
| target_audience_text | 文字列 | 条件付き | 対象者の自由記述。マスタに無い対象者を書く場合に使う | 対象者 / 8.8 検索軸 | [OI-23](01-requirements-usecases.md#4-未決事項リスト)確定。マスタ選択（CAMPAIGN_TARGET_AUDIENCE）と自由記述のどちらか一方以上が必須 |
| product_service_text | 文字列 | 条件付き | 製品・サービス・施策の自由記述 | 製品・サービス・施策 / 8.8 検索軸 | 同上（CAMPAIGN_PRODUCT と合わせて判定） |
| tone | 文字列 | 任意 | 希望するトーン | トーン | 共通項目（OI-01） |
| required_info | 文章 | 任意 | 必ず含める情報 | 必須情報 | 6.1で任意。レビュー観点に対応 |
| avoid_expressions | 文章 | 任意 | 使用を避ける表現 | 使用禁止表現 | 6.1「使用を避ける表現」と同義（表記統一） |
| start_date | 日付 | 任意 | キャンペーン開始日 | キャンペーン開始日 | 6.1に対応項目なし。[OI-11](01-requirements-usecases.md#4-未決事項リスト)確定（Briefに任意入力欄を追加） |
| end_date | 日付 | 任意 | キャンペーン終了日（6.1・8.7の「キャンペーン期限」と同義） | キャンペーン終了日 | 6.1で任意。[OI-11](01-requirements-usecases.md#4-未決事項リスト)確定 |
| note | 文章 | 任意 | 備考 | 備考 | |
| created_by | 参照（USER） | 必須 | 作成者。共有範囲の既定（本人のみ閲覧可）の基準 | 作成者（11章） | [OI-31](01-requirements-usecases.md#4-未決事項リスト)既定 |
| created_at | 日時 | 必須 | 作成日時 | 作成日 | |
| updated_at | 日時 | 必須 | Brief項目が最後に変更された日時 | — | |

> start_date ≤ end_date を保存時に確認する（両方が入っている場合）。

### 3.6a 対象者・製品のマスタと選択【確定: OI-23】

基本は**選択式（マスタ）**とし、マスタに無い値は**自由記述**も使える。検索（8.8）は、選択された値と自由記述の両方を対象にする。

**TARGET_AUDIENCE（対象者マスタ）／ PRODUCT（製品・サービス・施策マスタ）**

| 項目 | 型 | 必須/任意 | 説明 | 備考 |
|------|----|:--------:|------|------|
| target_audience_id ／ product_id | 識別子 | 必須 | 主キー | |
| name | 文字列 | 必須 | 表示名。重複しない | |
| is_enabled | 真偽 | 必須 | 利用中かどうか。停止後も既存の選択は残す | 既定は有効 |

**CAMPAIGN_TARGET_AUDIENCE ／ CAMPAIGN_PRODUCT（Campaignが選んだ値）**

| 項目 | 型 | 必須/任意 | 説明 | 備考 |
|------|----|:--------:|------|------|
| campaign_id | 参照（CAMPAIGN） | 必須 | 主キーの一部 | |
| target_audience_id ／ product_id | 参照 | 必須 | 主キーの一部 | 同一の組み合わせは1件のみ |

- 1つのCampaignに複数の対象者・複数の製品を選べる（要件書は単数・複数を規定していない。複数選択を採用）。
- 「対象者」と「製品・サービス・施策」のそれぞれについて、マスタの選択と自由記述の**どちらか一方以上**があれば保存できる。
- マスタへの値の追加は、利用者が行える（確定。チーム利用時の権限はサブタスク3）。個人利用では本人が追加できる。
- 自由記述の値をマスタへ昇格させる機能は本書では扱わない（表記ゆれ対策には有用だが、要件にない）。

### 3.7 SHARE_GRANT（共有範囲）【確定: OI-31】

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| share_grant_id | 識別子 | 必須 | 主キー | — | |
| campaign_id | 参照（CAMPAIGN） | 必須 | 共有対象の施策 | — | 確定: 単位はCampaign。Contentは所属Campaignの設定を継承 |
| user_id | 参照（USER） | 必須 | 共有先の利用者 | — | 同一(campaign_id, user_id)の重複は作らない |
| granted_by | 参照（USER） | 必須 | 共有を設定した利用者 | — | |
| granted_at | 日時 | 必須 | 設定日時 | — | |

> 既定は「本人のみ閲覧可」のため、SHARE_GRANTが無いCampaignは作成者のみが閲覧できる（OI-31）。

### 3.8 CONTENT（チャネル別コンテンツ）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| content_id | 識別子 | 必須 | 主キー | — | |
| campaign_id | 参照（CAMPAIGN） | 必須 | 所属する施策（1 : N） | — | OI-01確定 |
| channel_code | 参照（CHANNEL） | 必須 | 投稿チャネル。1 Content = 1チャネル | 投稿チャネル | OI-02確定 |
| content_title | 文字列 | 任意 | コンテンツタイトル。未入力時は画面で「キャンペーン名＋チャネル名」を表示用に派生（保存しない） | コンテンツタイトル | [OI-21](01-requirements-usecases.md#4-未決事項リスト)確定 |
| cta | 文字列 | 必須 | 受け手に取ってほしい行動 | CTA | 6.1に「任意」の記載なし |
| posting_url | URL | 任意 | 投稿文中に載せる掲載URL | 掲載URL | 公開URL（published_url）とは別項目 |
| status | 列挙 | 必須 | DRAFT / CONTENT_REVIEW / SCHEDULED / PUBLISHED | Status | OI-04確定（Content単位） |
| owner_user_id | 参照（USER） | 必須 | 担当者（Owner）。作成時は作成者が既定 | Owner / 担当者 | [OI-08](01-requirements-usecases.md#4-未決事項リスト)（Owner/作成者の対応） |
| latest_version_id | 参照（CONTENT_VERSION） | 必須（1版目の保存後） | 最新版として指定されている版 | 投稿文（最新版） | [OI-05](01-requirements-usecases.md#4-未決事項リスト)確定。§5 |
| scheduled_date | 日付 | 任意（Draft）／条件付き（Scheduled以降は必須） | 投稿予定日 | 投稿予定日 | 6.1で入力、6.4で確定 |
| published_date | 日付 | 条件付き（Published時は必須） | 公開日 | 公開日 | 7章 |
| published_url | URL | 条件付き（Published時は必須） | 公開済み投稿のURL | 公開URL | 6.4「公開済み投稿へのリンク」と同じ |
| review_due_date | 日付 | 任意 | レビュー期限。警告の対象外 | レビュー期限 | [OI-19](01-requirements-usecases.md#4-未決事項リスト)（警告対象外。要件どおり） |
| expires_at | 日付 | 任意 | コンテンツ有効期限（公開終了の基準） | コンテンツ有効期限 | [OI-10](01-requirements-usecases.md#4-未決事項リスト)確定。§6 |
| is_active | 真偽 | 必須 | 有効・無効。既定は有効 | 有効・無効 | [OI-12](01-requirements-usecases.md#4-未決事項リスト)確定。§6 |
| reflection_comment | 文章 | 任意 | 振り返りコメント（公開後の所感） | 振り返りコメント | 6.5・SUP-01。複数時点の振り返りは持たない |
| note | 文章 | 任意 | 備考 | 備考 | |
| created_by | 参照（USER） | 必須 | 作成者 | 作成者（11章） | |
| created_at | 日時 | 必須 | 作成日時 | 作成日 | |
| updated_at | 日時 | 必須 | 最終更新日時。§5.3の対象の変更で更新 | 最終更新日 | 実績の記録では更新しない |

> 状態に応じた必須（Status別の必須項目）の判定ルールは、サブタスク3で定義する。
> Reviewerは CONTENT_REVIEWER で複数名を持つ（§3.8a）。
> Contentは、作成直後（status = DRAFT、版なし、REVIEWなし）に限り削除できる。それ以外は削除せず、不要なものは is_active を無効にして表す（確定: Q-12）。PUBLISHED でも全項目を編集でき、変更は CHANGE_LOG に残る（確定: Q-03）。

### 3.8a CONTENT_REVIEWER（ContentごとのReviewer）【確定: OI-08・OI-30】

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| content_id | 参照（CONTENT） | 必須 | 対象のコンテンツ | Reviewer | 主キーの一部 |
| user_id | 参照（USER） | 必須 | Reviewer。Owner本人も指定可 | Reviewer | 主キーの一部。同一の組み合わせは1件のみ |
| assigned_by | 参照（USER） | 必須 | 指定した利用者 | — | |
| assigned_at | 日時 | 必須 | 指定日時 | — | |

- 行が0件でもよい（Reviewerは任意。OI-30）。人数の上限は設けない。
- 指定は Content Review への移行前でも後でも追加・解除できる（指定時期の制限なし）。
- 追加・解除は CHANGE_LOG（field_name = reviewers）に残す（§5.2）。
- Review記録（REVIEW）の記録者は、CONTENT_REVIEWER に含まれる利用者に限らない（指定外の利用者・本人も記録できる）。

### 3.9 CONTENT_VERSION（投稿文の版）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| content_version_id | 識別子 | 必須 | 主キー | — | |
| content_id | 参照（CONTENT） | 必須 | 対象のコンテンツ | 投稿文 | |
| version_no | 整数 | 必須 | Content内での連番（1から採番、重複不可） | — | 表示用の版番号 |
| body | 文章 | 必須 | 投稿文の本文 | 投稿文 | 8.3 |
| origin | 列挙 | 必須 | AI_GENERATED / MANUAL_EDIT / COPIED（複製で作成） | — | 生成・編集の区別 |
| saved_by | 参照（USER） | 必須 | 保存した利用者 | 変更履歴 | |
| saved_at | 日時 | 必須 | 保存日時 | 変更履歴 | |

> 版は追記のみ。本文を上書きせず、新しい版を作る（§5.1）。

### 3.10 REVIEW（レビュー記録）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| review_id | 識別子 | 必須 | 主キー | — | |
| content_id | 参照（CONTENT） | 必須 | 対象のコンテンツ | — | |
| target_version_id | 参照（CONTENT_VERSION） | 必須 | レビューした版。最新版と異なる場合もある | — | OI-05確定（Review記録は対象の版を参照） |
| recorded_by | 参照（USER） | 必須 | 記録者。本人が自分のReviewを書く場合も同じ | — | OI-30確定 |
| reviewed_at | 日時 | 必須 | レビュー日時 | レビュー日時（8.5） | 9章に無い項目。8.5で必要 |
| comment | 文章 | 任意 | レビューコメント | レビューコメント | |
| revision_note | 文章 | 任意 | 修正内容 | 修正内容（8.5） | 9章に無い項目。8.5で必要 |
| result | 列挙 | 任意 | APPROVED / REVISION_REQUESTED | — | 確定。差し戻し・完了条件はサブタスク3（[OI-06](01-requirements-usecases.md#4-未決事項リスト)） |

> REVIEWは追記のみ。過去のレビューを修正せず、必要なら新しいレビュー記録を作る。

### 3.11 REVIEW_CHECK（レビュー観点の結果）【確定: OI-22。個人利用では全項目を省略可（確定）】

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| review_check_id | 識別子 | 必須 | 主キー | — | |
| review_id | 参照（REVIEW） | 必須 | 対象のレビュー | — | |
| check_code | 列挙 | 必須 | TARGET_AUDIENCE（対象者）/ CTA（CTA）/ DATE（日付・期限）/ URL（URL）/ REQUIRED_INFO（必須情報）/ CHANNEL_FIT（長さ・トーン）/ OUTDATED（古い情報） | — | 6.3の7項目 |
| check_result | 列挙 | 必須 | OK / NG / NOT_CHECKED | — | 既定は NOT_CHECKED。個人利用で観点を省略できる |
| note | 文章 | 任意 | 観点ごとの補足 | — | |

> 同一の review_id × check_code の組み合わせは1件のみ。

### 3.12 STATUS_HISTORY（ステータス変更履歴）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| status_history_id | 識別子 | 必須 | 主キー | — | |
| content_id | 参照（CONTENT） | 必須 | 対象のコンテンツ | 変更履歴 | |
| from_status | 列挙 | 任意 | 変更前のStatus。作成時は空 | 変更履歴（変更前後） | 7章 |
| to_status | 列挙 | 必須 | 変更後のStatus | 変更履歴（変更前後） | 7章 |
| changed_by | 参照（USER） | 必須 | 変更者 | 変更履歴 | 7章 |
| changed_at | 日時 | 必須 | 変更日時 | 変更履歴 | 7章 |
| reason | 文章 | 任意 | 変更理由（差し戻し時など） | — | 確定 |

> 追記のみ。ステータス変更のたびに1件作成する。

### 3.13 CHANGE_LOG（汎用の変更履歴）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| change_log_id | 識別子 | 必須 | 主キー | — | |
| campaign_id | 参照（CAMPAIGN） | 条件付き | Campaignの項目変更時に設定（現設計では未使用。OI-18でBrief項目を対象外としたため。将来、全項目記録とする場合に使う） | 変更履歴 | campaign_id か content_id のどちらか必須 |
| content_id | 参照（CONTENT） | 条件付き | Contentの項目変更時に設定 | 変更履歴 | |
| field_name | 文字列 | 必須 | 変更した項目名（例: scheduled_date / owner_user_id / reviewers / is_active / expires_at / latest_version_id / content_title / cta / posting_url / published_date / published_url / review_due_date / channel_code / note / reflection_comment） | 変更履歴 | reviewers は CONTENT_REVIEWER の追加・解除（変更前後は利用者IDの一覧） |
| before_value | 文章 | 任意 | 変更前の値（文字列表現） | 変更履歴 | 新規作成時は空 |
| after_value | 文章 | 任意 | 変更後の値（文字列表現） | 変更履歴 | |
| changed_by | 参照（USER） | 必須 | 変更者 | 変更履歴 | 11章 |
| changed_at | 日時 | 必須 | 変更日時 | 変更履歴 | 11章 |

> 投稿文（CONTENT_VERSION）、ステータス（STATUS_HISTORY）、レビュー（REVIEW）は専用の履歴を持つため、CHANGE_LOGには重複して記録しない。

### 3.14 PERFORMANCE（実績の取得）【確定: OI-13の形式】

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| performance_id | 識別子 | 必須 | 主キー | — | |
| content_id | 参照（CONTENT） | 必須 | 対象のコンテンツ | — | 1 Content : N 取得 |
| fetched_at | 日時 | 必須 | 実績取得日時 | 実績取得日時 | 時系列の並び替えに使う |
| source | 列挙 | 必須 | MANUAL（手動入力）/ API（自動取得） | — | 拡張: API取得時に値を入れる。形式は同じ |
| recorded_by | 参照（USER） | 必須 | 記録者 | — | [OI-13](01-requirements-usecases.md#4-未決事項リスト)確定: 記録者を残す |

> 入力可能なStatusは PUBLISHED のみとする（[OI-13](01-requirements-usecases.md#4-未決事項リスト)確定）。

### 3.15 PERFORMANCE_VALUE（実績の指標値）

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| performance_value_id | 識別子 | 必須 | 主キー | — | |
| performance_id | 参照（PERFORMANCE） | 必須 | 親の取得回 | — | |
| metric_code | 列挙 | 必須 | LIKE / COMMENT / SHARE / CLICK / IMPRESSION / EMAIL_OPEN / CTA_CLICK / OTHER | いいね数 / コメント数 / シェア数 / クリック数 / インプレッション数 / メール開封数 / CTAクリック数 | 同一取得回で同じ指標は1件。適用外は作らない |
| other_metric_name | 文字列 | 条件付き（OTHER時は必須） | 「その他」の指標名 | 6.5「その他」 | |
| value | 整数 | 必須 | 指標の値 | 上記各項目 | 数値の型（小数の要否）は未決 |

### 3.16 ATTACHMENT（画像・参考資料）【確定: OI-14】

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| attachment_id | 識別子 | 必須 | 主キー | — | |
| campaign_id | 参照（CAMPAIGN） | 条件付き | 参考資料（kind = REFERENCE）の所属先 | 参考資料 | |
| content_id | 参照（CONTENT） | 条件付き | 画像（kind = IMAGE）の所属先 | 画像・添付ファイル | |
| kind | 列挙 | 必須 | IMAGE / REFERENCE | 画像・添付ファイル / 参考資料 | |
| location | URL | 必須 | 参照先のURL（URL参照のみ。ファイルのアップロードは対象外） | — | 拡張時の画像取得もこの項目を起点とする想定 |
| display_name | 文字列 | 任意 | 表示名 | — | |
| added_by | 参照（USER） | 必須 | 追加者 | — | |
| added_at | 日時 | 必須 | 追加日時 | — | |

> campaign_id と content_id のどちらか一方を必ず設定する。

### 3.17 WARNING_ACK（警告の確認済み）【確定: OI-20・Q-11】

| 項目 | 型 | 必須/任意 | 説明 | 9章対応 | 備考 |
|------|----|:--------:|------|---------|------|
| content_id | 参照（CONTENT） | 必須 | 対象のコンテンツ | — | 主キーの一部 |
| user_id | 参照（USER） | 必須 | 確認した利用者。個人利用では本人 | — | 主キーの一部。利用者ごとに保持 |
| warning_code | 列挙 | 必須 | 警告条件。CAMPAIGN_END_NEAR（①）/ PUBLISH_OVERDUE（②）/ CAMPAIGN_END_OVERDUE（③）/ OUTDATED（④）/ STALE（⑤）/ EXPIRED_STILL_ACTIVE（⑥） | — | 主キーの一部。8.7の6条件に対応 |
| basis_value | 文字列 | 必須 | 確認した時点の判定の基準値（例: ①③は Campaign.end_date、②は scheduled_date、⑥は expires_at、④は最新版ID、⑤は updated_at の日付）。値が変わったら未確認に戻す判定に使う | — | 文字列表現で保持 |
| acknowledged_at | 日時 | 必須 | 確認した日時 | — | |

- 「確認済み」は警告そのものを保存せず、この記録と現在の判定結果を突き合わせて表示を決める（警告は派生値）。
- **未確認に戻す条件**（利用者・条件ごとに判定）: (1) 現在の基準値が `basis_value` と異なる（期限・予定日・有効期限・最新版が変更された）、(2) 条件が一度解消して再び該当した。(2) は、条件に該当しなくなった時点でこの記録を削除することで表す。
- 同一の（content_id, user_id, warning_code）は1件のみ。確認し直した場合は上書きする。
- 変更履歴（CHANGE_LOG）の対象にしない（個人の表示状態であり、Contentの項目変更ではない）。
- 拡張機能（通知・リマインド。10.4）は本書では扱わない。

---

## 4. 9章データ項目の対応表

要件書9章の40項目すべてについて、割り当て先を示す。表記統一の結果（キャンペーン期限=キャンペーン終了日、使用を避ける表現=使用禁止表現、担当者=Owner）は、項目名の「割当先」に反映した。

| No | 9章の項目 | 割当先（エンティティ.項目） | 備考 |
|---:|-----------|-----------------------------|------|
| 1 | Campaign ID | CAMPAIGN.campaign_id | |
| 2 | キャンペーンタイトル | CAMPAIGN.campaign_title | |
| 3 | コンテンツタイトル | CONTENT.content_title | 確定（OI-21） |
| 4 | 目的 | CAMPAIGN.purpose | |
| 5 | 対象者 | CAMPAIGN_TARGET_AUDIENCE（TARGET_AUDIENCE の選択）／ CAMPAIGN.target_audience_text（自由記述） | 確定（OI-23）。選択式を基本、自由記述も可 |
| 6 | 製品・サービス・施策 | CAMPAIGN_PRODUCT（PRODUCT の選択）／ CAMPAIGN.product_service_text（自由記述） | 確定（OI-23）。同上 |
| 7 | Owner（担当者） | CONTENT.owner_user_id | 確定（OI-08） |
| 8 | Reviewer | CONTENT_REVIEWER（content_id, user_id） | 確定（OI-08）。Contentごとに複数名。任意（OI-30） |
| 9 | 投稿チャネル | CONTENT.channel_code（CHANNEL.channel_code を参照） | 確定（OI-15） |
| 10 | 投稿文 | CONTENT_VERSION.body（最新版は CONTENT.latest_version_id で指定） | 確定（OI-05） |
| 11 | 画像・添付ファイル | ATTACHMENT（kind = IMAGE, content_id） | 確定（OI-14） |
| 12 | 掲載URL | CONTENT.posting_url | |
| 13 | CTA | CONTENT.cta | |
| 14 | 参考資料 | ATTACHMENT（kind = REFERENCE, campaign_id） | 確定（OI-14）。Brief共通項目として扱う |
| 15 | トーン | CAMPAIGN.tone | 確定（OI-01：共通項目） |
| 16 | 必須情報 | CAMPAIGN.required_info | 確定（OI-01：共通項目） |
| 17 | 使用禁止表現 | CAMPAIGN.avoid_expressions | 確定（OI-01：共通項目） |
| 18 | 作成日 | CAMPAIGN.created_at（Campaign）／CONTENT.created_at（Content） | 両方に持つ |
| 19 | レビュー期限 | CONTENT.review_due_date | 警告対象外（OI-19） |
| 20 | 投稿予定日 | CONTENT.scheduled_date | 確定（OI-04：Content単位） |
| 21 | 公開日 | CONTENT.published_date | |
| 22 | キャンペーン開始日 | CAMPAIGN.start_date | 確定（OI-11） |
| 23 | キャンペーン終了日 | CAMPAIGN.end_date | 確定（OI-11）。6.1・8.7の「キャンペーン期限」と同一項目 |
| 24 | コンテンツ有効期限 | CONTENT.expires_at | 確定（OI-10） |
| 25 | 最終更新日 | CONTENT.updated_at | §5.3の対象の変更で更新 |
| 26 | Status | CONTENT.status | 確定（OI-04） |
| 27 | 有効・無効 | CONTENT.is_active | 確定（OI-12） |
| 28 | レビューコメント | REVIEW.comment | 確定（OI-30）。Review記録に記録者を残す |
| 29 | 変更履歴 | STATUS_HISTORY ／ CHANGE_LOG ／ CONTENT_VERSION ／ REVIEW（対象ごとに分けて保持） | 確定（OI-18）。§5.3 |
| 30 | 公開URL | CONTENT.published_url | 掲載URL（posting_url）とは別項目 |
| 31 | 備考 | CAMPAIGN.note ／ CONTENT.note | 両方に持つ |
| 32 | いいね数 | PERFORMANCE_VALUE（metric_code = LIKE） | 確定（OI-13：適用外の扱い） |
| 33 | コメント数 | PERFORMANCE_VALUE（metric_code = COMMENT） | 同上 |
| 34 | シェア数 | PERFORMANCE_VALUE（metric_code = SHARE） | 同上 |
| 35 | クリック数 | PERFORMANCE_VALUE（metric_code = CLICK） | 同上 |
| 36 | インプレッション数 | PERFORMANCE_VALUE（metric_code = IMPRESSION） | 同上 |
| 37 | メール開封数 | PERFORMANCE_VALUE（metric_code = EMAIL_OPEN） | 同上 |
| 38 | CTAクリック数 | PERFORMANCE_VALUE（metric_code = CTA_CLICK） | 同上 |
| 39 | 実績取得日時 | PERFORMANCE.fetched_at | 確定（OI-13：取得日時ごと） |
| 40 | 振り返りコメント | CONTENT.reflection_comment | 確定（複数時点の振り返りは持たない） |

### 4.1 9章に無い項目（要件書の他章から必要なもの）

| 項目 | 割当先 | 出典 |
|------|--------|------|
| レビュー日時 | REVIEW.reviewed_at | 8.5 |
| 修正内容 | REVIEW.revision_note | 8.5 |
| 観点の結果（6.3の7項目） | REVIEW_CHECK | 6.3（確定: OI-22） |
| レビュー結果（完了・差し戻し） | REVIEW.result | 7章（確定: OI-06） |
| 変更者・変更前後（ステータス） | STATUS_HISTORY | 7章 |
| 記録者（実績） | PERFORMANCE.recorded_by | 確定（OI-13） |

### 4.2 対応漏れの確認

- 9章の40項目はすべて §4 の表に1回ずつ現れる（検証はサブタスク2の完了時に実施済み）。
- 9章の「作成日」「変更履歴」「Owner」など、複数の対象に分かれる項目は、表の備考で対象を明記した。

---

## 5. 最新版・変更履歴の設計

### 5.1 最新版の特定（OI-05）

- 投稿文は CONTENT_VERSION に版ごとに1レコードで保存する。保存のたびに新しい版を作り、既存の版は変更しない。
- 「最新版」は **CONTENT.latest_version_id が指す版** とする。`version_no` の最大値ではない。
  - 理由: 過去版を最新版に戻す操作（復元）を、版の追加なしで表現できるため。
- **投稿文を保存したとき**: 新しい版を作り、`latest_version_id` をその版に更新する。
- **過去版を最新版に指定したとき（復元）**: 新しい版は作らず、`latest_version_id` を過去版に切り替える。切り替えは CHANGE_LOG（field_name = latest_version_id、変更前後の版ID）に残す。
- **AIが生成したとき**: 生成結果をチャネルごとに新しい版（origin = AI_GENERATED）として保存し、その版を最新版にする。再生成は上書きせず新しい版として追記する（OI-03 確定。docs/05 AG-27）。
- **複製（再利用）したとき**: 複製先Contentの最初の版として、複製元の版本文を origin = COPIED で保存する。
- **Reviewの対象版**: REVIEW.target_version_id に記録する。Review時点の文面はこの版から常に参照できる。

### 5.2 変更履歴の保持方式

| 対象 | 保持先 | 記録する内容 | 変更者・日時 |
|------|--------|--------------|--------------|
| 投稿文 | CONTENT_VERSION（追記のみ） | 本文・版番号・由来 | saved_by・saved_at |
| 最新版の指定 | CHANGE_LOG | 変更前後の版ID | changed_by・changed_at |
| ステータス | STATUS_HISTORY（追記のみ） | 変更前後のStatus・理由 | changed_by・changed_at |
| レビュー | REVIEW（追記のみ） | コメント・修正内容・結果・対象版 | recorded_by・reviewed_at |
| 投稿予定日 | CHANGE_LOG | 変更前後の日付 | changed_by・changed_at |
| 担当者（Owner）・Reviewer | CHANGE_LOG | 変更前後のUSER | changed_by・changed_at |
| 有効・無効、コンテンツ有効期限 | CHANGE_LOG | 変更前後の値 | changed_by・changed_at |
| Contentの編集可能項目（content_title・cta・posting_url・published_date・published_url・review_due_date・channel_code・note・reflection_comment） | CHANGE_LOG | 変更前後の値 | changed_by・changed_at |
| Brief共通項目（CAMPAIGN） | 対象外（OI-18確定） | — | CAMPAIGN の変更は記録しない（将来、全項目記録とする場合に CHANGE_LOG の campaign_id を使う） |

- 保存期間: **5年**（確定: Q-48）。履歴（STATUS_HISTORY・CHANGE_LOG・REVIEW・REVIEW_CHECK・CONTENT_VERSION）は、利用者の操作では更新・削除せず、5年を超えたものを保守処理で削除する（削除の単位・例外は [docs/03 HR-08](03-business-rules.md)）。作成直後のContent（DRAFT・版なし・Reviewなし）は、履歴が実質的に空のため削除できる（確定: Q-12）。[OI-18](01-requirements-usecases.md#4-未決事項リスト)確定。
- 履歴は画面で閲覧できること（UC-13）を前提とする。閲覧者への公開範囲は[OI-07](01-requirements-usecases.md#4-未決事項リスト)（サブタスク3）。
- 差分表示の要否は本書では扱わない（before_value / after_value を保持するため、後から表示可能）。

### 5.3 CONTENT.updated_at（最終更新日）の更新条件

- 次のいずれかの変更で更新する: Content項目の変更、投稿文の保存、最新版の切り替え、ステータス変更、レビュー記録の追加。
- 実績（PERFORMANCE）の記録では更新しない。
- 警告⑤「一定期間更新されていない」は、この項目と現在日時の差で判定する（閾値はサブタスク3）。

---

## 6. 有効・無効、有効期限、キャンペーン期間の表現

### 6.1 キャンペーン期間（CAMPAIGN）

| 項目 | 表現 | 説明 |
|------|------|------|
| start_date | 日付・任意 | キャンペーン開始日（確定: OI-11） |
| end_date | 日付・任意 | キャンペーン終了日。6.1・8.7の「キャンペーン期限」と同一（確定: OI-11） |

- 両方ある場合は start_date ≤ end_date を保存時に確認する。
- 警告①「期限が近づいている」・③「期限を過ぎている」の判定には end_date を使う。

### 6.2 コンテンツの有効期限（CONTENT）

| 項目 | 表現 | 説明 |
|------|------|------|
| expires_at | 日付・任意 | コンテンツ有効期限。空の場合は期限なし（確定: OI-10） |
| is_active | 真偽・必須（既定: 有効） | 有効・無効の手動フラグ（確定: OI-12） |

- **有効表示（派生値、保存しない）**: `is_active = 有効` かつ（`expires_at` が空、または `expires_at` ≥ 基準日）。
- **公開終了（確定: OI-10）**: `expires_at` を公開終了の基準とする。キャンペーン終了日（end_date）は公開終了の基準にしない。
- **警告⑥「公開終了後も有効状態」**: `is_active = 有効` かつ `expires_at` < 基準日。
- 有効・無効の設定者は Owner または管理者（確定: OI-12）。Statusとは独立させ、Statusを変えずに無効化できる。

### 6.3 Statusとの関係

- 有効・無効（is_active）はStatusと独立した項目。Statusは7章の4段階のみ。
- 無効化の履歴は CHANGE_LOG に残す（§5.2）。

---

## 7. 検索・再利用の索引対象項目

### 7.1 検索（8.8）の索引

| 検索軸（8.8） | 索引対象 | 所属 | 備考 |
|---------------|----------|------|------|
| 対象者 | CAMPAIGN_TARGET_AUDIENCE.target_audience_id（選択値）、CAMPAIGN.target_audience_text（自由記述） | CAMPAIGN | 選択値は一致検索、自由記述は部分一致。両方を対象にする（確定: OI-23） |
| 製品 | CAMPAIGN_PRODUCT.product_id（選択値）、CAMPAIGN.product_service_text（自由記述） | CAMPAIGN | 同上 |
| キャンペーン | CAMPAIGN.campaign_title | CAMPAIGN | |
| チャネル | CONTENT.channel_code | CONTENT | |
| 期間 | CONTENT.scheduled_date／published_date、CAMPAIGN.start_date／end_date | CONTENT・CAMPAIGN | 期間の軸（投稿予定日か公開日か）は画面で選択（[OI-24](01-requirements-usecases.md#4-未決事項リスト)） |
| 担当者 | CONTENT.owner_user_id（表示は USER.display_name） | CONTENT | |
| Status | CONTENT.status | CONTENT | |
| 投稿文（本文検索） | CONTENT_VERSION.body（最新版のみ） | CONTENT_VERSION | 過去版を検索対象にするかは未決（[ユーザー確認事項](#9-ユーザー確認事項の回答結果)） |
| 補助 | CONTENT.content_title、CONTENT.is_active、CONTENT.expires_at、CONTENT.updated_at | CONTENT | 一覧の並び替え・警告の絞り込み |

- 検索は**閲覧権限でフィルタした結果**に対して行う（SHARE_GRANT・作成者による絞り込み。権限判定はサブタスク3）。
- 複合索引の候補: （channel_code, status）、（campaign_id）、（owner_user_id, scheduled_date）。

### 7.2 再利用（複製）に必要な項目

| 区分 | 複製する項目 | 初期化する項目 |
|------|--------------|----------------|
| Brief（CAMPAIGN） | purpose、target_audience_text、product_service_text、CAMPAIGN_TARGET_AUDIENCE、CAMPAIGN_PRODUCT、tone、required_info、avoid_expressions、note | campaign_id（新規採番）、start_date／end_date（再入力）、created_by・created_at |
| 投稿（CONTENT） | channel_code、cta、posting_url、content_title | status（DRAFT）、scheduled_date、published_date、published_url、review_due_date、expires_at、is_active（有効）、reflection_comment、CONTENT_REVIEWER（Reviewerは複製しない）、latest_version_id |
| 投稿文（CONTENT_VERSION） | 複製元の最新版の本文を origin = COPIED で1版目として保存 | — |
| 添付（ATTACHMENT） | 参考資料（kind = REFERENCE）は複製対象として確定 | 画像（kind = IMAGE）は初期化 |
| 履歴・レビュー・実績 | 複製しない | — |

- 複製元との関連（複製元リンク）は保持しない（確定。[OI-16](01-requirements-usecases.md#4-未決事項リスト)、[docs/06 §12](06-api.md#12-oi-16複製元リンクの整理)、確認事項 Q-43）。項目は本書では追加しない。
- 「複製先の作成者」は複製を実行した利用者（created_by）とする。

---

## 付録: 用語と項目名の対応

| 用語（5章） | 論理項目名 | 表記ゆれの扱い |
|-------------|------------|----------------|
| キャンペーン期限 / キャンペーン終了日 | CAMPAIGN.end_date | 同一項目 |
| 使用を避ける表現 / 使用禁止表現 | CAMPAIGN.avoid_expressions | 同一項目 |
| 担当者 / Owner | CONTENT.owner_user_id | 同一項目（表示名は「担当者」） |
| キャンペーン名 / キャンペーンタイトル | CAMPAIGN.campaign_title | 同一項目 |
| 掲載するURL / 掲載URL | CONTENT.posting_url | 同一項目 |
| 公開済み投稿へのリンク / 公開URL | CONTENT.published_url | 同一項目。掲載URLとは別 |
| 作成者（ロール） | ROLE.role_code = CREATOR | Ownerとは別概念（OI-08） |

---

## 8. 未決事項の確定内容（まとめ）

[4章 未決事項リスト](01-requirements-usecases.md#4-未決事項リスト)の該当行に反映した。2026-11-30 のユーザー回答により、下表はすべて**確定**。

| OI | 論点 | 確定内容 | 反映先 |
|----|------|----------|--------|
| OI-08 | Reviewerの人数・指定時期 | Contentごとに**複数名**を指定できる（任意）。Owner本人も可。指定時期の制限は設けない | CONTENT_REVIEWER |
| OI-10 | 公開終了とコンテンツ有効期限 | 基準は CONTENT.expires_at。キャンペーン終了日は警告①③のみに使う | §6.2 |
| OI-11 | キャンペーン期限・開始日・終了日 | 期限=終了日として CAMPAIGN.end_date に統一（任意）。開始日は CAMPAIGN.start_date（任意）を追加し、Briefに任意入力欄を設ける | §6.1 |
| OI-12 | 有効・無効 | Content単位の手動フラグ（既定: 有効）。設定者はOwner・管理者。Statusとは独立 | CONTENT.is_active |
| OI-13 | 実績の残りの論点 | 適用外の指標は CHANNEL_METRIC で定義し、適用外は記録しない。記録者は PERFORMANCE.recorded_by。入力できるStatusは PUBLISHED のみ | §3.5, §3.14 |
| OI-14 | 画像・参考資料の形式 | URL参照のみ（ATTACHMENT.location）。ファイルのアップロードは対象外 | §3.16 |
| OI-15 | チャネル種別とマスタ | CHANNELマスタ（初期値: 6.2の6例＋Teams）。追加・停止は管理者（個人利用では本人） | §3.4 |
| OI-18 | 変更履歴の対象と保存期間 | 11章の4項目＋Contentの担当者・Reviewer・有効無効・有効期限・最新版指定。Brief項目は対象外。保存期間は5年（5年を超えた履歴は削除。HR-08） | §5.2 |
| OI-21 | Briefのタイトル | Campaignのタイトルを必須、Contentのタイトルは任意（未入力時は表示用に派生） | CAMPAIGN.campaign_title、CONTENT.content_title |
| OI-23 | 対象者・製品・施策の値の持ち方 | **選択式（マスタ）を基本とし、自由記述も可能**。検索は両方を対象にする | TARGET_AUDIENCE、PRODUCT、CAMPAIGN_TARGET_AUDIENCE、CAMPAIGN_PRODUCT、CAMPAIGN.*_text |
| OI-31 | 共有範囲の単位 | Campaign単位（SHARE_GRANT）。Contentは所属Campaignの設定を継承 | SHARE_GRANT |

### 8.1 確定した事項（旧・暫定）

| OI | 論点 | 確定内容 | 確定するサブタスク |
|----|------|--------|--------------------|
| OI-22 | レビュー観点の記録形式 | 観点ごとの結果を保存（OK / NG / 未確認）。必須チェックにはしない。個人利用では全項目を省略できる（確認事項12-bで確定） | 3, 4 |
| OI-06 | Review結果の値 | REVIEW.result は APPROVED / REVISION_REQUESTED | 3 |
| OI-23 付随 | 複数選択・マスタ追加権限 | 1つのCampaignに複数の対象者・製品を選べる。マスタへの追加は利用者が行える（チーム利用時の権限はサブタスク3） | 3 |

---

## 9. ユーザー確認事項の回答結果

2026-11-30 の回答を反映済み。

| No | 論点 | 回答 |
|----|------|------|
| 1 | OI-21（タイトル） | 提案どおり（Campaign必須・Content任意） |
| 2 | OI-31（共有範囲の単位） | 提案どおり（Campaign単位） |
| 3 | OI-08（Reviewer） | **変更: 複数名を指定できる** |
| 4 | OI-10（公開終了の基準） | 提案どおり（コンテンツ有効期限） |
| 5 | OI-12（有効・無効） | 提案どおり（手動フラグ） |
| 6 | OI-14（画像・参考資料） | 提案どおり（URL参照のみ） |
| 7 | OI-15（チャネル） | 提案どおり（マスタ管理） |
| 8 | OI-18（変更履歴） | 提案どおり（11章の4項目＋Contentの主要項目） |
| 9 | OI-23（対象者・製品） | **変更: 選択式（マスタ）を基本とし、自由記述も可能にする** |
| 10 | OI-13（実績） | 提案どおり（Publishedのみ、適用外は記録しない） |
| 11 | OI-11（キャンペーン開始日） | 提案どおり（任意入力欄を追加） |
| 12 | 個人利用での不便 | 提案どおり。a: 初回起動時にUSERを自動作成 / b: REVIEW_CHECKは全項目省略可 / c: Reviewerの指定は任意で省略可 |

> 現時点で、ユーザーへの未回答の確認事項はない。
