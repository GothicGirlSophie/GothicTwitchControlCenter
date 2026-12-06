"""Small asynchronous client for Twitch Helix API."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from gothic_twitch.twitch.config import get_twitch_config


logger = logging.getLogger(__name__)
HELIX_BASE_URL = "https://api.twitch.tv/helix"


class TwitchAPIError(RuntimeError):
    """Raised when Twitch Helix returns an unsuccessful response."""


class TwitchAPI:
    """Authenticated Twitch Helix API client for one connected account."""

    def __init__(self, access_token: str, *, timeout: float = 20.0) -> None:
        if not access_token or not access_token.strip():
            raise ValueError("A Twitch access token is required.")

        config = get_twitch_config()
        self._client_id = config.client_id
        self._access_token = access_token
        self._timeout = timeout

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Client-Id": self._client_id,
            "Content-Type": "application/json",
        }

    async def _request(
        self,
        method: str,
        endpoint: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{HELIX_BASE_URL}/{endpoint.lstrip('/')}"

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.request(
                    method,
                    url,
                    headers=self._headers,
                    params=params,
                    json=json,
                )
        except httpx.HTTPError as exc:
            logger.warning("Twitch Helix request failed: %s %s", method, endpoint)
            raise TwitchAPIError("Could not reach the Twitch API.") from exc

        if response.is_error:
            # Do not log request headers or token values.
            try:
                error_data = response.json()
                message = error_data.get("message", "Twitch API request failed.")
            except ValueError:
                message = "Twitch API request failed."

            logger.warning(
                "Twitch Helix returned HTTP %s for %s %s",
                response.status_code,
                method,
                endpoint,
            )
            raise TwitchAPIError(f"Twitch API error ({response.status_code}): {message}")

        if response.status_code == 204 or not response.content:
            return {}

        try:
            data = response.json()
        except ValueError as exc:
            raise TwitchAPIError("Twitch API returned invalid JSON.") from exc

        if not isinstance(data, dict):
            raise TwitchAPIError("Twitch API returned an unexpected response.")

        return data

    async def get_stream(self, user_id: str) -> dict[str, Any] | None:
        """Return the live stream record, or None when the channel is offline."""
        if not user_id:
            raise ValueError("A Twitch user ID is required.")

        result = await self._request(
            "GET",
            "/streams",
            params={"user_id": user_id},
        )
        streams = result.get("data", [])
        return streams[0] if streams else None

    async def get_channel_information(self, broadcaster_id: str) -> dict[str, Any]:
        """Return the channel title, category, language and delay settings."""
        if not broadcaster_id:
            raise ValueError("A Twitch broadcaster ID is required.")

        result = await self._request(
            "GET",
            "/channels",
            params={"broadcaster_id": broadcaster_id},
        )
        channels = result.get("data", [])
        if not channels:
            raise TwitchAPIError("Twitch did not return channel information.")
        return channels[0]

    async def update_channel_information(
        self,
        broadcaster_id: str,
        *,
        title: str | None = None,
        game_id: str | None = None,
        language: str | None = None,
        delay: int | None = None,
    ) -> None:
        """Update selected broadcast fields; omitted fields stay unchanged."""
        if not broadcaster_id:
            raise ValueError("A Twitch broadcaster ID is required.")

        payload: dict[str, Any] = {}
        if title is not None:
            clean_title = title.strip()
            if not clean_title:
                raise ValueError("The stream title cannot be empty.")
            if len(clean_title) > 140:
                raise ValueError("The stream title cannot exceed 140 characters.")
            payload["title"] = clean_title

        if game_id is not None:
            payload["game_id"] = game_id
        if language is not None:
            payload["broadcaster_language"] = language
        if delay is not None:
            if not 0 <= delay <= 900:
                raise ValueError("Stream delay must be between 0 and 900 seconds.")
            payload["delay"] = delay

        if not payload:
            raise ValueError("At least one channel field must be provided.")

        await self._request(
            "PATCH",
            "/channels",
            params={"broadcaster_id": broadcaster_id},
            json=payload,
        )

    async def search_categories(self, query: str, *, first: int = 10) -> list[dict[str, Any]]:
        """Search Twitch categories/games for a stream category selector."""
        clean_query = query.strip()
        if not clean_query:
            return []
        if not 1 <= first <= 100:
            raise ValueError("The result count must be between 1 and 100.")

        result = await self._request(
            "GET",
            "/search/categories",
            params={"query": clean_query, "first": first},
        )
        return result.get("data", [])
