# 06. API設計

- 対象アプリ: **Bizcast**（旧仮名: Content Campaign Assistant）
- 入力: [`docs/01-requirements-usecases.md`](01-requirements-usecases.md)（FR / UC / OI）、[`docs/02-data-model.md`](02-data-model.md)（エンティティ・項目名・列挙値、§7 検索・複製）、[`docs/03-business-rules.md`](03-business-rules.md)（SR / PR / WR / RR / HR / SC / VR、特に §10）、[`docs/04-screens.md`](04-screens.md)（§12.2 UC×画面、各画面の操作）、[`docs/05-ai-generation.md`](05-ai-generation.md)（AG-01〜AG-68）
- 方針: 実装方式に依らない**論理APIの定義**。REST風の表記（メソッド＋パス）を使うが、通信方式・フレームワーク・製品は技術選定（要件書12章）で決める。パス・パラメータ名は論理名であり、実装時に変更してよい。**実装コードは扱わない**
- 表記:
  - 確定: docs/01〜05 で「確定」とされた事項に基づく
  - 本書で置いた案（Q-39〜Q-47、[14章](#14-ユーザー確認事項)）も、提案どおり確定とした
  - 項目名・列挙値は docs/02 に統一（JSON のキー名は論理名としてキャメルケースで表記するが、対応は 1:1。例: `campaignTitle` = `campaign_title`）。docs/02 の変更が必要な場合は、変更せず確認事項に挙げる
- ID体系: エンドポイントは `EP-xx`（機能グループごとに番号帯を分け、欠番は意図的）。確認事項は Q-39 から採番。他資料との差異は `AD-xx`

---

## 0. 前提と共通方針

### 0.1 確定済みの前提（変更しない）

| 区分 | 内容 | 出典 |
|------|------|------|
| 権限判定 | **全リクエストで、サーバが利用者・対象・操作を毎回判定する**。画面の表示制御は根拠にしない | PR-12、SC-03、SC-04 |
| 閲覧範囲 | 一覧・検索・Calendar・警告・履歴・Review・実績・複製元の選択のすべてで**同じ閲覧範囲判定**を使う。経路ごとに範囲を変えない | SC-06、PR-03、PR-04 |
| 単独利用 | USER が1件のとき全操作可。ロール・共有の判定は同じ仕組みで「全許可」になるだけ。**他者の存在を前提にした必須パラメータを作らない**（Reviewer・共有・承認は常に任意） | PR-01、PR-10、SC-03 |
| 追記のみ | CONTENT_VERSION・REVIEW・REVIEW_CHECK・STATUS_HISTORY・CHANGE_LOG・PERFORMANCE は更新・削除のAPIを**提供しない**。5年を超えた履歴の削除は API ではなく保守処理（HR-08） | HR-01、PR-38、PR-41、PR-51 |
| 警告 | 派生値。判定のたびに算出し保存しない。保存するのは WARNING_ACK（確認済み）のみ | WR-11、docs/02 §3.17 |
| 原子性 | 状態変更と履歴の追加は同時に成功または失敗する | SR-13、HR-03、AG-38 |
| 生成 | 1要求 = 1 Content。結果は新しい版（`origin = AI_GENERATED`）。失敗時は既存の版を変更しない | AG-01、AG-10、AG-37 |
| 認証情報 | 外部AIへの接続情報を含め、レスポンス・ログ・エラーに出さない | SC-01、AG-46、AG-54 |
| 複製元リンク | 保持しない（**確定**。§12、Q-43） | docs/02 §7.2、docs/04 §9.3 |

### 0.2 リソース一覧

「briefs」は独立リソースにしない。Brief共通項目は CAMPAIGN の項目（OI-01、docs/02 §3.6）のため `campaigns` に含める（AD-01）。

| リソース（論理パス） | 対応エンティティ（docs/02） | 操作 | 節 |
|----------------------|------------------------------|------|----|
| `/campaigns` | CAMPAIGN、CAMPAIGN_TARGET_AUDIENCE、CAMPAIGN_PRODUCT | 作成・取得・更新 | 2 |
| `/campaigns/{id}/contents` | CONTENT | 作成・一覧 | 2 |
| `/contents/{id}` | CONTENT | 取得・更新・削除 | 3 |
| `/contents/{id}/versions` | CONTENT_VERSION | 作成・取得 | 3 |
| `/contents/{id}/latest-version` | CONTENT.latest_version_id | 切り替え | 3 |
| `/contents/{id}/status-transitions` | STATUS_HISTORY | 遷移操作・取得 | 3 |
| `/contents/{id}/change-log` | CHANGE_LOG | 取得 | 3 |
| `/contents/{id}/reviews` | REVIEW、REVIEW_CHECK | 作成・取得 | 4 |
| `/contents/{id}/reviewers` | CONTENT_REVIEWER | 追加・解除・取得 | 4 |
| `/warnings`、`/contents/{id}/warnings` | （派生）＋ WARNING_ACK | 取得・確認済み | 5 |
| `/calendar` | （派生） | 取得 | 6 |
| `/contents/{id}/generate` | CONTENT_VERSION（生成） | 実行 | 7 |
| `/search` | （派生） | 取得 | 8 |
| `/campaigns/{id}/copy-draft`、`/contents/{id}/copy-draft` | 複製の初期値（docs/02 §7.2。保存しない参照のみ） | 取得 | 9 |
| `/contents/{id}/performances` | PERFORMANCE、PERFORMANCE_VALUE | 作成・取得 | 10 |
| `/attachments` | ATTACHMENT | 追加・解除 | 2 |
| `/channels`、`/target-audiences`、`/products` | CHANNEL、CHANNEL_METRIC、TARGET_AUDIENCE、PRODUCT | 一覧・追加・更新 | 11 |
| `/settings` | 警告の設定値（WR-10。保持先は技術選定で決める: docs/07 TC-12） | 取得・更新 | 11 |
| `/users`、`/users/{id}/memberships` | USER、MEMBERSHIP | 一覧・追加・ロール割り当て | 11 |
| `/campaigns/{id}/shares` | SHARE_GRANT | 追加・解除・取得 | 11 |

### 0.3 共通レスポンス形式

**成功**: `{ "data": …, "meta": { "total": n, "offset": n, "limit": n } }`（`meta` は一覧のみ）

**失敗**: 一般的な文言のみ。内部情報・スタックトレース・設定値を含めない（SC、AG-39、AG-56）。

```
{ "error": { "code": "識別子", "message": "利用者向けの一般的な文言",
             "details": [ { "field": "項目名", "reason": "理由コード" } ] } }
```

| HTTP | 意味 | 使う場面 |
|:----:|------|----------|
| 400 | 形式不正 | 型・形式の誤り、必須パラメータの欠落（API契約の違反） |
| 401 | 未認証 | 認証方式は技術選定（OI-26） |
| 403 | 権限なし | **閲覧はできるが操作できない**（PR-27〜PR-42 など）。AG-65 の `FORBIDDEN` を含む |
| 404 | 対象なし | 存在しない、または**閲覧範囲外**（両者を区別しない。存在の漏洩防止。SC-06。確定: Q-44） |
| 409 | 競合 | 想定していた Status と現在が異なる（SR-12）、同一Contentの生成が実行中（AG-36） |
| 422 | 業務ルール違反 | 必須項目の不足（VR-01〜VR-04、SR-15）、日付の前後（VR-01）、遷移不可（SR-10）、削除条件を満たさない（PR-09）など。`details` に不足項目の一覧を返す |
| 429 | 利用制限 | 生成の利用集中（`RATE_LIMIT`）など |
| 500 | 想定外 | 詳細はサーバのログにのみ残す |

### 0.4 共通仕様

| 項目 | 設計 |
|------|------|
| 認証・認可 | 全EPで認証済みを要求。認証方式・利用者の出所は技術選定（OI-26）。権限は §0.1 のとおり毎回判定 |
| ページング | 一覧系は `limit`（既定20・上限100）、`offset`（既定0）。並べ替えは `sortBy`、`order`（asc / desc） |
| 日付・日時 | 日付は `YYYY-MM-DD`、日時は ISO 8601。**基準日はサーバ側の当日**（WR-12）。タイムゾーンは技術選定 |
| 空白・空文字 | 空文字・空白のみは「値なし」として扱う（VR-07） |
| URL | 形式のみ検証し、到達性は確認しない（VR-06）。認証情報を含むURLの自動検出・拒否はしない（SC-02） |
| 不足項目の返却 | 保存・遷移を拒否するときは 422 と `details` に**不足項目をすべて**列挙する（SR-15。画面の「不足項目パネル」の元データ） |
| 実行者の記録 | `created_by`・`changed_by`・`saved_by`・`recorded_by` は**リクエストの認証主体からサーバが設定**する。リクエストで指定させない（RR-06、AG-66） |
| 冪等性・同時更新 | Status遷移のみ「想定Status」で競合を検出する（SR-12）。それ以外の更新の楽観ロックは設けない |

---

## 1. FR・SUP・NFR とエンドポイントの対応

| FR / SUP / NFR | 主なエンドポイント | 参照ルール |
|----------------|--------------------|------------|
| FR-01 Brief入力 | EP-01〜EP-08、EP-53〜EP-58 | VR-01、VR-02、VR-06、SR-20〜SR-32、PR-20〜PR-25、PR-42、PR-47 |
| FR-02 AI文面生成 | EP-30（提供しない: Q-50） | AG-01〜AG-68（再開時用）、PR-33 |
| FR-03 投稿文編集 | EP-13〜EP-15、EP-11、EP-07〜EP-08（画像） | SR-21、SR-24、PR-33〜PR-35、HR-10、HR-11 |
| FR-04 Content Calendar | EP-29、EP-10 | PR-26、WR-20、SC-06 |
| FR-05 Review管理 | EP-20〜EP-24 | RR-01〜RR-11、PR-36〜PR-38、SR-33 |
| FR-06 ステータス管理 | EP-16、EP-17 | SR-01〜SR-16、PR-28、VR-04、HR-12 |
| FR-07 期限・有効性管理 | EP-25〜EP-27、EP-59〜EP-60 | WR-01〜WR-06、WR-10〜WR-26、PR-53、PR-54 |
| FR-08 検索・再利用 | EP-35、EP-40、EP-41 | PR-32、PR-52、SC-06、docs/02 §7 |
| SUP-01 公開・実績 | EP-16、EP-11、EP-45、EP-46 | SR-05、SR-30、SR-31、SR-34、PR-39〜PR-41 |
| NFR-01 権限・ロール | EP-61〜EP-67 | PR-01〜PR-12、PR-49、SC-03〜SC-05 |
| NFR-02 変更履歴 | EP-14、EP-17、EP-18、EP-21 | HR-01〜HR-20、PR-50、PR-51 |
| NFR-03 セキュリティ | 全EP | SC-01〜SC-10 |
| NFR-04 操作性 | 422 の `details`（不足項目） | SR-15、VR-07 |

---

## 2. Campaign・Brief・添付（FR-01）

### 2.1 エンドポイント

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-01 | POST `/campaigns` | CAMPAIGN＋CONTENT（チャネル分）を一括作成 | 作成者・管理者（PR-20） | UC-01、UC-19 | 確定 |
| EP-02 | GET `/campaigns` | Campaign一覧（閲覧可能な範囲） | PR-03、PR-04 | UC-14 | 確定 |
| EP-03 | GET `/campaigns/{campaignId}` | Campaign詳細（Brief共通項目・対象者・製品・参考資料・配下Contentの件数集計） | PR-03、PR-04 | UC-02 | 確定 |
| EP-04 | PATCH `/campaigns/{campaignId}` | Brief共通項目の更新 | 作成者は自分の Campaign のみ、管理者は全件（PR-22） | UC-02 | 確定 |
| EP-05 | POST `/campaigns/{campaignId}/contents` | 既存Campaignにチャネル（Content）を追加 | 閲覧可能な Campaign 配下（PR-25） | UC-01、UC-19 | 確定 |
| EP-06 | GET `/campaigns/{campaignId}/contents` | 配下のContent一覧 | PR-04 | UC-14 | 確定 |
| EP-07 | POST `/attachments` | 参考資料（REFERENCE）・画像（IMAGE）のURLを追加 | PR-42（下記） | UC-05 | 確定 |
| EP-08 | DELETE `/attachments/{attachmentId}` | 添付の解除（URL参照の解除のみ。ファイルは持たない） | PR-42 | UC-05 | 確定 |

### 2.2 EP-01（一括作成）

- 1回で CAMPAIGN 1件＋CONTENT 1件以上を作る（OI-01、OI-02、SR-01）。Content が0件の要求は 422。
- 作成した Content は `status = DRAFT`、STATUS_HISTORY に作成の1件（SR-01）。`created_by` は認証主体。`ownerUserId` の既定は認証主体（VR-02）。単独利用では指定不要。
- 検証: VR-01（Campaign）・VR-02（Content）。不足は 422＋`details`。`startDate` と `endDate` が両方あり `startDate > endDate` なら 422（VR-01）。投稿予定日・有効期限と終了日の前後は拒否しない（VR-03）。
- `channelCode` は `is_enabled` のチャネルのみ（OI-15）。マスタにない対象者・製品は先に EP-54・EP-57 で追加するか、自由記述を使う（OI-23）。

```
リクエスト
{
  "campaignTitle": 必須, "purpose": 必須,
  "targetAudienceIds": [...], "targetAudienceText": "…",      // どちらか一方以上が必須（VR-01）
  "productIds": [...],        "productServiceText": "…",      // 同上
  "tone": 任意, "requiredInfo": 任意, "avoidExpressions": 任意,
  "startDate": 任意, "endDate": 任意, "note": 任意,
  "referenceAttachments": [ { "location": "URL", "displayName": "…" } ],   // 任意
  "contents": [ {
      "channelCode": 必須, "cta": 必須, "postingUrl": 任意, "contentTitle": 任意,
      "scheduledDate": 任意, "expiresAt": 任意, "reviewDueDate": 任意,
      "ownerUserId": 任意（既定: 認証主体）, "reviewerUserIds": 任意（0件可）,
      "initialBody": 任意（1版目の本文。複製（§9）で使う。確定: Q-46）,
      "initialBodyOrigin": 任意（MANUAL_EDIT | COPIED。既定 MANUAL_EDIT。COPIED は複製の保存時のみ。確定: Q-46）
  } ]
}
レスポンス 201: { "data": { "campaignId": …, "contents": [ { "contentId": …, "channelCode": …, "status": "DRAFT" } ] } }
```

### 2.3 EP-04（Brief修正）・EP-05（Content追加）

- EP-04 は部分更新。Statusに依存せず常に更新できる（SR-20）。**CAMPAIGN の変更は変更履歴の対象外**（HR-19、HR-02）。配下に SCHEDULED / PUBLISHED の Content があっても拒否しない（SR-20 注1。注意表示は画面）。
- EP-05 は Content 1件分の入力（EP-01 の `contents` の1要素）を受ける。`ownerUserId` の変更先・`reviewerUserIds` は当該 Campaign を閲覧可能な利用者に限る（PR-08、PR-29）。

### 2.4 EP-07・EP-08（添付）

| kind | 親 | 追加・解除できる利用者（PR-42） | Status制限 |
|------|----|--------------------------------|------------|
| REFERENCE（参考資料） | CAMPAIGN | Campaign の作成者本人、管理者 | なし（Brief共通項目。SR-20） |
| IMAGE（画像） | CONTENT | Owner権限者、管理者 | なし（SR-24。PUBLISHED でも可） |

- リクエスト: `kind`、`campaignId` または `contentId`（kind と整合する一方のみ。docs/02 §3.16）、`location`（URL）、`displayName`。URL形式のみ検証（VR-06）。ファイルのアップロードは提供しない（OI-14）。
- 親の閲覧範囲外は 404、操作権限がなければ 403。
- 画像の追加・解除は変更履歴の対象外（docs/03 HR-20 の項目に含まれない）。

---

## 3. Content・版・Status（FR-03、FR-06）

### 3.1 エンドポイント

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-10 | GET `/contents/{contentId}` | Content詳細（項目・最新版の本文全体・Campaign要約・添付・Reviewer・警告・有効表示） | 閲覧可能な範囲（PR-04） | UC-13、UC-15 | 確定 |
| EP-11 | PATCH `/contents/{contentId}` | Contentの編集可能項目の更新 | Owner権限者・管理者（PR-27） | UC-02、UC-06、UC-17、UC-21 | 確定 |
| EP-12 | DELETE `/contents/{contentId}` | 作成直後のContentの削除 | Owner権限者・管理者（PR-31） | UC-01 | 確定（Q-12） |
| EP-13 | POST `/contents/{contentId}/versions` | 新しい版を保存（手入力） | Owner権限者・管理者、CONTENT_REVIEW 中の指定Reviewer（PR-33、PR-08） | UC-04 | 確定 |
| EP-14 | GET `/contents/{contentId}/versions` | 版一覧（本文を含む）。`versionId` 指定で1版 | 閲覧可能な範囲（PR-34）。閲覧者は最新版のみ（docs/04 §7.5） | UC-04 | 確定 |
| EP-15 | PUT `/contents/{contentId}/latest-version` | 最新版の切り替え（復元） | Owner権限者・管理者（PR-35） | UC-04 | 確定 |
| EP-16 | POST `/contents/{contentId}/status-transitions` | Statusの変更 | 遷移ごと（PR-28、SR-02〜SR-09） | UC-07、UC-10〜UC-12 | 確定 |
| EP-17 | GET `/contents/{contentId}/status-transitions` | STATUS_HISTORY の取得 | PR-50（閲覧者に出さない） | UC-13 | 確定 |
| EP-18 | GET `/contents/{contentId}/change-log` | CHANGE_LOG の取得（`fieldName` で絞り込み可） | PR-50 | UC-13 | 確定 |

### 3.2 EP-11（編集可能項目）

PATCH は変更する項目のみ送る。可否は SR-20〜SR-34、履歴は HR。**Status による拒否はしない**（Q-03 により PUBLISHED でも編集可）。ただし下表の「PUBLISHED のみ」は他Statusで 422。

| 項目 | 更新可能なStatus | 変更履歴（CHANGE_LOG の `field_name`） | 補足 |
|------|------------------|----------------------------------------|------|
| `channelCode` | すべて | `channel_code`（HR-20） | `is_enabled` のチャネルのみ（SR-22） |
| `contentTitle`・`cta`・`postingUrl`・`note` | すべて | HR-20 | VR-06（URL形式） |
| `scheduledDate` | すべて | `scheduled_date`（HR-14） | 過去日も可（SR-16、VR-03） |
| `reviewDueDate` | すべて | HR-20 | 警告対象外（WR-14） |
| `expiresAt`・`isActive` | すべて | `expires_at`（HR-18）、`is_active`（HR-17） | PR-30。Statusと独立（OI-12） |
| `ownerUserId` | すべて（団） | `owner_user_id`（HR-15） | 変更先は閲覧可能な利用者（PR-29） |
| `publishedDate`・`publishedUrl` | **PUBLISHED のみ**（訂正） | HR-20 | `publishedDate` は基準日以前（VR-03）。初回の設定は EP-16（SR-05） |
| `reflectionComment` | **PUBLISHED のみ** | HR-20 | 上書き更新（SR-31） |

- 変更した項目ごとに CHANGE_LOG を追記し、同時に `updated_at` を更新する（docs/02 §5.3、HR-03）。
- `status`・`latestVersionId`・`createdAt`・`updatedAt` は更新できない（それぞれ EP-16・EP-15・自動）。

### 3.3 EP-12（削除）

作成直後に限る（PR-09）: `status = DRAFT` かつ CONTENT_VERSION・REVIEW・PERFORMANCE が0件。満たさなければ 422（画面は「無効にする」を案内）。削除時は STATUS_HISTORY（作成の1件）・CHANGE_LOG・CONTENT_REVIEWER・ATTACHMENT・WARNING_ACK も合わせて削除する。CAMPAIGN は削除しない。

### 3.4 EP-13（版の保存）・EP-15（復元）

- EP-13 リクエスト: `{ "body": 必須 }`。`origin = MANUAL_EDIT` はサーバが設定（`AI_GENERATED` は EP-30、`COPIED` は複製の保存時に EP-01・EP-05 の `initialBody` で設定。確定: Q-46）。`versionNo` は連番でサーバ採番。保存者は認証主体。
- 版の追加・`latest_version_id` の更新・`updated_at` の更新は同時に成功または失敗（AG-38 と同趣旨）。**最新版の指定は CHANGE_LOG に残さない**（版が履歴を持つ。HR-10）。
- EP-15 リクエスト: `{ "latestVersionId": 必須 }`。対象 Content の版でなければ 422。新しい版は作らず、変更前後を CHANGE_LOG（`field_name = latest_version_id`）に追記（HR-11）。

### 3.5 EP-16（Status変更）

```
リクエスト
{ "expectedCurrentStatus": 必須,           // 画面が表示していた現在のStatus（SR-12）
  "targetStatus": 必須,
  "reason": 任意（Published→Scheduled のみ必須: SR-09）,
  "publishedDate": SCHEDULED→PUBLISHED で必須（基準日以前）,
  "publishedUrl":  SCHEDULED→PUBLISHED で必須 }
レスポンス 200: { "data": { "contentId", "status", "statusHistoryId", "warnings": [ … ] } }
```

判定の順序（docs/03 7.3、VR-04）:

1. 現在のStatus ≠ `expectedCurrentStatus` → **409**（再取得を促す。SR-12）
2. `targetStatus` が許可された遷移か（SR-02〜SR-09。それ以外は SR-10）→ 不可は **422**
3. 実行権限（PR-28、SR-06 の差し戻しは指定Reviewer可、SR-09 は管理者のみ）→ なければ **403**
4. 遷移先の必須項目（VR-04）。不足は **422**＋`details`（SR-15）
5. 遷移固有の条件（`publishedDate` ≤ 基準日、SR-09 の `reason`）→ **422**
6. すべて満たせば `status`・`updated_at`（SR-14）を更新し、STATUS_HISTORY を1件追記（`from_status`・`to_status`・`reason`・`changed_by`・`changed_at`。SR-13、HR-12）。SR-05 では `publishedDate`・`publishedUrl` も同時に保存

- **拒否しない注意**（過去日で Scheduled、最新レビューが REVISION_REQUESTED のまま Scheduled）は API では拒否せず、確認ダイアログは画面が担う（SR-16、RR-04）。レスポンスの `warnings` に遷移直後に該当する警告（`warningCode`）を返す。
- Review の有無は遷移の条件にしない（OI-28）。
- STATUS_HISTORY と CHANGE_LOG の統合時系列は返さない（AD-02、Q-39）。

---

## 4. Review・Reviewer（FR-05）

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-20 | POST `/contents/{contentId}/reviews` | Reviewを記録 | Owner権限者・管理者・閲覧可能なReviewer（指定外も可）（PR-36、PR-08、RR-09） | UC-09 | 確定 |
| EP-21 | GET `/contents/{contentId}/reviews` | Review一覧（観点の結果を含む。`reviewedAt` 降順） | 閲覧可能な範囲。**閲覧者は 403**（PR-37） | UC-08 | 確定 |
| EP-22 | POST `/contents/{contentId}/reviewers` | Reviewerを指定（複数可・任意・本人可） | Owner権限者・管理者（PR-29、SR-28） | UC-06 | 確定 |
| EP-23 | DELETE `/contents/{contentId}/reviewers/{userId}` | Reviewerを解除 | 同上 | UC-06 | 確定 |
| EP-24 | GET `/contents/{contentId}/reviewers` | Reviewer一覧 | 閲覧可能な範囲 | UC-06 | 確定 |

### EP-20

```
{ "targetVersionId": 任意（既定: 最新版。RR-05）,
  "comment": 任意, "revisionNote": 任意,
  "result": 任意（APPROVED | REVISION_REQUESTED）,
  "checks": [ { "checkCode": TARGET_AUDIENCE|CTA|DATE|URL|REQUIRED_INFO|CHANNEL_FIT|OUTDATED,
                "checkResult": OK|NG|NOT_CHECKED, "note": 任意 } ]      // 0件可。同一 checkCode は1件（RR-03）
}
```

- `comment`・`revisionNote`・`result`・`checks`（1件以上）の**いずれかが必須**。すべて空は 422（RR-07）。1観点も選ばずに保存できる（RR-02）。
- 記録できる Status は制限しない。PUBLISHED にも記録できる（RR-01、Q-25）。**Status・`status` は変更しない**（SR-11、RR-04）。保存後に `updated_at` を更新（HR-06）。
- `recordedBy`・`reviewedAt` はサーバが設定（RR-06）。他の利用者名義の記録は不可。
- 更新・削除のAPIは提供しない（PR-38、RR-08）。訂正は新しいReviewの追記。
- EP-22・EP-23 は CHANGE_LOG（`field_name = reviewers`）に追記（HR-16）。指定先は当該 Campaign を閲覧可能な利用者に限り、未共有なら 422（PR-08）。

---

## 5. 警告（FR-07）

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-25 | GET `/warnings` | 警告一覧と条件別件数 | 閲覧可能な範囲。**閲覧者は 403**（PR-53） | UC-16 | 確定 |
| EP-26 | GET `/contents/{contentId}/warnings` | 1件のContentの警告（確認済みを含む） | 同上 | UC-16 | 確定 |
| EP-27 | PUT `/contents/{contentId}/warnings/{warningCode}/acknowledgement` | 警告を確認済みにする（自分の表示のみ） | 閲覧可能な利用者本人（WR-22、WR-26） | UC-16 | 確定 |

### 5.1 判定（WR-01〜WR-06、docs/02 §3.17 の `warning_code`）

| `warningCode` | 条件 | 確認済みの基準値（`basis_value`。WR-25） |
|---------------|------|------------------------------------------|
| `CAMPAIGN_END_NEAR`（①） | WR-01 | Campaign の `end_date` |
| `PUBLISH_OVERDUE`（②） | WR-02 | `scheduled_date` |
| `CAMPAIGN_END_OVERDUE`（③） | WR-03 | Campaign の `end_date` |
| `OUTDATED`（④） | WR-04（a）（b） | 最新版ID |
| `STALE`（⑤） | WR-05 | `updated_at` の日付 |
| `EXPIRED_STILL_ACTIVE`（⑥） | WR-06 | `expires_at` |

- 閾値は設定値（EP-59。`warn_campaign_end_days` ほか）から読む（WR-10）。無効（`is_active`）の Content は①〜⑤の対象外（WR-13）。1件の Content が複数条件に該当すれば、すべて返す（WR-11）。
- **確認済みの扱い（サーバ側で判定）**: 取得のたびに、WARNING_ACK の `basis_value` と現在の基準値を比べ、異なれば未確認として返す（WR-25 (1)）。条件に該当しなくなった時点で WARNING_ACK を削除する（WR-25 (2)）。利用者の操作は不要。
- EP-27 は**リクエスト本文を取らない**。`basis_value` と `acknowledged_at` はサーバが現在の判定結果から設定する（クライアントに基準値を送らせない）。警告が現在該当していなければ 422。同一キーの再実行は上書き（docs/02 §3.17）。WARNING_ACK は CHANGE_LOG の対象外（WR-26）。
- 確認済みを手動で未確認に戻す操作は提供しない（WR-25 の自動のみ。Q-40）。

### 5.2 EP-25

- クエリ: `warningCode`（複数可）、`includeAcknowledged`（既定 `false`。WR-22）、`scope`（`mine` | `all`。チーム利用のみ意味を持つ。既定 `mine`。管理者は `all` 可。WR-21）、ページング。
- レスポンス: `counts`（条件別の件数。確認済みを除く）と `items`（`contentId`、`campaignTitle`、`channelCode`、`status`、`warningCode`、`detail`（`endDate`・残日数／超過日数、`scheduledDate`、`expiresAt`、`updatedAt`、理由）、`acknowledged`、`acknowledgedAt`）。並び順の既定は WR-24（③→②→⑥→①→④→⑤、日付の古い順）。

---

## 6. Content Calendar（FR-04）

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-29 | GET `/calendar` | カレンダー用の Content 一覧 | 閲覧可能な範囲。閲覧者は SCHEDULED / PUBLISHED のみ（PR-26） | UC-14、UC-15 | 確定（Q-23） |

- クエリ: `from`・`to`（期間。必須。ただし `unscheduledOnly=true` のときは不要）、`statusIn`（既定: すべて）、`channelCodes`、`campaignId`、`ownerUserId`（団）、`withWarningOnly`、`excludeInactive`（既定 `false`）、`unscheduledOnly`。
- 配置は `scheduled_date`（PUBLISHED も予定日に配置し、公開日が異なれば `publishedDate` を併記。Q-23）。`unscheduledOnly=true` のときは `scheduled_date` が空の Content だけを返す（「予定日未設定」リスト。確定: Q-41）。
- レスポンス1件（6.4 の11項目＋期限マーカー）: `contentId`、`campaignId`、`campaignTitle`、`channelCode`、`channelName`、`status`、`isActive`、`scheduledDate`、`publishedDate`、`campaignEndDate`（期限マーカー用）、`ownerUserId`・`ownerDisplayName`（団）、`reviewerUserIds`（団）、`latestVersionNo`、`bodyPreview`（最新版の先頭部分。確定: 200字）、`cta`、`publishedUrl`、`warningCodes`（閲覧者には含めない）。
- **本文全体・画像URL・`postingUrl` は返さない**。詳細パネルは EP-10 を呼ぶ（一覧を軽く保つため。確定）。`reviewDueDate` は詳細（EP-10）のみ（WR-14）。
- 無効の Content は既定で含める（確定。Q-23 の「無効バッジ付き表示」）。

---

## 7. AI文面生成（FR-02）

> **MVPでは提供しない**（Q-50）。本章の EP-30 は、生成を再開するときの設計として残す（docs/08 §2.3）。

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-30 | POST `/contents/{contentId}/generate` | 1チャネル分の投稿文を生成（再生成・追加指示つきを含む） | **Owner権限者・管理者のみ**（AG-65、Q-26）。Reviewer・閲覧者は 403 | UC-03 | **提供しない**（MVP対象外: Q-50。再開時の設計として残す） |

```
リクエスト:  { "additionalInstruction": 任意（保存しない。AG-30。指定時は表示中の版を土台に書き直す） }
レスポンス 200（成功）:
{ "data": { "contentVersionId", "versionNo", "body", "origin": "AI_GENERATED", "savedAt",
            "previousLatestVersionNo", "previousLatestOrigin",           // 確定: Q-42
            "validationWarnings": [ { "type": "REQUIRED_INFO_MISSING | AVOID_EXPRESSION_FOUND | PLACEHOLDER_REMAINING | UNSPECIFIED_URL",
                                      "item": "…" } ] } }
```

| 項目 | 設計 | 根拠 |
|------|------|------|
| 入力 | `contentId` から**保存済み**の CAMPAIGN・CONTENT を取得して送信範囲だけを組み立てる。リクエストに Brief の内容を含めさせない | AG-05、AG-43〜AG-45 |
| 前提判定 | VR-01・VR-02 を満たさなければ 422（`code = PRECONDITION`）＋不足項目一覧 | AG-06、SR-15 |
| 保存 | 成功時のみ、新しい版の追加・`latest_version_id`・`updated_at` を同時に更新。`savedBy` は実行した認証主体（管理者の代理でも本人） | AG-10、AG-66 |
| 二重実行 | 同一 Content の生成が実行中なら 409 | AG-36 |
| 失敗 | **既存の版・`latest_version_id`・Content項目を変更しない**。自動再試行しない。タイムアウトは必須 | AG-37、AG-40 |
| 検証 | `validationWarnings` は警告のみ。保存を妨げない。保存せず、本文の取得時にも同じ検証を返す（EP-10・EP-14 の `validationWarnings`） | AG-22〜AG-26 |
| まとめて生成 | 提供しない（API）。画面が未生成のチャネルごとに EP-30 を独立して呼ぶ。一部失敗は成功分を残す | AG-35、AG-41、AG-61 |
| Status | 制限しない（`is_active` 無効でも可） | AG-28 |

失敗レスポンスの `error.code`（docs/05 §7 の `result_category`）: `TIMEOUT_OR_CONNECTION`（503）、`RATE_LIMIT`（429）、`CONTENT_REFUSED`（422）、`EMPTY_OR_INVALID`（502相当・500系）、`INPUT_TOO_LONG`（422）、`PRECONDITION`（422）、`SERVICE_UNAVAILABLE`（503）、`FORBIDDEN`（403）。`message` は docs/05 §7 の一般的な文言のみ（内部の詳細・接続設定を含めない。AG-39）。

運用ログ（API内部の記録）の項目は AG-53、残さない項目は AG-54 に従う。ログ項目はAPIの入出力ではないため本書では定義しない。

---

## 8. 検索（FR-08）

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-35 | GET `/search` | 7軸＋本文の横断検索 | **閲覧可能な範囲に限る**（PR-52、SC-06） | UC-18、UC-22 | 確定 |

| クエリ | 対応する検索軸（docs/02 §7.1、docs/04 §9.1） | 方式 |
|--------|-----------------------------------------------|------|
| `targetAudienceIds`（複数） | 対象者（選択値） | 完全一致（OR） |
| `targetAudienceText` | 対象者（自由記述） | 部分一致 |
| `productIds`（複数）、`productServiceText` | 製品・サービス・施策 | 同上 |
| `campaignTitle` | キャンペーン | 部分一致 |
| `channelCodes`（複数） | チャネル | 完全一致（OR） |
| `periodType`（`SCHEDULED_DATE` / `PUBLISHED_DATE` / `CAMPAIGN_PERIOD`）、`periodFrom`、`periodTo` | 期間 | 範囲（Q-28。`periodType` 省略時は `SCHEDULED_DATE`） |
| `ownerUserIds`（複数） | 担当者（団のみ意味を持つ） | 完全一致（OR） |
| `statusIn`（複数） | Status | 完全一致（OR） |
| `keyword` | 本文（**最新版のみ**。Q-28） | 部分一致 |
| `isActive`（`true` / `false` / `all`） | 有効・無効 | 既定 `all`（Q-28） |
| `hasWarning` | 警告あり（閲覧者には無視） | — |
| ページング・`sortBy`（`updatedAt`、`scheduledDate`、`publishedDate`、`campaignTitle`）、`order` | 並べ替え | 既定: `updatedAt` 降順 |

- 条件はすべて任意。異なる条件は AND、同じ条件の複数値は OR。対象者・製品は「選択値 OR 自由記述」のどちらかが一致すればよい（docs/02 §7.1、OI-23）。何も指定しなければ閲覧可能な Content を新しい順に返す。
- 結果1件: `contentId`、`campaignId`、`campaignTitle`、`contentTitle`、`channelCode`、`channelName`、`status`、`isActive`、`scheduledDate`、`publishedDate`、`updatedAt`、`ownerUserId`・`ownerDisplayName`（団）、`bodyPreview`、`warningCodes`、`performanceSummary`（PUBLISHED のみ。最新の取得回の `fetchedAt` と主な指標。**閲覧のみ**: Q-27）。
- プレビューの全文・CTA・掲載URL・振り返り・実績の時系列は EP-10・EP-46 で取得する（UC-22）。
- 他の人の未共有 Content は結果にも件数（`meta.total`）にも含めない（PR-52、SC-06）。

---

## 9. 複製（再利用。FR-08）

**確定: Q-45**。複製は「初期値の取得（参照のみ）」と「保存（通常の作成EP）」に分ける。初期値の取得では何も保存しないため、キャンセルしても何も残らない（docs/04 §9.3 の「保存するまで確定しない」を満たす）。

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-40 | GET `/campaigns/{campaignId}/copy-draft` | **Briefごと**複製の初期値（Campaign の複製項目＋選択した Content の複製項目）を返す。**保存しない** | 複製元を閲覧可能な作成者・管理者（PR-32、PR-20） | UC-19 | 確定（Q-45）／詳細は確定 |
| EP-41 | GET `/contents/{contentId}/copy-draft` | **投稿文のみ**複製の初期値（Content の複製項目＋最新版の本文）を返す。**保存しない** | 複製元を閲覧可能な作成者・管理者（PR-32、PR-20） | UC-19 | 確定（Q-45）／詳細は確定 |

保存は通常のEPで行う。専用の保存EPは設けない。

| 複製の種類 | 初期値の取得 | 保存 |
|------------|--------------|------|
| Briefごと（docs/04 §9.3 (a)） | EP-40 | EP-01（Campaign＋Content を一括作成） |
| 投稿文のみ（同 (b)） | EP-41 | EP-05（既存 Campaign 配下に Content を追加。複製先 Campaign で PR-25） |

- クエリ: EP-40 は `contentIds`（任意。省略時は複製元 Campaign 配下の閲覧可能な全 Content）。EP-41 はなし（複製先 Campaign は保存時に EP-05 のパスで指定）。
- レスポンス（EP-40）: `{ "campaign": { EP-01 のリクエストと同じ形の複製項目 }, "contents": [ { `channelCode`、`channelEnabled`、`cta`、`postingUrl`、`contentTitle`、`initialBody`（複製元の最新版の本文。なければ null） } ] }`。EP-41: `{ "content": 上記の1要素 }`。**EP-01・EP-05 のリクエストにそのまま渡せる形**にする。
- **複製する項目・初期化する項目は docs/02 §7.2 のとおり**（本書で変えない）。要約: 返す = Brief（`purpose`、対象者・製品の選択値と自由記述、`tone`、`requiredInfo`、`avoidExpressions`、`note`、参考資料 REFERENCE）、投稿（`channelCode`、`cta`、`postingUrl`、`contentTitle`）、最新版の本文。返さない（初期化）= `startDate`・`endDate`・`scheduledDate`・`publishedDate`・`publishedUrl`・`reviewDueDate`・`expiresAt`・`reflectionComment`、Reviewer、画像（IMAGE）、履歴・Review・実績。保存時の `status = DRAFT`、`isActive` = 有効は EP-01・EP-05 の既定。
- 保存時の本文: 画面は返された `initialBody` を `initialBodyOrigin = COPIED` として EP-01・EP-05 に渡す。サーバは `origin = COPIED` の1版目を作成する（docs/02 §7.2）。利用者が保存前に本文を編集した場合の扱いは Q-46（確定: 編集後も `COPIED` のまま）。
- `createdBy`・`ownerUserId` は保存を実行した認証主体（docs/02 §7.2。EP-01・EP-05 の既定）。**複製元リンクは保存しない**（§12）。複製元に最新版がなければ `initialBody` は null で、本文なし（版0件）の Content になる。
- 複製元の Content の `channel_code` が停止（`is_enabled = false`）のときも**初期値は返す**（`channelEnabled = false`）。保存時は EP-01・EP-05 が 422（OI-15）にするため、画面で別チャネルを選んでもらう。
- 複製元が閲覧範囲外なら 404（Q-44）。複製元の Content の閲覧範囲は SC-06 と同じ判定。

---

## 10. 実績（SUP-01）

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-45 | POST `/contents/{contentId}/performances` | 実績の取得回を追加 | Owner権限者・管理者（PR-39） | UC-20 | 確定 |
| EP-46 | GET `/contents/{contentId}/performances` | 実績の時系列（`fetchedAt` 降順）と、チャネルで適用される指標の一覧 | 閲覧可能な範囲（PR-40） | UC-22 | 確定 |

```
EP-45 リクエスト:
{ "fetchedAt": 任意（既定: 現在日時。過去日時も可: Q-27）,
  "values": [ { "metricCode": LIKE|COMMENT|SHARE|CLICK|IMPRESSION|EMAIL_OPEN|CTA_CLICK|OTHER,
                "otherMetricName": OTHER のとき必須, "value": 整数 } ] }
```

- `status = PUBLISHED` 以外は 422（SR-34、OI-13）。`values` が0件なら 422（1件も入力のない取得回は保存しない。docs/04 §10.3）。
- `metricCode` は当該チャネルの CHANNEL_METRIC に含まれるものだけ。適用外は 422（記録しない。OI-13）。同一取得回で同じ指標の重複は 422（docs/02 §3.15）。
- `source = MANUAL`・`recordedBy` はサーバが設定。**追記のみ**（更新・削除なし。PR-41）。`CONTENT.updated_at` は更新しない（確定。docs/02 §5.3）。
- `fetchedAt` が未来の日時は 422。

---

## 11. マスタ・設定・メンバー・共有（NFR-01）

| ID | メソッド・パス | 操作 | 権限 | UC | 状態 |
|----|----------------|------|------|----|:----:|
| EP-50 | GET `/channels` | チャネル一覧（`isEnabled`、`guidelineNote`、適用指標。`includeDisabled` で停止中も） | 全ロール（PR-44） | UC-24 | 確定 |
| EP-51 | POST `/channels` | チャネル追加 | 管理者（PR-45） | UC-24 | 確定 |
| EP-52 | PATCH `/channels/{channelCode}` | 名称・`guidelineNote`・適用指標・停止（`isEnabled`） | 管理者（PR-45） | UC-24 | 確定（追加・停止） |
| EP-53 | GET `/target-audiences` | 対象者マスタ一覧 | 全ロール（PR-46） | UC-01 | 確定 |
| EP-54 | POST `/target-audiences` | 値の追加 | 作成者・管理者（PR-47） | UC-01 | 確定 |
| EP-55 | PATCH `/target-audiences/{id}` | 名称変更・停止 | 管理者（PR-48） | UC-24 | 確定 |
| EP-56 | GET `/products` | 製品マスタ一覧 | 全ロール（PR-46） | UC-01 | 確定 |
| EP-57 | POST `/products` | 値の追加 | 作成者・管理者（PR-47） | UC-01 | 確定 |
| EP-58 | PATCH `/products/{id}` | 名称変更・停止 | 管理者（PR-48） | UC-24 | 確定 |
| EP-59 | GET `/settings` | 警告の設定値（WR-10。既定値は docs/03 §3.3） | 管理者（PR-54）。単独では本人 | UC-24 | 確定 |
| EP-60 | PATCH `/settings` | 警告の設定値の更新。許容範囲外は 422 | 管理者（PR-54） | UC-24 | 確定 |
| EP-61 | GET `/users` | 利用者一覧（表示名・ロール） | 管理者（PR-49）。Owner・Reviewer 選択用の最小項目（`userId`・`displayName`）は閲覧可能な範囲で全ロール | UC-23 | 確定 |
| EP-62 | POST `/users` | 利用者の追加（2人目以降） | 管理者（PR-02、PR-49） | UC-23 | 確定 |
| EP-63 | GET `/users/{userId}/memberships` | ロール一覧 | 管理者、本人（PR-49） | UC-23 | 確定 |
| EP-64 | PUT `/users/{userId}/memberships` | ロール割り当て（置換。複数ロール可） | 管理者（PR-49）。ADMIN が0人になる変更は 422（PR-11） | UC-23 | 確定 |
| EP-65 | POST `/campaigns/{campaignId}/shares` | 共有先の追加 | Campaign の作成者本人・管理者（PR-24） | UC-25 | 確定 |
| EP-66 | DELETE `/campaigns/{campaignId}/shares/{userId}` | 共有先の解除 | 同上 | UC-25 | 確定 |
| EP-67 | GET `/campaigns/{campaignId}/shares` | 共有先一覧 | 同上（PR-24 の「閲覧」） | UC-25 | 確定 |

- マスタ・設定・MEMBERSHIP・SHARE_GRANT の変更は変更履歴の対象外（HR-02）。
- EP-62: **利用者が1人から2人になるとき**、既存の本人に ADMIN と CREATOR を自動付与する（PR-02、Q-01、確定: Q-20）。初回起動時の USER の自動作成（OI-29）は API ではなく初期化処理で行い、本書のエンドポイントは定義しない。
- 外部ユーザー（社外）は追加できない（SC-07）。
- EP-65: 共有先の追加時、レスポンスに「共有先から公開前（DRAFT・CONTENT_REVIEW）の Content も見える」旨のコード（`sharesPreReleaseContent: true`）を返す（SC-05 (3)。文言は画面）。共有先が VIEWER のみの場合は `viewerOnly: true`（PR-04。確定）。
- 対象者・製品マスタの無効化後も、既存の選択は残る（docs/02 §3.6a）。

---

## 12. OI-16（複製元リンク）の整理

docs/02 §7.2 は複製元リンクを「保持しない（OI-16 は担当サブタスク6で決定）」とし、docs/04 §9.3 も保持しない前提で設計している。本書でも**保持しない**とする。

- 根拠: (1) 要件書8.8に複製元との関連の保持要件がない。(2) docs/02 に追加の項目が要る（`source_content_id` など）。(3) 複製後は独立した Content として扱い、履歴・Review・実績も引き継がない（docs/02 §7.2）。
- 失うもの: 複製元の追跡はできない。複製で作った版は `origin = COPIED` により「複製由来」であることだけは分かる（元の Content は分からない）。複製元の実績を次回の検討に使う場面は、検索・参照（UC-22）で足りる（docs/04 §9.3）。
- 保持する場合: CONTENT（または CAMPAIGN）に参照項目を追加し、docs/02・docs/03・本書の EP-01・EP-05・EP-10・EP-40・EP-41 を更新する（Q-43）。

---

## 13. 画面・UC との対応

### 13.1 画面と主なエンドポイント

| 画面 | 呼び出すエンドポイント |
|------|------------------------|
| SCN-01 ホーム／警告 | EP-25、EP-27、EP-29（今後7日）、EP-02（進行中の件数）、EP-35（Status条件つきの遷移先） |
| SCN-02 Brief入力 | EP-01、EP-04、EP-05、EP-07、EP-08、EP-53、EP-54、EP-56、EP-57、EP-50、EP-61（団。担当者・Reviewer 選択） |
| SCN-03 文面生成・編集 | EP-10、EP-13、EP-14、EP-15、EP-30、EP-11（CTA・掲載URL）、EP-07、EP-08（画像） |
| SCN-04 Review | EP-10、EP-14、EP-20、EP-21、EP-16（次の操作）、EP-13（修正） |
| SCN-05 Calendar | EP-29、EP-10（詳細パネル） |
| SCN-06 コンテンツ詳細 | EP-10、EP-11、EP-12、EP-16、EP-17、EP-18、EP-14、EP-21、EP-22〜EP-24、EP-26、EP-27 |
| SCN-07 検索・再利用 | EP-35、EP-10、EP-46、EP-40、EP-41（初期値の取得）。保存は SCN-02＝EP-01、SCN-03＝EP-05 |
| SCN-08 公開・実績 | EP-16、EP-11、EP-45、EP-46 |
| SCN-09 Campaign詳細・共有 | EP-03、EP-06、EP-04、EP-65〜EP-67 |
| SCN-10 メンバー・ロール | EP-61〜EP-64 |
| SCN-11 設定 | EP-50〜EP-52、EP-53〜EP-58、EP-59、EP-60 |

### 13.2 UC とエンドポイント

| UC | エンドポイント |
|----|----------------|
| UC-01 | EP-01、EP-05 |
| UC-02 | EP-04、EP-11 |
| UC-03 | EP-30 |
| UC-04 | EP-13、EP-14、EP-15 |
| UC-05 | EP-07、EP-08 |
| UC-06 | EP-22〜EP-24、EP-01・EP-05（初期指定）、EP-11（`reviewDueDate`） |
| UC-07 | EP-16（`targetStatus = CONTENT_REVIEW`） |
| UC-08 | EP-21、EP-14 |
| UC-09 | EP-20 |
| UC-10 | EP-16（`targetStatus = DRAFT`） |
| UC-11 | EP-16（`targetStatus = SCHEDULED`）、EP-11（`scheduledDate`） |
| UC-12 | EP-16（`targetStatus = PUBLISHED`） |
| UC-13 | EP-17、EP-18、EP-14、EP-21 |
| UC-14 | EP-29、EP-06 |
| UC-15 | EP-29、EP-10 |
| UC-16 | EP-25、EP-26、EP-27 |
| UC-17 | EP-11（`isActive`） |
| UC-18 | EP-35 |
| UC-19 | EP-40、EP-41（初期値の取得）、EP-01・EP-05（保存） |
| UC-20 | EP-45 |
| UC-21 | EP-11（`reflectionComment`） |
| UC-22 | EP-35、EP-46、EP-10 |
| UC-23 | EP-61〜EP-64 |
| UC-24 | EP-50〜EP-60 |
| UC-25 | EP-62、EP-65〜EP-67 |

> UC-01〜UC-25 のすべてに1件以上のエンドポイントを割り当てた。

### 13.3 他資料との記述差異（**docs/01〜05 は本書の作業で変更していない。§15 の更新対象を除く**）

| No | 内容 | 本書の扱い | 確認 |
|----|------|------------|------|
| AD-01 | 計画書は `briefs` を独立リソースとして挙げるが、docs/02 に BRIEF エンティティはない（Brief共通項目は CAMPAIGN。OI-01） | `campaigns` に統合。`briefs` は設けない | — |
| AD-02 | docs/04 §8.5 の履歴タブは STATUS_HISTORY・CONTENT_VERSION・CHANGE_LOG・REVIEW を時系列に統合表示。統合を返す単一エンドポイントを docs/02〜03 は要求していない | 各EP（EP-14・EP-17・EP-18・EP-21）の結果を画面が統合する。単一EPは設けない | Q-39 |
| AD-03 | docs/03 PR-42 は、添付の追加・解除権限が kind により異なる（IMAGE は Owner権限者、REFERENCE は Campaign の作成者） | EP-07・EP-08 の1つのパスで `kind` に応じて判定する | — |
| AD-04 | docs/04 §9.3 は複製後の画面で「保存するまで確定しない（キャンセルで破棄）」。docs/04 §9.3 (a)(b) は「新しい…として作成し画面を開く」とも読める | **解消（Q-45 確定）**。EP-40・EP-41 は初期値を返す参照のみ。保存は EP-01・EP-05。docs/04 §9.3 の表現を整合（§15） | Q-45（確定） |
| AD-05 | docs/04 §9.3 (b)「投稿文のみ複製」は複製後に SCN-03 を開くとしていたが、Q-45 の確定で保存前は Content が存在しない。SCN-03 は保存済みの Content を前提にしている | (b) は SCN-02「Content追加」モード（Step 4）で初期値を編集し、保存（EP-05）後に SCN-03 で本文を編集する。docs/04 §9.3・§3.4 を更新済み | Q-47 |

---

## 14. ユーザー確認事項

既存の Q-01〜Q-38（[docs/03 §9](03-business-rules.md#9-ユーザー確認事項の回答結果)、[docs/04 §14](04-screens.md#14-ユーザー確認事項)、[docs/05 §13](05-ai-generation.md#13-ユーザー確認事項)）に続けて Q-39 から採番する。**Q-39〜Q-47 は未回答だったが、提案どおり確定とした。**

### 14.1 決定済み

| No | 論点 | 決定（ユーザー回答） | 反映先 |
|----|------|----------------------|--------|
| Q-45 | 複製後の確定タイミング | **確定**: 複製の初期値を返す参照EP（GET `…/copy-draft`）を設け、保存は通常のEP（EP-01・EP-05）で行う。キャンセルしても何も残らない | §9（EP-40・EP-41）、AD-04、docs/04 §9.3、docs/01 OI-16 |

### 14.2 個人利用で影響し得る箇所（優先）

| No | 論点 | 質問 | 確定内容（本書） | 他の選択肢 | 関連 |
|----|------|------|----------------|------------|------|
| Q-46 | 複製の本文の渡し方 | Q-45 の決定により、複製の保存時に本文（`origin = COPIED` の1版目）をどう作るかを決める必要があります。EP-01・EP-05 に `initialBody`・`initialBodyOrigin` を任意で追加する案でよいですか。個人利用でも通常の新規作成の入力は変わりません（省略可） | EP-01・EP-05 の `contents` 要素に `initialBody`（本文）と `initialBodyOrigin`（既定 `MANUAL_EDIT`、複製時 `COPIED`）を任意で追加。保存前に本文を編集しても `COPIED` のまま | (a) 保存（EP-01・EP-05）後に EP-13 で本文を保存する（`origin` は `MANUAL_EDIT` になり `COPIED` を使えない。docs/02 §7.2 と差が出る）／(b) 編集した場合は `MANUAL_EDIT` とする | Q-45、docs/02 §3.9・§7.2、EP-01・EP-05・EP-13 |
| Q-47 | 複製（投稿文のみ）の開き先 | 保存前は Content が存在しないため、「投稿文のみ複製」の複製後は SCN-03 を開けません。SCN-02「Content追加」モード（Step 4）で初期値を編集し、保存（EP-05）後に SCN-03 で本文を編集する案でよいですか。個人利用でも、保存前に本文を直接編集したい場合の流れが変わります | SCN-02 の Content追加モード（Step 4）で開き、保存後に SCN-03 へ（AD-05） | SCN-03 を「未保存の入力」状態で開けるようにする（画面が複雑になる） | AD-05、Q-45、Q-46、docs/04 §3.4・§9.3 |

### 14.3 その他の確認事項

| No | 論点 | 質問 | 確定内容（本書） | 他の選択肢 | 関連 |
|----|------|------|----------------|------------|------|
| Q-39 | 履歴の統合取得 | 履歴タブ（STATUS_HISTORY・版・CHANGE_LOG・REVIEW の統合表示）用に、統合した時系列を返す単一EP（例: GET `/contents/{id}/timeline`）を設けますか | 設けない。画面が EP-14・EP-17・EP-18・EP-21 を取得して統合 | 単一EPを設ける（画面は簡単になるが、閲覧者に出さない判定の重複が増える） | AD-02、UC-13、PR-50 |
| Q-40 | 確認済みの手動解除 | 確認済みを利用者が手動で未確認に戻す操作を設けますか | 設けない（WR-25 の自動解除のみ） | 解除EP（例: DELETE `…/acknowledgement`）を設ける | WR-22、WR-25 |
| Q-41 | 予定日なしの Content の取得 | 「予定日未設定」リストを `/calendar?unscheduledOnly=true` で取得する案でよいですか | `unscheduledOnly` を使う | EP-06 や EP-35 に条件を追加／専用EP | docs/04 §4.1、EP-29 |
| Q-42 | 生成レスポンスの前版情報 | 生成成功時に `previousLatestVersionNo`・`previousLatestOrigin`（直前の最新版が手動編集か等）を返す案でよいですか。画面が AG-33・AG-36 の注記を出しやすくなります | 返す | 返さない（画面が版一覧から判断） | AG-33、AG-36 |
| Q-43 | OI-16 複製元リンク | §12 のとおり保持しない案でよいですか | 保持しない | 保持する（docs/02 に項目追加） | OI-16、docs/02 §7.2 |
| Q-44 | 閲覧範囲外の応答 | 閲覧範囲外の対象を 404（存在しない扱い）で返す案でよいですか。403 にすると存在が分かります | 404 を返す | 403 を返す | SC-06、§0.3 |

---

## 15. docs/01〜05 への変更要否

| 資料 | 変更要否 | 内容 |
|------|:--------:|------|
| docs/01（要件・UC・未決事項） | 更新（反映済み） | OI-16 を「確定」とし、確定内容（複製元リンクは保持しない。複製は2種。docs/06 Q-43）を追記。複製の確定タイミング（Q-45）は確定として追記、本文の渡し方（Q-46）は確定 |
| docs/02（データモデル） | 更新（反映済み・注記のみ） | §7.2 の「OI-16 は担当サブタスク6で決定」を「確定。docs/06 §12、Q-43」に更新。**項目・列挙値の変更はなし** |
| docs/03（業務ルール） | 不要 | ルールIDを参照するのみ。SC-03 の「権限判定をAPI・画面で共通にする」は §0.1・§0.3 で満たした |
| docs/04（画面） | 更新（Q-45 確定の反映） | §9.3 の複製後の画面を「初期値を取得し、保存まで何も作成しない」に整合。(b) 投稿文のみ複製は SCN-02「Content追加」モードで開く（AD-05、確定: Q-47）。画面項目・操作は変更なし |
| docs/05（AI生成） | 不要 | EP-30 は AG を参照するのみ |
