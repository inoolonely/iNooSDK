<p align="center">
  <img src="./icon/logo.png" alt="iNooJS Logo" width="96" />
</p>

<h1 align="center">iNooJS Fingerprint SDK</h1>

<p align="center">
  <strong>Deterministic Python HTTP &amp; Hardware Fingerprint Generator for <code>curl_cffi</code></strong><br />
  Synchronizes <strong>TLS / HTTP2 (<code>impersonate</code>) · Client Hints (Chromium GREASE) · Geo / Timezone / Locale · Hardware Profiles</strong> — pure HTTP requests, zero browser overhead.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-%3E%3D3.10-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python >= 3.10" />
  <img src="https://img.shields.io/badge/engine-curl__cffi-009688?style=flat-square" alt="curl_cffi" />
  <img src="https://img.shields.io/badge/chromium-150--159-4285F4?style=flat-square&logo=googlechrome&logoColor=white" alt="Chromium 150-159" />
  <img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="MIT License" />
</p>

---

## Overview

`curl_cffi` provides low-level **TLS / JA3 / JA4 / HTTP2** impersonation, but its built-in targets use static header presets (e.g., macOS Chrome, no modern Edge, and document-navigation defaults even for API requests).

**iNooJS Fingerprint SDK** layers a deterministic identity and header synchronization engine on top of `curl_cffi`:

- **Chromium 150–159 + Official GREASE Algorithm**: Generates `User-Agent`, `Sec-Ch-Ua`, brand permutations, and GREASE pairs using Chromium's exact `GenerateBrandVersionList` formula for each major version.
- **Cross-Platform Coherence**: Supports `windows` (`chrome` / `edge`) and `android` (`chrome` with `sec-ch-ua-mobile: ?1`, `Linux; Android 10; K`, and real device `model` names).
- **Clean Navigation vs. API `fetch()` Modes**: Use `navigation=True` for document page loads, or `api=True` for CORS/XHR requests (`Accept: */*`, `Sec-Fetch-Mode: cors`, `Sec-Fetch-Dest: empty`, stripping `Upgrade-Insecure-Requests` and `Sec-Fetch-User`).
- **Geo / Timezone / Locale Alignment**: Pass `country="US" | "GB" | "DE" | "VN" | "JP" | ...` to align `Accept-Language` with mainstream population timezones (avoiding rare exclave timezones) or resolve across 246 regions in `regions.json`.
- **Sticky Identity (`seed` / `identity_key`)**: Passing the same `seed` or `identity_key` (e.g., an account ID) deterministically reproduces the exact same browser version, headers, and hardware profile across runs.
- **Complete Hardware & Noise Profile**: Generates consistent `webglInfo`, `gpuProfile` (WebGPU limits), `screen`/`viewport`, `processors`, `memoryCapacity`, and 9 deterministic noise factors (`factors`) ready for device telemetry payloads.

---

## Project Structure

```text
iNooJS/
├─ pyproject.toml                  # Package configuration (Python >= 3.10, curl_cffi >= 0.10.0)
├─ LICENSE
├─ README.md
├─ icon/
│  └─ logo.png
└─ inoojs_fingerprint/
   ├─ __init__.py                  # Public API exports
   ├─ profile.py                   # 32-bit PRNG, Chromium GREASE, Geo sync, GPU/Screen/Factors
   ├─ headers.py                   # build_headers (default / navigation / api / high_entropy) & metadata
   ├─ client.py                    # create_session, create_async_session, get_session_options, get/post
   └─ data/
      ├─ devices.json              # Android device models & platform definitions
      ├─ gpus.json                 # Desktop & mobile GPU renderer pools
      ├─ webglInfos.json           # WebGL capability presets
      └─ regions.json              # Region -> IANA timezones map (246 regions)
```

---

## Architecture

```mermaid
flowchart LR
    Opts["Options (platform, browser, country, seed / identity_key)"] --> Profile["profile.py + data/*.json"]
    Profile --> Payload["FingerprintProfile (UA, Brands, GPU, Screen, TZ, Factors)"]
    Payload --> Headers["headers.py (Client Hints + Navigation / API CORS)"]
    Headers --> Client["client.py (curl_cffi Session / AsyncSession)"]
    Payload --> Client
    Client --> Net["HTTP/2 + TLS (impersonate=chrome150) + Proxies passthrough"]
```

---

## Installation

```bash
pip install -e .
```

Or install directly from GitHub:

```bash
pip install "git+https://github.com/inoolonely/iNooJS.git"
```

---

## Quick Start

### 1. HTML Navigation & Clean API `fetch()` Requests

