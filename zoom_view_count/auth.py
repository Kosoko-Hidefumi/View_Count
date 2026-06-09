"""
auth.py - Zoom Server-to-Server OAuth 認証

アクセストークンの取得・キャッシュ（有効期限の 60 秒前に再取得）を行います。
"""
from __future__ import annotations

import time
from typing import Any

import requests

from config import Config


class ZoomAuthError(RuntimeError):
    """Zoom OAuth 認証に失敗した場合の例外。"""


class ZoomAuth:
    """Zoom Server-to-Server OAuth クライアント。"""

    def __init__(
        self,
        account_id: str | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
        oauth_url: str | None = None,
    ):
        self.account_id = account_id or Config.ZOOM_ACCOUNT_ID
        self.client_id = client_id or Config.ZOOM_CLIENT_ID
        self.client_secret = client_secret or Config.ZOOM_CLIENT_SECRET
        self.oauth_url = oauth_url or Config.ZOOM_OAUTH_URL
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0

    def get_access_token(self, *, force_refresh: bool = False) -> str:
        """有効なアクセストークンを返す。期限切れ間近なら自動で再取得する。"""
        now = time.time()
        if (
            not force_refresh
            and self._access_token
            and now < self._token_expires_at - 60
        ):
            return self._access_token

        resp = requests.post(
            self.oauth_url,
            data={
                "grant_type": "account_credentials",
                "account_id": self.account_id,
            },
            auth=(self.client_id, self.client_secret),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )
        if not resp.ok:
            detail = self._format_error(resp)
            raise ZoomAuthError(
                f"Zoom OAuth token request failed (HTTP {resp.status_code}): {detail}"
            )

        data = resp.json()
        token = data.get("access_token")
        if not token:
            raise ZoomAuthError(f"Zoom OAuth response missing access_token: {data}")

        self._access_token = token
        self._token_expires_at = now + float(data.get("expires_in", 3600))
        return token

    def auth_headers(self, *, force_refresh: bool = False) -> dict[str, str]:
        """Authorization ヘッダー付きの共通 HTTP ヘッダーを返す。"""
        return {
            "Authorization": f"Bearer {self.get_access_token(force_refresh=force_refresh)}",
            "Content-Type": "application/json",
        }

    @staticmethod
    def _format_error(resp: requests.Response) -> str:
        detail = resp.text
        try:
            err: dict[str, Any] = resp.json()
            reason = err.get("reason")
            err_code = err.get("error")
            if reason or err_code:
                detail = f"{err_code or ''} {reason or ''}".strip() or detail
        except Exception:
            pass
        return detail


def verify_credentials() -> dict[str, Any]:
    """
    認証情報を検証し、トークン取得結果の概要を返す。
    CLI やテストから呼び出す想定。
    """
    errors = Config.validate()
    if errors:
        raise ZoomAuthError("Configuration error:\n  - " + "\n  - ".join(errors))

    auth = ZoomAuth()
    token = auth.get_access_token()
    return {
        "ok": True,
        "token_prefix": token[:12] + "...",
        "expires_in_seconds": max(0, int(auth._token_expires_at - time.time())),
        "oauth_url": auth.oauth_url,
        "api_base": Config.ZOOM_API_BASE,
    }


if __name__ == "__main__":
    import json
    import sys

    sys.stdout.reconfigure(encoding="utf-8")

    try:
        result = verify_credentials()
        print("Zoom OAuth authentication succeeded.")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except ZoomAuthError as exc:
        print(f"Zoom OAuth authentication failed:\n{exc}", file=sys.stderr)
        print(
            "\n確認事項:"
            "\n  (1) zoom_view_count/.env に Account ID / Client ID / Client Secret を設定"
            "\n  (2) Marketplace の Server-to-Server OAuth アプリが Activate 済み"
            "\n  (3) EU アカウントなら ZOOM_OAUTH_URL=https://zoom.eu/oauth/token を試す",
            file=sys.stderr,
        )
        sys.exit(1)
