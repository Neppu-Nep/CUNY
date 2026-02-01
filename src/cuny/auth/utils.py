import logging
import time
import urllib.parse as urlparse
from http.cookies import SimpleCookie
from typing import Any

import bs4
from mintotp import totp

from cuny.auth.models import OAAProcessData

logger = logging.getLogger(__name__)


class TOTPGenerator:
    """
    Simple TOTP generator using the shared secret.

    Attributes:
        key (str): The shared secret key.
    """

    def __init__(self, key: str) -> None:
        self.key: str = key

    def generate(self) -> str:
        """Generate a TOTP code."""
        return totp(self.key)

    def __call__(self) -> str:
        return self.generate()


def parse_cookie_str(cookie_str: str) -> dict[str, str]:
    """
    Parse a raw browser cookie string into a dictionary.

    Args:
        cookie_str: Raw cookie string (e.g., "key=value; key2=value2").

    Returns:
        dict[str, str]: A dictionary of cookie names and values.
    """
    cookie: SimpleCookie[str] = SimpleCookie()
    cookie.load(cookie_str)
    return {key: morsel.value for key, morsel in cookie.items()}


def parse_oaa_form(html: str) -> dict[str, str] | None:
    """
    Parse the OAA authentication form from HTML content.

    Args:
        html: The HTML content of the page.

    Returns:
        dict[str, str] | None: A dictionary of form inputs, or None if not found.
    """
    soup = bs4.BeautifulSoup(html, "html.parser")
    oaa_form = soup.find("form")

    if oaa_form is None:
        return None

    return {
        input_tag["name"]: input_tag.get("value", "")
        for input_tag in oaa_form.find_all("input")
        if input_tag.has_attr("name")
    }


def parse_oaa_redirect_params(location_header: str) -> OAAProcessData:
    """
    Parse the OAA redirect URL to extract process data.

    Args:
        location_header: The 'Location' header from the redirect response.

    Returns:
        OAAProcessData: Extracted process data.
    """
    redirect_url = urlparse.urlparse(location_header)
    query_params = urlparse.parse_qs(redirect_url.query)

    return OAAProcessData(
        reqTok=query_params["reqTok"][0],
        randomId=int(time.time() * 1000) % 1000,
        tstok=query_params["tstok"][0],
    )


def parse_totp_redirect(
    process_response_json: dict[str, Any],
) -> tuple[urlparse.ParseResult, dict[str, list[str]]]:
    """
    Parse the TOTP redirect URL from the process response JSON.

    Args:
        process_response_json: The JSON response from the process step.

    Returns:
        tuple: The parsed URL and its query parameters.
    """
    redirect_url = urlparse.urlparse(process_response_json["redirectUrl"])
    query_params = urlparse.parse_qs(redirect_url.query)
    return redirect_url, query_params


def parse_tap_token(tap_token_response_json: dict[str, Any]) -> str:
    """
    Extract the tap_token from the response JSON.

    Args:
        tap_token_response_json: The JSON response containing the tap token.

    Returns:
        str: The extracted tap token.
    """
    return tap_token_response_json["actionData"]["tap_token"]


def parse_saml_response(html: str) -> str | None:
    """
    Parse the SAMLResponse value from the HTML.

    Args:
        html: The HTML content.

    Returns:
        str | None: The SAMLResponse value, or None if not found.
    """
    soup = bs4.BeautifulSoup(html, "html.parser")
    saml_input = soup.find("input", {"name": "SAMLResponse"})
    if saml_input:
        return saml_input.get("value")
    return None


__all__ = [
    "TOTPGenerator",
    "parse_cookie_str",
    "parse_oaa_form",
    "parse_oaa_redirect_params",
    "parse_totp_redirect",
    "parse_tap_token",
    "parse_saml_response",
]
