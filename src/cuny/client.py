import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from cuny.auth import AsyncAuth, TOTPGenerator
from cuny.brightspace import AsyncBrightspaceService
from cuny.schedulebuilder import AsyncScheduleBuilderService

logger = logging.getLogger(__name__)


@dataclass
class AsyncCUNYClient:
    """
    Asynchronous client for accessing CUNY services.

    Attributes:
        auth (AsyncAuth): The asynchronous authentication handler.
    """

    auth: AsyncAuth
    _keepalive_task: asyncio.Task[None] | None = field(default=None, init=False)
    _stop_keepalive: asyncio.Event = field(default_factory=asyncio.Event, init=False)
    _brightspace: AsyncBrightspaceService | None = field(default=None, init=False)
    _schedule_builder: AsyncScheduleBuilderService | None = field(
        default=None, init=False
    )

    @classmethod
    async def login_with_username_and_password(
        cls,
        username: str,
        password: str,
        totp_code: str | None = None,
        totp_generator: TOTPGenerator | None = None,
    ) -> "AsyncCUNYClient":
        """
        Initialize the client by logging in with username and password.

        Args:
            username: CUNYfirst username.
            password: CUNYfirst password.
            totp_code: A one-time TOTP code if available.
            totp_generator: A generator for TOTP codes if needed.

        Returns:
            AsyncCUNYClient: An authenticated client instance.
        """
        auth = AsyncAuth(
            username=username,
            password=password,
            totp_code=totp_code,
            totp_generator=totp_generator,
        )
        await auth.login()
        return cls(auth)

    @classmethod
    def login_with_cookies(cls, cookies: str) -> "AsyncCUNYClient":
        """
        Initialize the client using an existing cookie string.

        Args:
            cookies: A string of semi-colon separated cookies.

        Returns:
            AsyncCUNYClient: A client instance initialized with the given session.
        """
        auth = AsyncAuth(cookies_str=cookies)
        return cls(auth)

    @property
    def brightspace(self) -> AsyncBrightspaceService:
        """Access the Brightspace service."""
        if self._brightspace is None:
            self._brightspace = AsyncBrightspaceService(
                client=self, master_session=self.auth.session
            )
        return self._brightspace

    @property
    def schedule_builder(self) -> AsyncScheduleBuilderService:
        """Access the Schedule Builder service."""
        if self._schedule_builder is None:
            self._schedule_builder = AsyncScheduleBuilderService(
                client=self, master_session=self.auth.session
            )
        return self._schedule_builder

    def start_keepalive(self, interval_minutes: int = 15) -> None:
        """Start a background task to keep the session alive."""
        if self._keepalive_task and not self._keepalive_task.done():
            return
        self._stop_keepalive.clear()
        self._keepalive_task = asyncio.create_task(
            self._keepalive_loop(interval_minutes)
        )

    async def stop_keepalive(self) -> None:
        """Stop the background keepalive task."""
        self._stop_keepalive.set()
        if self._keepalive_task:
            try:
                await asyncio.wait_for(self._keepalive_task, timeout=5)
            except asyncio.TimeoutError:
                logger.warning("Keepalive task timed out during stop")
            except asyncio.CancelledError:
                pass

    async def close(self) -> None:
        """Gracefully stop keepalive and close underlying HTTP session."""
        await self.stop_keepalive()
        try:
            await self.auth.close()
        except Exception:
            logger.exception("Error closing auth session")

    async def __aenter__(self) -> "AsyncCUNYClient":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        await self.close()
        return False

    async def _keepalive_loop(self, interval_minutes: int) -> None:
        while not self._stop_keepalive.is_set():
            try:
                await self.auth.keep_session_alive()
            except Exception:
                logger.exception("Keepalive failed (continuing)")

            try:
                await asyncio.wait_for(
                    self._stop_keepalive.wait(), timeout=interval_minutes * 60
                )
                break
            except asyncio.TimeoutError:
                continue
