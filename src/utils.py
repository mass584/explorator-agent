"""
Utility module for Explorator-agent.
履歴管理（重複排除）、ロギング設定などのユーティリティ機能を提供する。
"""

import hashlib
import json
import logging
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .agent import AnalysisResult
from .fetcher import FetchedItem


@dataclass
class HistoryEntry:
    """履歴エントリ"""
    url: str
    url_hash: str
    title: str
    source_name: str
    sector_id: str
    importance_grade: str
    delivered_at: str  # ISO format


class HistoryManager:
    """
    配信履歴を管理するクラス。
    JSONファイルを使用してステートレスに履歴を保持する。
    """

    def __init__(self, history_path: str | Path | None = None):
        """
        Args:
            history_path: history.jsonへのパス（省略時はプロジェクトルート）
        """
        if history_path is None:
            self.history_path = Path(__file__).parent.parent / "history.json"
        else:
            self.history_path = Path(history_path)

        self._history: dict[str, HistoryEntry] = {}
        self._load()

    def _load(self) -> None:
        """履歴ファイルを読み込む"""
        if not self.history_path.exists():
            self._history = {}
            return

        try:
            with open(self.history_path, encoding="utf-8") as f:
                data = json.load(f)
                # 辞書形式で保持（キーはurl_hash）
                for entry_data in data.get("entries", []):
                    entry = HistoryEntry(**entry_data)
                    self._history[entry.url_hash] = entry
        except (json.JSONDecodeError, KeyError) as e:
            logging.warning(f"履歴ファイルの読み込みに失敗: {e}")
            self._history = {}

    def save(self) -> None:
        """履歴ファイルを保存する"""
        data = {
            "version": "1.0",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "entries": [asdict(entry) for entry in self._history.values()],
        }

        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def is_delivered(self, url: str) -> bool:
        """
        指定URLが配信済みか確認する。

        Args:
            url: チェック対象のURL

        Returns:
            bool: 配信済みの場合True
        """
        url_hash = self._hash_url(url)
        return url_hash in self._history

    def mark_delivered(self, result: AnalysisResult) -> None:
        """
        分析結果を配信済みとしてマークする。

        Args:
            result: 配信した分析結果
        """
        url_hash = self._hash_url(result.item.url)
        entry = HistoryEntry(
            url=result.item.url,
            url_hash=url_hash,
            title=result.item.title,
            source_name=result.item.source_name,
            sector_id=result.item.sector_id,
            importance_grade=result.importance_grade,
            delivered_at=datetime.now(timezone.utc).isoformat(),
        )
        self._history[url_hash] = entry

    def filter_undelivered(self, items: list[FetchedItem]) -> list[FetchedItem]:
        """
        未配信のアイテムのみをフィルタリングする。

        Args:
            items: 収集されたアイテムリスト

        Returns:
            list[FetchedItem]: 未配信のアイテムリスト
        """
        return [item for item in items if not self.is_delivered(item.url)]

    def get_stats(self) -> dict[str, Any]:
        """
        履歴の統計情報を取得する。

        Returns:
            dict: 統計情報
        """
        grade_counts = {"S": 0, "A": 0, "C": 0}
        for entry in self._history.values():
            grade = entry.importance_grade
            if grade in grade_counts:
                grade_counts[grade] += 1

        return {
            "total_entries": len(self._history),
            "by_grade": grade_counts,
        }

    def cleanup_old_entries(self, days: int = 30) -> int:
        """
        古いエントリを削除する。

        Args:
            days: 保持する日数

        Returns:
            int: 削除されたエントリ数
        """
        cutoff = datetime.now(timezone.utc).timestamp() - (days * 24 * 60 * 60)
        to_delete = []

        for url_hash, entry in self._history.items():
            try:
                entry_time = datetime.fromisoformat(entry.delivered_at).timestamp()
                if entry_time < cutoff:
                    to_delete.append(url_hash)
            except (ValueError, TypeError):
                # パースできない場合は削除
                to_delete.append(url_hash)

        for url_hash in to_delete:
            del self._history[url_hash]

        return len(to_delete)

    @staticmethod
    def _hash_url(url: str) -> str:
        """URLのハッシュを生成する"""
        return hashlib.sha256(url.encode()).hexdigest()[:16]


def setup_logging(verbose: bool = False) -> None:
    """
    ロギングを設定する。

    Args:
        verbose: 詳細ログを出力するかどうか
    """
    level = logging.DEBUG if verbose else logging.INFO
    format_str = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    logging.basicConfig(
        level=level,
        format=format_str,
        datefmt=date_format,
        handlers=[
            logging.StreamHandler(sys.stdout),
        ],
    )

    # 外部ライブラリのログレベルを調整
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def truncate_text(text: str, max_length: int, suffix: str = "...") -> str:
    """
    テキストを指定長で切り詰める。

    Args:
        text: 切り詰め対象のテキスト
        max_length: 最大長
        suffix: 切り詰め時に追加するサフィックス

    Returns:
        str: 切り詰められたテキスト
    """
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix
