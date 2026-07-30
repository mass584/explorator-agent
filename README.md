# Explorator-agent

LLM/AIの最新情報を収集・分析し、ソフトウェア開発者向けに日本語でSlack配信するエージェントです。プログラミング言語、データベース、一般的な技術ニュースは探索対象にしません。

## 探索対象

| セクター | 内容 |
|---|---|
| Frontier Models & AI Labs | OpenAI、Anthropic、Google DeepMind、Meta、Mistral、Hugging Faceのモデル・研究・製品・提携 |
| Developer Platforms, SDKs & Agents | 各社SDK、MCP、LangChain、LangGraph、LlamaIndexなどのリリース |
| Open Models, Inference & Research | Transformers、vLLM、Ollama、llama.cpp、Llama、arXivのAI/ML/NLP論文 |
| AI Policy, Economy & Infrastructure | NIST、EU、米国Federal Register、Google Newsの政策・投資・半導体情報、クラウドAI |

公式RSS/Atom、公式ニュースページ、GitHub Releases、arXivを組み合わせます。RSSを公開していないニュースルームは `html_page` ソースで取得し、日付を確認できた記事だけを対象にします。Google Newsは一次情報の代替ではなく、見落とし防止の発見用フィードです。

## セットアップ

```bash
python -m pip install -r requirements.txt
export OPENAI_API_KEY="..."
export SLACK_WEBHOOK_URL="..."
python main.py --dry-run --verbose
```

`GITHUB_TOKEN` はGitHub APIのレート制限を緩和する任意設定です。GitHub Actionsでは `OPENAI_API_KEY` と `SLACK_WEBHOOK_URL` をSecretsに登録してください。

## 実行

```bash
python main.py                  # 収集・分析してSlackへ配信
python main.py --dry-run       # Slackへ送らずログに出力
python main.py --verbose       # 詳細ログを有効化
python main.py --no-cleanup    # 履歴の古い項目を削除しない
```

GitHub Actionsの `Daily Scout` は毎日日本時間8:00に実行されます。手動実行時は `dry_run` を指定できます。収集期間は48時間で、定期実行の遅延や一時的なフィード障害による取りこぼしを抑えます。配信済みURLは `history.json` で重複排除されます。

## 分析と重要度

OpenAI APIで各項目を日本語要約し、開発者への影響を評価します。主要モデルの世代交代、APIの破壊的変更、重大な政策・安全性・経済ニュースは `Class S`、実用的な新機能や重要な研究・リリースは `Class A`、影響の小さい変更や重複・宣伝は `Class C` とします。通常はS/AのみをSlackへ配信します。

## 開発

設定は `config.yaml`、収集ロジックは `src/fetcher.py`、LLM評価は `src/agent.py`、Slack形式は `src/notifier.py` にあります。新しい情報源はまず公式一次情報を優先し、`config.yaml` に追加してください。専用の自動テストは未設定のため、変更後は `python main.py --dry-run --verbose` で確認します。
