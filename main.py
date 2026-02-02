#!/usr/bin/env python3
"""
Explorator-agent - 技術ニュース自動収集・配信システム

ローマ帝国の「斥候（Explorator）」が、デジタルの辺境（Web）から
戦略的価値のある諜報（News）を持ち帰るコンセプトで設計されています。

Usage:
    python main.py [--dry-run] [--verbose] [--no-cleanup]
"""

import argparse
import logging
import sys
import traceback

from src.agent import analyze_items, filter_for_delivery
from src.config import load_config, validate_env_vars
from src.fetcher import fetch_all_sources
from src.notifier import send_error_notification, send_slack_notification
from src.utils import HistoryManager, setup_logging

logger = logging.getLogger(__name__)


def main() -> int:
    """
    メインエントリーポイント。

    Returns:
        int: 終了コード（0: 成功, 1: エラー）
    """
    parser = argparse.ArgumentParser(
        description="Explorator-agent: 技術ニュース自動収集・配信システム",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # 通常実行
    python main.py

    # ドライラン（Slack送信なし）
    python main.py --dry-run

    # 詳細ログ出力
    python main.py --verbose
        """,
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Slack通知を行わず、結果をログに出力するのみ",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="詳細なログを出力",
    )
    parser.add_argument(
        "--no-cleanup",
        action="store_true",
        help="古い履歴エントリのクリーンアップをスキップ",
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="設定ファイルへのパス（デフォルト: config.yaml）",
    )

    args = parser.parse_args()

    # ロギング設定
    setup_logging(verbose=args.verbose)

    logger.info("=" * 60)
    logger.info("Explorator-agent 偵察任務開始")
    logger.info("=" * 60)

    try:
        # 設定の読み込み
        logger.info("設定を読み込み中...")
        config = load_config(args.config)

        # 環境変数の検証
        missing_vars = validate_env_vars()
        if missing_vars and not args.dry_run:
            logger.error(f"必須の環境変数が設定されていません: {', '.join(missing_vars)}")
            return 1
        elif missing_vars:
            logger.warning(f"環境変数が不足していますが、dry-runモードのため続行: {', '.join(missing_vars)}")

        # 履歴マネージャーの初期化
        history = HistoryManager()
        stats = history.get_stats()
        logger.info(f"履歴ファイル読み込み完了: {stats['total_entries']} 件の配信済み記録")

        # 古い履歴のクリーンアップ
        if not args.no_cleanup:
            deleted = history.cleanup_old_entries(days=30)
            if deleted > 0:
                logger.info(f"古い履歴エントリを削除: {deleted} 件")

        # Phase 1: 情報収集
        logger.info("-" * 40)
        logger.info("Phase 1: 情報収集 (Reconnaissance)")
        logger.info("-" * 40)
        all_items = fetch_all_sources(config)
        logger.info(f"収集完了: 合計 {len(all_items)} 件")

        # 重複排除
        new_items = history.filter_undelivered(all_items)
        logger.info(f"重複排除後: {len(new_items)} 件の新規アイテム")

        if not new_items:
            logger.info("新規の報告対象がありません。任務完了。")
            history.save()
            return 0

        # Phase 2: 分析
        logger.info("-" * 40)
        logger.info("Phase 2: 分析 (Intelligence Analysis)")
        logger.info("-" * 40)
        analysis_results = analyze_items(new_items, config)
        logger.info(f"分析完了: {len(analysis_results)} 件")

        # 配信対象のフィルタリング
        delivery_results = filter_for_delivery(analysis_results, config)
        logger.info(f"配信対象: {len(delivery_results)} 件 (Class C除外後)")

        # 分析結果のサマリー
        grade_summary = {"S": 0, "A": 0, "C": 0}
        for r in analysis_results:
            grade_summary[r.importance_grade] = grade_summary.get(r.importance_grade, 0) + 1
        logger.info(f"  Class S: {grade_summary['S']} 件")
        logger.info(f"  Class A: {grade_summary['A']} 件")
        logger.info(f"  Class C: {grade_summary['C']} 件 (配信対象外)")

        # Phase 3: 報告
        logger.info("-" * 40)
        logger.info("Phase 3: 報告 (Report Delivery)")
        logger.info("-" * 40)

        if args.dry_run:
            logger.info("[DRY-RUN] Slack通知をスキップします")
            logger.info("-" * 40)
            logger.info("配信予定の内容:")
            for result in delivery_results:
                logger.info(f"  [{result.importance_grade}] {result.item.title}")
                logger.info(f"      戦術: {result.summary_tactical}")
                logger.info(f"      戦略: {result.summary_strategic}")
        else:
            success = send_slack_notification(delivery_results, config)
            if not success:
                logger.error("Slack通知に失敗しました")
                return 1

        # 履歴の更新（配信成功した分のみ）
        for result in delivery_results:
            history.mark_delivered(result)
        history.save()
        logger.info("履歴ファイルを更新しました")

        logger.info("=" * 60)
        logger.info("Explorator-agent 偵察任務完了")
        logger.info("=" * 60)

        return 0

    except Exception as e:
        logger.error(f"予期せぬエラーが発生: {e}")
        logger.error(traceback.format_exc())

        # エラー通知（可能であれば）
        try:
            config = load_config(args.config)
            send_error_notification(str(e), config)
        except Exception:
            pass

        return 1


if __name__ == "__main__":
    sys.exit(main())
