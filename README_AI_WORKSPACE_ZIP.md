# FRB Apps — AI開発共有用ZIP

既存の全体バックアップ・配布用ZIPとは別に、LaunchとStudioの関連ソースを一回で共有する。

2026-12-17: components版とStudio UI版の収録範囲を統合。通常起動だけでStudio本体の開発ソースも共有できる。成果物名は従来のcomponents版を維持する。

## 起動

`F:\FRB_Apps\FRB_Launch\_make_frb_apps_ai_zip.bat` を起動する。
Launchと同じ `.venv\Scripts\python.exe` があれば利用し、なければ `py -3` を利用する。
Python標準ライブラリだけで生成できる。アプリの再ビルドは不要。

出力: `FRB_Launch\app_zip\FRB_Apps_AI_components_YYYYMMDD_HHMMSS_ffffff.zip`
成功時は出力フォルダーを開く。失敗時はコンソールを保持する。
ZIP内部は `FRB_Launch/` と `FRB_Studio/` の相対パス、および `AI_WORKSPACE_MANIFEST.json`。

毎回このBAT一つでよい。従来の `--studio-ui` は互換性のため受け付けるが、指定の有無で収録範囲やファイル名は変わらない。

例外的にMermaidライブラリ自体が検証に必要な場合のみ `--with-mermaid` を指定する。Studioソースが異なる場所にある場合は `--studio-root "D:\FRB_Studio"` を指定する。Studioルートの既定値はLaunchと同じ親フォルダーの `FRB_Studio`。インストール済みアプリや過去のZIPへ自動フォールバックしない。

## 対象範囲

- Launch: src, scripts, tests, defs, defaults, templates, config, assets, FRB_Assets, examples, tools、ルート直下の開発用ファイル。
- FRB_Assets: NameDictionary、view_definitions、format_definitions、rules_docs等の共通資産を収録する。従来の除外規則は適用する。ZIPは従来どおりファイル単位の収録であり、空フォルダーのみは収録しない。
- Studio: components、container、defs、fielddefs、wwwroot、NativeShell、tests、tools、SeleniumTaste、studio_overlays、主要開発スクリプト、共通レジストリと主要開発ルール。
- CodeMirrorは含む。Mermaid本体のみ通常は除く（特に必要な場合は上記オプション）。
- bulk data、Markdown、ユーザー設定、wwwroot/data（公開用データ）、レポート、旧バックアップ、ビルド成果物などは含めない。共通レジストリと主要開発ルールは指定した正本を収録する。

選択範囲は `src/ai_workspace_zip.py` の `STUDIO_PATHS` に一元定義する。旧components/STUDIO_UIの別の一覧は持たない。

## 品質・制約

- 既存 `make_launch_zip.py` と同じダイアログ・コンテキストメニュー・共通責務品質チェックを実行する。チェックの緩和は行わない。
- 主要ソースが欠けていた場合はエラーで停止する。Studio UIの起点（wwwroot/index.html、NativeShell/Program.cs、NativeShell/NativeShellForm.cs）も必須とする。旧components ZIPだけを展開した不完全なStudioソースからは生成できない。
- キャッシュ・ユーザー設定フォルダー・DB・ログ・アーカイブ・ビルド成果物を除外。シンボリックリンク、Windows reparse pointは追跡しない。
- ZIP内のファイル名と元ファイルのバイト列を保持。ZIPをCRC検証し、失敗時は不完全な生成物を削除する。元ソースの書き換えはしない。
- 既存の `_make_launch_zip.bat` とStudioのフルZIP生成は維持する。
- このZIPはAIへの開発資料共有用で、完全なバックアップや配布パッケージではない。全テスト実行に必要な追加データ・ライブラリを省く場合がある。
- フォルダー単位の除外は匿名化ではない。収録したconfig、defs、例、テスト、コード等に個人パスや機密情報が含まれる可能性があるので共有前に確認する。

## 差分適用

基準: FRB_Apps_AI_components_20261217_203056_647602.zip。
FRB_Apps直下へ上書きする。BAT変更・削除対象なし。Studio側の変更なし。incident_file/phaseの指定がないため既存インシデントを推測して更新しない。

## 今回の検証結果・Foundation 028

- Python標準unittest 7件 PASS: 通常範囲と除外、旧指定との内容一致、Mermaid追加時の範囲、必須UIソース欠落時の停止、品質ゲート失敗時の生成なし、リンク除外、旧バックアップ、CLI呼び出しを確認。実ファイルを持つ合成ワークスペースによるテスト。`FRB_Launch` から `PYTHONPATH=src python -m unittest discover -s tests -p test_ai_workspace_zip.py -v`（PowerShellでは先に `$env:PYTHONPATH='src'`）。
- 添付Launchソースの実品質ゲート（ダイアログ、コンテキストメニュー、共通責務）3件 PASS。
- 添付ZIPは旧components範囲のためNativeShellとwwwroot/index.htmlが未収録。新しい必須条件で正しく生成を拒否し、不完全なZIPを生成しなかったことを確認した。Windows実機の完全ソースからの生成は未確認。
- JS/UI・業務処理・個別Executor・既存通常バックアップの変更なし。既存選択処理、除外、CRC検証、品質チェックを再利用。対象範囲の定義を1本化（旧 --studio-ui は互換指定としてのみ残す）。
- 変更製品コード2ファイルの物理行: 245 → 239（-6行、テストとREADMEを除く）。Family全体の有効Stepは未計測。人間承認は未実施。

## 2026-12-20 共通名前資産の収録追加

- Launch側の収録対象一覧に `FRB_Assets` を追加。通常バックアップ・品質ゲート・既存除外規則は変更なし。
- 合成テストで共通資産の収録・バイト一致・旧除外規則・ZIP CRCを確認。現地Windowsの実フォルダーによる生成は未確認。
- Python unittest 8件 PASS。19:39版のソース展開先に今回の試作JSON 3ファイルを配置し、実CLIの品質ゲート3件PASS、ZIP生成・実資産3ファイルのバイト一致・CRCを確認。
