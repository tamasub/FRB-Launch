# FRB Forger — 複数文書ワークスペース（2026-12-04）

## 目的・判断

FRB Launch で複数の記事を開き、文書を切り替えながら執筆する。
Qiita対抗Webサービスの将来仕様はまだ確定しない。単一文書編集コアと複数文書ワークスペースの責務を分離し、Web版にも必要なら同様の管理層を後から追加できるようにする。
関連記事・フッターの入力支援は将来候補。今回の実装対象外。

## 責務

- Launch `forger_workspace.py`: ファイル選択、パスによる重複排除、タブ、選択中の文書、文書単位の終了、全体の終了、Dock / Desktop、共通ダイアログ。
- `OptionSettingsWindow`: 既存の単一文書セッション（WebEngine Page / Profile / Nodeサーバー、保存、Native Action、AirGrid、文書別希望高さ）。
- Generic Editor: 1ページ・1文書の編集。Native側タブ表示フラグは見た目の切り替えのみ。未保存表示用の読み取り専用 `frbEditorTabState()` は編集確定・保存を発生させない。Webサービス側にタブの実装を持ち込まない。
- Dock/Desktop間を移動する際は、ページ・プロファイル・サーバーを再利用し、描画用WebEngineViewのみ作り直す。外部Windowは独立したトップレベルWindow。タブ切替だけでは描画面も作り直さない。

## 操作

- LaunchのFiles ListからForger対応DataJSONを開くとタブ追加。既に開いている同一パスは既存タブへ移動。
- ＋：ファイル選択（複数選択可）。Forger用ViewDefのあるJSONだけを開く。普通の `.md` ファイルのObsidianルートは変更しない。
- タブの●：未保存（短周期の状態取得）。×：その文書だけ閉じる。Ctrl+Tab / Ctrl+Shift+Tab：次/前のタブ。Ctrl+S：カレント文書のみ保存。
- Forgerが外部Windowにある間にLaunchから別の文書を開くと、外部Windowのタブに追加し、そのWindowを表示する。勝手にDockしない。
- 外出し・「FRB Launchへ戻す」：全タブをひとまとまりとして移動。従来通り戻し先のLaunch Files 3列表示が利用できることが条件。Classic等の場合はFiles 3列表示を開いて再試行。
- Forger全体の×は全タブの状態を事前確認。保存/処理中は閉じない。未保存・状態不明の文書を列挙して共通確認を1回行う。キャンセルの場合は保存済みのタブも含め閉じない。状態取得タイムアウトも保持する。
- タブの並べ替え、起動時の前回タブ一覧復元、ファイル新規作成、直接Markdownファイル編集、複数画面への分割、Webサービス実装は対象外。

## 検証（今回）

- Portable Python：既存50 + 新規17件（実際のメソッド本体をAST抽出し、Qt依存部分をMock）。選択、カレント保存、重複排除、全体移動でセッション保持、全体終了のキャンセル、個別終了、保存中/状態不明、外部タブ追加。
- Chromium + 実Nodeサーバー：2記事の独立したport/token・未保存状態、ページ切替前後のカーソル/スクロール/Undo履歴、片方だけの保存と別記事不変、Undo/Redo、単一文書モードの表示を確認。
- Windows Qt/WebEngineの実機描画・クリック・IME・ネイティブショートカットは環境制約で未検証。外部Windowの黒領域の再発有無は実機で確認する。`forge.log` に `workspace.desktop.surface` / `workspace.desktop.viewport` 診断を出力（URL/トークン/本文なし）。

## Windows実機チェック（テスト用コピーで実施）

1. ShowcaseのコピーA/BをFiles Listで開く。Forgerは1つ、2タブになる。Aを再度開いても3タブにならない。
2. A本文を編集してスクロール、B本文も編集。各タブの●を確認。Aに戻りスクロール位置・編集内容・Undo履歴が残ること。BでCtrl+S、Bだけ保存されAには●が残ること。
3. 全タブを外へ出す。黒い描画領域がないこと。タブ切替・スクロール・文字入力・保存ができること。外部表示中、LaunchからCを開くと同じ外部Windowのタブが増えること。
4. 「FRB Launchへ戻す」で3タブともDockすること。元の編集内容を保持すること。
5. Aの×で未保存確認、Cancelなら全タブ維持。再度×で破棄承認ならAだけ閉じる。Forger全体の×もCancelで全タブ維持。最後まで閉じたら新規起動できること。
6. 小さいWindowでも保存ボタンが見え、プロパティ・Mermaid・テーブル・AirGridが従来どおり操作可能なこと。

実装の正はソース。実機で未確認の事項をPASSとして扱わない。

## Forger 文書オープン性能計測（2026-12-19）

