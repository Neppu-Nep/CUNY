import abc
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import backoff
import httpx

from cuny.exceptions import ServiceAuthError

if TYPE_CHECKING:
    from cuny.client import AsyncCUNYClient

logger = logging.getLogger(__name__)


@dataclass
class AsyncBaseService(abc.ABC):
    """
    Abstract base class for all asynchronous CUNY services.

    Attributes:
        master_session (httpx.AsyncClient): The shared async HTTP session.
        client (AsyncCUNYClient): Ref to main client for re-auth.
    """

    master_session: httpx.AsyncClient
    client: "AsyncCUNYClient"

    @abc.abstractmethod
    def response_indicates_auth_failure(self, response: httpx.Response) -> bool:
        """
        Check if response status indicates an auth failure (401/403).

        Args:
            response: The HTTP response to check.

        Returns:
            bool: True if auth failed, False otherwise.
        """
        pass

    @abc.abstractmethod
    async def refresh_service_session(self) -> None:
        """Refresh the service-specific session (e.g. obtain new tokens)."""
        pass

    @backoff.on_exception(backoff.expo, httpx.RequestError, max_tries=2)
    async def _send_request_with_retry(
        self, method: str, url: str, **kwargs: Any
    ) -> httpx.Response:
        """
        Executes an HTTP request with automatic retries for network failures.
        """
        return await self.master_session.request(method, url, **kwargs)

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        """
        Internal request wrapper associated with auto-reauth logic.

        Args:
            method: HTTP method (GET, POST).
            url: Target URL.
            **kwargs: Additional args passed to httpx.

        Returns:
            httpx.Response: The successful response.

        Raises:
            ServiceAuthError: If authentication fails even after retries/re-login.
        """
        kwargs.setdefault("timeout", 10)

        response = await self._send_request_with_retry(method, url, **kwargs)
        if not self.response_indicates_auth_failure(response):
            return response

        logger.debug("Auth failure detected. Refreshing service session.")
        await self.refresh_service_session()
        response = await self._send_request_with_retry(method, url, **kwargs)
        if not self.response_indicates_auth_failure(response):
            return response

        if self.client.auth and self.client.auth.can_auto_relogin:
            logger.warning(
                "Service session refresh failed. Attempting full client relogin."
            )
            await self.client.auth.login()
            response = await self._send_request_with_retry(method, url, **kwargs)
            if not self.response_indicates_auth_failure(response):
                return response

        raise ServiceAuthError(
            f"Persistent auth failure for {method} {url} after refresh and relogin."
        )

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        """Execute a GET request."""
        return await self._request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> httpx.Response:
        """Execute a POST request."""
        return await self._request("POST", url, **kwargs)
