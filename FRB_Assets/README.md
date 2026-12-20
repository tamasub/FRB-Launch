# FRB_Assets

共通資産の住居。運用上入口は必ずLaunchのため、Launch配下に置く。

構造: dictionary / validation_types / property_definitions / event_definitions / exception_definitions / interface_contracts / guarantees / format_definitions

資産は名前空間付きIDで呼ぶ（例 studio.format.integer）。利用側は物理パスを知らない。解決基盤が実場所を知り、下から上（文書内→アプリ固有→共通資産）へ解決する。
