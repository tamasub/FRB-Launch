# Forger — 横からつまめ原則（v0.2）

## 目的・適用
Studioで既に行っているDataとViewDefの関係を、Object単位へ広げる。既存の親子ForgerとObject返却の責務は変えない。
差分ZIPを `FRB_Launch` と `FRB_Studio` が並ぶルートに展開して、Launchを再起動する。`FRB_Launch/examples/FRBTreasureBoxGreatGrandchild_横からつまめ.json` をコピーし、LaunchからForgerで開く。既存の宝箱テンプレートと旧ひ孫サンプルは変更していない。

## 契約
- `view_def_id` は対象Object自身のViewDefを選ぶID。文書ルートの `view_defs` はIDをキーとする平坦な定義集合。今回のID解決範囲は同一文書内であり、ファイル横断の共有カタログは対象外。
- 各ViewDefは自身の編集項目と、直下の配列の一覧表示（`columns`）のみを定義すればよい。子の詳細編集ViewDefを埋め込む必要はない。配列内の各Objectが異なるIDを持ってもよく、同一IDを異なる階層で再利用できる。
- IDを利用する文書では、明示されたIDが不正・未登録ならエラー。IDのない行は従来の `item_view_def` があるときだけ従来方式で解決する。新方式のみの配列では各行にIDが必要。IDはローカルな辞書キーであってパスやコードではない。
- 新規Object生成方式は今回対象外。既存 `new_item` の契約を維持する。新サンプルは `new_item` を定義せず新規追加ボタンを無効化（既存行の編集・削除・並べ替えは従来通り）。新しいテンプレート形式やID選択UIは導入しない。
- OKでObjectを親へ返す。Cancelは破棄。最上位で保存するまでディスクは更新しない。サーバ側も同じID解決を使用し、実際のデータの深さに沿って検証。従来の呼び出し上限（子6、親込み7階層）を維持。定義や無関係の項目を保存時に保持する。旧inline/external ViewDefと旧item_view_def方式を維持。

## 検証結果
- Node option_settings関連40件中37成功。追加4件は全成功（4階層、同一IDの別階層再利用、異種ID混在、不正・未登録ID/型/必須/深度検証、定義の変更と保存整合性）。残り3件は添付の改修前でも同じ失敗（DOMスタブのaddEventListener欠落1件、NativeLaunchOptions.cs欠落2件）。
- Chromium + Node実ホスト: ID方式の5階層、異種ID・同一ID再利用、Cancel/OK、親保存だけでファイル更新、再読込を確認。従来の4階層の追加・編集・Cancel/OK・削除・順序変更・保存・再読込も成功。
- Launchのルーティング/テンプレートpytest 8件成功。Windows/WebView2実機、EXE再ビルド、Qiita APIは未検証。

```sh
node --test FRB_Studio/tests/option_settings/object_viewdef_id.test.mjs
CHROMIUM_PATH=/usr/bin/chromium FRB_ID_REFERENCE=1 python FRB_Studio/components/generic_editor/tests/forger_treasure_box_smoke.py
CHROMIUM_PATH=/usr/bin/chromium python FRB_Studio/components/generic_editor/tests/forger_treasure_box_smoke.py
python -m pytest -q FRB_Launch/tests/test_generic_editor_document_route.py FRB_Launch/tests/test_forger_templates_20261205.py
```
