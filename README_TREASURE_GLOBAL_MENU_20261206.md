# 宝箱から探索 — 起動入口追加 / 2026-12-06

元資材: FRB_Apps_AI_components_20261206_200951_299147.zip

## 変更
- Files ListのLaunch JSON仮想フォルダー／項目コンテキストメニュー: 「宝箱から探索」を登録・編集アクションの前に追加。既存の列ナビゲーションはそのまま。
- Ctrl+MenuのLaunchアクションメニュー: 「設定を表示」の次に「宝箱から探索」を追加。Files以外でも起動可能。
- 両入口は同じ `execute_launch_action('treasure_explore')` から既存 `open_treasure_explorer()` を呼ぶ。実フォルダー右クリックの起動経路も維持。
- 既存ホストのフォルダー引数はモード起動時の契約。仮想フォルダー等の入口では `LAUNCH_HOME` を利用する。探索先の絞り込みには使わない。
- Studio側・探索UI・検索Core・SQLite・既存UserDataは無変更。

## 適用
差分ZIPを F:\FRB_Apps に展開し、Launchを再起動（exe運用では既存の手順で再ビルド）。
別添 frb_treasure_box_GA追加.json は提供されたUserDataの定義をもとにGA探索先1件のみ追加したもの。既存3件とview_defsは維持。現行ファイルをバックアップし、frb_treasure_box.json に改名して %LOCALAPPDATA%\FRBLaunch\UserData へ配置する。ソースZIPにはUserDataを含めない。

## 確認
- 新規入口・既存フォルダー入口・Ctrl+Menu・ポップアップ寿命の対象テスト18件PASS。
- 広めの関連回帰テスト29件中25件PASS、4件FAIL。元資材のapp.pyに戻して同一テストを再実行し、同じ4件がFAILすることを確認。対象: test_launch_virtual_multi_context_guard_20261118.py 2件（古いモック）、test_files_column_context_common_20261112.py 1件（close_menu_tree未定義）、test_files_blank_context_unified_20261112.py 1件（旧呼び出し形式の文字列検証）。今回の範囲外として変更しない。
- GA探索先の列名はPhase1取得定義と照合済み。既存3件・view_defsの完全一致を検証。
- WindowsネイティブGUI、exe、実DBへの接続は未検証。実機で2つの追加入口と既存フォルダー入口から宝箱を開けること、コピーとキャンセルの動作、GA一覧を確認する。

## 残課題
UserData内のデータソース設定とViewDefの混在を解消する。今回の入口追加・GA登録と分離し、既存個人設定の移行・参照優先順位・編集時の保存先も含めて別途設計する。集計Core/動的ViewDef/再帰探索は次フェーズ。
