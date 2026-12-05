# FRB Forger — 宝箱からQiita記事リンク挿入 v0.4

## 適用と最短の使い方

1. Launchを終了し、差分ZIPを `FRB_Launch` と `FRB_Studio` が並ぶルートに上書き展開する（バックアップ推奨）。Launchを再起動する。
2. Forgerで記事を開く。関連記事を入れたい本文の空行で `/` を押す（右クリックでも可）。「宝箱から探索」→「Qiita記事一覧」を選ぶ。
3. タイトル・投稿日・更新日・閲覧数を表示する。初期表示は投稿日降順。列ヘッダーで昇順/降順を切り替え、行クリックで複数選択、超わがままサーチで絞り込む。
4. 「選択結果を挿入」で `- [%title%](%url%)` に展開したMarkdownをカーソル位置に一括挿入する。Ctrl+Zで一括取り消し可能。保存は既存のForger操作。

## 正式配置と個人の宝箱

参照順は次の2箇所のみ（毎回読み直す）。

1. `%LOCALAPPDATA%/FRBLaunch/UserData/frb_treasure_box.json`
2. `FRB_Launch/defaults/frb_treasure_box.json`

個人利用時は defaults のファイルを UserData に手動コピーし、Forgerで編集する。配布標準の URL には `YOUR_QIITA_USER_ID` を使用するため、実際のIDに変更するまでは通信を行わず案内を表示する。UserData が存在するが不正な場合はエラーを表示し、defaultsへ黙って切り替えない。自動コピー・自動移行・既存個人ファイルへの上書きは行わない。従来の `forger_treasure_box.json` パス設定は参照しない。

`/` と右クリックの両方から同一の「宝箱から探索」を選ぶ。文書側の「データソースを探索」は有効な JSON/SQLite の datasource が設定されている時にだけ表示する（宝箱未対応のホストでは従来どおり）。「ちょい掘り！」は維持する。

## 旧ファイルの整理（差分ZIP適用時に手動実施）

上書き展開では削除が反映されないため、旧テンプレート2ファイルをバックアップ後に templates/forger から取り除く。今回のZIPの `_archive` に基準ソースの旧ファイルも収録したが、ローカルで編集済みなら必ずそちらを優先保存する。

- `FRB_Launch/templates/forger/FRB Treasure Box Template.json`
- `FRB_Launch/templates/forger/FRB Treasure Box Explorer Template.json`

旧形式の回帰テストは `FRB_Studio/tests/option_settings/fixtures/frb_treasure_box_inline_legacy.json` を使用する。旧サンプル（examples）は実験履歴として維持する。

ログ: `%LOCALAPPDATA%/FRBLaunch/forge.log`。`treasure.box.loaded` の path で参照先、`treasure.qiita.request` / `response` / `complete` / `error` で通信先・認証有無・HTTPステータス・件数を確認できる。認証トークンや本文は記録しない。

## データソースの契約

```json
{
  "caption": "Qiita記事一覧",
  "url": "https://qiita.com/api/v2/users/YOUR_QIITA_USER_ID/items",
  "data_type": "qiita_articles",
  "columns": [
    {"field":"title","caption":"タイトル","width":600,"type":"text"},
    {"field":"created_at","caption":"投稿日・時刻","width":150,"type":"datetime"},
    {"field":"updated_at","caption":"更新日・時刻","width":150,"type":"datetime"},
    {"field":"page_views_count","caption":"閲覧数","width":80,"type":"number"}
  ],
  "sort": {"field":"created_at","direction":"desc"},
  "output_template": "- [%title%](%url%)"
}
```

同梱の編集用宝箱は独立した `view_defs` とObjectごとの `view_def_id` を利用する。列の編集も既存のobjectArray/Forgerの呼び出しへ委譲する。新規Object生成方式自体は前バージョンのまま。

- DataSource: 取得元・取得方式・列・初期ソート・出力テンプレートを保持。Qiitaレスポンス全フィールドを保持し、既存SmartSearchへ渡す。
- Data Explorer: 指定列のみ表示し、日時はJST表示・実時刻で比較、数値は数値比較、null/欠損は空欄・ソート末尾。検索・ソートしても選択を保持する。挿入順はその時点のソート順。初期ソート指定なしは取得順。UI操作で宝箱定義を変更しない。1回の挿入は最大500行。
- 取得アダプター: Nodeホスト経由の読み取り専用GET。100件ずつ取得して重複IDを除外。上限200ページ・64MB・60秒、超過時は中途半端な結果を返さずエラー。許可するURLは https://qiita.com/api/v2/users/<user>/items のみ、リダイレクト禁止。Qiita以外のdata_typeは今回未対応。
- 認証: 既存の投稿機能と同じQiita CLI既定アカウントのcredentials.jsonを参照する（既存blog_publish.jsonのqiita_credentials設定を優先）。認証情報なしなら匿名公開記事取得。トークンはホスト外へ出さない。閲覧数はAPIが返した場合だけ表示し、0と欠損を区別する。API側の権限や応答仕様に依存し、閲覧数取得を保証しない。
- Markdown挿入: `%field%` の置換と改行結合。出力テンプレートは文字列の生置換（Markdownエスケープを自動で行う仕様ではない）。本文が探索中に変更された場合は元の挿入契約に従い挿入しない。永続キャッシュなし。

## v0.4 検証結果

- Node: treasure_box_explorer / object_array / object_viewdef_id 10件成功。UserData優先、defaultsフォールバック、旧パス設定無視、再読込、不正JSON時のエラー、placeholder通信抑止、トークン非出力を確認。
- Chromium + 実Node: treasure_explorer、unified_menu_variable_layout、treasure_box、markdown_save の4スモーク成功。両入口から記事取得、旧メニュー非表示、既存JSON/SQLite探索、旧親子編集、検索、挿入、保存を確認。Qiita上流HTTPはモック。
- Launchテンプレート関連pytest 3件成功。Python構文検証成功。
- 実Qiita通信、WindowsのQt WebEngine実機・forge.logへの書込み、EXE再ビルドは未検証。数式MAXや入力支援は今回対象外。
