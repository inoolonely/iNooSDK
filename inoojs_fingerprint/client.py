from __future__ import annotations

from pathlib import Path
from typing import Any

from .cookies import load_cookies
from .headers import build_headers
from .profile import generate_profile


def _is_profile_object(value: Any) -> bool:
    return bool(isinstance(value, dict) and value.get("userAgent") and value.get("impersonate"))


def _resolve_profile(
    profile_or_options: dict[str, Any] | None = None,
    *,
    impersonate: str | None = None,
    platform: str | None = None,
    browser: str | None = None,
    country: str | None = None,
    language: str | None = None,
    timezone: str | None = None,
    seed: int | None = None,
    identity_key: str | None = None,
) -> dict[str, Any]:
    if _is_profile_object(profile_or_options) and not any(
        v is not None for v in (impersonate, platform, browser, country, language, timezone, seed, identity_key)
    ):
        return profile_or_options  # type: ignore[return-value]
    return generate_profile(
        profile_or_options,
        platform=platform,
        browser=browser,
        impersonate=impersonate,
        country=country,
        language=language,
        timezone=timezone,
        seed=seed,
        identity_key=identity_key,
    )


def get_session_options(
    profile_or_options: dict[str, Any] | None = None,
    *,
    impersonate: str | None = None,
    platform: str | None = None,
    browser: str | None = None,
    country: str | None = None,
    language: str | None = None,
    timezone: str | None = None,
    seed: int | None = None,
    identity_key: str | None = None,
    cookie_file: str | Path | None = None,
    high_entropy: bool = False,
    navigation: bool = False,
    api: bool = False,
    headers: dict[str, Any] | None = None,
    **session_kwargs: Any,
) -> dict[str, Any]:
    profile = _resolve_profile(
        profile_or_options,
        impersonate=impersonate,
        platform=platform,
        browser=browser,
        country=country,
        language=language,
        timezone=timezone,
        seed=seed,
        identity_key=identity_key,
    )
    req_headers = build_headers(
        profile,
        high_entropy=high_entropy,
        navigation=navigation,
        api=api,
        extra_headers=headers,
    )
    opts: dict[str, Any] = {
        "impersonate": profile["impersonate"],
        "headers": req_headers,
        **session_kwargs,
    }
    if cookie_file and "cookies" not in opts:
        cookie_path = Path(cookie_file)
        if cookie_path.is_file():
            opts["cookies"] = load_cookies(cookie_path)
    return opts


def create_session(
    profile_or_options: dict[str, Any] | None = None,
    *,
    impersonate: str | None = None,
    platform: str | None = None,
    browser: str | None = None,
    country: str | None = None,
    language: str | None = None,
    timezone: str | None = None,
    seed: int | None = None,
    identity_key: str | None = None,
    cookie_file: str | Path | None = None,
    high_entropy: bool = False,
    navigation: bool = False,
    api: bool = False,
    headers: dict[str, Any] | None = None,
    **session_kwargs: Any,
) -> Any:
    from curl_cffi.requests import Session

    profile = _resolve_profile(
        profile_or_options,
        impersonate=impersonate,
        platform=platform,
        browser=browser,
        country=country,
        language=language,
        timezone=timezone,
        seed=seed,
        identity_key=identity_key,
    )
    opts = get_session_options(
        profile,
        cookie_file=cookie_file,
        high_entropy=high_entropy,
        navigation=navigation,
        api=api,
        headers=headers,
        **session_kwargs,
    )
    session = Session(**opts)
    session.inoo_profile = profile
    session.inoo_impersonate = profile["impersonate"]
    session.inoo_cookie_file = Path(cookie_file) if cookie_file else None
    return session


def create_async_session(
    profile_or_options: dict[str, Any] | None = None,
    *,
    impersonate: str | None = None,
    platform: str | None = None,
    browser: str | None = None,
    country: str | None = None,
    language: str | None = None,
    timezone: str | None = None,
    seed: int | None = None,
    identity_key: str | None = None,
    cookie_file: str | Path | None = None,
    high_entropy: bool = False,
    navigation: bool = False,
    api: bool = False,
    headers: dict[str, Any] | None = None,
    **session_kwargs: Any,
) -> Any:
    from curl_cffi.requests import AsyncSession

    profile = _resolve_profile(
        profile_or_options,
        impersonate=impersonate,
        platform=platform,
        browser=browser,
        country=country,
        language=language,
        timezone=timezone,
        seed=seed,
        identity_key=identity_key,
    )
    opts = get_session_options(
        profile,
        cookie_file=cookie_file,
        high_entropy=high_entropy,
        navigation=navigation,
        api=api,
        headers=headers,
        **session_kwargs,
    )
    session = AsyncSession(**opts)
    session.inoo_profile = profile
    session.inoo_impersonate = profile["impersonate"]
    session.inoo_cookie_file = Path(cookie_file) if cookie_file else None
    return session


def request(
    method: str,
    url: str,
    *,
    profile: dict[str, Any] | None = None,
    impersonate: str | None = None,
    platform: str | None = None,
    browser: str | None = None,
    country: str | None = None,
    language: str | None = None,
    timezone: str | None = None,
    seed: int | None = None,
    identity_key: str | None = None,
    high_entropy: bool = False,
    navigation: bool = False,
    api: bool = False,
    headers: dict[str, Any] | None = None,
    **kwargs: Any,
) -> Any:
    with create_session(
        profile,
        impersonate=impersonate,
        platform=platform,
        browser=browser,
        country=country,
        language=language,
        timezone=timezone,
        seed=seed,
        identity_key=identity_key,
        high_entropy=high_entropy,
        navigation=navigation,
        api=api,
        headers=headers,
    ) as session:
        return session.request(method, url, **kwargs)


def get(url: str, **kwargs: Any) -> Any:
    return request("GET", url, **kwargs)


def post(url: str, **kwargs: Any) -> Any:
    return request("POST", url, **kwargs)
