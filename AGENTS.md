# Repository Guidelines

## プロジェクト構成とモジュール

このPythonアプリケーションは、技術ニュースを収集・分析し、配信します。

- `main.py` はCLIのエントリーポイントで、収集、分析、配信、履歴更新を統括します。
- `src/` には、RSS/GitHub収集用の `fetcher.py`、OpenAI分析用の `agent.py`、Slack通知用の `notifier.py`、設定用の `config.py`、履歴・ログ用の `utils.py` があります。
- `config.yaml` はセクター、情報源、フィルター、モデル、配信設定を定義します。
- `.github/workflows/daily_scout.yml` はエージェントを定期実行または手動実行します。
- `history.json` は実行時に生成される状態ファイルで、Gitの管理対象外です。専用のテストディレクトリはありません。

## ビルド・テスト・開発コマンド

ローカルではPython 3.13.5を使用してください（Workflowは現在Python 3.11で実行されます）。

```bash
python -m pip install -r requirements.txt  # 依存関係をインストール
python main.py --dry-run --verbose         # Slack通知なしで実行
python main.py --verbose                   # 実行してSlackへ配信
python main.py --no-cleanup                # 古い履歴の削除を省略
```

ビルド手順やテストランナーは設定されていません。標準的なローカル確認にはdry runを使い、分析にはネットワーク接続と `OPENAI_API_KEY` が必要です。

## コーディングスタイルと命名規則

標準的なPythonスタイルに従います。インデントは4スペース、関数・変数は `snake_case`、クラスは `PascalCase` とし、公開インターフェースには型注釈を付けます。モジュールの責務を分け、既存の `logging` 設定を使用し、ユーザー向けの簡潔な日本語メッセージを維持してください。フォーマッターやリンターは未設定のため、周辺コードに合わせて読みやすく保ちます。

## テスト方針

自動テストとカバレッジ要件は未設定です。動作を変更した場合は `python main.py --dry-run --verbose` を実行し、収集、フィルタリング、重要度判定、レポート出力を確認してください。開発中は実際のSlack通知を避け、テストを追加する場合はテスト用設定またはHTTPモックを使用します。

## コミットとプルリクエスト

既存のコミットは短く、命令形の形式で、`feat:` などのConventional Commits接頭辞も使用されています。例: `fix: handle missing RSS dates`。プルリクエストには変更内容、設定やSecretの変更、実行した確認コマンドと結果を記載し、Slackの表示を変更した場合は代表的な出力やスクリーンショットを添付してください。`.env`、APIキー、Webhook URL、生成物の `history.json` はコミットしないでください。

## 設定とセキュリティ

`OPENAI_API_KEY` と `SLACK_WEBHOOK_URL` は環境変数またはGitHub Actions Secretから渡します。`GITHUB_TOKEN` はAPIのレート制限回避用の任意設定です。`config.yaml` はSecretではありませんが、定期実行の挙動を変更する前に情報源URLとキーワードを確認してください。

## エージェントとのコミュニケーション

エージェントとの会話および回答は常に日本語で行ってください。コード、コマンド、環境変数名などの技術的な識別子は原文のまま記載します。
