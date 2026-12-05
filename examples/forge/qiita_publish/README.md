# FRB Forger — Qiita 投稿実験 v0.1

## 目的と配置

既存の Forger の汎用 Action を使い、現在の編集内容を Qiita へ投稿する。Forger/Launch 本体は変更しない。Qiita CLI はトークン登録に使用するだけで、記事投稿には直接 REST API を使う。

ZIP のルートは `FRB_Launch/`。`F:\FRB_Apps\` 直下に展開すると `F:\FRB_Apps\FRB_Launch\examples\forge\qiita_publish\` に配置される。JSON・スクリプト・設定は同じフォルダーに置く。新しい記事はひな形 JSON を同じフォルダー内に別名でコピーして作成する（以前の記事からコピーする場合は `qiita_id` を必ず空にする）。別の場所へ移す場合は Action の script 相対パスを調整し、スクリプト一式・設定の位置も確認する。

## 初回：文字だけで実験

Windows PowerShell 5.1（Launch の Python Action と同じ `py -3` を使用）:

```powershell
cd F:\FRB_Apps\FRB_Launch\examples\forge\qiita_publish
py -3 -m pip install -r requirements.txt
py -3 -c "import yaml, markdown_it, tkinter; print('OK')"
py -3 publish.py --preview 'Qiita 投稿.json'
```

最後のコマンドはネットワークなし、投稿・アップロードなし。確認用本文を標準出力へ表示する。初回は GitHub の設定なしで文字のみの投稿ができる。

1. 既に成功した Qiita CLI の `npx qiita login` が保存した `$HOME\.config\qiita-cli\credentials.json` を使用する。既定プロファイルのみを読む。古い `QIITA_TOKEN` 環境変数は使用しない。以前画面・ログに出したトークンは無効化し、`read_qiita` / `write_qiita` を持つ新しいトークンで CLI のログインを行う。トークンをチャットや共有 ZIP に入れない。
2. Launch から `Qiita 投稿.json` を Forger で開く。保存してから投稿ボタンを押す（保存は推奨。既存 Action は未保存編集を含むスナップショットを渡す）。
3. Launch の既存スクリプト実行確認に続いて、投稿専用の確認画面が開く。アカウント、公開範囲、タイトル、画像ファイル、変換済み本文を確認してチェックを付け、投稿実行を押す。
4. `private: true` は限定共有。下書き・完全非公開ではない。ひな形は限定共有を初期値とする。`private: false` を明示すれば全体公開を選べる。
5. 投稿結果の `qiita_id` を本文ヘッダーの `qiita_id` に入力して保存する。次回の投稿は PATCH 更新となる。元JSONはスクリプトが書き換えない。上部の文書名とは独立に、Markdown Front Matter の title を投稿タイトルとして利用する。

## 画像を付ける前に：GitHub画像専用リポジトリ

1. GitHubで自分専用の **public** リポジトリ（例: `FRB_Images`）を作り、README などで初期コミットを作る。空リポジトリのままでは不可。既存ソースリポジトリとは分離する。
2. `publish_config.json` の `github.owner`、`repo`、`branch` を設定する。`YOUR_GITHUB_USER` を実ユーザー名へ変更。branch は main などの英数字・ドット・ハイフン・下線のみ対応。Qiita の認証ファイル場所が標準と異なる場合だけ `qiita_credentials` を設定する。設定にはトークンを書かない。
3. GitHub の fine-grained personal access token を作り、**画像専用リポジトリだけ**に Contents: Read and write を付与する。Metadata は GitHub が必要に応じて付与する。トークンは `FRB_IMAGE_GITHUB_TOKEN` 環境変数で渡す。以下の方法では PowerShell への入力は非表示。Windowsユーザー環境変数に保存する場合は、同一ユーザーから読み取り可能な秘密情報として扱うこと。不要になったら無効化する。

```powershell
$secret = Read-Host "GitHub image token" -AsSecureString
$token = [System.Net.NetworkCredential]::new("", $secret).Password
$env:FRB_IMAGE_GITHUB_TOKEN = $token
[Environment]::SetEnvironmentVariable("FRB_IMAGE_GITHUB_TOKEN", $token, "User")
Remove-Variable token, secret
```

Launch を完全終了し、新しい環境変数が継承された状態で起動する（必要なら同じ PowerShell から起動、または Windows 再ログイン）。設定確認は `Test-Path Env:FRB_IMAGE_GITHUB_TOKEN` のみで行い、値は表示しない。恒久化不要なら User の設定行は省き、同じ PowerShell から Launch を起動する。削除する場合は `Remove-Item Env:FRB_IMAGE_GITHUB_TOKEN -ErrorAction SilentlyContinue` と `[Environment]::SetEnvironmentVariable("FRB_IMAGE_GITHUB_TOKEN", $null, "User")`。

4. Forger で画像を貼り付け、保存。投稿ボタンを押すまで GitHub へのアップロードは行わない。画像は記事が限定共有でも **公開** される。個人情報・未公開資料・秘密情報がないことを必ず確認する。

## 画像収録の責務

- Forger の既存 `forger_image_roots.json` を読む。標準は `%LOCALAPPDATA%\FRBLaunch\UserConfig\forger_image_roots.json` を優先し、なければ `FRB_Launch/config/forger_image_roots.json`。別の実行環境は `publish_config.json` の `forger_image_config` に実際の設定ファイルの絶対パスを指定。
- `%image_root%/%image_storage_id%/xxx.png` と登録済み画像ルート内の絶対パス（空白を含む場合は `<...>` で囲む）を解決。`image_storage_id: "%title%"` の禁止文字正規化は既存 Forger と同じ考え方。ルート外は拒否。ローカル画像のパスは文書の実行環境プロパティとして追加保存しない。
- SHA-256 はファイルの全バイトを対象とする。内容が同じ画像は、名前・フォルダー・表示幅に関係なく `images/ab/cd/<64桁hash>.png` のような同じ場所に収録する。拡張子は実体のシグネチャから選択。異なる内容は別ファイル。PNG/JPEG/GIF/WebP、1ファイル10 MiBまで（初期制約）。
- GitHub Contents API の既存ファイルの Git blob SHA-1・サイズを確認し、既存URLの公開読み取りで SHA-256 が一致することを確認。新規収録にのみ PUT を使用し、既存の sha を指定した更新はしない。公開URLが一致しない場合は記事を投稿しない。
- 投稿スクリプトは実際に投稿する本文のローカル画像だけを対象にする。コードフェンス・コードスパン内の画像記法は変換しない。通常のWeb画像はアップロードせずURLを維持。`frb-width=320` は Qiita向け `<img width="320">` に変換する。本文の `%title%` などは投稿用本文内だけ展開。元画像・原文・独自ヘッダーは変更しない。
- 投稿確認後に画像を公開し、その後 Qiita へ送信。途中で失敗した場合も公開済み画像は自動削除しない。次回同じ内容なら再利用する。

## 既存 Action の契約・今回の制限

`view_def.actions[].script` は文書フォルダーからの相対パス。既存の Launch は `py.exe -3 publish.py input.json result.json` で実行し、Input は現在の編集内容を含むJSON、Result は `message` / `detail`。Forgerの既存 `FRB_PROGRESS` プロトコルで進捗通知する。本体は投稿先・Qiita・GitHubを知らない。`publish_target` はMarkdownのカスタムプロパティ。現在は qiita のみ。未対応値は実行前に拒否する。

現在の Action 契約は文書の実パス・任意引数・結果の自動書き戻しを公開していない。そのため `%file_path%` 等のシステム変数拡張は今回行わない。文書相対画像パスは未対応。既存のForger画像管理（登録済み画像ルート）でまず実験する。投稿用Markdownは普通のMarkdownを対象にする。独自Box/Row等とfrb-tableは変換未実装のため、通常Markdownに直す。複雑な画像リンク（参照式・一部エスケープ等）も初版は拒否する。Forgerのすべての表現を変換するものではない。実際のQiitaで画像の幅が反映されるかは実機実験で確認。

投稿履歴は `%LOCALAPPDATA%\FRBLaunch\ArticlePublisher\publish_receipts.sqlite3` に保存。同一アカウント・同一投稿内容の新規投稿が成功または結果不明の場合は、同じ内容で再POSTしない。本文を編集すると別キーとなるため、重複防止には `qiita_id` の入力が必要。ネットワーク切断等で結果不明の場合は、Qiita上で確認してから対応する。履歴を削除して盲目的に再投稿しない。更新は自分の記事のみ、公開→限定共有は拒否、確認後の更新日時の変更も検出する（APIの原子的な競合防止ではない）。全サービス共通の記事DBと全件収録は今回の対象外。閲覧数等の分析も行わない。

現在のスクリプト固有確認画面は Python tkinter を使用（既存のLaunch確認と二段階）。今後汎用Action側に内容別確認・書き戻しが追加されたら見直す。Windows実機のForger起動、実APIの画像アップロード・投稿・更新は未実施。テストはローカルおよび模擬APIで検証した。

## 検証

```powershell
py -3 -m unittest -v test_publish
```

15件のオフラインテスト。Forger実ソースの `composeDocument` / `prepareDocumentAction` でも、ひな形JSONのAction定義、未保存編集のスナップショット受け渡し、元ファイル不変を確認済み。

公式仕様:
- https://qiita.com/api/v2/docs
- https://github.com/increments/qiita-cli/blob/main/src/lib/config.ts
- https://docs.github.com/en/rest/repos/contents?apiVersion=2022-11-28
