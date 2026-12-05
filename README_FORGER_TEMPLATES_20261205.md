# Forger 文書テンプレート正式配置 — 2026-12-05

## 配置と操作

- `defaults/`: 環境展開・初期化用。共通Action定義や初期設定は従来どおり。
- `templates/forger/`: 日常運用時の文書ひな形。
- `src/blog/`: 投稿実行資産。変更後もここを正本とする。
- Files/Expの既存コンテキストメニュー「新規作成」から「Forger 文書」または「Forger テンプレート」→「Qiita Article」を選択する。選択先の物理フォルダーに独立したJSONを生成し、既存のインラインファイル名変更処理を使う。同名時は連番を付ける。名前変更後に通常の方法でForgerを開く。
- `templates/forger` のJSONを動的に列挙。サブフォルダーはサブメニュー、末尾 ` Template` は表示名・新規ファイル名から省略する。標準 `Forger Document Template.json` は「Forger 文書」に対応し、サブメニューに重複表示しない。リンク、隠しファイル、空フォルダー、非JSONは対象外。
- テンプレート正本はコピー時に変更しない。標準の空文書は `title` が空のFront Matterのみで、Qiita Actionを持たない。Qiitaひな形は既存のプロパティ・本文をそのまま保持する。
- AI連携ZIPおよび更新/ポータブル配布ZIPに `templates` を追加し、旧 `defaults/forger` は配布しない。

## 旧ファイルの整理

差分ZIPの上書き展開では削除を実行できない。新テンプレートの存在を確認してから、旧 `defaults/forger/Qiita Article Template.json` を削除してよい。ただし、旧ファイルに独自編集があれば先に退避する。元の添付ZIP中の旧ファイルSHA-256は `75bff97422d87b7e60b43d9563ec4f64809610fef0cc123ba35d6ebc4aca0a60`。examplesやユーザー作成記事は自動削除しない。

## 文書タイトルとUI

- Markdown文書のタイトルはFront Matter `title` のみ。本文の `%title%` は従来の変数解決経路で利用する。旧JSONのトップレベルtitleからは補完しない。QiitaもFront Matterの文字列titleが必要。
- 新しいひな形にトップレベルtitleや専用タイトル欄を持たせない。旧文書のトップレベルtitleは保存時にもそのまま保持するが、通常の文書編集UIには表示しない。旧titleしかない文書は必要なときにFront Matterへ明示的に転記する。Git Commit等のロック可能な明示的フォーム入力は通常のデータ項目として維持する（専用タイトルレイアウトではない）。
- プレビュー/原文切替は既存のファイル名ヘッダー右側に移設。複数のMarkdownフィールドを持つViewDefのその他のフィールドは既存ツールバーを保持。
- プロパティ値をドラッグ選択→Ctrl+C、または右クリック→コピー。タグ/Actionチップも右クリックで実値をコピーする。Combo候補右クリック→コピーは共通ContextMenuを使用し、選択確定せずに候補一覧へ戻る。変数名は展開せず原文をコピー。通常のMarkdown記法は変更しない。

## 検証・制約

LinuxでPythonの関連テスト62件（22 subtestsを含む別表示）、既存3共通契約検査に成功。旧GUIリリーステスト1件は添付ソース内のファイル名が `_★release_FRBLaunch_GUI.ps1` であるのにテストが `_release_FRBLaunch_GUI.ps1` を参照するため失敗、今回の対象外として除外。Chromiumでプロパティ/Comboのコピー（Clipboard API模擬）、実ドラッグ選択、タイトル編集・変数再評価、固定フッター、保存/再読込、Git Commitサンプル、Action/画像の回帰テストを実施。Windowsネイティブメニュー、OSクリップボード実機、EXEビルド、実Qiita投稿は未検証。
