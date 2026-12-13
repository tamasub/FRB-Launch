# FRB WebView (Python / Qt) — 2026-12-13

## Context / Restrictions

LogosでGrid Ctrl+Cが機能せず、宝箱では機能した。比較で私有ローカルページのClipboardReadWrite権限設定がLogosにないことを確認。実機の原因確定は受入後。共通GridのJS/CSSは変更しない。C# WebView2、QtネイティブGrid、Window全体の管理は対象外。

Python側の既存PyInstaller収集経路で利用できるよう `FRB_Launch/src/frb_webview` を正本とする。Qtを遅延importする。ホスト内に権限設定・View/Page/Profile生成を再実装しない。既存のカスタムPage/Viewの型、所有者、ナビゲーション、ダイアログ、タブ、ドッキング、サーバ寿命は保持する。

## Public contract

- `create_profile(parent)` — off-the-record。
- `create_profile(parent, name=..., root=...)` — 既存Browserの名前・data/cache・Cookie永続化を維持。
- `create_view(parent, profile=..., clipboard_origin=...)` — 新規Page。信頼済みURLまたは遅延取得関数を指定。http://127.0.0.1 の同一明示ポートに限定してClipboardReadWriteを許可する。他ポート、外部URL、起動前は拒否。Qt新旧APIを共通担当が扱う。指定省略時は従来のQt標準動作（外部Browserに自動許可しない）。
- `create_view(parent, page=existing, attach=...)` — 既存Pageの状態・権限を保って新しいViewに接続。attachはsetPageより前に実行する。重複するprofile/policy指定はエラー。
- `page_factory`, `page_owner`, `view_factory` — 既存のカスタム型・所有者を接続する。`zoom`は初期倍率（1.0=100%）。

移行先: logos_launch.py, option_settings_window.py（設定・宝箱・ちょい掘り・AirGrid・Forgerの単独View）、forger_workspace.py、launch_web_view.py（Browser）。

## Verification

Pythonコンパイル成功。対象pytest 105 PASS / 6 FAIL。6件は基準版でも同じ失敗（ダイアログの呼び出し数、倍率標準値、古いBrowser接続断片、new_tab引数の旧モック等）。既存倍率テストのViewモックに不足していたsetStyleSheet/theme_paletteを補って実際の初期倍率設定順を再検証した。AirGrid位置の独立smoke 3条件PASS。新規テストはQt相当のテストダブルによる権限・オリジン・新旧API・Profile・Page再接続・構造確認。実Qt/Windows、EXE再ビルド、実クリップボードは未検証。

## Apply / acceptance

前回Grid差分適用済みのFRB_Appsに上書き。Launchを完全終了し、ソース起動なら再起動、EXE起動なら通常のLaunch再ビルド後に再起動。既存データ、ViewDef、C#、Gridには変更なし。削除ファイルなし。

1. Logos検索・集計で行選択→Ctrl+C→メモ帳/Excel。
2. 宝箱・ちょい掘りでも同操作。
3. Forgerのドッキング/デスクトップ切替で編集状態・コピー保持。
4. Browserの既存ログイン、拡大率、タブ、ダウンロードを確認。

実機でLogosが直らない場合、共通WebViewのpermissionRequested到達とQt実行環境を診断する。個別Gridへのコピー実装は禁止。
