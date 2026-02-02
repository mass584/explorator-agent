# Explorator-agent

> デジタルの辺境から技術的諜報（ニュース）を収集・要約・報告するLLM駆動の斥候エージェント

## 概要

**Explorator-agent** は、特定の技術トピックに関する信頼性の高い情報を自律的に収集・選別し、重要度付きで要約してSlackに日次配信するシステムです。

ローマ帝国の精鋭斥候部隊「Explorator（エクスプロラトル）」が、辺境（Web）から戦略的価値のある諜報（News）を持ち帰るというコンセプトで設計されています。

## 機能

### 情報収集 (Collection)

3つのセクターから、過去24時間の新規情報を自動収集します。

| セクター | 対象 | ソース |
|---------|------|--------|
| **Sector A** | PostgreSQL & Aurora (最重要) | AWS What's New RSS, PostgreSQL Official News RSS |
| **Sector B** | General DB & Case Studies | Snowflake, Databricks, MongoDB ブログ、Uber/Netflix Eng Blog RSS |
| **Sector C** | Agent Workflow (新興) | GitHub Releases (LangChain, LangGraph, LlamaIndex, AutoGen, OpenAI SDK) |

### 分析・加工 (Analysis)

LLM (OpenAI API / gpt-4o-mini) を使用し、各記事に対して以下を実行します：

- **要約**: 技術的な変更点と、それがもたらすメリット/影響を簡潔にまとめる
- **重要度判定 (Grading)**:
  - `Class S (Critical)`: メジャーアップデート、破壊的変更、重要機能の追加
  - `Class A (Normal)`: 通常の機能追加、有用な事例
  - `Class C (Minor)`: バグ修正のみ、広報的な内容（配信対象外）
- **和訳**: 全ての出力は日本語

### 配信 (Delivery)

- **頻度**: 1日1回（日本時間 朝 8:00）
- **媒体**: Slack (Incoming Webhook)
- **フォーマット**: 重要度に応じた絵文字付きのMarkdown装飾

## アーキテクチャ

```
┌─────────────────────────────────────────────────────────────┐
│                     GitHub Actions                          │
│                  (Daily 08:00 JST)                          │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                    Explorator Agent                         │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │ config.yaml │  │ fetcher.py  │  │     agent.py        │  │
│  │  (Sources)  │→ │ (RSS/API)   │→ │ (LLM Analysis)      │  │
│  └─────────────┘  └─────────────┘  └─────────────────────┘  │
│                                              │              │
│  ┌─────────────┐                             ▼              │
│  │history.json │  ┌─────────────┐  ┌─────────────────────┐  │
│  │ (Dedup Log) │← │ notifier.py │← │   Report Builder    │  │
│  └─────────────┘  └─────────────┘  └─────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
                    ┌───────────────┐
                    │     Slack     │
                    │   Webhook     │
                    └───────────────┘
```

## ディレクトリ構造

```
explorator-agent/
├── .github/
│   └── workflows/
│       └── daily_scout.yml  # スケジュール実行定義
├── src/
│   ├── __init__.py
│   ├── config.py            # 設定読み込み
│   ├── fetcher.py           # RSS/API取得ロジック
│   ├── agent.py             # LLMとの対話・分析ロジック
│   ├── notifier.py          # Slack送信ロジック
│   └── utils.py             # 履歴管理(JSON)など
├── config.yaml              # 監視対象URLリスト
├── history.json             # 配信済みURLの記録
├── main.py                  # エントリーポイント
├── requirements.txt
└── README.md
```

## セットアップ

### 1. 依存関係のインストール

```bash
pip install -r requirements.txt
```

### 2. 環境変数の設定

以下の環境変数を設定してください：

| 変数名 | 必須 | 説明 |
|--------|------|------|
| `OPENAI_API_KEY` | Yes | OpenAI API Key |
| `SLACK_WEBHOOK_URL` | Yes | Slack Incoming Webhook URL |
| `GITHUB_TOKEN` | No | GitHub API レート制限回避用（GitHub Actions では自動設定） |

### 3. GitHub Secrets の設定

GitHub リポジトリの Settings > Secrets and variables > Actions で以下を設定：

- `OPENAI_API_KEY`: OpenAI API Key
- `SLACK_WEBHOOK_URL`: Slack Incoming Webhook URL

## 使用方法

### ローカル実行

```bash
# 通常実行
python main.py

# ドライラン（Slack送信なし）
python main.py --dry-run

# 詳細ログ出力
python main.py --verbose

# 組み合わせ
python main.py --dry-run --verbose
```

### GitHub Actions

- **自動実行**: 毎日 JST 8:00 に自動実行されます
- **手動実行**: Actions タブから "Daily Scout" ワークフローを手動トリガー可能

## 設定のカスタマイズ

`config.yaml` を編集して監視対象を追加・変更できます：

```yaml
sectors:
  sector_a:
    name: "PostgreSQL & Aurora"
    priority: 1
    sources:
      - name: "AWS What's New"
        type: rss
        url: "https://aws.amazon.com/about-aws/whats-new/recent/feed/"
        keywords:
          - "Aurora"
          - "PostgreSQL"
```

### ソースタイプ

- `rss`: RSSフィードからの収集
- `github_releases`: GitHub Releases API からの収集

### キーワードフィルタ

`keywords` が空の場合、そのソースからの全記事が対象となります。キーワードを指定すると、タイトルまたは本文にいずれかのキーワードを含む記事のみが収集されます。

## 重要度判定基準

### Class S (至急報告)
- メジャーバージョンアップ (e.g., v1.0 → v2.0)
- 業界にインパクトを与える画期的な新機能
- 重大な破壊的変更 (Breaking Changes)
- セキュリティ上の緊急性が高い警告

### Class A (通常報告)
- 開発効率や性能が向上する有用な新機能
- 信頼できる企業の大規模な移行・採用事例
- パフォーマンス改善のリリース

### Class C (破棄対象)
- パッチバージョンのマイナーなバグ修正のみ
- 単なるマーケティングやイベント告知
- 極めて限定的なSDKの更新
- 信頼性が低い、または内容が薄い記事

## 非機能要件

- **重複排除**: 過去に配信済みの記事は再送しない（`history.json` で管理）
- **ステートレス性**: データベースサーバー不要、ファイルベースで履歴管理
- **保守性**: `config.yaml` で監視URLやキーワードを容易に追加・変更可能
- **自動クリーンアップ**: 30日以上前の履歴エントリは自動削除

## ライセンス

MIT License
