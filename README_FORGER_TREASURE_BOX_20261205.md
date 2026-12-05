# FRB Treasure Box — Forger 親子呼び出し実験 v0.1

> 歴史資料。現行の正式配置・運用は `README_FORGER_TREASURE_EXPLORER_20261205.md` を参照。旧テンプレートは廃止され、回帰テスト用のJSONは `FRB_Studio/tests/option_settings/fixtures/frb_treasure_box_inline_legacy.json` に移動した。

## 適用・操作
- 差分ZIPを `FRB_Launch` と `FRB_Studio` が並ぶルートに上書き展開する（既存ファイルはバックアップ推奨）。
- Launchを再起動し、Files/Expの任意フォルダーの「新規作成」→「Forger テンプレート」→「FRB Treasure Box」を選ぶ。生成したJSONをForgerで開く。直接テンプレートを開くのではなくコピーを編集する。
- 初期データはQiita記事一覧1件。新規追加・編集（行ダブルクリック可）・削除・上下移動・保存・再読込を行える。削除も親の保存までディスクへ反映しない。

## 能力の契約
- `type: objectArray` はオブジェクト配列を描画する読み取り用グリッド。直接セル編集は行わない。
- `columns` は表示定義、`new_item` は新規入力、`item_view_def` は呼び出す同じGeneric Editorへの定義。行編集時には既存Objectのコピーを渡す。
- 子ForgerのOKで新しいObjectを親へ返す。Cancel/Escで破棄する。親の保存までファイルを更新しない。未定義の既存プロパティを保持する。
- 子Forgerでも `objectArray` を使用可能。子の深さは暫定で最大6（親を含め最大7階層）。子で使用できる型は text/boolean/select/number/stringArray/objectArray。子でのMarkdown/画像/Action/ファイル選択/読み取り専用・ロック等は今回対象外。
- 子画面表示中は保存ブリッジが最前面の子のOKとして動作し、親のファイル保存はしない。親を閉じる・再読込・Action実行は子の終了まで抑止する。
- Treasure Boxは独立したDataJSONであり、文書ヘッダーには追加しない。保存場所はユーザーが選ぶ。共通宝箱の場所の設定、Qiita等への通信、`/` からのデータ探索・選択・テンプレート変換・挿入は次の段階。APIへのアクセスは今回実行していない。

## 検証
- Chromium + Nodeホスト: 親・子・孫・ひ孫の4階層でCancel/OK、順次Object返却、親保存のみディスク更新、必須入力、行追加・編集・順序・削除・再読込、既存未知項目保持を確認。孫・ひ孫はテスト用ViewDefの追加のみで実現し、配布する宝箱は親子2階層に留める。
- Node: object_array.test.mjs 3件成功。関連option_settings一式は33/36成功、失敗3件は添付の未改修ソースでも同じ（DOMテストスタブにaddEventListenerなし、NativeShellのNativeLaunchOptions.cs欠落2件）。
- Launchテンプレート関連pytest 3件成功。
- Windowsの実機・WebView2・EXE再ビルド・実Qiita API通信は未検証。

```sh
node --test FRB_Studio/tests/option_settings/object_array.test.mjs
CHROMIUM_PATH=/usr/bin/chromium python FRB_Studio/components/generic_editor/tests/forger_treasure_box_smoke.py
```
