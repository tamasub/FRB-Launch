# 内部CLI起動の共通責務 — 2026-11-28

基準: launch_app_20261128_143856.zip

## 協働における言語化コストの最小化 — 失敗事例 #2

人間の指摘: EXEのダブルクリック起動でDOS窓が2回出る現象が再発。共通化しておくべき勘所が外れている。

前回(11/27)は登録処理の内部CLIに共通関数を導入したが、他の同期CLI経路を対象外としたため、同じ意図が全体の制約になっていなかった。今回の有力な原因候補は Launcher.__init__ → effective_options_path(file_index / webview) → Node Option Composer の2経路。各UserConfigが存在する場合に直接 subprocess.run を呼んでいた。Windows上での原因確定は未実施。

## 責務・制約・Expected

- 内部同期CLIのWindowsコンソール非表示の判断は `src/process_runner.py` の `run_internal_process` / `_console_options` に集約する。機能ごとにフラグを個別指定しない。実行コマンド、入出力、文字コード、終了コード、タイムアウト、エラーの契約は変えない。
- Expected: EXE通常起動で不要なコンソール表示0回。両方のUser設定があれば両方を正常に合成する。内部CLIのエラーを成功と扱わない。
- 明示的なコンソール付きRun、ターミナル、開発用ビルドスクリプトは非表示の対象外。既存のGUIアプリ起動と非同期QProcessは今回の同期CLI共通化と別の実行方式であるため変更しない。非同期経路の実機非表示は未検証。

## 対応

既存共通関数にテスト用runner注入を追加し、Option Composer、Git、設定初期化のバックアップ、Obsidian CLI、クラウドリンク、Defenderの旧経路、Updaterのtasklistを接続。既存の登録Change Core経路も維持。機能ごとに別の非表示実装は作らない。

新規ASTテストでsrc内の直接の同期subprocess API参照・importを検出する。共通関数と明示的に除外した2本の開発ビルド用スクリプトのみ許容。動的呼出しや非同期QProcessまで完全に検出するものではない。

## 検証

- 新規3テストおよび前回8テスト: 11 PASS。
- 関連テスト: 90 PASS / 2 SKIP / 1 FAIL。FAILは既存 `test_context_is_declared_and_only_single_file_action` (KeyError: action_id)。元のcontext_menu_actions.pyでも同じFAILを確認。今回の対象外。SKIPはテストの環境条件による。
- Linux上で実施。Windowsフラグはモックで検証。実際のWindows EXEビルド、画面上のDOS窓表示回数、Qt非同期プロセスは未確認。

## 実機受入

1. Launchを完全終了し、既存のビルド手順で再ビルドする。
2. file_index / webviewの既存UserConfigを維持したままEXEを直接ダブルクリック。DOS窓0回と通常起動、両設定の反映を確認する。
3. ExplorerからのDrop登録・Git等の内部処理で不要なDOS窓が出ないこと、明示的なコンソール起動は表示されることを確認する。

ユーザー設定、バージョン、ビルド方法、QProcessやGUI起動の実装は変更しない。今回の修正を適用済みとするには実機受入が必要。