```python
from inoojs_fingerprint import create_session

# Document navigation (Windows Chrome 150-159, US)
with create_session(platform="windows", browser="chrome", country="US", seed=101, navigation=True) as s:
    res = s.get("https://example.com/")
    print(s.inoo_impersonate, s.inoo_profile["major"], res.status_code)

# Clean CORS/XHR API request (strips Upgrade-Insecure-Requests & Sec-Fetch-User)
with create_session(platform="windows", browser="chrome", country="DE", seed=202, api=True) as s:
    res = s.post("https://example.com/api/data", json={"ok": True})
```

### 2. Sticky Identity & Country Geo Sync

```python
from inoojs_fingerprint import create_session

# Same identity_key reproduces the exact same fingerprint across runs
with create_session(
    platform="android",
    browser="chrome",
    country="VN",
    identity_key="account-01",
    navigation=True,
) as s:
    print(s.inoo_profile["userAgent"], s.inoo_profile["model"], s.inoo_profile["timezone"])
    res = s.get("https://example.com/")
```

### 3. Passing `proxies` to `curl_cffi` & Async Usage

```python
import asyncio
from inoojs_fingerprint import create_async_session, get

# One-shot GET with curl_cffi proxies passthrough
res = get(
    "https://example.com/",
    platform="windows",
    browser="edge",
    country="GB",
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

## API Reference

### Profile (`inoojs_fingerprint.profile`)

| Symbol | Description |
|---|---|
| `generate_profile(options=None, *, platform, browser, impersonate, country, language, timezone, location, seed, identity_key)` | Generates a deterministic `FingerprintProfile` synchronized with `curl_cffi`. |
| `resolve_geo_profile(country, rng=None)` | Resolves `country`, mainstream `timezone`, and `language` (`Accept-Language`). |
| `pick_impersonate(platform, browser, major=None, seed=None)` | Selects the matching `curl_cffi` impersonation target (`chrome150`). |
| `make_gpu_profile`, `resolve_webgl_info`, `resolve_screen`, `resolve_factors`, `enforce_hardware_consistency` | Composable hardware, WebGL/WebGPU, screen, and 9-factor noise generators. |
| `CHROMIUM_VERSIONS`, `IMPERSONATE_TARGETS`, `PLATFORM_DEFINITIONS`, `DATASETS`, `Rng`, `hashcode` | Version tables, datasets, and 32-bit deterministic PRNG utilities. |

### Headers (`inoojs_fingerprint.headers`)

| Symbol | Description |
|---|---|
| `build_headers(profile, *, high_entropy=False, navigation=False, api=False, extra_headers=None)` | Builds browser-accurate HTTP headers (`navigation`, `api`, or `high_entropy` Client Hints). |
| `build_user_agent_metadata(profile)` | Returns structured Client Hints metadata (`brands`, `fullVersionList`, `platform`, `platformVersion`, `architecture`, `model`, `mobile`, `bitness`). |
| `is_client_hints_enabled(profile)` | Checks whether `profile` includes valid Client Hints `brands`. |

### Client (`inoojs_fingerprint.client`)

| Symbol | Description |
|---|---|
| `get_session_options(...)` | Returns `{"impersonate", "headers", **session_kwargs}` for manual `curl_cffi` instantiation. |
| `create_session(...)` | Returns a `curl_cffi.requests.Session` with `.inoo_profile` and `.inoo_impersonate` attached. |
| `create_async_session(...)` | Returns a `curl_cffi.requests.AsyncSession` with `.inoo_profile` and `.inoo_impersonate` attached. |
| `request(method, url, ...)` / `get(url, ...)` / `post(url, ...)` | One-shot request helpers backed by `create_session`. |

---

## `FingerprintProfile` Schema

| Group | Keys |
|---|---|
| **Identity & Network** | `id`, `name`, `seed`, `factorSeed`, `impersonate`, `country` |
| **Browser & UA-CH** | `os`, `deviceType`, `browser`, `major`, `userAgent`, `uaFullVersion`, `uaInfo`, `brands`, `fullVersionList`, `platform`, `platformVersion`, `arch`, `bitness`, `mobile`, `model` |
| **Geo & Locale** | `language`, `timezone`, `timezoneAuto`, `location` |
| **Hardware & Noise** | `webglInfo`, `gpuProfile`, `screen`, `viewport`, `memoryCapacity`, `processors`, `factors` (`audio`, `canvas`, `fonts`, `plugins`, `webgl`, `webglParams`, `webgpu`, `voice`, `clientRect`) |

---

## License

[MIT](./LICENSE)
