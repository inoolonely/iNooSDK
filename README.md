<p align="center">
  <img src="./icon/logo.png" alt="iNooJS Logo" width="96" />
</p>

<h1 align="center">iNooJS Fingerprint SDK</h1>

<p align="center">
  <strong>Python HTTP &amp; Hardware Fingerprint Generator cho <code>curl_cffi</code></strong><br />
  Đồng bộ <strong>TLS / HTTP2 (<code>impersonate</code>) · Client Hints (GREASE) · Geo/Timezone/Language · Cookie Jar</strong> — thuần HTTP request, không cần trình duyệt.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-%3E%3D3.10-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python >= 3.10" />
  <img src="https://img.shields.io/badge/engine-curl__cffi-009688?style=flat-square" alt="curl_cffi" />
  <img src="https://img.shields.io/badge/chromium-150--159-4285F4?style=flat-square&logo=googlechrome&logoColor=white" alt="Chromium 150-159" />
  <img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="MIT License" />
</p>

---

## Tổng quan & Giá trị bổ trợ trên `curl_cffi`

`curl_cffi` xử lý tốt tầng **TLS / JA3 / JA4 / HTTP2**, nhưng khi chạy đơn lẻ vẫn bị cố định một vài bộ header mặc định (macOS Chrome, không có Edge mới, thiếu đồng bộ quốc gia/thiết bị, luôn chèn header tải trang HTML ngay cả khi gọi API).

**iNooJS Fingerprint SDK** bổ sung lớp sinh và đồng bộ danh tính đầy đủ lên trên `curl_cffi`:

- **Chromium 150–159 + Thuật toán GREASE chuẩn C++**: Tự sinh `User-Agent`, `Sec-Ch-Ua`, thứ tự brand và cặp GREASE theo đúng công thức `GenerateBrandVersionList` của Chromium cho từng major version.
- **Đa nền tảng nhất quán**: Hỗ trợ `windows` (`chrome` / `edge`) và `android` (`chrome` với `sec-ch-ua-mobile: ?1`, `Linux; Android 10; K`, `model` thiết bị thật).
- **Tách rõ Navigation vs API `fetch()`**: Chế độ `navigation=True` cho tải trang HTML; chế độ `api=True` tự đặt `Accept: */*`, `Sec-Fetch-Mode: cors`, `Sec-Fetch-Dest: empty` và gỡ bỏ `Upgrade-Insecure-Requests` / `Sec-Fetch-User`.
- **Geo ↔ Locale ↔ Timezone Sync**: Truyền `country="VN" | "US" | "DE" | "JP" | ...` để tự khớp `Accept-Language` và múi giờ phổ biến nhất (tránh timezone hiếm), hoặc tra cứu 246 vùng từ `regions.json`.
- **Sticky Identity (`seed` / `identity_key`)**: Cùng một `identity_key` (ví dụ `account_id`) luôn tái tạo chính xác cùng một bộ profile phần cứng, header và `impersonate`.
- **Quản lý Cookie RFC 6265**: Lưu/nạp `CookieJar` dạng JSON (tương thích Cookie-Editor) hoặc Netscape `cookies.txt`, tự lọc cookie hết hạn và hỗ trợ `warmup()` lấy `Set-Cookie` thật từ server.
- **Hồ sơ phần cứng đầy đủ**: Sinh sẵn `webglInfo`, `gpuProfile` (WebGPU limits), `screen`/`viewport`, `processors`, `memoryCapacity` và 9 hệ số nhiễu deterministic (`factors`) để dùng cho các payload/telemetry cần thông số thiết bị.

---

## Cấu trúc thư mục

