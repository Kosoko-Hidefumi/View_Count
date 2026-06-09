"""
analytics.py - 録画の再生/ダウンロード回数集計
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from zoom_client import AnalyticsScopeError, RecordingMeeting, ZoomClient


@dataclass
class RecordingStats:
    """出力用の録画統計。"""

    meeting_id: str
    meeting_uuid: str
    topic: str
    start_date: str
    start_time: str
    play_count: int
    download_count: int
    play_url: str
    download_url: str

    def as_row(self) -> dict[str, str | int]:
        return {
            "ミーティングID": self.meeting_id,
            "トピック": self.topic,
            "開催日": self.start_date,
            "開始時刻": self.start_time,
            "再生回数": self.play_count,
            "ダウンロード回数": self.download_count,
            "試聴URL": self.play_url,
            "ダウンロードURL": self.download_url,
            "UUID": self.meeting_uuid,
        }


def collect_stats(
    client: ZoomClient,
    meetings: list[RecordingMeeting],
    *,
    analytics_to: date | None = None,
    skip_analytics: bool = False,
) -> list[RecordingStats]:
    """各ミーティングの analytics_summary を集計。"""
    today = analytics_to or date.today()
    results: list[RecordingStats] = []
    scope_warning_shown = False

    for idx, meeting in enumerate(meetings, start=1):
        print(f"  [ANALYTICS] ({idx}/{len(meetings)}) {meeting.topic[:50]}")

        play_count = 0
        download_count = 0
        if not skip_analytics:
            try:
                counts = client.get_recording_analytics_summary(
                    meeting.meeting_id,
                    meeting.analytics_from_date,
                    today,
                )
                play_count = counts["play_count"]
                download_count = counts["download_count"]
            except AnalyticsScopeError as exc:
                if not scope_warning_shown:
                    print(f"  [WARN] {exc}")
                    print("  [WARN] 再生/ダウンロード回数は 0 として出力します。")
                    scope_warning_shown = True

        results.append(
            RecordingStats(
                meeting_id=meeting.meeting_id,
                meeting_uuid=meeting.meeting_uuid,
                topic=meeting.topic,
                start_date=meeting.start_date_jst,
                start_time=meeting.start_time_jst.strftime("%H:%M:%S"),
                play_count=play_count,
                download_count=download_count,
                play_url=meeting.play_url,
                download_url=meeting.download_url,
            )
        )

    return results
