from __future__ import annotations

import json
import time
from http.cookiejar import Cookie, CookieJar, MozillaCookieJar
from pathlib import Path
from typing import Any


def _detect_format(path: Path, fmt: str | None) -> str:
    if fmt:
        norm = fmt.strip().lower()
        if norm in ("netscape", "txt"):
            return "netscape"
        return "json"
    return "netscape" if path.suffix.lower() == ".txt" else "json"


def _extract_jar(session_or_jar: Any) -> CookieJar:
    if isinstance(session_or_jar, CookieJar):
        return session_or_jar
    cookies = getattr(session_or_jar, "cookies", None)
    if cookies is not None:
        jar = getattr(cookies, "jar", None)
        if isinstance(jar, CookieJar):
            return jar
        if isinstance(cookies, CookieJar):
            return cookies
    raise TypeError("Expected a CookieJar or curl_cffi Session with .cookies.jar")


def _cookie_to_dict(cookie: Cookie) -> dict[str, Any]:
    return {
        "name": cookie.name,
        "value": cookie.value,
        "domain": cookie.domain,
        "path": cookie.path or "/",
        "secure": bool(cookie.secure),
        "expires": cookie.expires,
        "httpOnly": bool(cookie.has_nonstandard_attr("HttpOnly") or cookie.has_nonstandard_attr("httponly")),
    }


def _dict_to_cookie(data: dict[str, Any]) -> Cookie:
    domain = str(data.get("domain") or "")
    raw_exp = data.get("expires") if data.get("expires") is not None else data.get("expirationDate")
    expires: int | None = None
    if raw_exp is not None:
        try:
            expires = int(float(raw_exp))
        except (TypeError, ValueError):
            expires = None
    http_only = bool(data.get("httpOnly"))
    return Cookie(
        version=0,
        name=str(data["name"]),
        value=str(data.get("value") or ""),
        port=None,
        port_specified=False,
        domain=domain,
        domain_specified=bool(domain),
        domain_initial_dot=domain.startswith("."),
        path=str(data.get("path") or "/"),
        path_specified=True,
        secure=bool(data.get("secure", False)),
        expires=expires,
        discard=expires is None,
        comment=None,
        comment_url=None,
        rest={"HttpOnly": ""} if http_only else {},
        rfc2109=False,
    )


def save_cookies(
    session_or_jar: Any,
    path: str | Path | None = None,
    *,
    fmt: str | None = None,
    ignore_expired: bool = True,
) -> Path:
    target = path or getattr(session_or_jar, "inoo_cookie_file", None)
    if not target:
        raise ValueError("path is required when session has no inoo_cookie_file")
    out_path = Path(target)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    jar = _extract_jar(session_or_jar)
    now = int(time.time())
    kind = _detect_format(out_path, fmt)

    if kind == "netscape":
        moz = MozillaCookieJar(str(out_path))
        for c in jar:
            if ignore_expired and c.is_expired(now):
                continue
            moz.set_cookie(c)
        moz.save(ignore_discard=True, ignore_expires=not ignore_expired)
        return out_path

    items = [
        _cookie_to_dict(c)
        for c in jar
        if not (ignore_expired and c.is_expired(now))
    ]
    out_path.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path


def load_cookies(
    path: str | Path,
    *,
    fmt: str | None = None,
    ignore_expired: bool = True,
) -> CookieJar:
    in_path = Path(path)
    jar = CookieJar()
    if not in_path.is_file():
        return jar

    now = int(time.time())
    kind = _detect_format(in_path, fmt)

    if kind == "netscape":
        moz = MozillaCookieJar(str(in_path))
        moz.load(ignore_discard=True, ignore_expires=not ignore_expired)
        for c in moz:
            if ignore_expired and c.is_expired(now):
                continue
            jar.set_cookie(c)
        return jar

    raw = json.loads(in_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        return jar
    for entry in raw:
        if not isinstance(entry, dict) or not entry.get("name"):
            continue
        cookie = _dict_to_cookie(entry)
        if ignore_expired and cookie.is_expired(now):
            continue
        jar.set_cookie(cookie)
    return jar


def apply_cookies(
    session: Any,
    path: str | Path,
    *,
    fmt: str | None = None,
    ignore_expired: bool = True,
) -> int:
    loaded = load_cookies(path, fmt=fmt, ignore_expired=ignore_expired)
    target_jar = _extract_jar(session)
    count = 0
    for c in loaded:
        target_jar.set_cookie(c)
        count += 1
    return count


def warmup(
    session: Any,
    url: str,
    *,
    cookie_file: str | Path | None = None,
    **kwargs: Any,
) -> Any:
    resp = session.get(url, **kwargs)
    target = cookie_file or getattr(session, "inoo_cookie_file", None)
    if target:
        save_cookies(session, target)
    return resp


async def warmup_async(
    session: Any,
    url: str,
    *,
    cookie_file: str | Path | None = None,
    **kwargs: Any,
) -> Any:
    resp = await session.get(url, **kwargs)
    target = cookie_file or getattr(session, "inoo_cookie_file", None)
    if target:
        save_cookies(session, target)
    return resp
