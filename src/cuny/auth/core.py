import logging
import urllib.parse as urlparse
from json import JSONDecodeError
from typing import Any

import httpx
from backoff import expo, on_exception
from pydantic import SecretStr

from cuny.auth.models import Credentials, TOTPSubmitData
from cuny.auth.utils import (
    TOTPGenerator,
    parse_cookie_str,
    parse_oaa_form,
    parse_oaa_redirect_params,
    parse_saml_response,
    parse_tap_token,
    parse_totp_redirect
)
from cuny.constants import AUTH, BRIGHTSPACE, CUNYFIRST, SCHEDULE_BUILDER
from cuny.exceptions import (
    APIError,
    CUNYError,
    CUNYfirstDownException,
    LoginException,
    NotFoundError
)

logger = logging.getLogger(__name__)


class AsyncAuth:
    """
    Asynchronous authentication handler for CUNYfirst.

    Attributes:
        username (str | None): CUNYfirst username.
        session (httpx.AsyncClient): The asynchronous HTTP session.
    """

    def __init__(
        self,
        username: str | None = None,
        password: str | None = None,
        totp_code: str | None = None,
        totp_generator: TOTPGenerator | None = None,
        cookies_str: str | None = None,
    ) -> None:
        self.username = username
        self._password: SecretStr | None = SecretStr(password) if password else None
        self.totp_code = totp_code
        self.totp_generator = totp_generator

        self.brightspace_token: str | None = None
        self.can_auto_relogin: bool = bool(username and password and totp_generator)

        self.session: httpx.AsyncClient = httpx.AsyncClient(timeout=10.0)
        self.session.headers.update({"User-Agent": "Nep-CUNY/0.1"})
        if cookies_str:
            self.session.cookies.update(parse_cookie_str(cookies_str))

    @property
    def password(self) -> str | None:
        return self._password.get_secret_value() if self._password else None

    @password.setter
    def password(self, value: str | None) -> None:
        self._password = SecretStr(value) if value else None

    def export_cookies(self) -> str:
        """Export session cookies as a string."""
        return "; ".join([f"{c.name}={c.value}" for c in self.session.cookies.jar])

    def _handle_request_error(self, error: httpx.RequestError) -> None:
        raise APIError(f"Request failed: {error}") from error

    def _check_portal_down(self, response: httpx.Response) -> None:
        if response.status_code >= 500:
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as e:
                raise CUNYfirstDownException(
                    f"CUNY server error ({response.status_code})"
                ) from e

        if str(response.url) == CUNYFIRST.PORTAL_DOWN_URL:
            raise CUNYfirstDownException("CUNYfirst portal is down for maintenance.")

    def _resolve_totp_code(self) -> str:
        """Resolve a TOTP code."""
        if self.totp_code is not None:
            code = self.totp_code
            self.totp_code = None
            return code

        if self.totp_generator is not None:
            return self.totp_generator.generate()

        raise LoginException(
            "TOTP code required: provide a one-time code or a TOTPGenerator"
        )

    @on_exception(expo, httpx.RequestError, max_tries=3)
    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        kwargs.setdefault("follow_redirects", True)
        if "allow_redirects" in kwargs:
            kwargs["follow_redirects"] = kwargs.pop("allow_redirects")

        try:
            response: httpx.Response = await self.session.request(method, url, **kwargs)
        except httpx.RequestError as e:
            self._handle_request_error(e)
            raise e

        self._check_portal_down(response)
        return response

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        logger.debug(f"GET {url}")
        response = await self._request("GET", url, **kwargs)
        if response.is_error:
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404:
                    raise NotFoundError(f"Resource not found: {url}") from e
                raise APIError(f"HTTP Error {e.response.status_code}") from e
        return response

    async def post(self, url: str, **kwargs: Any) -> httpx.Response:
        logger.debug(f"POST {url}")
        response = await self._request("POST", url, **kwargs)
        if response.is_error:
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404:
                    raise NotFoundError(f"Resource not found: {url}") from e
                raise APIError(f"HTTP Error {e.response.status_code}") from e
        return response

    async def login(self) -> None:
        """
        Perform the full login flow sequentially.
        """
        if not (self.username and self.password):
            raise LoginException("Username and password are required for login.")

        # Helper variables to satisfy type checker
        username: str = self.username
        password: str = self.password

        logger.info("Logging in to CUNYfirst...")
        self.session.cookies.clear()

        # Step 1: Initial Page Load & Credentials Submission
        auth_response = await self._step_1_submit_credentials(username, password)

        # Step 2: OAA Flow (Form parsing -> Auth -> Process)
        process_response = await self._step_2_perform_oaa_flow(auth_response)

        # Step 3: TOTP Flow (Redirect -> Token Validation -> TAP Token)
        tap_token = await self._step_3_perform_totp_flow(process_response)

        # Step 4: Finalize Login
        await self._step_4_finalize_login(tap_token)
        logger.info("Login to CUNYfirst completed successfully.")

    async def _step_1_submit_credentials(
        self, username: str, password: str
    ) -> httpx.Response:
        """Load the base URL and submit username/password."""
        await self.get(CUNYFIRST.BASE_URL)
        return await self.post(
            AUTH.SUBMIT_URL,
            data=Credentials(username=username, password=password).model_dump(
                mode="json"
            ),
        )

    async def _step_2_perform_oaa_flow(
        self, auth_response: httpx.Response
    ) -> httpx.Response:
        """Handle the OAA authentication redirect dance."""
        oaa_data = parse_oaa_form(auth_response.text)
        if not oaa_data:
            raise LoginException("OAA auth form not found.")

        auth_response = await self.post(
            AUTH.OAA_AUTH_URL, data=oaa_data, allow_redirects=False
        )
        if "Location" not in auth_response.headers:
            raise LoginException("OAA Auth failed: No redirect location header.")

        try:
            process_data = parse_oaa_redirect_params(auth_response.headers["Location"])
        except (KeyError, IndexError) as e:
            raise LoginException(f"Failed to parse OAA redirect params: {e}")

        return await self.post(AUTH.OAA_PROCESS_URL, data=process_data.model_dump())

    async def _step_3_perform_totp_flow(
        self, process_response: httpx.Response
    ) -> str:  # Returns tap_token
        """Handle TOTP verification and retrieval of the final tap token."""
        try:
            totp_redirect_url, totp_query_params = parse_totp_redirect(
                process_response.json()
            )
        except (JSONDecodeError, KeyError) as e:
            raise LoginException("Failed to parse OAA process JSON response.") from e

        totp_response = await self.get(f"{AUTH.OAA_TOTP_URL}?{totp_redirect_url.query}")

        try:
            validation_token = totp_response.json().get("validationToken")
            if not validation_token:
                raise LoginException("Validation token missing from TOTP response.")

            totp_data = TOTPSubmitData(
                cid=totp_query_params["cid"][0],
                nonce=totp_query_params["nonce"][0],
                validationToken=validation_token,
                otpValue=self._resolve_totp_code(),
            )
        except (JSONDecodeError, KeyError, IndexError) as e:
            raise LoginException("Failed to construct TOTP payload.") from e

        totp_submit_response = await self.post(
            AUTH.OAA_TOTP_URL, data=totp_data.model_dump(), allow_redirects=False
        )

        if "Location" not in totp_submit_response.headers:
            raise LoginException("TOTP failed: Invalid code or no redirect.")

        tap_token_url = f"{AUTH.OAA_REDIRECT_URL}?{urlparse.urlparse(totp_submit_response.headers['Location']).query}"
        tap_token_response = await self.get(tap_token_url)

        try:
            return parse_tap_token(tap_token_response.json())
        except (JSONDecodeError, KeyError) as e:
            raise LoginException("Failed to extract final tap_token.") from e

    async def _step_4_finalize_login(self, tap_token: str) -> None:
        """Submit the TAP token and refresh sub-sessions."""
        await self.post(AUTH.SUBMIT_URL, data={"tap_token": tap_token})
        await self.refresh_schedule_builder_session()
        await self.refresh_brightspace_session()

    async def refresh_schedule_builder_session(self) -> None:
        """Refresh the Schedule Builder sub-session."""
        await self.get(SCHEDULE_BUILDER.MAIN_URL)

    async def refresh_brightspace_session(self) -> None:
        """Refresh the Brightspace sub-session."""
        result = await self.get(BRIGHTSPACE.BASE_URL)
        if "window['SchoolUrl'] = \"brightspace.cuny.edu\"" not in result.text:
            saml_value = parse_saml_response(result.text)
            if not saml_value:
                raise LoginException(
                    "Brightspace handshake failed: SAMLResponse input not found"
                )
            await self.post(
                BRIGHTSPACE.SAML_LOGIN_URL, data={"SAMLResponse": saml_value}
            )

        try:
            response = await self.get(BRIGHTSPACE.XSRF_TOKENS_URL)
            xsrf_token = response.json().get("referrerToken")
        except JSONDecodeError as e:
            raise LoginException("Brightspace XSRF response was not valid JSON") from e

        if not xsrf_token:
            raise LoginException(
                "Brightspace handshake failed: XSRF token not obtained"
            )

        access_token_response = await self.post(
            BRIGHTSPACE.TOKEN_URL,
            data={"scope": "*:*:*"},
            headers={"x-csrf-token": xsrf_token},
        )

        try:
            access_token = access_token_response.json().get("access_token")
        except JSONDecodeError as e:
            raise LoginException("Brightspace Token response was not valid JSON") from e

        if not access_token:
            raise LoginException(
                "Brightspace handshake failed: access token not obtained"
            )

        self.brightspace_token = access_token

    async def keep_session_alive(self) -> None:
        try:
            await self.get(CUNYFIRST.PING_URL)
        except CUNYError as exc:
            logger.warning(f"Keepalive ping failed: {exc}")

    async def close(self) -> None:
        await self.session.aclose()
