"""
main.py - Zoom クラウド録画 View Count 取得 CLI

Usage:
    python main.py --from 2025-01-01 --to 2025-01-31
    python main.py --meeting-id 1234567890
    python main.py --from 2025-01-01 --to 2025-01-31 --format xlsx --dry-run
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from auth import ZoomAuthError, verify_credentials
from analytics import collect_stats
from config import Config
from exporter import export_stats, print_stats_table
from zoom_client import ZoomClient


def parse_date(value: str) -> date:
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise argparse.ArgumentTypeError(f"日付形式が不正です: {value} (YYYY-MM-DD)")


def default_date_range() -> tuple[date, date]:
    today = date.today()
    return today - timedelta(days=29), today


def resolve_output_dir(path: Path | None) -> Path:
    if path is None:
        return Config.OUTPUT_DIR
    return path


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Zoom クラウド録画の再生回数・ダウンロード回数を取得",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
例:
  python main.py --from 2025-01-01 --to 2025-01-31
  python main.py --meeting-id 6840331990
  python main.py --from 2025-01-01 --to 2025-01-31 --format xlsx
  python main.py --from 2025-01-01 --to 2025-01-31 --dry-run
  python main.py --from 2025-01-01 --to 2025-01-31 --no-analytics
        """,
    )
    parser.add_argument("--from", dest="date_from", type=parse_date, help="録画一覧の開始日")
    parser.add_argument("--to", dest="date_to", type=parse_date, help="録画一覧の終了日")
    parser.add_argument("--meeting-id", type=str, help="特定ミーティング ID（数値 or UUID）")
    parser.add_argument(
        "--format",
        choices=("csv", "xlsx"),
        default="csv",
        help="出力形式（既定: csv）",
    )
    parser.add_argument("--output", type=Path, help="出力ファイルパス（省略時: output/view_count_*.csv）")
    parser.add_argument("--output-dir", type=Path, help="出力ディレクトリ")
    parser.add_argument("--dry-run", action="store_true", help="ファイル出力せず一覧のみ表示")
    parser.add_argument(
        "--no-analytics",
        action="store_true",
        help="Analytics API を呼ばず録画メタデータのみ取得",
    )

    args = parser.parse_args()

    errors = Config.validate()
    if errors:
        print("[ERROR] 設定エラー:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)

    try:
        verify_credentials()
    except ZoomAuthError as exc:
        print(f"[ERROR] 認証失敗: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.meeting_id:
        date_from = date_to = None
    else:
        date_from = args.date_from
        date_to = args.date_to
        if date_from is None or date_to is None:
            date_from, date_to = default_date_range()
            print(f"[INFO] 期間未指定のため直近 30 日を使用: {date_from} ~ {date_to}")
        if date_from > date_to:
            print("[ERROR] --from は --to 以前の日付を指定してください。", file=sys.stderr)
            sys.exit(1)

    print(f"\n{'=' * 70}")
    print("Zoom Cloud Recording View Count")
    print(f"{'=' * 70}\n")

    client = ZoomClient()

    if args.meeting_id:
        meeting = client.get_meeting_recordings(args.meeting_id)
        meetings = [meeting] if meeting else []
    else:
        meetings = client.list_recordings(date_from, date_to)

    if not meetings:
        print("[WARN] 対象の録画が見つかりませんでした。")
        sys.exit(0)

    stats = collect_stats(
        client,
        meetings,
        skip_analytics=args.no_analytics,
    )

    print(f"\n{'=' * 70}")
    print(f"取得件数: {len(stats)}")
    print_stats_table(stats)

    if args.dry_run:
        print("\n[DRY-RUN] ファイル出力はスキップしました。")
        return

    out_path = export_stats(
        stats,
        output_dir=resolve_output_dir(args.output_dir),
        output_path=args.output,
        fmt=args.format,
    )
    print(f"\n[OK] 出力完了: {out_path.resolve()}")


if __name__ == "__main__":
    main()
