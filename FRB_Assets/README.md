# FRB_Assets

共通資産の住居。運用上入口は必ずLaunchのため、Launch配下に置く。

構造: NameDictionary / view_definitions / dictionary / validation_types / property_definitions / event_definitions / exception_definitions / interface_contracts / guarantees / format_definitions / _rules_docs

資産は名前空間付きIDで呼ぶ（例 studio.format.integer）。利用側は物理パスを知らない。解決基盤が実場所を知り、下から上（文書内→アプリ固有→共通資産）へ解決する。

## 名前辞書と表示定義（2026-12-20）

- NameDictionary は名前・意味・責務を管理する。note は利用例などの任意の備考で、参照関係の正本ではない。
- 名前空間は JSON 内に明示し、ファイル名・物理配置から推測しない。同一名前空間のファイル分割を許容し、同一名前の重複定義は禁止する。
- view_definitions/person_view_definitions.json は common.person の各項目について、Grid と Editor の表示サイズ分類を管理する。
- view_definitions/size_definitions.json は ViewSizeDef の標準サイズ体系 common.view.size.standard の実寸を管理する。数値の単位は px。FULL はコンテナの利用可能な全幅（Editor では一行の全幅）を表し、固定数値ではない。
- ViewSizeDef と項目ごとの ViewDef を分離する。XS / S / M / L / FULL の実幅を変更しても、項目側の分類は変更しなくてよい。
- 名前辞書側にも DefType.ViewSizeDef と common.view.size.standard の意味・責務を登録した。

今回の ViewDef / ViewSizeDef は設計試作資産であり、実行基盤と接続済みではない。実寸は仮値。文書独自のサイズ体系の参照・優先順位および未指定時の標準サイズ分類算出基準は今後の設計対象とする。既存資産の承認状態は変更しない。
