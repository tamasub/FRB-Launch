# FRB Forger / 共通ダイアログ・Exp・ファイルパス

適用元: FRB_Apps_AI_components_20261129_163528_081052.zip。FRB_Apps 直下に差分ZIPを展開する。起動中のLaunch/Forgerを終了してから上書きする。ユーザーDataJSON、Git設定、既存の右クリックGit実装、ソート共通コアは変更しない。

## 共通ダイアログ利用契約（AI・実装者向け v0.2）

表示担当者は `src/message_dialog.py`。呼出側は意味を分けた sections を渡し、独自のQDialogを作らない。既存の `show_launch_notice` / `ask_remote_confirmation` と同じ入口、同じぐりぐり・キャンセル契約を使用する。従来の文字列呼出しも維持する。

```python
sections = [
    {"type": "field", "caption": "リポジトリ", "value": "FRB Launch", "emphasis": True},
    {"type": "field", "caption": "コミットメッセージ", "value": "共通ダイアログ対応"},
    {"type": "list", "caption": "変更対象", "items": [" M src/app.py", " M src/expanded_view.py"]},
    {"type": "warning", "value": "未追跡ファイルも対象です。"},
    {"type": "details", "caption": "詳細情報", "value": "実行ファイルなど"},
]
answer = launcher.ask_remote_confirmation(
    "Git Commit — 実行確認", "実行しますか？", sections=sections,
    warning=True, yes_text="Git Commit", no_text="キャンセル", owner=owner,
)
# answer == QMessageBox.StandardButton.Yes のときだけ実行する
```

- `field`: caption/value は文字列。emphasis は任意の真偽値。項目と値を別に描画する。
- `list`: caption は文字列、items は文字列配列（全件）。件数は描画担当が算出し、一覧だけ高さを制限してスクロールする。任意の `tone: "warning"` で警告一覧にする（省略時または `normal` は通常一覧）。色・枠・余白は共通表示担当が決める。
- `details`: caption/value は文字列。初期状態は閉じる。クリックで開閉。
- `text` / `warning`: value は文字列。通常説明／警告。caption は指定しない。
- sections と informative/rich の混用不可。未対応type・不正な値・未知のプロパティは例外。定義・表示で任意HTMLを解釈しない。
- 通知は `launcher.show_launch_notice(QMessageBox.Icon.Information, title, message, sections=sections)`。アクションボタンは表示担当者が下部に固定する。画面が小さい場合や詳細展開時は全体の補助スクロールを許容する。
- 今回はGit Commit確認とファイル索引の状態、Forger一般スクリプト確認を移行。外部スクリプトから任意の対話ダイアログを開くAPIは今回追加していない。

## Exp

Files Exp は1列のナビゲーションツリー。ソート用ヘッダーを挿入せず、ネイティブヘッダーを非表示、1列をStretch。ソートは従来のフォルダー右クリックメニューと共通ソート状態を利用する。Files Listのヘッダー・ソートは維持。

## Forger `file-select`

DataJSON内のViewDefで `type: "file-select"` と指定した項目に適用する。現在の環境の USERPROFILE 配下の絶対パスを `%USERPROFILE%\\Downloads\\...` に圧縮する。既存データは開くと圧縮表示、選択直後も圧縮表示、保存時に圧縮値をJSONへ保存する。実行前のスナップショットでは実際の USERPROFILE に展開する。実行のみでは元のDataJSONを書き換えない。パス比較はWindowsでは大文字小文字非区別、セグメント境界を確認。別のユーザーやドライブ、通常の文章、未定義項目、ViewDefは変換しない。USERPROFILE未設定でトークンを実行しようとした場合はエラー。パス契約の実装は `FRB_Studio/components/generic_editor/file_path_contract.mjs`。

## 確認項目

1. Git Commit: リポジトリ名、コミット文、全変更候補の独立スクロール、詳細開閉、キャンセル初期選択。
2. 索引状態: 各状態・対象ルート・全ルート別状態・警告が分離表示されること。
3. Exp: 狭い幅・広い幅、埋込み/独立で文字領域が全幅を使用。Listの並び順・矢印を維持。
4. ZIP選択: %USERPROFILE%表示、保存/再読込、実行時のみ絶対パス。別のパスや日本語ファイルも確認。

Linuxでの検証: 対象Pythonテスト58 pass/5 skip、Node option_settings 28 pass/2 fail（軽量ZIPにNativeShell/NativeLaunchOptions.csがないことによる）。PySide6がないためQt描画テストは未実行。Windows実機で上記画面確認が必要。

## 2026-11-29 16:57版からの追加差分

- 共通ダイアログ: ライトテーマは淡緑の外側と白い情報カード・白い一覧。警告一覧は `tone: "warning"` で識別し淡い黄系、ダークテーマは対応する暗色。見出し・ラベル・値の濃さを共通担当が決める。連続 field は一枚のカードにまとめる。既存ボタン・結果・操作契約は変更しない。
- Keyboarder Ex Web: `createPopup(anchor, {width=520})` が配置・表示/非表示・画面端補正・外側クリック・Esc・破棄を担当する。`panel` に候補を描画し、内容更新後に `position()`、選択時に `close()`、フォーカスには `focus(element)` を使用する。`bindList` は既存の矢印操作を維持し、浮動パネル内では一覧だけをスクロールする。Forgerは候補取得と値の反映を担当。
- `keyboarder_ex_web.css` に浮動パネルの配色、候補枠線なし、最大高さ、選択色を集約。既存の別用途の bindList 呼出しは置換しない。
- Expected: 開閉・検索・候補移動・確定によって既存フォームの座標、ページ高さ、スクロール位置が変わらない。狭いドックでも表示が画面内に収まる。
- Chromium 実ブラウザで上記の座標比較、矢印移動、Esc、候補選択、狭幅ダーク、既存 Git 実行要求・保存を確認。対象 Python 18 pass / 4 skip、対象 Node 28 pass。Qt描画テストは PySide6 がないため未実行。Windows実機とぐりぐり操作は要確認。
- 適用元: FRB_Apps_AI_components_20261129_165721_483493.zip。起動中の Launch/Forger を終了してから FRB_Apps 直下に差分を上書きする。
