"""
Fetcher module for Explorator-agent.
RSS フィードと GitHub Releases API からの情報収集を行う。
"""

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import feedparser
import requests

from .config import Config, Source, get_github_token

logger = logging.getLogger(__name__)


@dataclass
class FetchedItem:
    """収集されたアイテムの共通フォーマット"""
    source_name: str
    sector_id: str
    title: str
    url: str
    content: str  # 本文またはスニペット
    published_at: datetime
    raw_data: dict[str, Any]


def fetch_all_sources(config: Config) -> list[FetchedItem]:
    """
    全セクターの全ソースから情報を収集する。

    Args:
        config: アプリケーション設定

    Returns:
        list[FetchedItem]: 収集されたアイテムのリスト
    """
    items: list[FetchedItem] = []
    cutoff_time = datetime.now(timezone.utc) - timedelta(hours=config.collection.lookback_hours)

    for sector_id, sector in config.sectors.items():
        logger.info(f"[{sector.name}] セクターの収集を開始")
        for source in sector.sources:
            try:
                if source.type == "rss":
                    fetched = fetch_rss(
                        source=source,
                        sector_id=sector_id,
                        cutoff_time=cutoff_time,
                        max_items=config.collection.max_items_per_source,
                    )
                elif source.type == "github_releases":
                    fetched = fetch_github_releases(
                        source=source,
                        sector_id=sector_id,
                        cutoff_time=cutoff_time,
                        max_items=config.collection.max_items_per_source,
                    )
                else:
                    logger.warning(f"Unknown source type: {source.type}")
                    fetched = []

                items.extend(fetched)
                logger.info(f"  [{source.name}] {len(fetched)} 件取得")
            except Exception as e:
                logger.error(f"  [{source.name}] 取得エラー: {e}")

    return items


def fetch_rss(
    source: Source,
    sector_id: str,
    cutoff_time: datetime,
    max_items: int,
) -> list[FetchedItem]:
    """
    RSSフィードから記事を取得する。

    Args:
        source: ソース定義
        sector_id: セクターID
        cutoff_time: この時刻以降の記事のみ取得
        max_items: 最大取得件数

    Returns:
        list[FetchedItem]: 取得した記事リスト
    """
    # requestsでフェッチしてからfeedparserに渡す（SSL問題回避）
    try:
        headers = {
            "User-Agent": "Explorator-agent/1.0 (RSS Reader)",
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        }
        response = requests.get(source.url, headers=headers, timeout=30)
        response.raise_for_status()
        feed = feedparser.parse(response.content)
    except requests.RequestException as e:
        logger.warning(f"RSS fetch error for {source.name}: {e}")
        return []

    if feed.bozo and feed.bozo_exception:
        # パースエラーがあってもエントリが取得できている場合は続行
        if not feed.entries:
            logger.warning(f"RSS parse error for {source.name}: {feed.bozo_exception}")
            return []
        logger.debug(f"RSS parse warning for {source.name} (entries available): {feed.bozo_exception}")

    items: list[FetchedItem] = []
    for entry in feed.entries[:max_items * 2]:  # キーワードフィルタ後でmax_itemsになるよう多めに取得
        # 公開日時のパース
        published = parse_feed_date(entry)
        if published is None:
            continue
        if published < cutoff_time:
            continue

        # タイトルとコンテンツの取得
        title = entry.get("title", "No Title")
        content = extract_content(entry)
        url = entry.get("link", "")

        # キーワードフィルタ（キーワードが空の場合は全て通過）
        if source.keywords:
            if not matches_keywords(title, content, source.keywords):
                continue

        items.append(FetchedItem(
            source_name=source.name,
            sector_id=sector_id,
            title=title,
            url=url,
            content=content,
            published_at=published,
            raw_data=dict(entry),
        ))

        if len(items) >= max_items:
            break

    return items