目的：性能改善の前に、文書オープンの遅い区間を事実で特定する。既存のオープン・保存・描画順序・キャッシュ方針は変更しない。Launchの既存 `forge.log` に同じ管理ログ機構で出力する。各新規文書セッションのログには共通の `open_id` を付与し、複数タブの記録を識別する。すでに開いているタブへの移動は新規オープン計測の対象外。

| event | 主な内容 |
|---|---|
| document.open | 既存の文書名、ネイティブアクション有無。以降 `elapsed_ms` はLaunchのオープン要求からの単調時計による累計 |
| web.view.created | profile_ms / view_ms（WebEngine ProfileとView/Page生成の同期所要時間） |
| web.process.start / started / error | Nodeプロセス起動要求・起動通知・起動エラー |
| web.server.ready | Nodeから起動完了通知を受けた時点 |
| web.navigation.start / web.page.loaded | WebEngineのナビゲーション開始・loadFinished通知 |
| web.startup.summary | Browser内部の初回オープン計測（下表）。success=0 なら途中までの計測 |
| web.startup.frame | 編集準備完了後、表示状態の場合の2回目のrequestAnimationFrame。実画面にピクセルが出た時刻の保証ではない |

`web.startup.summary.metrics` / `web.startup.frame.metrics` の時計はBrowserのPerformance API。ネイティブの `elapsed_ms` はログ受信時の累計なのでBrowserの時計と直接引き算しない。各時間はms。累計時間と区間時間、および内包される区間があるため全項目を単純加算しない。

| metric | 計測範囲 |
|---|---|
| module_ms | Browserナビゲーション基準からGeneric Editorモジュール実行開始まで（基礎HTML/CSS/JS等を含む） |
| catalog_ms / compose_ms / image_config_ms | カタログ・文書構成データ・画像設定の各API待ち（通信・JSON解釈込み） |
| assets_wait_ms | Markdown部品の準備待ち全体 |
| css_ms / css_count | Markdown用CSS並行ロード時間と件数 |
| js_ms / js_count / slowest_js_ms / slowest_js_index | Markdown用JS順次ロード時間と件数、最も長かった1件（ログの slowest_js は既存アセット一覧の相対URL） |
| assets_reused / mermaid_loaded / registry_ms | 部品再利用有無、Mermaidロード成否、アダプタ登録時間 |
| fields_build_ms / field_count | 表示対象フィールド生成全体と件数 |
| markdown_field_ms / markdown_fields / markdown_chars / markdown_lines | Markdownフィールド生成全体、フィールド数・UTF-16文字単位数・行数（合計） |
| markdown_mount_ms / markdown_bind_ms / markdown_mode_ms | Markdownコンポーネントのmount、command連結、初期モード設定 |
| markdown_parse_ms / markdown_paint_count / markdown_paint_ms | 初期同期paint内のブロック構造解析時間、実行回数、CodeMirror operation全体（解析時間を含む） |
| finalize_ms / ready_ms / finished_ms / success / visible_at_ready | フィールド生成後処理、編集準備完了時点、初回処理終了時点、成否、完了時表示状態 |
| frame_ms / visible | 表示中の編集準備完了後の描画機会（ログは別イベント） |

APIの計測はクライアント往復時間であり、ディスク読込単体の時間ではない。paintは同期処理だけで非同期画像・Mermaid・OS描画完了等は保証しない。キャッシュ利用・対象なし・途中失敗の場合に項目が未出力でも0とは扱わない。ログの送信は待たず、失敗しても既存編集操作へ影響させない。本文やトークン等を新規計測することはなく、送信は認証済みLoopback内で4000バイト程度の数値メタデータ（上限4096 bytes）、各イベント1回に限定する。既存ログ保持設定はそのまま。

### 実機計測方法
1. Launchを再起動。小さいMD・遅いMD・Forger JSONそれぞれを、新規タブとして開く。
2. 各文書で閉じて開く操作を3〜5回。Forger全体を閉じた初回と、別タブが開いている状態での追加も区別する。
3. `forge.log` を回収する。同じ `open_id` のイベントを合わせ、Native累計とBrowser区間時間から遅い処理を絞り込む。

### 検証（2026-12-19差分）
- Node Option Settings関連：59件中58件成功（新規の診断API/アセット順序・再利用2件とも成功）。既存 editor_visibility の1件は原本でも同じ `root.addEventListener is not a function` で失敗。
- Portable Python：実メソッドAST抽出の既存テスト+受信計測テスト計19ケース成功。pytest未導入のためテスト関数を直接実行。
- Browser smoke：既存の複数タブ・保存テストに初回ログ検証を追加。Chromium未導入のため未実行。Windows Qt/WebEngine実機も未確認。
- 今回のZIPにはインシデントデータ/対象IDの指定がないため、インシデント登録は行わず本READMEに記録する。
