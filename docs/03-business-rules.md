# 03. 業務ルール（ステータス遷移・権限・警告・Review・履歴・セキュリティ）

- 対象アプリ: **Bizcast**（旧仮名: Content Campaign Assistant）
- 入力: [`docs/01-requirements-usecases.md`](01-requirements-usecases.md)（0章 利用モデル / 3章 UC / 4章 未決事項）、[`docs/02-data-model.md`](02-data-model.md)（エンティティ・項目名・列挙値）、要件書 6.3・7章・8.7・11章
- 方針: 技術非依存の論理設計。画面（サブタスク4）・API（サブタスク6）は本書のルールIDを参照する
- 表記:
  - 確定: docs/01 の4章で「確定」とされた事項
  - 確定: 要件書に記載がなく本書で置いた案を含め、すべて確定とした（未回答だった確認事項も提案どおり確定。経緯は [docs/07 §2.2](07-traceability-and-next-steps.md)）。docs/01 の4章へは「確定内容: …」として反映した
  - エンティティ名・項目名・列挙値は docs/02 に統一する。変更が必要な場合は変更せず、確認事項に挙げる
- 範囲外: 要件書10章（拡張機能: 通知・自動品質チェックなど）、13章（MVP対象外: 複雑な承認フロー・外部ユーザーなど）。本書では仕様を追加せず、備考で触れるのみ

---

## 0. 前提と共通定義

### 0.1 確定済みの前提（変更しない）

| 区分 | 内容 | 出典 |
|------|------|------|
| 利用モデル | 個人でもチームでも使える単一の構造。モード切り替えなし。他者の存在を前提にした必須ルールを作らない | docs/01 0章 |
| Review | 任意。Draft → Scheduled を許可する | OI-28 |
| 権限 | 利用者が1人のときは全操作可（MEMBERSHIPが無い／本人のみ）。チームではロールを割り当てられる | OI-29 |
| Reviewer | 任意項目。Owner本人も指定可。Review記録には記録者を残す | OI-30 |
| Reviewer人数 | Contentごとに複数名（CONTENT_REVIEWER） | OI-08 |
| 閲覧範囲 | 既定は本人のみ閲覧可。共有範囲の単位は Campaign（SHARE_GRANT）。Contentは継承 | OI-31 |
| 公開終了 | 基準は CONTENT.expires_at。キャンペーン終了日（end_date）は警告①③のみ | OI-10 |
| 有効・無効 | is_active は手動フラグ。設定者は Owner と管理者。Statusとは独立 | OI-12 |
| 実績入力 | PUBLISHED のみ | OI-13 |
| チャネル | 追加・停止は管理者（個人利用では本人） | OI-15 |
| 変更履歴 | 対象は docs/02 §5.2 | OI-18 |
| レビュー期限 | 警告対象に含めない（要件どおり） | OI-19（本書では確定内容として扱う） |
| 個人利用 | 初回起動時に USER を自動作成 / REVIEW_CHECK は全項目省略可 / Reviewer指定は任意 | docs/02 §9 |
| 範囲 | 複雑な承認フローはMVP対象外。外部ユーザーは対象外 | 13章、OI-25 |

### 0.2 ルールID体系

| 接頭辞 | 対象 | 章 |
|--------|------|----|
| SR-xx | ステータス遷移・Status別の編集可否 | 1 |
| PR-xx | 権限・閲覧範囲 | 2 |
| WR-xx | 警告（要件書8.7の6条件）と設定値 | 3 |
| RR-xx | Review・レビュー観点 | 4 |
| HR-xx | 変更履歴 | 5 |
| SC-xx | セキュリティ制約（11章） | 6 |
| VR-xx | Status別の必須項目判定 | 7 |
| Q-xx | ユーザー確認事項 | 9 |

各ルールの状態は「確定」または「確定」で示す。状態欄が空のルールは作らない。

### 0.3 共通用語

| 用語 | 定義 |
|------|------|
| 基準日 | 判定時点の当日。日付のみを比較し、時刻は見ない。タイムゾーンは利用者のローカル日付とする |
| 未公開 | CONTENT.status が DRAFT / CONTENT_REVIEW / SCHEDULED のいずれか |
| 有効 | CONTENT.is_active が有効（docs/02 §6.2） |
| 単独利用状態 | PR-01 で定義。この状態の利用者は全操作可 |
| Owner権限者 | PR-05 で定義。対象Contentの担当者として操作できる利用者 |
| 閲覧可能 | PR-03・PR-04 で定義 |

---

## 1. ステータス遷移（SR）

### 1.1 各Statusの意味（要件書7章）

| Status | 意味 | 備考 |
|--------|------|------|
| DRAFT | Brief入力または投稿文の作成・修正を行っている状態 | Content作成時の初期値 |
| CONTENT_REVIEW | 投稿文をReviewerまたは関係者が確認している状態 | 修正依頼・レビューコメントを記録できる（7章） |
| SCHEDULED | レビューが完了し、投稿予定日が確定している状態 | Reviewは任意のため、Reviewを経ない場合もある（OI-28） |
| PUBLISHED | 対象チャネルへの公開が完了している状態 | 公開日・公開URL・実績値を記録する。公開は手動（13章: 自動投稿は対象外） |

- Statusは Content 単位（OI-04確定）。Campaign単位のStatusは持たない。表示が必要な場合は配下Contentの件数を集計する（派生値）。

### 1.2 遷移図

```mermaid
stateDiagram-v2
    [*] --> DRAFT: 作成
    DRAFT --> CONTENT_REVIEW: レビュー依頼
    DRAFT --> SCHEDULED: Reviewを経ずに予定確定
    CONTENT_REVIEW --> SCHEDULED: 予定確定
    CONTENT_REVIEW --> DRAFT: 差し戻し
    SCHEDULED --> PUBLISHED: 公開
    SCHEDULED --> DRAFT: 修正のため戻す
    SCHEDULED --> CONTENT_REVIEW: 再レビュー
    PUBLISHED --> SCHEDULED: 誤操作の取り消し（管理者のみ）
```

### 1.3 遷移表（変更前 × 変更後）

○ = 許可 / × = 不許可 / ◎ = 確定済みの許可 / △ = 確定で許可（権限限定あり）。

| 変更前 ＼ 変更後 | DRAFT | CONTENT_REVIEW | SCHEDULED | PUBLISHED |
|------------------|:-----:|:--------------:|:---------:|:---------:|
| （新規作成） | ○ SR-01 | × | × | × |
| DRAFT | —（同一不可） | ○ SR-02 | ◎ SR-03（OI-28） | × SR-10 |
| CONTENT_REVIEW | ○ SR-06 | —（同一不可） | ○ SR-04 | × SR-10 |
| SCHEDULED | ○ SR-07 | ○ SR-08 | —（同一不可） | ○ SR-05 |
| PUBLISHED | × SR-10 | × SR-10 | △ SR-09（管理者のみ） | —（同一不可） |

### 1.4 遷移ルール

