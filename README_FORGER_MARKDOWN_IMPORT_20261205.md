# Forger: Markdown取り込み・README HTML表示 v0.6

基準: FRB_Apps_AI_components_20261205_222818_365912.zip。差分ZIPをルートへ上書き展開。削除・個人設定の上書きは不要。

## 操作

1. Launchを再起動し、歯車 → オプション設定 → アプリ連携 → Markdown（.md）ファイルを開くアプリ → FRB Forger を選択して保存。
2. Launchを完全終了・再起動。Files Listの.mdをダブルクリック（Enterも共通経路）。未指定時は従来のObsidian。Obsidianの埋め込み設定はForger選択中に非表示になるだけで、保存値は保持。
3. Forger Document TemplateのbodyにUTF-8 Markdownをそのまま読み込む。読み込みだけではファイルを作らない。
4. 保存で同じディレクトリ・ベース名の.jsonを排他的に新規作成。元.mdは不変。同名JSONがある場合はエラーとして中止（別名保存UIは今回は追加しない）。既存JSONを別途開くことは可能。
5. 保存後の同じセッションは.jsonを保存対象とする。元.mdの再選択はそのセッションを表示する。タブを閉じれば別途取り込める。初回保存前のActionはサーバーで拒否する。

## README HTMLの最小対応

- 対応: 閉じたdiv（入れ子可）と単独imgブロック。h1–h6/p/br/strong/b/em/i/sub/sup/a/img、alignと画像のwidth/height。従来のdetails/dlを保持。
- 原文はMarkdown bodyに保持。描画時のみinert templateで解析し、新しい許可要素・属性を構築。script・イベント属性・危険URLなどを実行しない。
- 相対画像は既存の画像API（文書フォルダーと登録画像ルートの範囲）を使用。HTTP(S)の画像・Ctrl+クリックの外部リンクも既存契約に合わせる。相対リンクのローカルファイル起動、任意HTML、CSS、HTMLのGUI直接編集は対象外。
- 原文編集は既存のbounded source overlayを使用。切替時の幅・高さは変えない。長い原文は内部スクロール。従来の明示的な最大化操作は共通仕様のまま。

## 検証

- Python関連pytest 53件成功（設定・リリース・Workspace・第三列関連）。
- Node 21件中16件成功。残り5件は基準ZIPでも再現（editor_visibilityのテストスタブ不足1件、サンプル欠落4件）。Markdown取り込みの新規テスト2件は成功。
- Chromium＋実Nodeホスト：添付READMEを元に安全性確認タグを追加したテストで、HTML表示、相対画像（テスト用PNG）、原文編集の幅高さ保持、初回保存、以降のJSON保存、元.md不変を確認。既存ソース最大化の回帰スモークも成功。
- Windows実機（Qt WebEngine、実際のFiles Listからの起動・保存・タブ表示）は未検証。初回保存は同一ファイルシステム内でハードリンクによる排他公開を使用するため、ハードリンク非対応の保存先では安全に失敗する。外部画像の実通信は未検証。
