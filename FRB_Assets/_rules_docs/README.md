# rules_docs

ルール系統の資産置き場。他の資産フォルダと違うぞ、というアピールで
`rules_docs` と名付けた（2026-12-20、tamasub）。

## 3つのファイルの役割（2026-12-20 整理）

- `forger_constitution_doc.json` — **Forger憲法の文章**。Keyboarder Exで
  指定してForgerで開き、Markdownエディターでだらだらスクロールして読む。
  内容は今の憲法25条そのまま。承認表ではない。
  文書プロパティで `update_history: true` を宣言しており、保存すると
  末尾の更新履歴表（Date/User/Field/Before/After/Note）に共通方式で
  行が自動追加される。
- `forger_constitution.json` — **憲法資産（構造化正本）**。Logos憲法
  v0.2（25条）を FRB_Studio/data/json/00_rules から移行したもの。
  承認記録と資産側の更新履歴はここが持つ。旧住所は参照用に残す。
- `forger_constitution_approval.json` — **承認文書（承認操作専用）**。
  Keyboarder Exで指定してForgerで開く。承認トグル＋条文表＋更新履歴表。
  読む場所は憲法文章に移ったので、ここは承認する／取り消す操作だけの
  場所として残す。

役割が重なっていたのは「読む」部分だけだったので、承認文書と憲法資産は
消さずに残し、読む場所を憲法文章として分けた。AIは承認を付けない。

## 更新履歴の共通方式（第1弾）

Forger文書側に「更新履歴つけてね」申請があれば、みんな同じ方式で
保存時に履歴を追加する。

- 申請は文書プロパティ（front matter）: `update_history: true`
  （Property Gridのチェックボックスでも付け外しできる）。
  宣言が無ければ今まで通りの保存で、履歴は付かない。
- 履歴は本文末尾のMarkdown表。列は Date/User/Field/Before/After/Note。
  変更された項目ごとに1行。自動は記録までで、意味の判断は人間。
- Noteは任意の備考。文書プロパティ `update_note` に書いてあれば
  その保存の行に入る。変更理由の義務ではない。
- Userは文書プロパティ `author`、無ければOSユーザー名。
- 実行は保存ホスト側の共通モジュール
  `FRB_Studio/components/generic_editor/update_history.mjs`。
  Python共通モジュール `FRB_Launch/src/assets/json_update.py` と
  記録の形・要約・表の形式を共有する（資産JSONの更新はそちら）。

資産は `update_policy` で「この項目は更新してよい」と自分で宣言し、
更新は共通ルーチン（FRB_Launch/src/assets/json_update.py）が実行して
`update_history` に自動記録する。
