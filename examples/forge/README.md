# FRB Forge サンプル #1 — Git Commit (Draft 0.1)


既存のLaunch右クリック「Gitコミット」は削除・変更しない。Forgeで業務画面を組み立てる最初の開発環境向けサンプル。Launchを再ビルド・完全終了・再起動し、Files Exp/Listで `FRB_Launch/examples/forge/Git Commit.json` を開く。Studio NativeShellの再ビルド不要。Windows側の `py.exe -3` と Git が必要。ソースツリーの既存Git実装を利用するため、現時点では配布専用環境のサンプルとしては保証しない。

1. 初期ロックされたタイトル/本文を確認。ロック解除で編集できる。標準保存・Ctrl+Sが利用可能。
2. Keyboarder Ex Webの既存キーボード操作を利用したファイル選択からDownloadsのZIPを選ぶ。更新日時降順、拡張子絞り込み、検索、上下/Enter/右、Esc/左。初版はDownloads直下（最大2000件）のみ。QtのWindows既定ダウンロード先を使用。
3. コミット先を選ぶ。既存のGit設定（UserConfigのversion=2）から候補を読み、サンプル側にリポジトリパスを複製しない。設定変更後は文書を閉じて開き直す。
4. メッセージは空欄なら選択ZIPのファイル名。Git Commitで実行内容、スクリプトパス、Git変更候補を確認。ZIP展開・Pushなし。既存Gitのステージング規則（`include_untracked`）に従う。設定がtrueなら未追跡ファイルも対象。確認後に変更候補一覧と設定を再確認するが、Git操作全体の排他やファイル内容の固定は未保証。
5. 共通実行担当者がInput JSON/Result JSONを一時ディレクトリーに作成。元のJSONは自動保存しない。共通進捗担当者は右下に非モーダル表示、完了担当者は既存バルーンを表示、ログ管理担当者を再利用。完了後に一時ファイルを削除する。Forgeの実行は全画面で同時1件。Launchの無関係な操作は可能。既存のファイル操作用モーダル表示は変更しない。通知の重なりやWindowsの実フォーカスは実機確認が必要。

## ViewDef追加契約（Draft）

- `actions: [{id, caption, script, enabled?, show_progress?, show_completion?}]`。scriptはDataJSON所在ディレクトリーからの相対パスまたは絶対パス。未指定なら準備中（無効）。表示既定true、falseで抑止（失敗時もForge内ステータス・実行ログは保持）。保存はForge標準、`standard_actions.save.visible:false` または `enabled:false` はCtrl+Sと保存APIにも適用。
- `readOnly:true` と `lockable:true` で初期ロック・画面上の切り替えを可能にする。永久読取専用は `lockable` 未指定。ロックはUI誤操作防止であり権限管理ではない。
- `type:file-select`, `initial_directory:%Downloads%`, `filter:*.zip`。既存Webナビゲーションを再利用。任意フォルダー階層やフォルダー選択は未実装。
- `type:select`, `options_source:git_repositories` は信頼済みLaunchホスト提供の選択肢を解決する。既存のoptions定義も維持する。サンプル固有のGit実行前確認は `forge_action_host.py` から既存Git担当者に依頼。汎用の実行口は一つ。実行時は毎回明示確認。未信頼のJSON・スクリプトは実行しないこと（サンドボックスではない）。
- スクリプトの第1引数は現在の全DataJSONのUTF-8スナップショット、第2引数はResult JSONの出力先。既存の `FRB_PROGRESS` 標準出力契約を利用する。元データ・外部ViewDefの更新検知は既存revision契約を利用。

## 検証

- Python関連49 PASS（一時リポジトリへの実コミット含む）、Node関連26 PASS、Chromium/実Nodeサーバーのブラウザー試験1 PASS（ローカルHTTP制限のため既存試験同様にHTTPブリッジで資産を読込）。共通契約3検査PASS。
- 旧Gitテスト8 FAILは未変更版でも同じ。軽量ZIPにないNativeShellファイルを必要とするNodeテスト2件は対象外。Windowsの実EXE・Qt・PowerShell/BATは未検証。
