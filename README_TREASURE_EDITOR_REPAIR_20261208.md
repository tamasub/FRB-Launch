# 宝箱 Data Source 編集定義の修正 (2026-12-08)

前回の Treasure / QuickDive / ViewDef / FormatDef 差分に重ねて適用する。

- `data_type`: 既存の Generic Editor の `select` を使用。現行の探索ホストがサポートする `qiita_articles` / `sqlite_table` を選択できる。既存のその他の値は移行時に選択肢へ残すが、新たな探索アダプターを提供するものではない。
- `table` / `output_template`: `edit.required=false`。空文字を許容する。名称・URL・Data Type は従来どおり必須。
- 新規作成用の defaults だけでなく、既存の UserData 内のインライン ViewDef の修正が必要。

## 適用
1. Forger で宝箱の編集タブを閉じる（未保存内容は必要に応じて控えておく）。
2. 差分を FRB_Apps のルートに展開する。
3. `FRB_Launch/repair_treasure_box_editor.bat` を実行する。既定では `%LOCALAPPDATA%/FRBLaunch/UserData/frb_treasure_box.json` を対象にする。別の場所で管理している場合は引数にフルパスを指定する。
4. Forger で宝箱を開き直す。

既存の登録データ、他の ViewDef、テンプレート文字列は変更しない。移行前のバイト列は同じフォルダの日時付き `.bak` に保存。変更がなければファイルを書き換えない。ID レジストリ方式と旧 inline item_view_def 方式に対応。アプリが使用する Python 環境（.venv または py -3）が必要。

## 検証
`node --test FRB_Studio/tests/option_settings/treasure_editor_repair.test.mjs FRB_Studio/tests/option_settings/treasure_box_explorer.test.mjs FRB_Studio/tests/option_settings/action_rules.test.mjs` : 8/8 PASS (Linux, Node 22, Python 3.13)。
両方式の旧定義を移行し、既存登録とバックアップが保持されること、空テンプレートで SQLite 登録を保存・再読込できること、再実行が無変更になることを確認。
Windows Qt/Forger 実機 GUI は未検証。ユーザーの実際の JSON は未提供のため、直接書換えは行っていない。
