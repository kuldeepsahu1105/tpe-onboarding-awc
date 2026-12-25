"""Read engine choices from Blueprint documents and the AWC Console catalog."""

from __future__ import annotations

import base64
import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import yaml


def blueprint_engines(text: str) -> list[dict]:
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid Blueprint YAML: {exc}") from exc
    if not isinstance(document, dict) or document.get("kind") != "Blueprint":
        raise ValueError("Expected a Blueprint resource")
    spec = document.get("spec")
    instances = spec.get("instances") if isinstance(spec, dict) else None
    if not isinstance(instances, list) or not instances:
        raise ValueError("Blueprint must contain spec.instances")
    result = []
    for instance in instances:
        if not isinstance(instance, dict) or not all(
            isinstance(instance.get(k), (str, int, float)) and not isinstance(instance.get(k), bool)
            and str(instance[k]).strip() for k in ("name", "engine", "minimumVersion")
        ):
            raise ValueError("Each imported instance needs name, engine and minimumVersion")
        reuse = instance.get("reuseOnly")
        if reuse is not None and not isinstance(reuse, bool):
            raise ValueError("Imported reuseOnly must be a boolean")
        result.append({"instance": instance["name"], "engine": instance["engine"],
                       "minimumVersion": str(instance["minimumVersion"]), "reuseOnly": reuse})
    return result


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _validate_url(base_url: str) -> str:
    if not isinstance(base_url, str):
        raise ValueError("An HTTPS service URL is required")
    url = urlsplit(base_url.strip())
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or url.query or url.fragment):
        raise ValueError("Service URL must be an HTTPS URL without credentials, query or fragment")
    return base_url.strip().rstrip("/")


def _json_request(request: Request) -> dict:
    try:
        with build_opener(_NoRedirect).open(request, timeout=15) as response:
            data = response.read(2 * 1024 * 1024 + 1)
            if len(data) > 2 * 1024 * 1024:
                raise ValueError("Service response is too large")
        result = json.loads(data)
    except HTTPError as exc:
        raise ValueError(f"Service request failed (HTTP {exc.code}); check access and URL") from exc
    except (URLError, OSError, json.JSONDecodeError) as exc:
        raise ValueError("Could not read the service response; check URL, TLS and connection") from exc
    if not isinstance(result, dict):
        raise ValueError("Service returned an unexpected response")
    return result


def exchange_access_key(base_url: str, client_id: str, client_secret: str) -> dict:
    """Exchange access key credentials for a short-lived JWT using the Auth API."""
    base = _validate_url(base_url)
    if not isinstance(client_id, str) or not client_id or not isinstance(client_secret, str) or not client_secret:
        raise ValueError("Client ID and client secret are required")
    credentials = f"{quote_plus(client_id)}:{quote_plus(client_secret)}".encode("ascii")
    authorization = base64.b64encode(credentials).decode("ascii")
    request = Request(base + "/api/v1/auth/access-keys/token", data=b"grant_type=client_credentials",
                      headers={"Authorization": "Basic " + authorization,
                               "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    result = _json_request(request)
    if not isinstance(result.get("access_token"), str) or not result["access_token"] or result.get("token_type", "").lower() != "bearer":
        raise ValueError("Auth returned an invalid token response")
    return result


def _request(base_url: str, token: str, path: str) -> dict:
    base = _validate_url(base_url)
    if not isinstance(token, str):
        raise ValueError("Console JWT is required")
    if not token.strip() or "\n" in token or "\r" in token:
        raise ValueError("Enter a valid Console JWT")
    request = Request(base + path,
                      headers={"Authorization": "Bearer " + token.strip(), "Accept": "application/json"})
    return _json_request(request)


def list_blueprints(base_url: str, token: str, offset: int = 0) -> dict:
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        raise ValueError("Invalid catalog offset")
    result = _request(base_url, token, f"/api/v1/console/blueprints?limit=100&offset={offset}")
    if not isinstance(result.get("data"), list) or not isinstance(result.get("pagination"), dict):
        raise ValueError("Console returned an invalid Blueprint catalog")
    return result


def blueprint_version(base_url: str, token: str, blueprint_id: int, version_id: int) -> dict:
    if any(not isinstance(i, int) or isinstance(i, bool) or i < 1 for i in (blueprint_id, version_id)):
        raise ValueError("Blueprint and version IDs must be positive integers")
    detail = _request(base_url, token, f"/api/v1/console/blueprints/{blueprint_id}/versions/{version_id}")
    if not isinstance(detail.get("engines"), list):
        raise ValueError("Console returned invalid engine choices")
    return detail
