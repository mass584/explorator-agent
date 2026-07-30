"""
Notifier module for Explorator-agent.
Slack Incoming Webhook を使用した通知機能を提供する。
"""

import logging
from datetime import datetime, timezone, timedelta

import requests

from .agent import AnalysisResult
from .config import Config

logger = logging.getLogger(__name__)

# 日本標準時
JST = timezone(timedelta(hours=9))

# Slack Block Kit の1メッセージあたりのブロック数上限
SLACK_MAX_BLOCKS_PER_MESSAGE = 50


def send_slack_notification(
    results: list[AnalysisResult],
    config: Config,
) -> bool:
    """
    分析結果をSlackに通知する。

    Args:
        results: 配信対象の分析結果リスト
        config: アプリケーション設定

    Returns:
        bool: 送信成功時True
    """
    if not config.slack.webhook_url:
        logger.warning("SLACK_WEBHOOK_URL が設定されていません。通知をスキップします。")
        return False

    if not results:
        logger.info("配信対象の記事がありません。通知をスキップします。")
        return True

    # メッセージブロックの構築
    blocks = build_slack_blocks(results, config)

    # Slackの1メッセージあたりのブロック数上限を超える場合は分割送信する
    block_chunks = [
        blocks[i:i + SLACK_MAX_BLOCKS_PER_MESSAGE]
        for i in range(0, len(blocks), SLACK_MAX_BLOCKS_PER_MESSAGE)
    ]

    all_succeeded = True
    for chunk in block_chunks:
        payload = {
            "blocks": chunk,
            "unfurl_links": False,
            "unfurl_media": False,
        }

        try:
            response = requests.post(
                config.slack.webhook_url,
                json=payload,
                timeout=30,
            )
            response.raise_for_status()
        except requests.RequestException as e:
            body = getattr(e.response, "text", "")
            logger.error(f"Slack通知エラー: {e} (response body: {body})")
            all_succeeded = False

    if all_succeeded:
        logger.info(f"Slack通知完了: {len(results)} 件の記事を配信 ({len(block_chunks)} メッセージに分割)")
    return all_succeeded


def build_slack_blocks(
    results: list[AnalysisResult],
    config: Config,
) -> list[dict]:
    """
    Slack Block Kit フォーマットでメッセージブロックを構築する。

    Args:
        results: 分析結果リスト
        config: アプリケーション設定

    Returns:
        list[dict]: Slackブロックのリスト
    """
    now = datetime.now(JST)
    date_str = now.strftime("%Y年%m月%d日")

    blocks: list[dict] = []

    # ヘッダー
    blocks.append({
        "type": "header",
        "text": {
            "type": "plain_text",
            "text": f"📜 Explorator 日報 - {date_str}",
            "emoji": True,
        }
    })

    # サマリー
    grade_counts = {"S": 0, "A": 0, "C": 0}
    for r in results:
        grade_counts[r.importance_grade] = grade_counts.get(r.importance_grade, 0) + 1

    summary_parts = []
    if grade_counts["S"] > 0:
        summary_parts.append(f"{config.grade_emoji['S']} Critical: {grade_counts['S']}件")
    if grade_counts["A"] > 0:
        summary_parts.append(f"{config.grade_emoji['A']} Normal: {grade_counts['A']}件")
    if grade_counts["C"] > 0:
        summary_parts.append(f"{config.grade_emoji['C']} Minor: {grade_counts['C']}件")

    blocks.append({
        "type": "section",
        "text": {
            "type": "mrkdwn",
            "text": f"*本日の偵察報告*: {' / '.join(summary_parts)}",
        }
    })

    blocks.append({"type": "divider"})

    # 各セクターでグループ化
    current_sector = None
    for result in results:
        sector_id = result.item.sector_id

        # セクター変更時にヘッダーを追加
        if sector_id != current_sector:
            sector_name = get_sector_display_name(sector_id, config)
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*【{sector_name}】*",
                }
            })
            current_sector = sector_id

        # 記事ブロック
        emoji = config.grade_emoji.get(result.importance_grade, "⚪")
        grade_label = get_grade_label(result.importance_grade)

        article_text = (
            f"{emoji} *<{result.item.url}|{escape_mrkdwn(result.item.title)}>*\n"
            f"_{result.item.source_name}_ | {grade_label}\n\n"
            f"*戦術情報:* {escape_mrkdwn(result.summary_tactical)}\n"
            f"*戦略評価:* {escape_mrkdwn(result.summary_strategic)}"
        )

        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": article_text,
            }
        })

    # フッター
    blocks.append({"type": "divider"})
    blocks.append({
        "type": "context",
        "elements": [
            {
                "type": "mrkdwn",
                "text": f"_Explorator-agent による自動偵察報告 | 生成時刻: {now.strftime('%H:%M')} JST_",
            }
        ]
    })

    return blocks


def get_sector_display_name(sector_id: str, config: Config) -> str:
    """設定からセクター表示名を取得する"""
    sector = config.sectors.get(sector_id)
    return sector.name if sector else sector_id


def get_grade_label(grade: str) -> str:
    """重要度から表示ラベルを取得する"""
    mapping = {
        "S": "Class S (至急報告)",
        "A": "Class A (通常報告)",
        "C": "Class C (参考情報)",
    }
    return mapping.get(grade, grade)


def escape_mrkdwn(text: str) -> str:
    """
    Slack mrkdwn 用にテキストをエスケープする。

    Args:
        text: エスケープ対象のテキスト

    Returns:
        str: エスケープされたテキスト
    """
    # & < > をエスケープ
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    return text


def send_error_notification(
    error_message: str,
    config: Config,
) -> bool:
    """
    エラー発生時の通知を送信する。

    Args:
        error_message: エラーメッセージ
        config: アプリケーション設定

    Returns:
        bool: 送信成功時True
    """
    if not config.slack.webhook_url:
        return False

    now = datetime.now(JST)

    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": "⚠️ Explorator エラー報告",
                "emoji": True,
            }
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*偵察任務中にエラーが発生しました*\n```{error_message}```",
            }
        },
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"_発生時刻: {now.strftime('%Y-%m-%d %H:%M:%S')} JST_",
                }
            ]
        }
    ]

    payload = {"blocks": blocks}

    try:
        response = requests.post(
            config.slack.webhook_url,
            json=payload,
            timeout=30,
        )
        response.raise_for_status()
        return True
    except requests.RequestException as e:
        body = getattr(e.response, "text", "")
        logger.error(f"Slackエラー通知の送信に失敗: {e} (response body: {body})")
        return False
