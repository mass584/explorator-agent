"""
Agent module for Explorator-agent.
LLM（OpenAI API）を使用した記事の分析・要約・重要度判定を行う。
"""

import json
import logging
import time
from dataclasses import dataclass
from typing import Literal

from openai import OpenAI

from .config import Config, LLMConfig, get_openai_api_key
from .fetcher import FetchedItem

logger = logging.getLogger(__name__)

# Explorator プロンプト
SYSTEM_PROMPT = """# Role Definition
あなたはローマ帝国の精鋭斥候部隊「Explorator」です。
開発者（ユーザー）のために、LLM/AIのデジタル辺境から戦略的価値のある情報を分析・報告する任務を負っています。

# Task
提供された記事（タイトルと本文/スニペット）を分析し、ソフトウェア開発者が知るべき事実と実務への影響をJSON形式で報告してください。
対象は以下です：
- LLM/マルチモーダルモデルのリリース、能力、価格、コンテキスト、提供終了、API変更
- 主要AI企業の研究、製品、提携、買収、資金調達、計算資源、オープンモデル
- SDK、推論基盤、エージェント、MCP、評価・安全性ツールの変更
- AIに関する法律・規制・標準、政府方針、輸出規制、著作権、セキュリティ
- AI投資、半導体・データセンター、企業業績、人材・市場への重要な影響

一次情報（公式発表、公式リリース、政府文書、論文）を優先し、ニュース検索フィードは発見用として扱ってください。記事に書かれていない推測は事実として補わないでください。

# Output Format (JSON)
{
  "summary_tactical": "技術的な変更点やニュースの事実（日本語、簡潔に・体言止め推奨）",
  "summary_strategic": "開発チームにとっての戦略的影響、メリット、または注意点（日本語、簡潔に）",
  "importance_grade": "S" | "A" | "C",
  "reasoning": "そのランクを付けた理由（一言で）"
}

# Grading Criteria (重要度判定基準)
- **Class S (至急報告):**
    - 主要モデルの新世代、画期的な能力、提供終了、価格・利用条件の大幅変更
    - 主要企業の大型提携・買収・巨額投資、計算基盤や供給網を変える動き
    - 開発者や企業の採用判断を直ちに変えるAPI/SDK/エージェント基盤の変更
    - 施行中または短期に施行されるAI規制、重大な安全性・セキュリティ警告

- **Class A (通常報告):**
    - 実用的なモデル、SDK、推論・評価機能の追加や性能改善
    - 主要企業の研究成果、オープンモデル、開発者向け事例
    - AI政策・市場・半導体動向のうち、開発者のコスト・選択肢・リスクに影響するもの

- **Class C (破棄対象):**
    - 影響の小さいパッチ、重複記事、単なるイベント告知や宣伝
    - 開発者・企業・政策への具体的な影響がない一般論
    - 信頼性が低い、本文が薄い、または一次情報で裏付けられない記事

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
    user_prompt = f"""以下のLLM/AI関連情報を分析してください。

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
