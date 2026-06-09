"""
zoom_client.py - Zoom API 録画一覧・個別取得
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests

from auth import ZoomAuth
from config import Config

JST = ZoneInfo(Config.TIMEZONE)

RECORDING_TYPE_PRIORITY = (
    "shared_screen_with_speaker_view",
    "shared_screen_with_speaker_view(CC)",
    "shared_screen_with_gallery_view",
    "active_speaker",
    "gallery_view",
    "shared_screen",
)


@dataclass
class RecordingMeeting:
    """ミーティング単位のクラウド録画情報。"""

    meeting_id: str
    meeting_uuid: str
    topic: str
    start_time: datetime
    start_time_jst: datetime
    play_url: str = ""
    download_url: str = ""
    recording_count: int = 0
    total_size: int = 0

    @property
    def start_date_jst(self) -> str:
        return self.start_time_jst.strftime("%Y-%m-%d")

    @property
    def analytics_from_date(self) -> date:
        """Analytics API クエリ開始日（録画開始日）。"""
        return self.start_time_jst.date()


class AnalyticsScopeError(RuntimeError):
    """Analytics 用 OAuth スコープが不足している。"""


class ZoomClient:
    """Zoom Cloud Recording API クライアント。"""

    def __init__(self, auth: ZoomAuth | None = None):
        self.auth = auth or ZoomAuth()
        self.base_url = Config.ZOOM_API_BASE.rstrip("/")
        self.user_id = Config.ZOOM_USER_ID

    def list_recordings(
        self,
        date_from: date,
        date_to: date,
    ) -> list[RecordingMeeting]:
        """期間内のクラウド録画をミーティング単位で取得。"""
        meetings: list[RecordingMeeting] = []
        seen_uuids: set[str] = set()
        current_from = date_from

        while current_from <= date_to:
            current_to = min(
                current_from + timedelta(days=Config.MAX_DATE_RANGE_DAYS - 1),
                date_to,
            )
            from_str = current_from.isoformat()
            to_str = current_to.isoformat()
            print(f"  [ZOOM] Fetching recordings: {from_str} ~ {to_str}")

            page_token = ""
            while True:
                params: dict[str, str | int] = {
                    "from": from_str,
                    "to": to_str,
                    "page_size": 300,
                }
                if page_token:
                    params["next_page_token"] = page_token

                data = self._request(
                    "GET",
                    f"/users/{self.user_id}/recordings",
                    params=params,
                )
                for meeting in data.get("meetings", []):
                    parsed = self._parse_meeting(meeting)
                    if parsed is None:
                        continue
                    if parsed.meeting_uuid in seen_uuids:
                        continue
                    seen_uuids.add(parsed.meeting_uuid)
                    meetings.append(parsed)

                page_token = data.get("next_page_token", "")
                if not page_token:
                    break

            current_from = current_to + timedelta(days=1)

        print(f"  [ZOOM] Total meetings fetched: {len(meetings)}")
        return meetings

    def get_meeting_recordings(self, meeting_id: str) -> RecordingMeeting | None:
        """特定ミーティングの録画情報を取得。"""
        encoded_id = encode_meeting_id(meeting_id)
        print(f"  [ZOOM] Fetching meeting recordings: {meeting_id}")
        try:
            data = self._request("GET", f"/meetings/{encoded_id}/recordings")
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                print(f"  [ZOOM] No recording found for meeting: {meeting_id}")
                return None
            raise
        return self._parse_meeting(data)

    def get_recording_analytics_summary(
        self,
        meeting_id: str,
        date_from: date,
        date_to: date,
    ) -> dict[str, int]:
        """
        analytics_summary を期間指定で取得し、views / downloads を合算して返す。
        API は最大 1 ヶ月単位のため、内部で分割リクエストする。
        """
        total_views = 0
        total_downloads = 0
        current_from = date_from

        while current_from <= date_to:
            current_to = min(
                current_from + timedelta(days=Config.MAX_DATE_RANGE_DAYS - 1),
                date_to,
            )
            encoded_id = encode_meeting_id(meeting_id)
            params = {
                "from": current_from.isoformat(),
                "to": current_to.isoformat(),
            }
            try:
                data = self._request(
                    "GET",
                    f"/meetings/{encoded_id}/recordings/analytics_summary",
                    params=params,
                )
            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code == 404:
                    return {"play_count": 0, "download_count": 0}
                if exc.response is not None and exc.response.status_code == 400:
                    detail = exc.response.text
                    if "recording_analytics_summary" in detail:
                        raise AnalyticsScopeError(
                            "Analytics スコープが不足しています。"
                            " Marketplace で cloud_recording:read:recording_analytics_summary:admin"
                            " を追加し、アプリを再 Activate してください。"
                        ) from exc
                raise

            for row in data.get("analytics_summary", []):
                total_views += int(row.get("views_total_count") or 0)
                total_downloads += int(row.get("downloads_total_count") or 0)

            current_from = current_to + timedelta(days=1)

        return {"play_count": total_views, "download_count": total_downloads}

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
    ) -> dict:
        url = f"{self.base_url}{path}"
        last_error: Exception | None = None

        for attempt in range(Config.MAX_RETRIES):
            resp = requests.request(
                method,
                url,
                headers=self.auth.auth_headers(),
                params=params,
                timeout=60,
            )
            if resp.status_code == 429:
                wait = Config.RETRY_DELAY * (attempt + 1)
                print(f"  [ZOOM] Rate limited. Retrying in {wait:.0f}s...")
                time.sleep(wait)
                last_error = requests.HTTPError(response=resp)
                continue
            if resp.status_code == 401 and attempt == 0:
                resp = requests.request(
                    method,
                    url,
                    headers=self.auth.auth_headers(force_refresh=True),
                    params=params,
                    timeout=60,
                )
            if not resp.ok:
                detail = resp.text
                try:
                    err = resp.json()
                    detail = err.get("message") or err.get("reason") or detail
                except Exception:
                    pass
                raise requests.HTTPError(
                    f"Zoom API {method} {path} failed ({resp.status_code}): {detail}",
                    response=resp,
                )
            return resp.json()

        if last_error:
            raise last_error
        raise RuntimeError(f"Zoom API request failed: {method} {path}")

    def _parse_meeting(self, meeting: dict) -> RecordingMeeting | None:
        start_time = parse_zoom_datetime(meeting.get("start_time", ""))
        if start_time is None:
            return None

        start_jst = start_time.astimezone(JST)
        play_url, download_url = pick_primary_urls(meeting.get("recording_files", []))

        return RecordingMeeting(
            meeting_id=str(meeting.get("id", "")),
            meeting_uuid=str(meeting.get("uuid", "")),
            topic=str(meeting.get("topic", "")),
            start_time=start_time,
            start_time_jst=start_jst,
            play_url=play_url,
            download_url=download_url,
            recording_count=int(meeting.get("recording_count") or 0),
            total_size=int(meeting.get("total_size") or 0),
        )


def encode_meeting_id(meeting_id: str) -> str:
    """UUID 等の meetingId を Zoom API 向けにエンコード。"""
    if meeting_id.isdigit():
        return meeting_id
    if meeting_id.startswith("/") or "//" in meeting_id:
        return quote(quote(meeting_id, safe=""), safe="")
    return quote(meeting_id, safe="")


def parse_zoom_datetime(dt_str: str) -> datetime | None:
    if not dt_str:
        return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%dT%H:%M:%S",
    ):
        try:
            dt = datetime.strptime(dt_str, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def pick_primary_urls(recording_files: list[dict]) -> tuple[str, str]:
    """MP4 ファイルから優先 recording_type の play/download URL を選ぶ。"""
    mp4_files = [f for f in recording_files if f.get("file_type") == "MP4"]
    if not mp4_files:
        if recording_files:
            f = recording_files[0]
            return f.get("play_url", ""), f.get("download_url", "")
        return "", ""

    def priority_index(recording_type: str) -> int:
        try:
            return RECORDING_TYPE_PRIORITY.index(recording_type)
        except ValueError:
            return len(RECORDING_TYPE_PRIORITY)

    mp4_files.sort(
        key=lambda f: (
            priority_index(f.get("recording_type", "")),
            -(f.get("file_size") or 0),
        )
    )
    best = mp4_files[0]
    return best.get("play_url", ""), best.get("download_url", "")
