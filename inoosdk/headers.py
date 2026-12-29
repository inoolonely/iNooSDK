from __future__ import annotations

import re
from typing import Any

_API_HEADERS: dict[str, Any] = {
    "Accept": "*/*",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Dest": "empty",
    "Upgrade-Insecure-Requests": None,
    "Sec-Fetch-User": None,
}


def is_client_hints_enabled(profile: dict[str, Any] | None) -> bool:
    return bool(profile and isinstance(profile.get("brands"), list) and len(profile["brands"]) > 0)


def _resolve_platform_name(profile: dict[str, Any]) -> str:
    if profile.get("platform"):
        return str(profile["platform"])
    os_name = str(
        ((profile.get("uaInfo") or {}).get("os") or {}).get("name") or profile.get("os") or ""
    ).lower()
    return "Android" if "android" in os_name else "Windows"


def _format_brand_list(items: list[dict[str, Any]]) -> str:
    return ", ".join(f'"{b["brand"]}";v="{b["version"]}"' for b in items)


def _normalize_brand_list(items: Any) -> list[dict[str, str]]:
    if not isinstance(items, list):
        return []
    return [{"brand": str(b["brand"]), "version": str(b["version"])} for b in items]


_NAVIGATION_HEADERS: dict[str, str] = {
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-User": "?1",
    "Sec-Fetch-Dest": "document",
}


def build_headers(
    profile: dict[str, Any] | None,
    *,
    high_entropy: bool = False,
    navigation: bool = False,
    api: bool = False,
    extra_headers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not profile:
        return dict(extra_headers or {})

    headers: dict[str, Any] = {}
    ua = str(profile.get("userAgent") or "")
    lang = str(profile.get("language") or "")

    if lang:
        headers["Accept-Language"] = lang
    if ua:
        headers["User-Agent"] = ua

    if ua and is_client_hints_enabled(profile):
        headers["Sec-Ch-Ua"] = _format_brand_list(profile["brands"])
        headers["Sec-Ch-Ua-Mobile"] = "?1" if profile.get("mobile") else "?0"
        headers["Sec-Ch-Ua-Platform"] = f'"{_resolve_platform_name(profile)}"'

        if high_entropy:
            arch = profile.get("arch") or "x86"
            bitness = profile.get("bitness") or "64"
            if re.search(r"Win64|x64|WOW64", ua):
                arch = "x86"
                bitness = "64"
            elif re.search(r"arm|aarch64", ua, re.I):
                arch = "arm"
                bitness = "64"

            ua_full = profile.get("uaFullVersion") or ""
            full_ver = (
                ua_full
                if ua_full and len(str(ua_full).split(".")) >= 4
                else ((profile.get("uaInfo") or {}).get("browser") or {}).get("version") or ""
            )

            headers["Sec-Ch-Ua-Platform-Version"] = f'"{profile.get("platformVersion") or "15.0.0"}"'
            headers["Sec-Ch-Ua-Arch"] = f'"{arch}"'
            headers["Sec-Ch-Ua-Bitness"] = f'"{bitness}"'
            if full_ver:
                headers["Sec-Ch-Ua-Full-Version"] = f'"{full_ver}"'
            full_list = profile.get("fullVersionList")
            if isinstance(full_list, list) and full_list:
                headers["Sec-Ch-Ua-Full-Version-List"] = _format_brand_list(full_list)

    if navigation:
        for k, v in _NAVIGATION_HEADERS.items():
            headers.setdefault(k, v)
    elif api:
        for k, v in _API_HEADERS.items():
            headers.setdefault(k, v)

    if extra_headers:
        headers.update(extra_headers)

    return headers


def build_user_agent_metadata(profile: dict[str, Any] | None) -> dict[str, Any] | None:
    if not profile or not is_client_hints_enabled(profile):
        return None
    return {
        "brands": _normalize_brand_list(profile.get("brands")),
        "fullVersionList": _normalize_brand_list(profile.get("fullVersionList")),
        "fullVersion": profile.get("uaFullVersion")
        or ((profile.get("uaInfo") or {}).get("browser") or {}).get("version")
        or "",
        "platform": _resolve_platform_name(profile),
        "platformVersion": profile.get("platformVersion") or "15.0.0",
        "architecture": profile.get("arch") or "x86",
        "model": profile.get("model") or "",
        "mobile": bool(profile.get("mobile")),
        "bitness": str(profile.get("bitness") or "64"),
        "wow64": False,
    }