```text
iNooJS/
├─ pyproject.toml                  # Cấu hình package (Python >= 3.10, curl_cffi >= 0.10.0)
├─ LICENSE
├─ README.md
├─ icon/
│  └─ logo.png
├─ inoojs_fingerprint/
│  ├─ __init__.py                  # Public API exports
│  ├─ profile.py                   # PRNG 32-bit, Chromium GREASE, Geo sync, GPU/Screen/Factors
│  ├─ headers.py                   # build_headers (default / navigation / api / high_entropy) & metadata
│  ├─ cookies.py                   # save_cookies, load_cookies, apply_cookies, warmup / warmup_async
│  ├─ client.py                    # create_session, create_async_session, get_session_options, get/post
│  └─ data/
│     ├─ devices.json              # Danh sách model Android & cấu hình thiết bị
│     ├─ gpus.json                 # Tập GPU Desktop & Mobile
│     ├─ webglInfos.json           # WebGL capability presets
│     └─ regions.json              # Map Region -> danh sách IANA Timezone (246 vùng)
```

---

## Kiến trúc đồng bộ

```mermaid
flowchart LR
    Opts["Options (platform, browser, country, seed / identity_key)"] --> Profile["profile.py + data/*.json"]
    Profile --> Payload["FingerprintProfile (UA, Brands, GPU, Screen, TZ, Factors)"]
    Payload --> Headers["headers.py (Client Hints + Navigation / API CORS)"]
    Cookies["cookies.py (JSON / cookies.txt + warmup)"] --> Client["client.py (curl_cffi Session / AsyncSession)"]
    Headers --> Client
    Payload --> Client
    Client --> Net["HTTP/2 + TLS (impersonate=chrome150) + Proxies passthrough"]
```

---

## Cài đặt

```bash
pip install -e .
```

---

## Hướng dẫn sử dụng

### 1. Tải trang HTML (Navigation) & gọi API `fetch()` (`api=True`)

```python
from inoojs_fingerprint import create_session

# Tải trang HTML (Windows Chrome 150-159, Mỹ)
with create_session(platform="windows", browser="chrome", country="US", seed=101, navigation=True) as s:
    html = s.get("https://example.com/")
    print(s.inoo_impersonate, s.inoo_profile["major"], html.status_code)

# Gọi API CORS/XHR (tự bỏ Upgrade-Insecure-Requests & Sec-Fetch-User)
with create_session(platform="windows", browser="chrome", country="DE", seed=202, api=True) as s:
    res = s.post("https://example.com/api/data", json={"ok": True})
```

### 2. Sticky Identity + Warm-up + Lưu Cookie bền vững

```python
from inoojs_fingerprint import create_session, save_cookies, warmup

# Cùng identity_key + cookie_file -> giữ nguyên danh tính và cookie thật qua nhiều lần chạy
with create_session(
    platform="android",
    browser="chrome",
    country="VN",
    identity_key="acc-01",
    cookie_file="cookies/acc01.json",
    navigation=True,
) as s:
    if not s.cookies:
        warmup(s, "https://example.com/")
    r = s.get("https://example.com/profile")
    save_cookies(s)
```

### 3. Truyền `proxy` / `proxies` trực tiếp cho `curl_cffi` & Async

```python
import asyncio
from inoojs_fingerprint import create_async_session, get

# One-shot GET kèm proxy của curl_cffi
resp = get(
    "https://example.com/",
    country="GB",
    platform="windows",
    browser="edge",
    navigation=True,
    proxies={"http": "http://user:pass@127.0.0.1:8080", "https": "http://user:pass@127.0.0.1:8080"},
)

async def fetch_async() -> None:
    async with create_async_session(country="JP", seed=7, navigation=True) as s:
        r = await s.get("https://example.com/")
        print(r.status_code, s.inoo_profile["timezone"])

asyncio.run(fetch_async())
```

---

## Tham chiếu API

### Profile (`inoojs_fingerprint.profile`)