def fetch_github_releases(
    source: Source,
    sector_id: str,
    cutoff_time: datetime,
    max_items: int,
) -> list[FetchedItem]:
    """
    GitHub Releases API からリリース情報を取得する。

    Args:
        source: ソース定義
        sector_id: セクターID
        cutoff_time: この時刻以降のリリースのみ取得
        max_items: 最大取得件数

    Returns:
        list[FetchedItem]: 取得したリリースリスト
    """
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    # GitHub Tokenがあればレート制限を回避
    token = get_github_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    api_url = f"https://api.github.com/repos/{source.repo}/releases"
    params = {"per_page": max_items * 2}

    response = requests.get(api_url, headers=headers, params=params, timeout=30)
    response.raise_for_status()

    releases = response.json()
    items: list[FetchedItem] = []

    for release in releases:
        # Pre-release の除外
        if release.get("prerelease", False) and not source.include_prerelease:
            continue

        # Draft の除外
        if release.get("draft", False):
            continue

        # 公開日時のパース
        published_str = release.get("published_at", "")
        if not published_str:
            continue
        published = datetime.fromisoformat(published_str.replace("Z", "+00:00"))

        if published < cutoff_time:
            continue

        tag_name = release.get("tag_name", "")
        name = release.get("name", "") or tag_name
        body = release.get("body", "") or ""
        url = release.get("html_url", "")

        # タイトルを構築
        title = f"{source.name} {name}"

        items.append(FetchedItem(
            source_name=source.name,
            sector_id=sector_id,
            title=title,
            url=url,
            content=body[:2000],  # 長すぎる場合は切り詰め
            published_at=published,
            raw_data=release,
        ))

        if len(items) >= max_items:
            break

    return items


def parse_feed_date(entry: dict[str, Any]) -> datetime | None:
    """
    フィードエントリから公開日時をパースする。

    Args:
        entry: feedparserのエントリ

    Returns:
        datetime | None: パースされた日時（UTCタイムゾーン付き）
    """
    # published_parsed が最も信頼性が高い
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        try:
            dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
            return dt
        except (TypeError, ValueError):
            pass

    # updated_parsed を次に試す
    if hasattr(entry, "updated_parsed") and entry.updated_parsed:
        try:
            dt = datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)
            return dt
        except (TypeError, ValueError):
            pass

    # 文字列からのパースを試みる
    for date_field in ["published", "updated", "created"]:
        date_str = entry.get(date_field, "")
        if date_str:
            parsed = try_parse_datetime(date_str)
            if parsed:
                return parsed

    return None


def try_parse_datetime(date_str: str) -> datetime | None:
    """
    様々な日付フォーマットからdatetimeへのパースを試みる。

    Args:
        date_str: 日付文字列

    Returns:
        datetime | None: パースされた日時
    """
    formats = [
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d %H:%M:%S",
        "%a, %d %b %Y %H:%M:%S %z",
        "%a, %d %b %Y %H:%M:%S %Z",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(date_str, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def extract_content(entry: dict[str, Any]) -> str:
    """
    フィードエントリからコンテンツを抽出する。

    Args:
        entry: feedparserのエントリ

    Returns:
        str: 抽出されたコンテンツ（HTMLタグ除去済み）
    """
    # content フィールドを優先
    if "content" in entry and entry.content:
        content = entry.content[0].get("value", "")
    elif "summary" in entry:
        content = entry.summary
    elif "description" in entry:
        content = entry.description
    else:
        content = ""

    # HTMLタグを除去
    content = strip_html_tags(content)

    # 長すぎる場合は切り詰め
    if len(content) > 2000:
        content = content[:2000] + "..."

    return content


def strip_html_tags(text: str) -> str:
    """HTMLタグを除去する"""
    clean = re.sub(r"<[^>]+>", "", text)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def matches_keywords(title: str, content: str, keywords: list[str]) -> bool:
    """
    タイトルまたはコンテンツがキーワードにマッチするか判定する。

    Args:
        title: 記事タイトル
        content: 記事コンテンツ
        keywords: マッチさせるキーワードリスト

    Returns:
        bool: いずれかのキーワードにマッチした場合True
    """
    text = (title + " " + content).lower()
    for keyword in keywords:
        if keyword.lower() in text:
            return True
    return False
