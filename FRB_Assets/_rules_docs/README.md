# _rules_docs

ルール系統の資産置き場。他の資産フォルダと違うぞ、というアピールで
`rules_docs` と名付け（2026-12-20、tamasub）、後に `_rules_docs` に
改名した。

## ファイルの役割

- `forger_constitution_doc.json` — **Forger憲法の正本**。Keyboarder Exで
  指定してForgerで開き、Markdownエディターでだらだらスクロールして読む
  文章。現在28条。冒頭に承認欄トグル（承認／未承認）が埋め込まれており、
  読む場所と承認する場所はこの文書に一本化されている。
  文書プロパティで `update_history: true` を宣言しており、保存すると
  末尾の更新履歴表（Date/User/Field/Before/After/Note）に共通方式で
  行が自動追加される。改定したら承認は解除され、人間の再承認を待つ。
  AIは承認を付けない。
- `README.md` — このファイル。置き場の説明。

以前ここにあった憲法資産 `forger_constitution.json`（構造化JSON）と
承認文書 `forger_constitution_approval.json`（承認操作専用）は削除済み。
役割は憲法文書に統合されたので、再生成しないこと。

旧正本 `FRB_Studio/data/json/00_rules/frb_logos_constitution_data_v0_2.json`
（25条）は参考資料であり、正本ではない。条文や承認状態が食い違う場合は
この文書（28条）が正しい。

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