| Hàm / Hằng số | Mô tả |
|---|---|
| `generate_profile(options=None, *, platform, browser, impersonate, country, language, timezone, location, seed, identity_key)` | Sinh `FingerprintProfile` đầy đủ và đồng bộ theo `seed` hoặc `identity_key`. |
| `resolve_geo_profile(country, rng=None)` | Trả về `country`, `timezone` phổ biến và `language` (`Accept-Language`) từ `_COUNTRY_PROFILES` hoặc `regions.json`. |
| `pick_impersonate(platform, browser, major=None, seed=None)` | Chọn target `curl_cffi` phù hợp (`chrome150`). |
| `make_gpu_profile`, `resolve_webgl_info`, `resolve_screen`, `resolve_factors`, `enforce_hardware_consistency` | Các hàm thành phần sinh phần cứng, WebGL/WebGPU, màn hình và 9 hệ số nhiễu. |
| `CHROMIUM_VERSIONS`, `IMPERSONATE_TARGETS`, `PLATFORM_DEFINITIONS`, `DATASETS`, `Rng`, `hashcode` | Bảng phiên bản, dữ liệu và PRNG 32-bit deterministic. |

### Headers (`inoojs_fingerprint.headers`)

| Hàm | Mô tả |
|---|---|
| `build_headers(profile, *, high_entropy=False, navigation=False, api=False, extra_headers=None)` | Sinh HTTP headers chuẩn theo chế độ (`navigation` / `api` / `high_entropy`). |
| `build_user_agent_metadata(profile)` | Trả về cấu trúc Client Hints metadata đầy đủ (`brands`, `fullVersionList`, `platform`, `platformVersion`, `architecture`, `model`, `mobile`, `bitness`). |
| `is_client_hints_enabled(profile)` | Kiểm tra profile có danh sách `brands` hợp lệ hay không. |

### Client (`inoojs_fingerprint.client`)

| Hàm | Mô tả |
|---|---|
| `get_session_options(...)` | Trả về dict kwargs (`impersonate`, `headers`, `cookies`, cộng toàn bộ `**session_kwargs`) để tự khởi tạo `curl_cffi`. |
| `create_session(...)` | Khởi tạo `curl_cffi.requests.Session` có gắn `.inoo_profile`, `.inoo_impersonate`, `.inoo_cookie_file`. |
| `create_async_session(...)` | Khởi tạo `curl_cffi.requests.AsyncSession` có gắn `.inoo_profile`, `.inoo_impersonate`, `.inoo_cookie_file`. |
| `request(method, url, ...)` / `get(url, ...)` / `post(url, ...)` | Helper gửi một request nhanh bằng `create_session`. |

### Cookies (`inoojs_fingerprint.cookies`)

| Hàm | Mô tả |
|---|---|
| `save_cookies(session_or_jar, path=None, *, fmt=None, ignore_expired=True)` | Lưu `CookieJar` ra file JSON (mặc định) hoặc Netscape `.txt`, tự bỏ cookie hết hạn. |
| `load_cookies(path, *, fmt=None, ignore_expired=True)` | Đọc file cookie (JSON / Netscape `.txt`) thành `http.cookiejar.CookieJar`. |
| `apply_cookies(session, path, *, fmt=None, ignore_expired=True)` | Nạp cookie từ file vào `session.cookies.jar` đang mở. |
| `warmup(session, url, *, cookie_file=None, **kwargs)` / `warmup_async(...)` | Gọi `GET` lấy `Set-Cookie` thật từ server và tự lưu xuống `cookie_file`. |

---

## Cấu trúc `FingerprintProfile`

| Nhóm trường | Các key chính |
|---|---|
| **Định danh & Network** | `id`, `name`, `seed`, `factorSeed`, `identityKey` (nguồn seed), `impersonate`, `country` |
| **Browser & UA-CH** | `os`, `deviceType`, `browser`, `major`, `userAgent`, `uaFullVersion`, `uaInfo`, `brands`, `fullVersionList`, `platform`, `platformVersion`, `arch`, `bitness`, `mobile`, `model` |
| **Geo & Locale** | `language`, `timezone`, `timezoneAuto`, `location` |
| **Phần cứng & Nhiễu** | `webglInfo`, `gpuProfile`, `screen`, `viewport`, `memoryCapacity`, `processors`, `factors` (`audio`, `canvas`, `fonts`, `plugins`, `webgl`, `webglParams`, `webgpu`, `voice`, `clientRect`) |
