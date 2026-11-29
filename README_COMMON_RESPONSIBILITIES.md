# FRB 共通担当者整備 v0.1 — 2026-11-29

基準: FRB_Apps_AI_components_20261129_135810_508984.zip

## Context / Orientation

同じ承認・指摘を二度させない。既存の Launch / 将来の Forge が同じ責務を利用する。新しい業務ボタンを実装する前に、既存担当者の能力を整備する。

## Accountability / Restrictions

| 担当者 | 共通入口 | 保証する世界 |
| --- | --- | --- |
| ログ管理 | `log_manager.append_text`, `append_json`, `rotating_handler`, `capture_run`, `prune_matching` | UTF-8 記録、既存形式の維持、ローテーション、対象限定の保存管理 |
| 実行 | `process_runner`, `script_execution.execute_script/execute_action` | 既存の隠しコンソール方針、引数、終了コード、結果取得 |
| 途中経過 | `processing_display().run_reported` | MESSAGE/PROGRESS を GUI スレッドで描画し、終了・例外で解除。既存 CURSOR も維持 |
| 完了通知 | `CompletionPresenter.notify` | 既存バルーンを閉じるまで保持、結果のキュー、ログ表示・コピー |
| ダイアログ | 既存 Launch 共通入口 | ぐりぐり・確認・警告の既存契約。新規実装しない |

利用側で同じ責務を再実装しない。`scripts/check_common_responsibilities.py` で既知の直接呼び出しを検査する。既存の GUI 起動、外部ウィンドウ、アップデータ、開発ツール、QProcess 等の異なる実行目的は、既存式と個数を明示して例外扱い。静的検査は意味的な完全保証ではない。従来のダイアログ・コンテキストメニュー検査と合わせ、通常ZIP・軽量ZIP・Windowsビルドの入口で実行する。

## 実行用インターフェース（初期契約）

信頼済みホストから `ScriptCompletionController.run_action(script_path, input_path, result_path, parent=..., source='FRB Forge')` を GUI スレッドで呼ぶ。同じコントローラーを利用すること。未信頼の ViewDef や JavaScript から直接呼ばない。認可済みスクリプトと専用の実行ディレクトリーはホストが用意する。Input は既存ファイル、Result は未作成パスを要求する。元 DataJSON の保存や自動書き換えは行わない。スナップショット生成、ViewDef ボタン、信頼判定、JS/Qt 接続は次の Forge 実装範囲。

- 第1引数: Input JSON の絶対パス。
- 第2引数: Result JSON の絶対パス。
- PS1/BAT/CMD/Python/Node.js/EXE のコマンド生成。既存 Launch 右クリック対象は変更しない。
- Result JSON は任意、UTF-8、最大1MiB。出力が無ければ終了コードのみで通知。存在して形式が不正な場合は失敗（元の終了コードも保持）。
- 終了コード 0 は正常、それ以外は異常。起動・結果取得エラーは失敗。`message` と `detail` は文字列。
- 途中経過は UTF-8 の標準出力1行に `FRB_PROGRESS ` プレフィックスと JSON オブジェクト。改行・flush を行うこと。通常出力や無効通知も元のバイト列のままログに残す。

例:

```text
FRB_PROGRESS {"type":"MESSAGE","message":"読込中"}
FRB_PROGRESS {"type":"PROGRESS","message":"集計中","current":2,"total":5}
```

```json
{"message":"処理完了","detail":"5件処理しました"}
```

開始時は既存 MESSAGE、通知に応じて MESSAGE/PROGRESS を切り替える。高速な通知は最新値を描画する（全件描画を保証しない）。通知がなくても完了時に表示解除する。

## ログ方針

既存の日時形式・JSONL・生出力を尊重。first_hand_trace に日時フィールドを追加。記録/ローテーション/削除の実装を log_manager に寄せる。既存の Wi-Fi/Audio の件数・最小経過時間の設定は維持。`ScriptRunLogs` の生成形式に一致する古いファイルだけ、新しい実行時に削除する。既定は30日（仮決定、`config/log_retention_options.json` の `script_run_retention_days` で変更可能）。`enabled:false` ではこの期限削除を停止。現在の Launch プロセスで生成したログはセッション中保持し、バルーンやログウィンドウから参照できるようにする。対象外ファイルは削除しない。従来のサイズローテーションは継続。

ログの同期は同一プロセス内。異なるプロセス間の排他、外部 PowerShell の独自 Transcript、Studio Node/JS のログ、アップデータのファイル単位の保存期限は未統合。旧 PowerShell ビルド完了バルーンも対象外。すべてのアプリを通した一つの実装にするには別途接続設計が必要。

## TestPattern / Expected

`tests/test_common_responsibilities_20261129.py` に追加。通常・日本語・ローテーション・JSONL同時書込・期限削除と保護・設定無効・実子プロセス往復・異常結果・不正通知・引数・共通契約違反・途中経過解除・完了通知接続。

既存回帰試験を含め 139 PASS、2 FAIL（基準ZIPにも同じFAIL）、2 SKIP。FAIL は Sakura の旧ソース断片 `EXISTING_SELECTION` の期待と、無効化された Shuriken 診断フラグのテスト。SKIP は Windows実BAT と PySide6 Qt 描画。別途、正しいUnicodeファイル名で展開し直したソースで通常・軽量ZIP生成成功。Windows実機・EXEビルドは未検証。今回の変更に Studio 側のファイルはない。

## 適用

FRB_Apps 配下へ差分ZIPを展開し、Launchを再ビルド、完全終了、再起動。過去のログを保管したい場合は初回実行前に保存日数を調整すること。
