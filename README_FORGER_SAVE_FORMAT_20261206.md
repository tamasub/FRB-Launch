# FRB Forger — 保存形式選択 v0.9

基準: FRB_Apps_AI_components_20261205_235934_168427.zip

## 責務・仕様

- Ctrl+S / 保存は現在の拡張子を維持する。Markdownを開いてもJSONを自動生成しない。
- 保存ボタン横の⌄から Markdown形式（.md）またはForger形式（.json）を選択する。形式変更時は同一フォルダー・同じベース名のファイルを対象とする。名前を付けて保存は対象外。
- Markdown本文のない一般DataJSONやオプション設定は従来の保存のみ。
- 変換元は削除・更新しない。形式変更後は保存したファイルを現在の文書とし、通常保存もその形式になる。
- 通常のMarkdown、HTML原文は既存の標準Markdown出力で変換不要ならそのまま保持する。MarkdownのBOMを維持し、無変更時は書き込まない。
- 保存前に共通Markdown解析・標準出力を利用して既知の劣化を検知する。列幅/行高、色、セル別配置、入れ子・複数行の表、独自レイアウト、図、注記、JSON固有の追加項目等を通知する。注記は原文を保持するが他のビューアでは同じ表示にならない可能性を通知する。
- 劣化時の選択肢: Markdown形式で保存する / Forger形式で保存する / キャンセル。別形式の同名ファイルが既に存在する場合は上書き確認も行う。未承認では書き込まない。
- 承認は文書リビジョン、編集値、保存形式、対象パス、対象ファイルのハッシュ、警告内容に紐づける。外部更新時は再読み込みを求める。任意の保存先パスはHTTPから受け付けない。
- Markdown変換後は保存内容を再読込する。変換のない通常保存は既存の編集状態を維持する。

## 検証

- Node: document_core / object_viewdef_id / options_core / object_array / forge_action / options_server の35テスト成功。
- 実Nodeホスト + Chromium: forger_markdown_import_readme_smoke.py をLaunch READMEで実行。HTML描画・原文保持・検索・Markdown通常保存・同名保存キャンセル・リッチ表劣化警告・Forgerへの切替・Markdownへの再変換に成功。
- 実Nodeホスト + Chromium: markdown_save_smoke.py 成功。従来の設定、JSON/SQLite探索、編集内容の保存、データ原本保護を検証。
- Pythonの変更箇所は構文チェック済み。WindowsのQt/WebEngine実機とGitHub上の描画は未検証。完全な意味的Diffや全HTML/Markdown方言に対する互換性保証は対象外。
- 新規ファイル作成は従来どおりハードリンクによる排他的な公開方式。非対応ファイルシステムはエラーとなる。

旧 README_FORGER_MARKDOWN_IMPORT_20261205.md の初回JSON自動保存仕様は本仕様で置き換える。