「実行可能ロール」はチーム利用時の判定。単独利用状態（PR-01）では、すべての許可遷移を本人が実行できる。
「必須項目」の詳細は [7章（VR）](#7-status別の必須項目判定vr)。STATUS_HISTORY は全遷移で 1件追加し、content_id・from_status・to_status・changed_by・changed_at を必ず記録する。表の「reason」欄は変更理由（任意項目）の扱い。

| ID | 遷移 | 状態 | 実行可能ロール（チーム利用） | 遷移条件 | 遷移時の必須項目 | STATUS_HISTORY の記録 | UC / FR |
|----|------|:----:|------------------------------|----------|------------------|------------------------|---------|
| SR-01 | （作成）→ DRAFT | 確定 | Owner権限者（作成者）、管理者（PR-06） | Campaignを閲覧できること。Content作成時に自動で設定 | VR-02 | from_status = 空、to_status = DRAFT、reason は空でよい | UC-01 / FR-01, FR-06 |
| SR-02 | DRAFT → CONTENT_REVIEW | 確定 | Owner権限者、管理者 | 最新版（latest_version_id）が存在する。Reviewerの指定は不要 | VR-04 | reason 任意 | UC-07 / FR-06 |
| SR-03 | DRAFT → SCHEDULED | 確定（OI-28） | Owner権限者、管理者 | 最新版が存在し、投稿予定日が入力されている。Review記録の有無は問わない | VR-04（投稿予定日） | reason 任意 | UC-11 / FR-04, FR-06 |
| SR-04 | CONTENT_REVIEW → SCHEDULED | 確定 | Owner権限者、管理者 | SR-03 と同じ。REVIEW.result が APPROVED であることは条件にしない（Reviewは任意のため）。最新のReview結果が REVISION_REQUESTED の場合は、画面で確認を求める（ブロックしない。RR-04） | VR-04（投稿予定日） | reason 任意 | UC-11 / FR-04, FR-06 |
| SR-05 | SCHEDULED → PUBLISHED | 確定（7章） | Owner権限者、管理者 | 公開日と公開URLが入力されている。公開日は基準日以前 | VR-04（公開日・公開URL） | reason 任意 | UC-12 / FR-06, SUP-01 |
| SR-06 | CONTENT_REVIEW → DRAFT（差し戻し） | 確定 | Owner権限者、管理者、そのContentに指定された Reviewer（PR-08） | 条件なし。差し戻し理由は任意。REVIEW の記録（result = REVISION_REQUESTED）と同時に行えるが、自動では記録しない（RR-04） | なし | reason に差し戻し理由を残せる（任意） | UC-10 / FR-06 |
| SR-07 | SCHEDULED → DRAFT | 確定 | Owner権限者、管理者 | 条件なし。投稿予定日は消さずに保持する | なし | reason 任意 | UC-10 / FR-06 |
| SR-08 | SCHEDULED → CONTENT_REVIEW | 確定 | Owner権限者、管理者 | 条件なし（予定確定後の再レビュー） | なし | reason 任意 | UC-07 / FR-06 |
| SR-09 | PUBLISHED → SCHEDULED（取り消し） | 確定 | 管理者のみ（PR-06）。個人利用では本人 | 誤操作の訂正を目的とする。公開日・公開URLは削除せず保持し、再度 PUBLISHED にする際に上書きする。蓄積済みの実績（PERFORMANCE）は削除しない | VR-04（SCHEDULEDの必須項目） | reason **必須** | — / FR-06 |
| SR-10 | 上記以外の遷移 | 確定 | 不可 | DRAFT / CONTENT_REVIEW → PUBLISHED の直接遷移、PUBLISHED → DRAFT / CONTENT_REVIEW、同一Statusへの遷移は許可しない | — | 記録しない（拒否する） | — / FR-06 |

### 1.5 遷移の共通ルール

| ID | ルール | 状態 | UC / FR |
|----|--------|:----:|---------|
| SR-11 | Statusは明示的な操作でのみ変わる。Review結果・日付の経過・警告の発生で自動的に遷移しない。複雑な承認フロー（多段承認・承認者必須など）は設けない（13章） | 確定（13章、OI-28） | FR-06 |
| SR-12 | 遷移要求は「現在のStatus」を前提とする。要求時に想定していた変更前Statusと現在のStatusが異なる場合は拒否し、再取得を促す | 確定 | FR-06 |
| SR-13 | 遷移と STATUS_HISTORY の追加は同時に成功または同時に失敗する。STATUS_HISTORY は追記のみで、修正・削除しない（docs/02 §3.12） | 確定（7章） | FR-06, NFR-02 |
| SR-14 | 遷移のたびに CONTENT.updated_at を更新する（docs/02 §5.3） | 確定 | FR-07 |
| SR-15 | 遷移時に必須項目を満たさない場合は拒否し、不足項目を利用者に示す（VR-04） | 確定 | NFR-04 |
| SR-16 | 投稿予定日が基準日より前の日付でも SCHEDULED への遷移は拒否しない。直ちに警告②の対象になり得る旨を画面で表示する（WR-02） | 確定 | FR-04, FR-07 |

### 1.6 Status別の編集可否

○ = 編集可 / × = 編集不可 / 注記は表の下。操作できる利用者は [2章（PR）](#2-権限と閲覧範囲pr) で判定する。

| ID | 対象 | DRAFT | CONTENT_REVIEW | SCHEDULED | PUBLISHED | 状態 |
|----|------|:-----:|:--------------:|:---------:|:---------:|:----:|
| SR-20 | CAMPAIGN の共通項目（Brief） | ○ | ○ | ○ | ○ | 確定（注1） |
| SR-21 | 投稿文（新しい版の保存・最新版の切り替え） | ○ | ○（注2） | ○ | ○（注4） | 確定（Q-03） |
| SR-22 | channel_code（チャネル） | ○ | ○ | ○ | ○（注4） | 確定（Q-03） |
| SR-23 | content_title / cta / posting_url | ○ | ○ | ○ | ○（注4） | 確定（Q-03） |
| SR-24 | 画像（ATTACHMENT kind = IMAGE）の追加・解除 | ○ | ○ | ○ | ○（注4） | 確定（Q-03） |
| SR-25 | scheduled_date（投稿予定日） | ○ | ○ | ○（変更は CHANGE_LOG） | ○（注4。変更は CHANGE_LOG） | 確定（Q-03） |
| SR-26 | review_due_date（レビュー期限） | ○ | ○ | ○ | ○（注4） | 確定（Q-03） |
| SR-27 | owner_user_id（担当者）の変更 | ○ | ○ | ○ | ○ | 確定（Q-03） |
| SR-28 | CONTENT_REVIEWER（Reviewer）の追加・解除 | ○ | ○ | ○ | ○（注4） | 確定（OI-08: 指定時期の制限なし。Q-03: PUBLISHED でも可） |
| SR-29 | expires_at / is_active | ○ | ○ | ○ | ○ | 確定（OI-12。Statusと独立） |
| SR-30 | published_date / published_url | ×（注3） | ×（注3） | ×（注3） | ○（訂正。注4） | 確定（Q-03） |
| SR-31 | reflection_comment（振り返り） | × | × | × | ○ | 確定 |
| SR-32 | note（備考） | ○ | ○ | ○ | ○ | 確定 |
| SR-33 | REVIEW の追加（RR-01） | ○ | ○ | ○ | ○（注5） | 確定（Q-03） |
| SR-34 | PERFORMANCE の追加 | × | × | × | ○ | 確定（OI-13） |

- 注1: CAMPAIGN はStatusを持たないため、配下Contentの Status に依存せず編集できる。Brief項目の変更は履歴対象外（OI-18）。配下に SCHEDULED / PUBLISHED のContentがある場合は、画面で注意を表示する。
- 注2: CONTENT_REVIEW 中の投稿文修正は、Owner権限者に加え、指定された Reviewer も行える（6.3「作成者またはReviewerが確認・修正」。PR-08）。版は追記のため、Review時点の文面は target_version_id から常に参照できる。
- 注3: 公開日・公開URLは遷移 SR-05 で入力する。DRAFT / CONTENT_REVIEW / SCHEDULED では入力しない。SR-09（取り消し）後は前回値が残る。
- 注4（確定: Q-03）: PUBLISHED でも全項目を編集できる。公開済みの文面・日付・URLなどを変更した場合は、変更前後を CHANGE_LOG に残す（HR-20）。投稿文は新しい版として追記し、公開時点の文面は過去版として参照できる（REVIEW や公開時点の版との対応は版ID・日時で追跡する）。
- 注5: PUBLISHED のContentへのレビュー記録の追加は、公開後の振り返りや訂正の確認に使えるため許可する（Q-03 に伴う）。
- PUBLISHED でも全項目を編集できる（確定: Q-03）。変更は履歴に残るため、誤字の訂正・URLの差し替えを複製せずに行える。公開した文面の記録は、CONTENT_VERSION（版は追記のみ）と CHANGE_LOG で追跡できる。
- Content の削除は、作成直後（DRAFT・版なし・REVIEWなし）に限り行える（確定: Q-12。PR-09）。それ以外の削除と、Campaign の削除は提供しない。不要になったContentは is_active を無効にして表す。

---

## 2. 権限と閲覧範囲（PR）

要件書11章はロール名（作成者 / Reviewer / 管理者 / 閲覧者）のみを定め、権限の細部は記載していない（OI-07）。本章の細部はすべて**確定**であり、確定したのは OI-29（単独利用は全操作可）・OI-31（既定は本人のみ閲覧可、共有単位は Campaign）・OI-12・OI-15・OI-30 に関する部分。

### 2.1 判定の基本ルール

| ID | ルール | 状態 | UC / FR |
|----|--------|:----:|---------|
| PR-01 | **単独利用状態**: USER が1件のみのとき（MEMBERSHIP が無い、または本人のみ）、その利用者は本書のすべての操作（管理者の操作を含む）を行える。ロール・共有範囲の判定は行わない。初回起動時に USER を自動作成する（確定: OI-29、docs/02 §9-12a） | 確定 | 全UC / NFR-01 |
| PR-02 | **チーム利用への移行**: USER が2件以上になったとき、ロール・共有範囲の判定を有効にする。2人目の追加時に、既存の利用者へ ADMIN と CREATOR を割り当てる。追加する利用者には1つ以上のロールを指定する。この移行はモード切り替えではなく、データ（USER・MEMBERSHIP・SHARE_GRANT）の状態で判定する | 確定（Q-01） | UC-23, UC-25 / NFR-01 |
| PR-03 | **閲覧可能なCampaign**（既定は本人のみ閲覧可）: 次のいずれかを満たす。(1) CAMPAIGN.created_by が本人、(2) SHARE_GRANT に本人が含まれる、(3) 本人が ADMIN ロールを持つ（管理者は共有範囲に関わらず全Campaignを閲覧できる） | 確定（(1)(2): OI-31） | UC-25 / NFR-03 |
| PR-04 | **閲覧可能なContent**: 所属Campaignが閲覧可能（PR-03）であること。Contentは所属Campaignの設定を継承し、Content単位の共有は設けない（確定: OI-31）。VIEWER のみを持つ利用者は、さらに CONTENT.status が SCHEDULED または PUBLISHED のContentに限る | 確定（継承） | UC-14, UC-15, UC-18 / NFR-03 |
| PR-05 | **Owner権限者**: ロール CREATOR を持ち、かつ対象Contentの owner_user_id である利用者。作成者であっても Owner を他者に変更した後は Owner権限者ではない | 確定（Q-06） | UC-01〜UC-12 |
| PR-06 | **管理者（ADMIN）**: Owner権限者と同じ操作を代理で行える（代理操作。OI-07）。履歴の changed_by・recorded_by・saved_by には、実際に操作した管理者本人を記録する（Owner名義にしない）。管理者のみが行える操作は、ロールの割り当て（MEMBERSHIP）、利用者の追加、チャネルマスタの追加・停止、SR-09 の取り消し | 確定（チャネル: OI-15、有効・無効の設定者: OI-12） | UC-23, UC-24 / NFR-01 |
| PR-07 | **複数ロール**: 利用者は複数のロールを持てる（MEMBERSHIP）。権限は持つロールの和集合で判定する | 確定（docs/02 §3.3） | NFR-01 |
| PR-08 | **Reviewer操作**: ロール REVIEWER を持つ、または当該Contentの CONTENT_REVIEWER に指定された利用者は、閲覧可能なContentに REVIEW（と REVIEW_CHECK）を記録できる。**投稿文の保存**と**差し戻し（SR-06）**は、そのContentの CONTENT_REVIEWER に指定されている場合に限り、かつ Status が CONTENT_REVIEW の間のみ行える。指定先は、当該Contentを閲覧可能（PR-04）な利用者に限る（未共有の利用者を指定する場合は、先にCampaignの共有範囲を設定する）。Owner本人の指定は常に可。**AI生成（UC-03）の実行は Owner権限者・管理者のみ**で、Reviewer は生成できない（確定: Q-26） | 確定（生成不可は確定: Q-26） | UC-04, UC-08〜UC-10 / FR-03, FR-05 |
| PR-09 | **削除の範囲**（確定: Q-12）: **作成直後のContent**（`status = DRAFT`、CONTENT_VERSION が0件、REVIEW が0件、PERFORMANCE が0件）に限り、Content を削除できる。このとき、そのContentの STATUS_HISTORY（作成の1件）・CHANGE_LOG・CONTENT_REVIEWER・ATTACHMENT・WARNING_ACK も合わせて削除する。それ以外は削除しない: CAMPAIGN、版が1件でもあるContent、CONTENT_VERSION・REVIEW・REVIEW_CHECK・STATUS_HISTORY・CHANGE_LOG・PERFORMANCE（履歴は5年保持。OI-18、HR-08）。不要になったContentは is_active を無効にして表す。ATTACHMENT（URL参照）の解除、SHARE_GRANT・CONTENT_REVIEWER・MEMBERSHIPの解除は行える | 確定（Q-12） | NFR-02 |
| PR-10 | **他者の存在を前提にした必須ルールは置かない**: Reviewer以外の記録を禁止しない。Owner本人が自分のContentにReviewを記録してよい（OI-30）。作成者と承認者の分離、承認者の必須化、共有の必須化は行わない（SR-11、13章） | 確定（0章） | UC-08, UC-09 |
| PR-11 | **管理者の不在防止**: チーム利用（PR-02）では、ADMIN ロールを持つ利用者が0人になる変更（ロール解除）を拒否する | 確定 | UC-23 |
| PR-12 | **権限の判定はサーバ側で毎回行う**。画面の表示制御は利便のためであり、権限の根拠にしない（SC-04） | 確定（11章の趣旨） | NFR-01, NFR-03 |

### 2.2 権限マトリクス（リソース × 操作 × ロール）

凡例: ○ = 可 / △ = 条件付き（表下の注） / × = 不可 / 「提供しない」= 機能として設けない。
列は「作」= 作成者（CREATOR）、「Rv」= Reviewer、「管」= 管理者（ADMIN）、「閲」= 閲覧者（VIEWER）。**単独利用状態（PR-01）では、すべて ○**。

| ID | リソース | 操作 | 作 | Rv | 管 | 閲 | 注 | UC / FR | 状態 |
|----|----------|------|:--:|:--:|:--:|:--:|----|---------|:----:|
| PR-20 | CAMPAIGN | 作成 | ○ | × | ○ | × | | UC-01 / FR-01 | 確定 |
| PR-21 | CAMPAIGN | 閲覧 | △ | △ | ○ | △ | PR-03 | UC-14, UC-15 / FR-04 | 確定（範囲） |
| PR-22 | CAMPAIGN | 更新（Brief共通項目） | △ | × | ○ | × | 作: created_by が本人のCampaign。他の作成者は更新できない（Q-06） | UC-02 / FR-01 | 確定 |
| PR-23 | CAMPAIGN | 削除 | 提供しない | 提供しない | 提供しない | 提供しない | PR-09 | — | 確定（Q-12） |
| PR-24 | SHARE_GRANT | 追加・解除・閲覧 | △ | × | ○ | × | 作: created_by が本人のCampaignのみ | UC-25 / NFR-01, NFR-03 | 確定（単位: OI-31） |
| PR-25 | CONTENT | 作成 | △ | × | ○ | × | 作: 閲覧可能なCampaign配下。作成者本人が Owner（既定）になる | UC-01 / FR-01 | 確定 |
| PR-26 | CONTENT | 閲覧 | △ | △ | ○ | △ | PR-04。閲: SCHEDULED / PUBLISHED のみ | UC-14, UC-15 / FR-04 | 確定 |
| PR-27 | CONTENT | 更新（Status別の可否は SR-20〜SR-34。PUBLISHED でも全項目可: Q-03） | △ | △ | ○ | × | 作: Owner権限者（PR-05）。Rv: PR-08（投稿文のみ） | UC-02, UC-04 / FR-01, FR-03 | 確定 |
| PR-28 | CONTENT | Status変更 | △ | △ | ○ | × | 作: Owner権限者。Rv: SR-06 の差し戻しのみ（PR-08）。SR-09 は管理者のみ | UC-07, UC-10〜UC-12 / FR-06 | 確定 |
| PR-29 | CONTENT | 担当者（owner_user_id）の変更・Reviewer指定 | △ | × | ○ | × | 作: Owner権限者。変更先は当該Contentを閲覧可能な利用者（PR-08） | UC-06 / FR-01, FR-05 | 確定 |
| PR-30 | CONTENT | is_active・expires_at の変更 | △ | × | ○ | × | 作: Owner権限者（確定: OI-12 設定者は Owner と管理者） | UC-17 / FR-07 | 確定 |
| PR-31 | CONTENT | 削除 | △ | × | ○ | × | 作: Owner権限者。作成直後のContentのみ（PR-09）。それ以外は提供しない | UC-01 / FR-01 | 確定（Q-12） |
| PR-32 | CONTENT（複製） | 複製元から新規作成 | △ | × | ○ | × | 作: 複製元を閲覧可能で、複製先のCampaignで PR-25 を満たすこと。複製後の作成者・Ownerは複製した利用者（docs/02 §7.2） | UC-19 / FR-08 | 確定 |
| PR-33 | CONTENT_VERSION | 保存（新しい版の作成） | △ | △ | ○ | × | 作: Owner権限者。Rv: PR-08（手入力の保存のみ。AI生成による版の作成は Reviewer 不可: Q-26） | UC-04 / FR-03 | 確定 |
| PR-34 | CONTENT_VERSION | 閲覧（過去版を含む） | △ | △ | ○ | △ | 閲覧可能なContent（PR-04）に従う | UC-04, UC-08 / FR-03, FR-05 | 確定 |
| PR-35 | CONTENT_VERSION | 最新版の切り替え（復元） | △ | × | ○ | × | 作: Owner権限者。変更は CHANGE_LOG（HR-11） | UC-04 / FR-03 | 確定 |
| PR-36 | REVIEW / REVIEW_CHECK | 作成（記録） | △ | △ | ○ | × | 作: Owner権限者（自分のContentを自分でReviewできる。OI-30）。Rv: PR-08 | UC-08, UC-09 / FR-05 | 確定（記録者必須） |
| PR-37 | REVIEW / REVIEW_CHECK | 閲覧 | △ | △ | ○ | × | 閲覧可能なContentに従う。閲覧者には公開しない（確定: OI-07） | UC-08 / FR-05 | 確定 |
| PR-38 | REVIEW / REVIEW_CHECK | 更新・削除 | 提供しない | 提供しない | 提供しない | 提供しない | 追記のみ。誤りは新しいレビュー記録で補う（docs/02 §3.10） | UC-09 / FR-05 | 確定 |
| PR-39 | PERFORMANCE / PERFORMANCE_VALUE | 作成（実績の記録） | △ | × | ○ | × | 作: Owner権限者。Status = PUBLISHED のContentのみ（SR-34、OI-13） | UC-20 / SUP-01 | 確定（Status） |
| PR-40 | PERFORMANCE / PERFORMANCE_VALUE | 閲覧 | △ | △ | ○ | △ | 閲覧可能なContentに従う | UC-22 / SUP-01 | 確定 |
| PR-41 | PERFORMANCE | 更新・削除 | 提供しない | 提供しない | 提供しない | 提供しない | 追記のみ（時系列。OI-13）。誤りは新しい取得回で補う | UC-20 / SUP-01 | 確定（Q-12: 削除しない） |
| PR-42 | ATTACHMENT | 追加・解除 | △ | × | ○ | × | 作: IMAGE は Owner権限者、REFERENCE は Campaign の created_by。URL参照のみ（OI-14） | UC-05 / FR-03 | 確定 |
| PR-43 | ATTACHMENT | 閲覧 | △ | △ | ○ | △ | 親（CAMPAIGN / CONTENT）の閲覧可否に従う | UC-15 / FR-04 | 確定 |
| PR-44 | CHANNEL（マスタ） | 閲覧 | ○ | ○ | ○ | ○ | | UC-01 / FR-01 | 確定 |
| PR-45 | CHANNEL / CHANNEL_METRIC | 追加・停止（is_enabled）・名称・指標の変更 | × | × | ○ | × | 確定: 追加・停止は管理者（個人利用では本人）。名称・guideline_note・CHANNEL_METRIC の変更も管理者とする | UC-24 / FR-01 | 確定（追加・停止: OI-15） |
| PR-46 | TARGET_AUDIENCE / PRODUCT（マスタ） | 閲覧 | ○ | ○ | ○ | ○ | | UC-01 / FR-01 | 確定 |
| PR-47 | TARGET_AUDIENCE / PRODUCT（マスタ） | 値の追加 | ○ | × | ○ | × | 確定: 作成者と管理者が追加できる。docs/02 §3.6a は「利用者が追加できる」とし、チーム利用時の権限を本書に委ねている（Q-07） | UC-01 / FR-01 | 確定 |
| PR-48 | TARGET_AUDIENCE / PRODUCT（マスタ） | 停止（is_enabled）・名称変更 | × | × | ○ | × | 表記ゆれ対策のため管理者のみ | UC-24 | 確定 |
| PR-49 | USER / MEMBERSHIP | 追加・ロール割り当て・解除・一覧閲覧 | × | × | ○ | × | PR-02、PR-11。自分自身のロールの確認は全員可（○） | UC-23 / NFR-01 | 確定（管理者） |
| PR-50 | STATUS_HISTORY / CHANGE_LOG | 閲覧 | △ | △ | ○ | × | 閲覧可能なContentに従う。閲覧者には公開しない（確定: OI-07） | UC-13 / NFR-02 | 確定 |
| PR-51 | STATUS_HISTORY / CHANGE_LOG | 更新・削除 | 提供しない | 提供しない | 提供しない | 提供しない | 追記のみ（HR-01） | UC-13 / NFR-02 | 確定 |
| PR-52 | 検索（FR-08） | 実行 | ○ | ○ | ○ | ○ | 結果は閲覧可能な範囲に限る（PR-03、PR-04）。docs/02 §7.1 | UC-18 / FR-08 | 確定（範囲: OI-31） |
| PR-53 | 警告（WR） | 閲覧 | △ | △ | ○ | × | 閲覧可能なContentの警告のみ。対象者はWR-21 | UC-16 / FR-07 | 確定（OI-20） |
| PR-54 | 警告の設定値（WR-10） | 閲覧・変更 | × | × | ○ | × | 設定値の保持先は Q-09 | UC-16 / FR-07 | 確定（OI-09） |

### 2.3 権限マトリクスの補足

- **作成者の「△」の読み方**: ロール CREATOR を持つだけでは他人のContentを編集できない。自分が Owner（PR-05）または作成者（created_by）であるCampaign・Contentに限る。他の作成者が同じCampaignに自分のチャネルのContentを追加したい場合は、PR-25 により新しいContentを作成して自分が Owner になる。
- **閲覧者の範囲**: 共有されたCampaignの SCHEDULED / PUBLISHED のContentについて、Brief共通項目・最新版の投稿文・公開情報・実績を閲覧できる。DRAFT / CONTENT_REVIEW のContent、Reviewの記録、履歴は閲覧できない（11章「公開前コンテンツを必要以上に共有しない」の趣旨。Q-05）。
- **管理者の閲覧範囲**: 運用管理に必要なため全Campaignを閲覧できる。共有範囲外のContentを管理者が閲覧・変更した場合も、履歴には操作者が残る（Q-04）。
- **Reviewの意味づけ**: REVIEW の記録は Status を自動的に変えない（RR-04、SR-11）。差し戻しなど Status の変更は SR の権限（PR-28）で別に行う。
- **外部ユーザーは対象外**（13章、OI-25）。PR-02 の追加対象は社内の利用者に限る。

---

## 3. 警告ルール（WR）

要件書8.7の6条件を、判定式・使用項目・基準日・除外条件に具体化する。8.7は条件名のみを定めており、閾値・除外条件・表示先はすべて**確定**（OI-09、OI-20）。

### 3.1 共通ルール

| ID | ルール | 状態 | UC / FR |
|----|--------|:----:|---------|
| WR-10 | **閾値は設定値として持つ**（固定値にしない）。変更できるのは管理者（個人利用では本人。PR-54）。既定値は[3.3](#33-設定値の既定値案)。設定値は警告の判定にだけ使い、Content・Campaignの項目には影響しない | 確定（OI-09。保持先は Q-09） | UC-16 / FR-07 |
| WR-11 | **警告は派生値**。判定のたびに現在のデータから算出し、保存しない（docs/02 §6.2 の「有効表示」と同じ考え方）。1件のContentが複数の条件に該当する場合は、該当するすべての条件を表示する | 確定 | UC-16 / FR-07 |
| WR-12 | **基準日**は判定時点の当日（日付のみ。0.3参照）。日付項目（end_date・scheduled_date・expires_at・published_date）との比較は、日付単位で行う | 確定 | FR-07 |
| WR-13 | **除外条件（共通）**: ① is_active が無効のContentは、条件①②③④⑤の対象にしない（運用対象外とみなす。警告を止めたい場合は無効にする）。② 条件⑥は定義上、有効なContentのみが対象。③ 対象の単位は Content（Campaignには警告を持たせず、配下Contentの件数を集計して表示する） | 確定（Q-10） | FR-07 |
| WR-14 | **レビュー期限（review_due_date）は警告対象に含めない**（要件どおり。OI-19）。画面では値を表示するだけで、警告の条件にも件数にも含めない。通知・リマインドは拡張機能（10.4）であり、本書では扱わない | 確定（OI-19） | FR-05, FR-07 |
| WR-15 | **「古い情報」の判定にAIを使わない**。AIによる自動品質チェック（10.2）は拡張機能のため、本書では日付とレビュー記録に基づく判定のみとする | 確定（OI-09） | FR-07 |

### 3.2 6条件の判定ルール

使用項目は docs/02 の項目名。「未公開」は DRAFT / CONTENT_REVIEW / SCHEDULED。基準日は WR-12。設定値名は[3.3](#33-設定値の既定値案)。

| ID | 要件書8.7の条件 | 判定式（該当する条件） | 使用項目 | 対象Status | 除外条件 | 備考 | 状態 |
|----|-----------------|------------------------|----------|-----------|----------|------|:----:|
| WR-01 | ① キャンペーン期限が近づいている | `end_date` が空でない かつ `0 ≤ (end_date − 基準日) ≤ warn_campaign_end_days` | CAMPAIGN.end_date、CONTENT.status、CONTENT.is_active | 未公開 | PUBLISHED（公開済みは対象外）、is_active が無効（WR-13） | 期限の当日を含む（残り0日も該当）。期限は Content の所属 Campaign の end_date を使う（OI-10: end_date は ①③ のみ） | 確定 |
| WR-02 | ② 投稿予定日を過ぎても Published になっていない | `scheduled_date` が空でない かつ `scheduled_date < (基準日 − warn_publish_grace_days)` かつ `status ≠ PUBLISHED` | CONTENT.scheduled_date、CONTENT.status、CONTENT.is_active | 未公開（DRAFT / CONTENT_REVIEW / SCHEDULED） | PUBLISHED、is_active が無効 | 投稿予定日が当日のものは該当しない（翌日から該当）。DRAFT 中に入力された予定日（6.1）も対象。SR-16 のとおり、過去日で SCHEDULED にしたContentは直ちに該当し得る | 確定 |
| WR-03 | ③ キャンペーン期限を過ぎている | `end_date` が空でない かつ `end_date < (基準日 − warn_campaign_overdue_grace_days)` | CAMPAIGN.end_date、CONTENT.status、CONTENT.is_active | 未公開 | PUBLISHED、is_active が無効 | 期限の当日は ① の対象で、翌日から ③ の対象。同一Contentで ① と ③ が同時に該当することはない | 確定 |
| WR-04 | ④ 古い情報を含む可能性がある | 次の**いずれか**: **(a)** 最新のレビュー（REVIEW.reviewed_at が最新）の対象版が CONTENT.latest_version_id と一致し、その REVIEW_CHECK の check_code = OUTDATED が check_result = NG。**(b)** `status = PUBLISHED` かつ `expires_at` が空 かつ `(基準日 − published_date) ≥ warn_outdated_published_days` | REVIEW、REVIEW_CHECK、CONTENT.latest_version_id、CONTENT.status、CONTENT.published_date、CONTENT.expires_at | (a) 未公開、(b) PUBLISHED | is_active が無効。(a) は、その後に新しい版が最新版になった場合（対象版が最新版でなくなった場合）は該当しない | (a) は人の判断（RR-02の「古い情報」観点）を警告に反映する。(b) は日付からの機械判定で、公開後長期間たっても期限を設けず有効のままのContentを拾う。要件書は判定方法を定めていない（OI-09）。(b) の採用可否は Q-08 | 確定 |
| WR-05 | ⑤ 一定期間更新されていない | `(基準日 − CONTENT.updated_at の日付) ≥ warn_stale_days` | CONTENT.updated_at、CONTENT.status、CONTENT.is_active | 未公開 | PUBLISHED（公開後は実績記録で更新しない設計のため、常に該当してしまう。docs/02 §5.3）、is_active が無効 | updated_at の更新条件は docs/02 §5.3（Content項目の変更・投稿文の保存・最新版の切り替え・ステータス変更・レビュー記録の追加。実績の記録では更新しない） | 確定 |
| WR-06 | ⑥ 公開終了後も有効状態になっている | `is_active = 有効` かつ `expires_at` が空でない かつ `expires_at < 基準日` | CONTENT.is_active、CONTENT.expires_at | すべてのStatus（docs/02 §6.2 の定義どおり） | is_active が無効（定義上対象外）、expires_at が空 | 公開終了の基準は expires_at のみ（確定: OI-10）。キャンペーン終了日は使わない。猶予日数は設けない（expires_at 当日は該当せず、翌日から該当） | 確定（判定の基準: OI-10） |

> 「公開終了」を expires_at とすることは確定（OI-10）。警告①③は end_date、警告⑥は expires_at を使う（docs/02 §6）。

### 3.3 設定値の既定値案

| 設定値（論理名） | 使用する条件 | 既定値案 | 単位 | 許容範囲 | 状態 |
|------------------|--------------|:--------:|------|-------------------|:----:|
| warn_campaign_end_days | WR-01（期限が近い） | 7 | 日 | 1〜90 | 確定 |
| warn_publish_grace_days | WR-02（投稿予定日超過の猶予） | 0 | 日 | 0〜30 | 確定 |
| warn_campaign_overdue_grace_days | WR-03（期限超過の猶予） | 0 | 日 | 0〜30 | 確定 |
| warn_outdated_published_days | WR-04(b)（公開後の経過） | 180 | 日 | 30〜730 | 確定（Q-08） |
| warn_stale_days | WR-05（更新なし） | 30 | 日 | 1〜365 | 確定 |

- 既定値案は要件書に根拠がない。運用の実態を見て調整する前提で置いた。確定は Q-09 で確認する。
- 設定値の保持先（docs/02 にエンティティがない）は技術非依存の論理設計では「システム設定」として扱う。docs/02 の変更は行わず、Q-09 に挙げる。
- 設定値の変更は CHANGE_LOG の対象にしない（CHANGE_LOG は Content / Campaign の項目変更用。HR-02）。

### 3.4 警告の表示先・対象者・確認済み管理

| ID | ルール | 状態 | UC / FR |
|----|--------|:----:|---------|
| WR-20 | **表示先**: 警告は一覧として確認でき（ホームの警告一覧。条件別の件数と該当Content）、Content Calendar上のマークおよびContent詳細・一覧のバッジでも表示する。画面の配置はサブタスク4で定める。通知（Teams・メール）は拡張機能（10.4）のため扱わない | 確定（OI-20） | UC-14〜UC-16 / FR-04, FR-07 |
| WR-21 | **対象者**: 警告は、閲覧可能なContent（PR-03、PR-04）の範囲で、閲覧できる利用者に表示する。既定の表示は Owner本人のContent。管理者は全件を確認できる。閲覧者（VIEWER）には表示しない（PR-53）。単独利用状態では全件が本人に表示される | 確定（OI-20） | UC-16 / FR-07 |
| WR-22 | **確認済み管理を持つ**（確定: OI-20・Q-11）。利用者は、自分に表示されている警告を「確認済み」にできる（Content × 警告条件 × 利用者。WARNING_ACK。docs/02 §3.17）。確認済みの警告は、警告一覧・バッジ・件数から外れ、「確認済み」として区別して表示できる（Content詳細では常に確認できる）。確認は**必須ではない**（未確認のままでもよい）。**個人利用では本人の1件のみ**を保持する | 確定（Q-11） | UC-16 / FR-07 |
| WR-25 | **確認済みを未確認に戻す条件**（利用者ごと・条件ごと）: (1) 判定の基準値が、確認時の `basis_value` から変わった（①③: Campaignの end_date、②: scheduled_date、⑥: expires_at、④: 最新版、⑤: updated_at の日付）。(2) 条件が一度解消し、再び該当した（条件に該当しなくなった時点で WARNING_ACK を削除する）。期限・予定日の変更は (1) で、公開・無効化・投稿文の更新による解消後の再発は (2) で扱う。いずれも自動で行い、利用者の操作は要らない。**解除のタイミング**（Q-53）: 警告に影響する書き込みの同じトランザクションと、警告の取得時 | 確定（Q-11、Q-53） | UC-16 / FR-07 |
| WR-26 | **確認済みの範囲**: 確認済みにした利用者本人にのみ反映される。他の利用者の表示・件数には影響しない。管理者が他者の確認済みを操作することはできない。WARNING_ACK は変更履歴（CHANGE_LOG）の対象にしない（個人の表示状態。docs/02 §3.17） | 確定（Q-11） | UC-16 / FR-07 |
| WR-23 | **警告の解消手段**（操作の整理。「確認済み」は解消ではなく表示の整理で、条件は残る。WR-22）: (1) Content を PUBLISHED にする（WR-01〜WR-03・WR-05 が解消）、(2) 日付（scheduled_date・expires_at・Campaignの end_date）を更新する（WR-01〜WR-03・WR-06 が解消）、(3) is_active を無効にする（WR-01〜WR-06 すべてが解消。WR-13）、(4) 投稿文を保存する・Content項目を更新する（WR-05 が解消。投稿文を保存して最新版が変わると WR-04(a) も解消）| 確定 | UC-16, UC-17 / FR-07 |
| WR-24 | **警告の並び順**: 該当条件の緊急性の高い順（③ → ② → ⑥ → ① → ④ → ⑤）、同順位内は日付の古い順。画面の詳細はサブタスク4 | 確定 | UC-16 / FR-07 |

---

## 4. Review（RR）

### 4.1 レビュー観点チェックリスト（要件書6.3の7項目 × REVIEW_CHECK.check_code）

check_code と check_result の値は docs/02 §3.11 に従う。check_result は OK / NG / NOT_CHECKED。

| 観点No | 要件書6.3の観点 | check_code | 確認の拠り所（docs/02 の項目） | NG の例 | 警告との関係 |
|:------:|-----------------|------------|--------------------------------|---------|--------------|
| 1 | 対象者が明確であるか | TARGET_AUDIENCE | CAMPAIGN の CAMPAIGN_TARGET_AUDIENCE / target_audience_text、最新版の本文 | 誰向けか分からない | なし |
| 2 | CTAが明確であるか | CTA | CONTENT.cta、最新版の本文 | 取ってほしい行動が書かれていない | なし |
| 3 | 日付や期限が正しく記載されているか | DATE | CONTENT.scheduled_date、CAMPAIGN.start_date / end_date、CONTENT.expires_at、最新版の本文 | 本文の日付が予定日・期限と食い違う | なし |
| 4 | URLが設定されているか | URL | CONTENT.posting_url、最新版の本文 | 掲載URLが未設定、またはリンク切れ | なし |
| 5 | 必須情報が含まれているか | REQUIRED_INFO | CAMPAIGN.required_info（および avoid_expressions の不使用）、最新版の本文 | 必ず含める情報が抜けている | なし |
| 6 | チャネルに適した長さやトーンであるか | CHANNEL_FIT | CHANNEL.guideline_note、CAMPAIGN.tone、最新版の本文 | 文字量・文体がチャネルに合わない | なし |
| 7 | 古い情報や期限切れの情報が含まれていないか | OUTDATED | CONTENT.expires_at、CAMPAIGN.end_date、最新版の本文 | 終了した日程・旧製品名が残っている | **あり**（NG は WR-04(a) の判定に使う） |

### 4.2 Reviewルール

| ID | ルール | 状態 | UC / FR |
|----|--------|:----:|---------|
| RR-01 | **Reviewは任意**。Reviewの記録がなくても、DRAFT から SCHEDULED へ進める（OI-28）。REVIEW は DRAFT / CONTENT_REVIEW / SCHEDULED のContentに記録でき、PUBLISHED にも記録できる（SR-33 注5、確定: Q-25）。CONTENT_REVIEW 以外の Status でも記録できる（個人利用でStatusを動かさずに記録するため）。記録しても Status は変わらない | 確定（任意: OI-28、PUBLISHED への記録: Q-25） | UC-08, UC-09 / FR-05 |
| RR-02 | **チェックリストは7観点を定義として持つ**。画面では7観点を一覧表示し、1観点ずつ OK / NG / 未確認 を選べる。**必須にしない**。1観点も選ばずに REVIEW を保存できる（個人利用で全項目省略可。確定） | 確定（省略可） | UC-08 / FR-05 |
| RR-03 | **未選択の観点の扱い**: REVIEW_CHECK は選択された観点についてのみ作成する。作成されていない観点は NOT_CHECKED と同じ（未確認）として扱う。同一 review_id × check_code は1件のみ（docs/02 §3.11） | 確定 | UC-08 / FR-05 |
| RR-04 | **REVIEW.result の扱い**: result は任意（空でもよい）。値は APPROVED（承認）と REVISION_REQUESTED（修正依頼）の2値（docs/02 の列挙値。確定）。result は**情報として残すだけ**で、Status を自動で変えない（SR-11）。APPROVED でなければ SCHEDULED に進めない、という条件は置かない（OI-28）。最新のレビューが REVISION_REQUESTED の状態で SCHEDULED にする場合は、画面で確認を表示する（拒否しない。SR-04）。「レビュー完了」を示す専用の値・Statusは置かない | 確定（OI-06, OI-22。列挙値の変更が必要な場合は Q-14） | UC-08〜UC-11 / FR-05, FR-06 |
| RR-05 | **対象版**: REVIEW.target_version_id は必須。画面の既定は記録時点の最新版（latest_version_id）。最新版でない版を対象にすることもできる（過去版の確認）。対象版が最新版でない場合は、その旨を一覧に表示する | 確定（OI-05） | UC-08 / FR-05 |
| RR-06 | **記録者と日時**: recorded_by は実際に操作した利用者（Owner本人でもよい）、reviewed_at は記録時点の日時。いずれも必須で、画面からの入力を求めない（自動設定）。他の利用者の名義で記録しない | 確定（記録者必須: OI-30） | UC-09 / FR-05 |
| RR-07 | **最低限の記入**: REVIEW は comment・revision_note・result・REVIEW_CHECK（1件以上）のうち少なくとも1つがあれば保存できる。すべて空の記録は保存しない（空のレビューを作らないため） | 確定 | UC-09 / FR-05 |
| RR-08 | **追記のみ**: 保存後の REVIEW・REVIEW_CHECK は変更・削除しない。訂正は新しい REVIEW を追記する（PR-38）。最新のレビューは reviewed_at が最も新しい REVIEW とする | 確定（docs/02 §3.10） | UC-09 / FR-05 |
| RR-09 | **Reviewer指定とReview記録は独立**: Reviewer（CONTENT_REVIEWER）が0名でも、指定外の利用者でも、REVIEW を記録できる（PR-08、PR-10）。Reviewerを指定してもReviewを必須にしない | 確定（OI-30） | UC-06, UC-09 / FR-05 |
| RR-10 | **レビュー期限（review_due_date）**: 任意項目として保持し表示する。期限超過を警告しない（WR-14）。Reviewの完了・未完了の判定にも使わない | 確定（OI-19） | UC-06 / FR-05 |
| RR-11 | **修正内容（revision_note）**: Reviewerが行った・求めた修正の内容を文章で残す項目。投稿文の差分は CONTENT_VERSION（版）で保持するため、revision_note に差分を自動生成しない | 確定 | UC-09 / FR-05 |

> 自動品質チェック（10.2）によるチェック結果の自動入力は拡張機能のため、本書では扱わない。REVIEW_CHECK は将来の自動入力先にもなり得るが、MVPでは人が入力する。

---

## 5. 変更履歴（HR）

要件書7章・11章のとおり、投稿文・ステータス・レビューコメント・投稿予定日などの変更履歴を保存する。対象と保持先は docs/02 §5.2 に統一する（OI-18 確定: 11章の4項目＋Contentの担当者・Reviewer・有効無効・有効期限・最新版指定。Brief項目は対象外。保存期間は5年。5年を超えた履歴は削除する。HR-08）。

### 5.1 変更履歴の対象一覧

| ID | 対象 | 保持先 | 記録する内容 | 変更者・日時 | 記録のきっかけ | 状態 |
|----|------|--------|--------------|--------------|----------------|:----:|
| HR-10 | 投稿文 | CONTENT_VERSION（追記のみ） | body・version_no・origin | saved_by・saved_at | 投稿文の保存（新しい版の作成） | 確定 |
| HR-11 | 最新版の指定 | CHANGE_LOG（field_name = latest_version_id） | 変更前後の版ID | changed_by・changed_at | 過去版の復元（最新版の切り替え） | 確定 |
| HR-12 | ステータス | STATUS_HISTORY（追記のみ） | from_status・to_status・reason | changed_by・changed_at | SR-01〜SR-09 の遷移 | 確定（7章） |
| HR-13 | レビュー | REVIEW（追記のみ）・REVIEW_CHECK | comment・revision_note・result・target_version_id・観点の結果 | recorded_by・reviewed_at | RR の記録 | 確定 |
| HR-14 | 投稿予定日 | CHANGE_LOG（field_name = scheduled_date） | 変更前後の日付 | changed_by・changed_at | scheduled_date の変更 | 確定 |
| HR-15 | 担当者（Owner） | CHANGE_LOG（field_name = owner_user_id） | 変更前後のUSER | changed_by・changed_at | owner_user_id の変更 | 確定 |
| HR-16 | Reviewer | CHANGE_LOG（field_name = reviewers） | 変更前後の利用者IDの一覧 | changed_by・changed_at | CONTENT_REVIEWER の追加・解除 | 確定 |
| HR-17 | 有効・無効 | CHANGE_LOG（field_name = is_active） | 変更前後の値 | changed_by・changed_at | is_active の変更 | 確定 |
| HR-18 | コンテンツ有効期限 | CHANGE_LOG（field_name = expires_at） | 変更前後の日付 | changed_by・changed_at | expires_at の変更 | 確定 |
| HR-19 | Brief共通項目（CAMPAIGN） | **対象外** | — | — | — | 確定（OI-18） |
| HR-20 | Contentの編集可能項目（Q-03 により PUBLISHED でも編集可能とするため追加） | CHANGE_LOG（field_name = content_title / cta / posting_url / published_date / published_url / review_due_date / channel_code / note / reflection_comment） | 変更前後の値 | changed_by・changed_at | 各項目の変更 | 確定（Q-03・Q-13） |

### 5.2 履歴のルール

| ID | ルール | 状態 | UC / FR |
|----|--------|:----:|---------|
| HR-01 | STATUS_HISTORY・CHANGE_LOG・REVIEW・CONTENT_VERSION は**追記のみ**で、利用者の操作では修正・削除しない。保存期間は5年で、期間経過後の削除は HR-08 に従う。例外は、作成直後のContentを削除する場合（PR-09）で、そのContentの履歴も合わせて削除する | 確定（OI-18・Q-12） | UC-13 / NFR-02 |
| HR-02 | 次は変更履歴の対象にしない: CAMPAIGN の項目、PERFORMANCE の記録（記録者・日時を自身が持つ）、マスタ（CHANNEL・TARGET_AUDIENCE・PRODUCT）の変更、MEMBERSHIP・SHARE_GRANT の変更、警告の設定値（WR-10）、WARNING_ACK（WR-26）。Contentの編集可能項目（content_title・cta・posting_url・review_due_date・note・reflection_comment など）は、Q-03 により PUBLISHED でも編集できるため、HR-20 で対象にする | 確定（Q-03・Q-13） | NFR-02 |
| HR-03 | 履歴の記録は、元の操作と同時に成功または失敗する（履歴だけが欠けた状態を作らない）。変更前後が同じ値の場合は記録しない | 確定 | NFR-02 |
| HR-04 | 変更者は実際に操作した利用者。管理者による代理操作でも管理者本人を記録する（PR-06）。個人利用では本人（自動作成された USER） | 確定（11章） | NFR-02 |
| HR-05 | 履歴は画面で閲覧できる（UC-13）。閲覧可能な範囲は PR-50。差分表示は本書では定めない（before_value / after_value を保持するため、後から表示できる） | 確定（閲覧要） | UC-13 / NFR-02 |
| HR-06 | CONTENT.updated_at を更新する変更は docs/02 §5.3 に従う（Content項目の変更・投稿文の保存・最新版の切り替え・ステータス変更・レビュー記録の追加）。実績の記録では更新しない。この更新は警告 WR-05 の判定に使う | 確定（docs/02） | FR-07 |
| HR-07 | PUBLISHED のContentで published_date / published_url を訂正した場合は、HR-20 により CHANGE_LOG に残す | 確定（Q-03・Q-13） | NFR-02 |
| HR-08 | **保存期間と削除**（確定: Q-48）: STATUS_HISTORY・CHANGE_LOG・REVIEW・REVIEW_CHECK・CONTENT_VERSION の保存期間は**5年**。各レコードの記録日時（changed_at・reviewed_at・saved_at）から5年を超えたものを、**保守処理が削除する**（利用者の操作・APIでは削除しない。PR-38・PR-51）。次は削除しない: (1) CONTENT.latest_version_id が指す版、(2) 削除されずに残る REVIEW が target_version_id で参照する版。REVIEW を削除するときは、その REVIEW_CHECK も合わせて削除する。CAMPAIGN・CONTENT・PERFORMANCE・ATTACHMENT は保存期間の対象外（履歴ではない）。削除の実行は、起動時または定期の保守処理とし、実行結果（件数のみ）を運用ログに残す（内容は残さない）。削除は元に戻せないため、バックアップの扱いは docs/08 AU-05 | 確定（Q-48） | NFR-02 |

---

## 6. セキュリティ制約（SC）

要件書11章「セキュリティ」の4項目を、設計上の制約として整理する。実装方式（接続情報の保管先など）は技術選定（OI-26）で決めるため、本書では**守るべき制約**のみを定める。

| ID | 制約 | 11章の記載との対応 | 設計への影響 | 状態 | UC / FR |
|----|------|--------------------|--------------|:----:|---------|
| SC-01 | **認証情報（APIキー・パスワード・トークン等）を保持する項目・エンティティを docs/02 に置かない**。画面・一覧・Content・Campaign・備考・履歴にも保存しない。外部サービス連携（拡張機能・10.1）に必要な認証情報は、アプリのデータとは別の安全な保管領域（接続情報など）で管理する | 「APIキーや認証情報をアプリ画面やデータ一覧に直接保存しない」「安全な保管領域で管理する」 | データモデルに認証情報の項目を追加しない（現状の docs/02 は満たしている）。保管領域の具体策は技術選定で決める | 確定（11章） | NFR-03 |
| SC-02 | **自由記述欄への認証情報の入力を抑止する**: note・参考資料・URL欄などの自由入力欄に、認証情報を入力しない旨の注意を画面に表示する。URL参照（ATTACHMENT.location、posting_url、published_url）に、認証情報を含むURL（アクセストークン付きURLなど）を入れない旨も案内する | 同上 | 画面の注意書き（サブタスク4）。自動検出・拒否は行わない（要件にない） | 確定 | NFR-03, NFR-04 |
| SC-03 | **必要範囲のみ閲覧・編集を許可する**（最小権限）。閲覧は PR-03・PR-04、編集は PR-20〜PR-54 と SR-20〜SR-34 の組み合わせで判定する。個人利用（PR-01）でも、判定の仕組みは同じで、利用者が1人のため全操作可となるだけ | 「ユーザーごとに必要な範囲のみ閲覧・編集を許可する」 | 権限判定をAPI・画面で共通にする（サブタスク6） | 確定（11章） | NFR-01, NFR-03 |
| SC-04 | **権限判定はサーバ側で毎回行う**。画面の非表示・非活性は利便のためで、権限の根拠にしない（PR-12） | 同上 | API は各リクエストで利用者・対象・操作を判定する | 確定 | NFR-01 |
| SC-05 | **公開前コンテンツを必要以上に共有しない**: (1) 既定は本人のみ閲覧可（OI-31）、(2) 共有は Campaign 単位で明示操作（SHARE_GRANT）、(3) 共有先の利用者に公開前のContent（DRAFT / CONTENT_REVIEW）が見えることを、共有時に画面で明示する、(4) 閲覧者（VIEWER）は SCHEDULED / PUBLISHED のみ閲覧できる（PR-04、確定）、(5) Reviewer指定は閲覧可能な利用者に限る（PR-08） | 「外部公開前のコンテンツを必要以上に共有しない」 | Campaign単位の共有は、配下のすべてのContentを共有することになる。Content単位の共有は設けない（OI-31）。この粒度でよいかは Q-05 | 確定（既定・単位） | NFR-03 |
| SC-06 | **閲覧範囲はすべての経路で同じ判定を適用する**: 一覧・検索（PR-52）・Content Calendar・警告（PR-53）・履歴（PR-50）・複製元の選択（PR-32）・Review記録（PR-37）・実績（PR-40）。経路ごとに閲覧範囲が異なる状態を作らない | 同上 | 検索索引（docs/02 §7.1）は閲覧権限でフィルタした結果に対して行う | 確定（docs/02 §7.1） | NFR-03, FR-08 |
| SC-07 | **外部ユーザーは対象外**: 社外の利用者を USER に追加しない（13章、OI-25）。顧客向けメール等のコンテンツも、レビュー・閲覧は社内の利用者のみ | 13章 | PR-02 の追加対象は社内の利用者に限る。認証方式・ユーザーの出所は技術選定（OI-26） | 確定（13章） | NFR-03 |
| SC-08 | **履歴・レビューの機密性**: STATUS_HISTORY・CHANGE_LOG・REVIEW には公開前の文面・修正内容が含まれ得る。履歴は利用者が削除できないため、閲覧範囲は対象Contentと同じ判定（PR-50）とし、より広い範囲に出さない | 「外部公開前のコンテンツを必要以上に共有しない」 | 履歴の閲覧は VIEWER に出さない | 確定（OI-07） | NFR-02, NFR-03 |
| SC-09 | **外部のAIサービスへ送る範囲**: 生成に必要な Brief 項目のみ送る。利用者情報・備考・参考資料URL・履歴・Review・実績・他のContentは送らない。注意表示はダイアログにせず常時表示（詳細は docs/05 AG-43〜AG-48） | 「外部公開前のコンテンツを必要以上に共有しない」 | 自動マスキングは行わない（SC-02 と同じ）。外部サービスの条件は docs/05 AG-49 | 確定（docs/05 Q-29、Q-33、Q-38） |
| SC-10 | **生成の運用ログに機密情報を残さない**: Brief の内容・追加指示・本文・プロンプト・応答・接続情報・URL・氏名はログに残さない。保持は90日以上、閲覧は管理者（個人利用では本人）のみ（docs/05 AG-52〜AG-58） | セキュリティ規約（ログ） | 保存先・閲覧方法は技術選定。閲覧画面はMVPで設けない | 確定（docs/05 Q-37） |

> 備考: AI文面生成（FR-02）の機密情報の扱いとログ方針は [docs/05](05-ai-generation.md) の8・9章で定め、SC-09・SC-10 として反映した。**MVPでは生成を提供しない（Q-50）ため、SC-09・SC-10 は生成を再開するときの制約として残す。**

---

## 7. Status別の必須項目判定（VR）

docs/02 §3.8 の「状態に応じた必須」を具体化する。項目名・必須区分は docs/02 に従う。必須の判定は**保存時**と**遷移時**に行い、満たさない場合は拒否して不足項目を利用者に示す（SR-15）。個人利用でも判定は同じ。他者（Reviewer・承認者）の存在を前提にした必須項目は置かない。

### 7.1 判定の共通ルール

| ID | ルール | 状態 | UC / FR |
|----|--------|:----:|---------|
| VR-01 | **Campaign保存時の必須**（Status に依存しない）: campaign_title（OI-21）、created_by（自動設定）、purpose（確定。docs/02 §3.6 で「必須」）、対象者（CAMPAIGN_TARGET_AUDIENCE か target_audience_text の一方以上）、製品・サービス・施策（CAMPAIGN_PRODUCT か product_service_text の一方以上）。start_date と end_date が両方あるときは start_date ≤ end_date | 確定（campaign_title・対象者・製品の選択: OI-21, OI-23） | UC-01, UC-02 / FR-01 |
| VR-02 | **Content作成時（DRAFT）の必須**: campaign_id、channel_code（有効なチャネル。is_enabled = 有効）、cta（確定。docs/02 §3.8 で「必須」）、owner_user_id（既定は作成者）、status（= DRAFT。自動設定）、is_active（= 有効。自動設定）、created_by（自動設定）。content_title・posting_url・scheduled_date・review_due_date・expires_at・note は任意。latest_version_id は最初の版の保存後に必須（docs/02 §3.8） | 確定（項目構成） | UC-01 / FR-01 |
| VR-03 | **日付の整合**（保存時）: published_date は基準日以前。それ以外の日付の前後関係（scheduled_date と end_date、expires_at と scheduled_date など）は拒否せず、警告（WR）で扱う | 確定 | UC-11, UC-12 / FR-04, FR-07 |
| VR-04 | **遷移時の必須**: 7.2 の表のとおり、遷移後のStatusの必須項目をすべて満たすこと。判定は遷移時点のデータで行う | 確定 | UC-07, UC-11, UC-12 / FR-06 |
| VR-05 | **Reviewer・Review・REVIEW_CHECK・reflection_comment・実績・画像・参考資料・expires_at は、どのStatusでも必須にしない**（Reviewは任意。OI-28、OI-30、docs/02 §9-12）。公開前に Reviewer を置くことも、Review記録を残すことも要求しない | 確定（OI-28, OI-30） | UC-06〜UC-09, UC-20, UC-21 / FR-05, SUP-01 |
| VR-06 | **URL形式**: posting_url・published_url・ATTACHMENT.location は、URLとして解釈できる値のみ保存する（到達性は確認しない）。SC-02 の注意も表示する | 確定 | UC-05, UC-12 / FR-01, FR-03 |
| VR-07 | **値の取り扱い**: 必須の項目は、空文字・空白のみを「値あり」とみなさない。Status別の必須判定の対象は CONTENT の項目と、その所属 CAMPAIGN の VR-01 の項目 | 確定 | NFR-04 |

### 7.2 Status別の必須項目表

凡例: 必須 = 値がないと、そのStatusで保存・遷移できない / 任意 = 空でよい / — = そのStatusでは入力しない（SR-30、SR-31）。「Status」は遷移後（保存後）のStatus。

| 項目 | DRAFT | CONTENT_REVIEW | SCHEDULED | PUBLISHED | 判定のタイミング | 状態 |
|------|:-----:|:--------------:|:---------:|:---------:|------------------|:----:|
| campaign_id | 必須 | 必須 | 必須 | 必須 | 作成時 | 確定 |
| channel_code | 必須 | 必須 | 必須 | 必須 | 作成時 | 確定 |
| owner_user_id | 必須 | 必須 | 必須 | 必須 | 作成時（既定は作成者）。PR-29 で変更 | 確定 |
| cta | 必須 | 必須 | 必須 | 必須 | 作成時・遷移時 | 確定（docs/02 の確定を踏襲） |
| latest_version_id（投稿文の最新版） | 任意（版を保存するまで空） | **必須** | **必須** | 必須 | SR-02・SR-03 の遷移時 | 確定 |
| scheduled_date（投稿予定日） | 任意 | 任意 | **必須** | 必須（SCHEDULED時の値を保持） | SR-03・SR-04・SR-09 の遷移時 | 確定（docs/02 §3.8） |
| published_date（公開日） | — | — | — | **必須** | SR-05 の遷移時 | 確定（docs/02 §3.8） |
| published_url（公開URL） | — | — | — | **必須** | SR-05 の遷移時 | 確定（docs/02 §3.8） |
| posting_url（掲載URL） | 任意 | 任意 | 任意 | 任意 | — | 確定（6.1「任意」） |
| content_title | 任意 | 任意 | 任意 | 任意 | — | 確定（OI-21） |
| review_due_date | 任意 | 任意 | 任意 | — | — | 確定（OI-19。警告対象外） |
| expires_at | 任意 | 任意 | 任意 | 任意 | — | 確定（OI-10） |
| is_active | 必須（既定: 有効） | 必須 | 必須 | 必須 | 作成時 | 確定（OI-12） |
| reflection_comment | — | — | — | 任意 | — | 確定 |
| note | 任意 | 任意 | 任意 | 任意 | — | 確定 |
| CONTENT_REVIEWER | 任意 | 任意 | 任意 | 任意 | — | 確定（OI-30） |
| REVIEW / REVIEW_CHECK | 任意 | 任意 | 任意 | — | — | 確定（OI-28、VR-05） |
| PERFORMANCE | — | — | — | 任意 | — | 確定（OI-13） |

- 要件書6.4「レビュー完了後、投稿予定日を設定」は、Reviewが任意であること（OI-28）により、SCHEDULED への遷移条件を「投稿予定日が入力されている」ことに置き換えた。
- SR-04（CONTENT_REVIEW → SCHEDULED）・SR-03（DRAFT → SCHEDULED）では、遷移後のStatusの必須項目が満たされていれば遷移できる。REVIEW の有無・result の値は判定に使わない（RR-04）。
- SR-07・SR-06 など SCHEDULED から前に戻す遷移では、scheduled_date を保持する。DRAFT では任意のため、遷移を妨げない。

### 7.3 遷移時の判定手順（VR-04 の詳細）

遷移要求を受けたとき、次の順で判定する。いずれかで失敗した時点で拒否する。

1. 遷移表（1.3）で許可された遷移か（SR-10）
2. 要求者が実行可能か（PR-28、SR-01〜SR-09 の実行可能ロール）。単独利用状態は常に可（PR-01）
3. 現在の Status が要求時の想定と一致するか（SR-12）
4. 遷移後の Status の必須項目（7.2）が満たされているか。不足項目を一覧で返す
5. 遷移固有の条件（SR-05 の公開日が基準日以前、SR-09 の reason が入力されている）
6. すべて満たせば、CONTENT.status・updated_at を更新し、STATUS_HISTORY を1件追加する（SR-13、SR-14）

---

## 8. ルールIDとUC・FR・未決事項の対応

### 8.1 UC別に参照するルール

| UC | ユースケース（docs/01 3.2） | FR | 参照するルールID |
|----|------------------------------|----|------------------|
| UC-01 | Briefを入力して保存する | FR-01 | SR-01、PR-20、PR-25、PR-47、VR-01、VR-02、VR-06、SC-02 |
| UC-02 | 保存済みBriefを修正する | FR-01 | SR-20〜SR-32、PR-22、PR-27、VR-01 |
| UC-03 | Briefから投稿文案をAI生成する（MVPでは提供しない: Q-50） | FR-02 | SR-21、PR-33 |
| UC-04 | 投稿文を編集し最新版として保存する | FR-03 | SR-21、PR-08、PR-33、PR-35、HR-10、HR-11 |
| UC-05 | 画像・添付ファイルを紐づける | FR-03 | SR-24、PR-42、VR-06、SC-02 |
| UC-06 | Reviewerを任意で指定する | FR-01, FR-05 | SR-26、SR-28、PR-29、PR-08、RR-09、RR-10、HR-16 |
| UC-07 | DRAFT → CONTENT_REVIEW | FR-06 | SR-02、SR-08、PR-28、VR-04 |
| UC-08 | レビュー観点に沿って確認する | FR-05 | RR-01〜RR-05、PR-36、PR-37、4.1 の7観点 |
| UC-09 | レビューコメント・修正内容を記録する | FR-05 | RR-01、RR-06〜RR-09、RR-11、PR-36、PR-10、HR-13 |
| UC-10 | 差し戻しでDRAFTへ戻す | FR-06 | SR-06、SR-07、PR-08、PR-28、RR-04 |
| UC-11 | 投稿予定日を確定し SCHEDULED へ | FR-04, FR-06 | SR-03、SR-04、SR-16、VR-03、VR-04、RR-04、HR-14 |
| UC-12 | PUBLISHED へ変更し公開日・公開URLを記録 | FR-06, SUP-01 | SR-05、SR-09、VR-03、VR-04、VR-06 |
| UC-13 | 変更履歴を確認する | NFR-02 | HR-01〜HR-07、HR-10〜HR-19、PR-50、PR-51、SC-08 |
| UC-14 | Content Calendarで一覧する | FR-04 | PR-03、PR-04、PR-26、WR-20、SC-06 |
| UC-15 | 予定を選択し詳細を確認する | FR-04 | PR-04、PR-26、PR-34、PR-43、SC-05、SC-06 |
| UC-16 | 警告対象を確認する | FR-07 | WR-01〜WR-06、WR-10〜WR-15、WR-20〜WR-24、PR-53、PR-54 |
| UC-17 | 有効・無効を変更する | FR-07 | SR-29、PR-30、HR-17、HR-18、WR-13 |
| UC-18 | 過去の投稿を検索する | FR-08 | PR-52、SC-06 |
| UC-19 | 過去の投稿を複製して再利用する | FR-08 | PR-32、SR-01、VR-02 |
| UC-20 | 実績値を手動で記録する | SUP-01 | SR-34、PR-39、PR-41 |
| UC-21 | 振り返りコメントを記録する | SUP-01 | SR-31、VR-05 |
| UC-22 | 実績・振り返りを参照する | SUP-01, FR-08 | PR-40、PR-52 |
| UC-23 | ロールを割り当てる | NFR-01 | PR-01、PR-02、PR-06、PR-11、PR-49 |
| UC-24 | チャネル等のマスタを管理する | — | PR-44〜PR-48 |
| UC-25 | メンバーを追加し共有範囲を設定する | NFR-01, NFR-03 | PR-02、PR-03、PR-24、SC-05 |

### 8.2 FR・NFR別に参照するルール

| FR / NFR | 参照するルール |
|----------|----------------|
| FR-01 | SR-01、SR-20〜SR-32、PR-20〜PR-31、VR-01、VR-02、VR-06 |
| FR-02 | SR-21、PR-33、SC-09、SC-10（生成の詳細は docs/05） |
| FR-03 | SR-21、SR-24、PR-33〜PR-35、HR-10、HR-11 |
| FR-04 | SR-03、SR-16、PR-26、PR-34、WR-20 |
| FR-05 | RR-01〜RR-11、PR-36〜PR-38、SR-33、HR-13 |
| FR-06 | SR-01〜SR-16、PR-28、VR-04、VR-05、HR-12 |
| FR-07 | WR-01〜WR-06、WR-10〜WR-24、PR-53、PR-54 |
| FR-08 | PR-32、PR-52、SC-06 |
| SUP-01 | SR-05、SR-30、SR-31、SR-34、PR-39〜PR-41 |
| NFR-01 | PR-01〜PR-12、PR-20〜PR-54、SC-03、SC-04 |
| NFR-02 | HR-01〜HR-19、PR-50、PR-51、SC-08 |
| NFR-03 | SC-01〜SC-08、PR-03、PR-04 |
| NFR-04 | SR-15、VR-07、SC-02 |

### 8.3 8.7の6条件と6.3の7観点の対応

| 8.7の条件 | ルールID | 設定値 | 6.3の観点との関係 |
|-----------|----------|--------|--------------------|
| ① キャンペーン期限が近づいている | WR-01 | warn_campaign_end_days | 観点3（DATE）は本文の日付の確認であり、警告とは独立 |
| ② 投稿予定日を過ぎても Published になっていない | WR-02 | warn_publish_grace_days | 観点3（DATE） |
| ③ キャンペーン期限を過ぎている | WR-03 | warn_campaign_overdue_grace_days | 観点7（OUTDATED）は人の判断であり、警告とは独立 |
| ④ 古い情報を含む可能性がある | WR-04 | warn_outdated_published_days | 観点7（OUTDATED）の NG を (a) で使用 |
| ⑤ 一定期間更新されていない | WR-05 | warn_stale_days | — |
| ⑥ 公開終了後も有効状態になっている | WR-06 | なし | — |

| 6.3の観点 | check_code | 警告に使うか |
|-----------|------------|--------------|
| 1 対象者 | TARGET_AUDIENCE | 使わない |
| 2 CTA | CTA | 使わない |
| 3 日付・期限 | DATE | 使わない |
| 4 URL | URL | 使わない |
| 5 必須情報 | REQUIRED_INFO | 使わない |
| 6 長さ・トーン | CHANNEL_FIT | 使わない |
| 7 古い情報 | OUTDATED | WR-04(a) で使う |

### 8.4 未決事項（docs/01 4章）との対応

| OI | 本書での扱い | 状態 | 関連ルール |
|----|--------------|:----:|------------|
| OI-06 | 差し戻し・戻り・Status別の編集可否・REVIEW.result の扱い | 確定 | SR-04、SR-06〜SR-10、SR-20〜SR-34、RR-04 |
| OI-07 | ロール別権限、閲覧者の範囲、管理者の権限範囲、マスタ追加権限 | 確定 | PR-01〜PR-12、PR-20〜PR-54 |
| OI-09 | 警告6条件の判定式と設定値 | 確定 | WR-01〜WR-06、WR-10、WR-15、3.3 |
| OI-19 | レビュー期限は警告対象外 | 確定 | WR-14、RR-10 |
| OI-20 | 警告の表示先・対象者・確認済み管理 | 表示先・対象者は確定、確認済み管理は確定（Q-11） | WR-20〜WR-26 |
| OI-22 | REVIEW_CHECK の記録形式 | 確定 | RR-02、RR-03、4.1 |
| OI-25 | 外部ユーザーは対象外 | 確定（13章に従う） | SC-07 |
| OI-28 | Review任意・DRAFT → SCHEDULED を許可 | 確定 | SR-03、RR-01、VR-05 |
| OI-29 | 単独利用は全操作可 | 確定 | PR-01 |
| OI-30 | Reviewer任意・記録者を残す | 確定 | PR-10、RR-06、RR-09 |
| OI-31 | 既定は本人のみ閲覧・共有単位は Campaign | 確定 | PR-03、PR-04、SC-05 |
| OI-08 / OI-10 / OI-12 / OI-13 / OI-15 / OI-18 | 確定済みの内容をルールに反映 | 確定 | SR-28、WR-06、SR-29、SR-34、PR-45、HR-10〜HR-19 |

---

## 9. ユーザー確認事項

確定内容のうち、選択が必要なものを質問形式でまとめる。特に利用モデル（個人でもチームでも使える単一の構造）の観点で「チーム前提で個人利用が不便になる箇所」になり得るものを先頭に置いた。各質問の「確定内容」は、本書の内容のとおり確定した。

### 9.1 個人利用が不便になり得る箇所（優先）

| No | 論点 | 質問 | 確定内容（本書の記載） | 他の選択肢 | 関連ルール |
|----|------|------|----------------------|------------|------------|
| Q-01 | チーム利用への移行 | 2人目の利用者を追加した時点で、ロール・共有範囲の判定を有効にする設計でよいですか。その際、既存の本人に ADMIN と CREATOR を自動で割り当ててよいですか | 2人目の追加でロール判定を有効にし、既存の本人に ADMIN と CREATOR を割り当てる（PR-02） | 手動で割り当てる／1人目を管理者のみにする | PR-01、PR-02 |
| Q-02 | 差し戻し・戻りの遷移 | 次の戻り遷移を許可する案でよいですか: CONTENT_REVIEW → DRAFT（差し戻し）、SCHEDULED → DRAFT、SCHEDULED → CONTENT_REVIEW、PUBLISHED → SCHEDULED（管理者のみ・理由必須）。個人利用では、すべて本人が実行でき、確認の手間は増えません | 左記のとおり許可。差し戻し理由は任意（SR-09のみ必須） | 前進のみ（誤りは複製で対応）／PUBLISHED からの戻りは不可／SCHEDULED から戻る際は理由必須 | SR-06〜SR-10 |
| Q-03 | PUBLISHED の編集 | PUBLISHED のContentで、投稿文・CTA・掲載URL・投稿予定日などを編集不可（公開した文面の記録を保つため）としてよいですか。誤字の訂正は複製で対応する案です。個人利用で不便な場合は、編集可（履歴に残す）にもできます | **回答済み（確定）: PUBLISHED でも全項目を編集可（変更前後を変更履歴に残す。HR-20）**。投稿文は新しい版として追記し、公開時点の文面は過去版で参照できる（SR-21〜SR-30 の注4） | 編集不可（誤字は複製で対応）／管理者のみ編集可 | SR-21〜SR-31 |
| Q-04 | 管理者の全件閲覧 | チーム利用で、管理者は共有範囲に関わらず全Campaignを閲覧できる案でよいですか（11章「必要以上に共有しない」との兼ね合い） | 閲覧可。操作者は履歴に残る（PR-03(3)） | 共有された範囲のみ閲覧可（管理者も SHARE_GRANT が必要）／管理者は設定のみで中身は閲覧不可 | PR-03、PR-06 |
| Q-05 | 閲覧者（VIEWER）の範囲 | 閲覧者に、SCHEDULED / PUBLISHED のContentだけを見せ、DRAFT・CONTENT_REVIEW、レビュー記録、履歴は見せない案でよいですか（OI-07） | 左記のとおり | 共有されたCampaignの全Contentを閲覧可／PUBLISHED のみ閲覧可 | PR-04、PR-37、PR-50、SC-05 |
| Q-06 | 作成者・Ownerの関係と編集範囲 | ロール「作成者」は、自分が Owner のContentと、自分が作成したCampaignのみ編集できる案でよいですか。Owner を他の人に変更すると、元の担当者は編集できなくなります | 左記のとおり（PR-05、PR-22） | 同じCampaignの作成者ロールは全Contentを編集可／Ownerを変更しても元の担当者は編集可 | PR-05、PR-22 |
| Q-07 | マスタ（対象者・製品）の追加権限 | チーム利用で、対象者・製品の値の追加を作成者と管理者に許可し、停止・名称変更は管理者のみとする案でよいですか（個人利用では本人が全操作可） | 追加: 作成者・管理者。停止・名称変更: 管理者のみ（PR-47、PR-48） | 追加も管理者のみ／全ロールが追加・変更可 | PR-47、PR-48 |
| Q-08 | 警告④（古い情報）の判定 | 次の2つを判定に使う案でよいですか。(a) 最新版に対する REVIEW_CHECK の OUTDATED が NG、(b) PUBLISHED で有効期限が空のまま、公開後 180 日以上経過。(b) は不要なら外せます | (a) と (b) の両方 | (a) のみ／手動フラグを新設（docs/02 の変更が必要）／判定しない | WR-04 |
| Q-09 | 警告の設定値 | 既定値案でよいですか: 期限が近い = 7日前、投稿予定日の猶予 = 0日、期限超過の猶予 = 0日、公開後の経過 = 180日、更新なし = 30日。また、設定値の保持先（システム設定）をデータモデルに追加してよいですか（docs/02 は変更していません） | 3.3 の既定値。保持先は「システム設定」として論理的に扱い、docs/02 には追加しない（実際の保持先は技術選定で決める。docs/07 TC-12） | 値の変更／固定値にして設定画面を設けない | WR-10、3.3 |
| Q-10 | 無効なContentの警告 | is_active が無効のContentは警告①〜⑤の対象外としてよいですか（警告⑥は定義上、有効なContentのみ） | 対象外（無効にすると警告が消える） | 無効でも警告する | WR-13 |
| Q-11 | 確認済み管理 | 警告に「確認済み」「非表示」の状態を持たせない案でよいですか。個人利用で確認操作が不要になり、警告は条件の解消で消えます。持たせる場合は docs/02 にエンティティの追加が必要です | **回答済み: 利用者ごとに確認済みを保持する（WR-22。docs/02 §3.17 WARNING_ACK）**。表示は docs/04 Q-18 で確定 | 持たせない／一定期間のスヌーズを持つ | WR-22 |

### 9.2 その他の確認事項

| No | 論点 | 質問 | 確定内容（本書の記載） | 他の選択肢 | 関連ルール |
|----|------|------|----------------------|------------|------------|
| Q-12 | 削除の提供 | Campaign・Content・Review・実績の削除機能を設けない案でよいですか（履歴は保存期間内は保持する。不要なContentは無効にする）。個人利用で誤って作ったContentを消せなくなります | **回答済み（確定）: 作成直後のContent（DRAFT・版0件・Review0件・実績0件）のみ削除可（PR-09、PR-31）**。それ以外の削除と Campaign の削除は提供しない。不要なContentは無効にして表す | 削除を提供しない／管理者のみ削除可 | PR-09、PR-31、PR-41 |
| Q-13 | 変更履歴の追加対象 | 履歴の対象を docs/02 §5.2 のままとしてよいですか。content_title・cta・posting_url・review_due_date・published_date・published_url の変更を追加する場合は、対象の拡張を確認します | §5.2 のまま（HR-02、HR-07） | 上記の項目を CHANGE_LOG に追加 | HR-02、HR-07 |
| Q-14 | REVIEW.result の列挙値 | REVIEW.result を APPROVED / REVISION_REQUESTED の2値のままとし、「承認でも修正依頼でもない」場合は空にする案でよいですか。個人利用で「確認のみ」を表したい場合は空にします | 2値のまま、空を許可（RR-04）。docs/02 の変更なし | 値を追加（例: COMMENT_ONLY。docs/02 の変更が必要） | RR-04 |
| Q-15 | Reviewerによる投稿文修正と差し戻し | チーム利用で、指定された Reviewer が CONTENT_REVIEW 中に投稿文を保存し、差し戻しを実行できる案でよいですか（6.3「作成者またはReviewerが確認・修正」に基づく）。Reviewer以外の利用者もレビュー記録は追記できます（OI-30） | 指定された Reviewer のみ、CONTENT_REVIEW 中に限り可（PR-08、SR-06） | Reviewer は記録のみで投稿文は修正できない／Reviewerロールを持つ全員が可 | PR-08、SR-06 |
| Q-16 | 管理者の代理操作 | 管理者が Owner の代わりに全操作を代理できる案でよいですか。履歴には管理者本人を記録します（Owner名義にはしません） | 代理可。操作者は管理者本人（PR-06、HR-04） | 代理操作は Owner 変更後のみ／管理者は設定のみで代理不可 | PR-06、HR-04 |
| Q-17 | 基準日のタイムゾーン | 警告の基準日を利用者のローカル日付とする案でよいですか（チームで拠点が複数ある場合は、組織の標準時にする案もあります） | 利用者のローカル日付（0.3） | 組織の標準時で固定 | 0.3、WR-12 |

---

## 10. 確定内容の一覧（サブタスク4以降への引き継ぎ）

### 10.1 画面に影響するルール

| ルールID | 画面への影響 | 関連画面（サブタスク4） |
|----------|--------------|--------------------------|
| SR-02〜SR-09、SR-12、SR-15 | Status変更の操作は、現在のStatusから許可された遷移のみを表示し、不足項目を一覧で示す | Content詳細、Review |
| SR-16、RR-04 | 過去日で SCHEDULED にする場合、最新レビューが修正依頼の場合は確認を表示する（拒否しない） | Content詳細、Content Calendar |
| SR-20〜SR-34 | Status別に編集可否を切り替える（編集不可の項目は表示のみ） | Brief入力、投稿文編集、Content詳細 |
| PR-01、PR-02 | 利用者が1人のときは、ロール・共有・メンバー管理の画面要素を出さず、全操作を表示する。2人目の追加でこれらを有効にする | 全画面、メンバー管理 |
| PR-03、PR-04、PR-21 | 共有設定は Campaign 単位。共有時に公開前コンテンツが見えることを明示する（SC-05） | Campaign詳細、共有設定 |
| PR-20〜PR-54 | ロール別の操作の表示・非表示（権限の根拠は常にサーバ側。PR-12） | 全画面 |
| RR-02、RR-03、4.1 | レビュー画面に7観点を並べ、各観点は OK / NG / 未確認 を任意で選べる。1観点も選ばずに保存できる | Review |
| RR-05、RR-07 | 対象版（既定は最新版）の表示。コメント等がすべて空の記録は保存できない | Review |
| WR-01〜WR-06、WR-20〜WR-26 | 警告一覧（条件別の件数・該当Content）、カレンダー上のマーク、一覧・詳細のバッジ。確認済み操作を設ける（WR-22。任意の補助操作。見せ方は docs/04 Q-18） | ホーム／警告ダッシュボード、Content Calendar |
| VR-01〜VR-07、7.2 | 必須・任意の明示、遷移時の不足項目の表示、日付・URLの入力チェック | Brief入力、Content詳細 |
| SC-02、SC-05 | 自由記述欄・URL欄の注意書き、共有時の注意表示 | Brief入力、共有設定 |

### 10.2 確定内容と確認事項

| 区分 | 確定のルール | 確認事項 |
|------|--------------|----------|
| ステータス遷移 | SR-04、SR-06〜SR-10、SR-12、SR-15、SR-16 | Q-02 |
| 編集可否 | SR-20、SR-31、SR-32（SR-21〜SR-30、SR-33 は Q-03 で確定） | Q-03（確定済みの反映） |
| 権限 | PR-02〜PR-06、PR-08、PR-11、PR-20〜PR-54 の確定部分（PR-09 は Q-12 で確定） | Q-01、Q-04〜Q-07、Q-15、Q-16 |
| 警告 | WR-01〜WR-05、WR-10〜WR-15、WR-20〜WR-24、設定値の既定値案 | Q-08〜Q-11、Q-17 |
| Review | RR-01〜RR-07、RR-10、RR-11 | Q-14 |
| 変更履歴 | HR-02〜HR-08 | Q-13、Q-16、Q-48 |
| セキュリティ | SC-02、SC-03・SC-05・SC-06・SC-08 の確定部分 | Q-04、Q-05 |
| 必須項目 | VR-01 の purpose、VR-02 の cta、VR-03〜VR-04、VR-06〜VR-07、7.2 の確定の行 | — |

### 10.3 docs/02 への変更要否

- 本書は docs/02 のエンティティ名・項目名・列挙値を変更していない。
- 確定内容のとおり、docs/02 の変更は不要: 警告の設定値は論理上の「システム設定」として扱い docs/02 に追加しない（Q-09）、REVIEW.result は2値のまま（Q-14）、CHANGE_LOG の対象項目は §5.2 のまま（Q-13）、警告④の手動フラグは設けない（Q-08）。警告の確認済み状態は WARNING_ACK として反映済み（Q-11）。
- docs/02 §3.6a の「マスタへの値の追加は利用者が行える」は、PR-47 で作成者と管理者に具体化した。
- docs/04 の確認事項 Q-18〜Q-28 は全問「確定内容」で確定した。これに伴う docs/03 の更新は RR-01（Q-25）、PR-08・PR-33（Q-26）、§9.1 Q-11・§10.1 の確認済み操作（D-01）のみで、docs/02 の変更は不要。
- §9.1 Q-03、§9.2 Q-12 の「確定内容」欄を、確定内容（Q-03: PUBLISHED でも全項目編集可、Q-12: 作成直後のContentのみ削除可）に更新した（D-03・D-04 の解消）。§10.2 の確定の一覧からも Q-03・Q-12 を除いた。

