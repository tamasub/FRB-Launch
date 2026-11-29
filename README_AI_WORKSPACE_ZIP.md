# FRB Apps — AI開発共有用ZIP

既存の全体バックアップ・配布用ZIPとは別に、LaunchとStudioの関連ソースを一回で共有する。

## 起動

`F:\FRB_Apps\FRB_Launch\_make_frb_apps_ai_zip.bat` を起動する。
Launchと同じ `.venv\Scripts\python.exe` があれば利用し、なければ `py -3` を利用する。
Python標準ライブラリだけで生成できる。アプリの再ビルドは不要。

出力: `FRB_Launch\app_zip\FRB_Apps_AI_components_YYYYMMDD_HHMMSS_ffffff.zip`
成功時は出力フォルダーを開く。失敗時はコンソールを保持する。
ZIP内部は `FRB_Launch/` と `FRB_Studio/` の相対パス、および `AI_WORKSPACE_MANIFEST.json`。

## 対象を切り替える

PowerShellでLaunchルートから:

```powershell
# 通常: コンポーネント開発・Launch接続
.\_make_frb_apps_ai_zip.bat
# Studio本体の画面、NativeShell、テスト等まで必要な場合
.\_make_frb_apps_ai_zip.bat --studio-ui
# Mermaidライブラリ自体が検証に必要な場合のみ追加
.\_make_frb_apps_ai_zip.bat --with-mermaid
# Studioのソースが別の場所にある場合
.\_make_frb_apps_ai_zip.bat --studio-root "D:\FRB_Studio"
```

`--studio-ui` と `--with-mermaid` は併用可能。Studioルートの既定値はLaunchと同じ親フォルダーの `FRB_Studio`。インストール済みアプリや過去のZIPへ自動フォールバックしない。

## 対象範囲

- Launch: src, scripts, tests, defs, defaults, config, assets, examples, tools、ルート直下の開発用ファイル。大きな資料、旧バックアップ、ウィンドウ検査レポート、ユーザー設定、ビルド成果物等は除く。
- Studio: components 全体、defs、fielddefs、Option Settings、Change Core、関連テスト、検索・定義・差分関連JS、共通レジストリと主要開発ルール。CodeMirrorは含む。通常はNativeShell、その他のStudio画面、Mermaid本体を含めない。
- `--studio-ui`: Studioのwwwroot、NativeShell、tests、tools、SeleniumTaste、studio_overlays等の開発ソースを追加する。業務データ全体は追加しない。
- `--with-mermaid`: 現在の `wwwroot/js/lib/mermaid` を追加する。

選択範囲は `src/ai_workspace_zip.py` に一元定義する。今後、新しい依存ソースやルールの版を追加する際は、必要に応じて対象を更新する。

## 品質・制約

- 既存 `make_launch_zip.py` と同じダイアログ・コンテキストメニュー品質チェックを実行する。チェックの緩和は行わない。
- 主要ソースが欠けていた場合はエラーで停止する。欠けたまま成功としない。
- キャッシュ・ユーザー設定フォルダー・DB・ログ・アーカイブ・ビルド成果物を除外。シンボリックリンク、Windows reparse pointは追跡しない。
- ZIP内のファイル名と元ファイルのバイト列を保持。ZIPをCRC検証し、失敗時は不完全な生成物を削除する。元ソースの書き換えはしない。
- 既存の `_make_launch_zip.bat` とStudioのフルZIP生成は維持する。
- このZIPはAIへの開発資料共有用で、完全なバックアップや配布パッケージではない。全テスト実行に必要な追加データ・ライブラリを省く場合がある。
- フォルダー単位の除外は匿名化ではない。収録したconfig、defs、例、テスト、コード等に個人パスや機密情報が含まれる可能性があるので共有前に確認する。
