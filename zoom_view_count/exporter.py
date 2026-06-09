"""
exporter.py - CSV / Excel 出力
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from analytics import RecordingStats
from config import Config

OUTPUT_COLUMNS = [
    "ミーティングID",
    "トピック",
    "開催日",
    "開始時刻",
    "再生回数",
    "ダウンロード回数",
    "試聴URL",
    "ダウンロードURL",
    "UUID",
]


def export_stats(
    stats: list[RecordingStats],
    *,
    output_dir: Path | None = None,
    output_path: Path | None = None,
    fmt: str = "csv",
) -> Path:
    """統計データを CSV または Excel に出力。"""
    if not stats:
        raise ValueError("出力するデータがありません。")

    rows = [s.as_row() for s in stats]
    df = pd.DataFrame(rows, columns=OUTPUT_COLUMNS)

    out_dir = output_dir or Config.OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    if output_path is None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        ext = "xlsx" if fmt == "xlsx" else "csv"
        output_path = out_dir / f"view_count_{stamp}.{ext}"
    else:
        output_path = Path(output_path)
        if not output_path.is_absolute():
            output_path = out_dir / output_path

    if fmt == "xlsx" or output_path.suffix.lower() == ".xlsx":
        df.to_excel(output_path, index=False, engine="openpyxl")
    else:
        df.to_csv(output_path, index=False, encoding="utf-8-sig")

    return output_path


def print_stats_table(stats: list[RecordingStats]) -> None:
    """コンソールに簡易一覧を表示。"""
    if not stats:
        print("  (データなし)")
        return

    header = f"{'開催日':<12} {'再生':>6} {'DL':>6}  {'トピック'}"
    print(header)
    print("-" * len(header.encode("utf-8")) + "-" * 20)
    for s in stats:
        topic = s.topic[:60] + ("..." if len(s.topic) > 60 else "")
        print(
            f"{s.start_date:<12} {s.play_count:>6} {s.download_count:>6}  {topic}"
        )
