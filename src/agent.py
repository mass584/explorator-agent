"""
Agent module for Explorator-agent.
LLM（OpenAI API）を使用した記事の分析・要約・重要度判定を行う。
"""

import json
import logging
import time
from dataclasses import dataclass
from src.fetcher import FetchedItem
from typing import Literal

from openai import OpenAI

from .config import Config, LLMConfig, get_openai_api_key
from .fetcher import FetchedItem

logger = logging.getLogger(__name__)

# Explorator プロンプト
SYSTEM_PROMPT = """# Role Definition
あなたはローマ帝国の精鋭斥候部隊「Explorator」です。
皇帝（ユーザー）のために、デジタルの辺境から収集された技術情報を分析・報告する任務を負っています。

# Task
提供された技術記事（タイトルと本文/スニペット）を分析し、以下の基準でJSON形式のレポートを作成してください。

# Output Format (JSON)
{
  "summary_tactical": "技術的な変更点やニュースの事実（日本語、簡潔に・体言止め推奨）",
  "summary_strategic": "開発チームにとっての戦略的影響、メリット、または注意点（日本語、簡潔に）",
  "importance_grade": "S" | "A" | "C",
  "reasoning": "そのランクを付けた理由（一言で）"
}

# Grading Criteria (重要度判定基準)
- **Class S (至急報告):**
    - メジャーバージョンアップ (e.g., v1.0 -> v2.0)
    - 業界にインパクトを与える画期的な新機能 (e.g., Aurora Serverless, Vector Searchのネイティブサポート)
    - 重大な破壊的変更 (Breaking Changes)
    - セキュリティ上の緊急性が高い警告

- **Class A (通常報告):**
    - 開発効率や性能が向上する有用な新機能
    - 信頼できる企業（Uber, Netflix等）の大規模な移行・採用事例
    - パフォーマンス改善のリリース

- **Class C (破棄対象):**
    - パッチバージョンのマイナーなバグ修正のみ
    - 単なるマーケティングやイベント告知
    - 極めて限定的なSDKの更新
    - 信頼性が低い、または内容が薄い記事

# Tone & Style
- 報告は常に客観的かつ軍事的な規律をもって行うこと。
- 感情的な表現は避け、事実とロジックを優先すること。

# Important
- 必ず有効なJSONのみを出力してください。他の説明文は不要です。"""


@dataclass
class AnalysisResult:
    """分析結果"""
    item: FetchedItem
    summary_tactical: str
    summary_strategic: str
    importance_grade: Literal["S", "A", "C"]
    reasoning: str


def analyze_items(items: list[FetchedItem], config: Config) -> list[AnalysisResult]:
    """
    収集した全アイテムをLLMで分析する。

    Args:
        items: 収集されたアイテムリスト
        config: アプリケーション設定

    Returns:
        list[AnalysisResult]: 分析結果リスト
    """
    if not items:
        logger.info("分析対象のアイテムがありません")
        return []

    client = OpenAI(api_key=get_openai_api_key())
    results: list[AnalysisResult] = []

    for index, item in enumerate[FetchedItem](items):
        try:
            result = analyze_single_item(item, config.llm, client)
            results.append(result)
            logger.info(f"  [{item.source_name}] {item.title[:50]}... -> Class {result.importance_grade}")
        except Exception as e:
            logger.error(f"  [{item.source_name}] 分析エラー: {e}")
            # エラー時はClass Cとして扱う
            results.append(AnalysisResult(
                item=item,
                summary_tactical="分析中にエラーが発生",
                summary_strategic="手動確認が必要",
                importance_grade="C",
                reasoning="LLM分析エラー",
            ))
        if index < len(items) - 1:
            time.sleep(1)

    return results


def analyze_single_item(
    item: FetchedItem,
    llm_config: LLMConfig,
    client: OpenAI,
) -> AnalysisResult:
    """
    単一のアイテムをLLMで分析する。

    Args:
        item: 分析対象のアイテム
        llm_config: LLM設定
        client: OpenAIクライアント

    Returns:
        AnalysisResult: 分析結果
    """
    user_prompt = f"""以下の技術記事を分析してください。

## Source
{item.source_name} ({item.sector_id})

## Title
{item.title}

## URL
{item.url}

## Content
{item.content[:1500]}"""

    response = client.chat.completions.create(
        model=llm_config.model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=llm_config.max_tokens,
        temperature=llm_config.temperature,
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content
    if not content:
        raise ValueError("Empty response from LLM")

    parsed = parse_llm_response(content)

    return AnalysisResult(
        item=item,
        summary_tactical=parsed["summary_tactical"],
        summary_strategic=parsed["summary_strategic"],
        importance_grade=parsed["importance_grade"],
        reasoning=parsed["reasoning"],
    )


def parse_llm_response(response_text: str) -> dict:
    """
    LLMのレスポンスをパースする。

    Args:
        response_text: LLMからのレスポンス文字列

    Returns:
        dict: パースされた辞書

    Raises:
        ValueError: パースに失敗した場合
    """
    try:
        data = json.loads(response_text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON response: {e}")

    # 必須フィールドの検証
    required_fields = ["summary_tactical", "summary_strategic", "importance_grade", "reasoning"]
    for field in required_fields:
        if field not in data:
            raise ValueError(f"Missing required field: {field}")

    # 重要度の正規化
    grade = data["importance_grade"].upper()
    if grade not in ("S", "A", "C"):
        logger.warning(f"Unknown grade '{grade}', defaulting to 'C'")
        grade = "C"
    data["importance_grade"] = grade

    return data


def filter_for_delivery(
    results: list[AnalysisResult],
    config: Config,
) -> list[AnalysisResult]:
    """
    配信対象の結果をフィルタリングする。

    Args:
        results: 全分析結果
        config: アプリケーション設定

    Returns:
        list[AnalysisResult]: 配信対象の結果（重要度順にソート）
    """
    filtered = []
    for result in results:
        # Class Cは配信対象外（設定で変更可能）
        if result.importance_grade == "C" and not config.slack.post_class_c:
            continue
        filtered.append(result)

    # 重要度でソート（S > A > C）
    grade_order = {"S": 0, "A": 1, "C": 2}
    filtered.sort(key=lambda r: (grade_order.get(r.importance_grade, 99), r.item.sector_id))

    return filtered
