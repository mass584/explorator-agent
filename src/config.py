"""
Configuration loader for Explorator-agent.
設定ファイル（config.yaml）の読み込みと環境変数の管理を行う。
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Source:
    """情報ソースの定義"""
    name: str
    type: str  # "rss", "github_releases", or "html_page"
    url: str = ""
    repo: str = ""
    url_prefix: str = ""
    keywords: list[str] = field(default_factory=list)
    include_prerelease: bool = False


@dataclass
class Sector:
    """セクターの定義"""
    name: str
    priority: int
    sources: list[Source]


@dataclass
class LLMConfig:
    """LLM設定"""
    model: str
    max_tokens: int
    temperature: float


@dataclass
class SlackConfig:
    """Slack設定"""
    webhook_url: str
    post_class_c: bool


@dataclass
class CollectionConfig:
    """収集設定"""
    lookback_hours: int
    max_items_per_source: int


@dataclass
class Config:
    """メイン設定クラス"""
    sectors: dict[str, Sector]
    llm: LLMConfig
    slack: SlackConfig
    collection: CollectionConfig
    grade_emoji: dict[str, str]


def load_config(config_path: str | Path | None = None) -> Config:
    """
    設定ファイルを読み込み、Configオブジェクトを返す。

    Args:
        config_path: config.yamlへのパス（省略時はプロジェクトルート）

    Returns:
        Config: 設定オブジェクト

    Raises:
        FileNotFoundError: 設定ファイルが見つからない場合
        ValueError: 必須の環境変数が設定されていない場合
    """
    if config_path is None:
        config_path = Path(__file__).parent.parent / "config.yaml"
    else:
        config_path = Path(config_path)

    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(config_path, encoding="utf-8") as f:
        raw_config: dict[str, Any] = yaml.safe_load(f)

    # Sectorsのパース
    sectors: dict[str, Sector] = {}
    for sector_id, sector_data in raw_config.get("sectors", {}).items():
        sources = []
        for src in sector_data.get("sources", []):
            sources.append(Source(
                name=src.get("name", ""),
                type=src.get("type", "rss"),
                url=src.get("url", ""),
                repo=src.get("repo", ""),
                url_prefix=src.get("url_prefix", ""),
                keywords=src.get("keywords", []),
                include_prerelease=src.get("include_prerelease", False),
            ))
        sectors[sector_id] = Sector(
            name=sector_data.get("name", ""),
            priority=sector_data.get("priority", 99),
            sources=sources,
        )

    # LLM設定
    llm_data = raw_config.get("llm", {})
    llm_config = LLMConfig(
        model=llm_data.get("model", "gpt-4o-mini"),
        max_tokens=llm_data.get("max_tokens", 1000),
        temperature=llm_data.get("temperature", 0.3),
    )

    # Slack設定（環境変数からWebhook URLを取得）
    slack_data = raw_config.get("slack", {})
    slack_webhook_url = os.environ.get("SLACK_WEBHOOK_URL", "")
    slack_config = SlackConfig(
        webhook_url=slack_webhook_url,
        post_class_c=slack_data.get("post_class_c", False),
    )

    # 収集設定
    collection_data = raw_config.get("collection", {})
    collection_config = CollectionConfig(
        lookback_hours=collection_data.get("lookback_hours", 24),
        max_items_per_source=collection_data.get("max_items_per_source", 10),
    )

    # 絵文字マッピング
    grade_emoji = raw_config.get("grade_emoji", {"S": "🔴", "A": "🟡", "C": "⚪"})

    return Config(
        sectors=sectors,
        llm=llm_config,
        slack=slack_config,
        collection=collection_config,
        grade_emoji=grade_emoji,
    )


def validate_env_vars() -> list[str]:
    """
    必須の環境変数が設定されているか検証する。

    Returns:
        list[str]: 不足している環境変数のリスト
    """
    required_vars = ["OPENAI_API_KEY", "SLACK_WEBHOOK_URL"]
    missing = []
    for var in required_vars:
        if not os.environ.get(var):
            missing.append(var)
    return missing


def get_openai_api_key() -> str:
    """OpenAI API Keyを取得"""
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        raise ValueError("OPENAI_API_KEY environment variable is not set")
    return api_key


def get_github_token() -> str | None:
    """GitHub Token を取得（オプション、レート制限回避用）"""
    return os.environ.get("GITHUB_TOKEN")
