# FRB Forger — Blog Action 正式運用

## 配置

- `src/blog/`: 唯一の投稿実装。Python依存は requirements.txt。
- `defaults/forger_actions.json`: 信頼済み共通Action定義（実行パス、事前確認、キャプション、追加プロパティ）。
- `templates/forger/Qiita Article Template.json`: 新規記事ひな形。コピーして任意の場所へ保存する。
- `config/blog_publish.json`: 開発環境の設定。配布用標準設定は `defaults/blog_publish.json`（リポジトリパス未設定）。ユーザー設定 `LOCALAPPDATA/FRBLaunch/UserConfig/blog_publish.json` があれば優先。
- `tests/blog/`: 投稿・Gitテスト。

## 初回設定（重要）

1. LaunchとForgerを終了し、差分ZIPをFRB_Appsルートへ展開する。
2. `F:\FRB\.gitignore` に `/FRB_Images/` を追加する（同等の除外規則があれば不要）。未公開のハッシュ画像を通常のCommit・Pushに含めないための設定。既存追跡済み画像は引き続き追跡される。投稿処理だけが承認対象の画像を `git add -f -- <対象>` で追加する。無関係な未公開ハッシュ画像を通常同期候補に検出した場合は停止する。既存のGit設定・履歴・画像はインストール時に変更しない。
3. `git -C F:\FRB check-ignore --no-index -- FRB_Images/ab/cd/test.png` で除外を確認する。
4. 必要なら `py -3 -m pip install -r F:\FRB_Apps\FRB_Launch\src\blog\requirements.txt`。Qiita CLIの既存認証、Git認証を使用。専用GitHubトークン不要。
5. 画像ルート設定の `images_Root_FRB_Images` が `F:/FRB/FRB_Images` を指すことを確認する。変更された環境ならプロパティのComboで選択する。
6. Launchを再起動する。新規文書はひな形をコピーして開き、タイトル・タグ・本文を設定する。限定共有が初期値。

## 既存記事

保存して閉じ、次を1文書ずつ実行する。旧本文、ID、画像リンク、他のActionを保持し、`actions: ["qiita.publish"]` とhashモードを追加する。バックアップ `.before-production.bak` を作成。既存画像の自動移動・削除はしない。

```powershell
py -3 F:\FRB_Apps\FRB_Launch\src\blog\upgrade_document.py "F:\FRB_Apps\FRB_Launch\examples\forge\qiita_publish\Qiita 投稿.json"
```

実験フォルダーの旧Pythonファイルは互換入口に置き換わる。実装は正式位置のみ。旧設定・旧ひな形・執筆データは削除しない。既存文書の移行後は、不要な実験資産を手動で整理できる。

## 動作と制約

- 文書には `actions` のIDだけを保持。登録済みActionを選ぶとボタンが表示され、IDが入れば記事更新へ切り替わる。未登録Actionは実行しない。旧ViewDef内Actionは互換維持。
- `hash` モードでは貼り付け時に保存PNGのSHA-256から2階層の収録先を決定する。既存の同じ実体を再利用し、画像そのものは変更しない。旧folderモードと旧リンクは維持する。
- 投稿時は共通確認を一度だけ行う。承認された通常Git変更と参照画像を同期し、画像取得確認後にQiitaへ投稿。リモートが先行する場合、承認後の変更、既存画像の破損・未参照公開画像の削除等は中止。記事が限定共有でもGitHubへ同期した画像は公開される。
- 単一画像実体の消失は、同一内容がGit HEADにあれば復元できる。未公開で他に実体が存在しない画像は再生成できないため、再貼り付けまたはバックアップが必要。
- 投稿成功時は `qiita_id` が編集中文書へ反映される。保存して確定する。
- タグ候補取得、画像のゴミ掃除、旧画像の一括移行は対象外。Web側の選択UIは既存Smart Search Comboを再利用。投稿実行・承認は従来通りLaunchホストとローカルPython/Gitを必要とする。

## テスト

```powershell
py -3 F:\FRB_Apps\FRB_Launch\tests\blog\test_publish.py
```
