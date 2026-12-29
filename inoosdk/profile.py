from __future__ import annotations

import json
import re
import secrets
from pathlib import Path
from typing import Any, Callable

_DATA_DIR = Path(__file__).resolve().parent / "data"


def _load_json(filename: str) -> Any:
    return json.loads((_DATA_DIR / filename).read_text(encoding="utf-8-sig"))


DATASETS: dict[str, Any] = {
    "devices": _load_json("devices.json"),
    "gpus": _load_json("gpus.json"),
    "webglInfos": _load_json("webglInfos.json"),
    "regions": _load_json("regions.json"),
}

PLATFORM_DEFINITIONS: dict[str, dict[str, Any]] = {
    "windows": {"label": "Windows", "deviceTypes": ["desktop"], "os": "windows"},
    "android": {"label": "Android", "deviceTypes": ["mobile"], "os": "android"},
}

_MEMORY_CAPACITY_OPTIONS = [4, 8]
_PROCESSOR_CORE_OPTIONS = [6, 8, 10, 12, 16]

_DESKTOP_VIEWPORTS = [
    {"width": 1920, "height": 1080},
    {"width": 1536, "height": 864},
    {"width": 1440, "height": 900},
    {"width": 1366, "height": 768},
    {"width": 2560, "height": 1440},
]

_MOBILE_VIEWPORTS = [
    {"width": 390, "height": 844},
    {"width": 412, "height": 915},
    {"width": 393, "height": 852},
    {"width": 430, "height": 932},
]

CHROMIUM_VERSIONS: dict[int, dict[str, int]] = {
    major: {"minor": 0, "build": build, "patch": patch}
    for major, build, patch in [
        (150, 7640, 38),
        (151, 7680, 44),
        (152, 7720, 52),
        (153, 7760, 36),
        (154, 7800, 64),
        (155, 7840, 48),
        (156, 7880, 72),
        (157, 7920, 41),
        (158, 7960, 59),
        (159, 8000, 35),
        (160, 8179, 0),
        (161, 8219, 4),
    ]
}

IMPERSONATE_TARGETS: dict[str, dict[str, Any]] = {
    "chrome150": {"platform": "windows", "browser": "chrome", "major": 150},
}

_DEFAULT_IMPERSONATE_POOLS: dict[tuple[str, str], list[str]] = {
    ("windows", "chrome"): ["chrome150"],
    ("android", "chrome"): ["chrome150"],
    ("windows", "edge"): ["chrome150"],
}

_FACTOR_SEED_ROTATIONS: dict[str, int] = {
    "canvas": 0x9E3779B9,
    "webgl": 0x6C62272E,
    "webglParams": 0x2F6E2B1D,
    "fonts": 0x811C9DC5,
    "audio": 0xB7E15163,
    "webgpu": 0x517CC1B7,
    "voice": 0xD8163841,
    "plugins": 0xA9DC0843,
    "clientRect": 0xC4CEB9FE,
}


def _i32(x: int) -> int:
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def _u32(x: int) -> int:
    return x & 0xFFFFFFFF


def _imul(a: int, b: int) -> int:
    return _i32((a & 0xFFFFFFFF) * (b & 0xFFFFFFFF))


def _urshift(x: int, n: int) -> int:
    return (x & 0xFFFFFFFF) >> n


def hashcode(s: str = "") -> int:
    h = 0
    for ch in s:
        h = _i32((h << 5) - h + ord(ch))
    return h


def is_auto(v: Any) -> bool:
    return v in ("auto", "dynamic", "-1", -1)


def mk_rand(seed: int | float = 0) -> Callable[[], float]:
    s = _i32(int(seed)) or _imul(_i32(int(seed * 1e4)), 1)

    def _next() -> float:
        nonlocal s
        s = _i32(s + 1831565813)
        t = s
        t = _imul(t ^ _urshift(t, 15), 1 | t)
        t = _i32(t ^ _i32(t + _imul(t ^ _urshift(t, 7), 61 | t)))
        return _urshift(t ^ _urshift(t, 14), 0) / 4294967296.0

    return _next


class Rng:
    def __init__(self, seed: int | float = 0) -> None:
        self.set_seed(seed)

    def set_seed(self, seed: int | float = 0) -> None:
        self._seed = _i32(int(seed)) or _imul(_i32(int(seed * 1e4)), 1)
        self.rand = mk_rand(self._seed)

    def int(self, lo: int, hi: int) -> int:
        return (abs(_i32(int(self.rand() * (hi - lo) * 1e6))) % (hi - lo)) + lo

    def item(self, arr: list[Any] | tuple[Any, ...] = ()) -> Any:
        return arr[self.int(0, len(arr))] if arr else None

    def str(
        self,
        length: int = 16,
        charset: str = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
    ) -> str:
        return "".join(charset[self.int(0, len(charset))] for _ in range(length))


def crypto_seed32() -> int:
    return int.from_bytes(secrets.token_bytes(4), "big")


def crypto_seed128() -> str:
    return secrets.token_hex(16)


def _hash_factor_seed(value: str) -> int:
    h = 0x811C9DC5
    for ch in value:
        h ^= ord(ch)
        h = _u32(h * 0x01000193)
    return h or 1


def _derive_factor_seed(profile_seed: str, rotation: int) -> int:
    h = _hash_factor_seed(f"{profile_seed}:{rotation}")
    h = _u32(_imul(h ^ _urshift(h, 16), 0x45D9F3B))
    h = _u32(_imul(h ^ _urshift(h, 16), 0x45D9F3B))
    h = _u32(h ^ _urshift(h, 16))
    return h or 1


def _factor_from_seed(sub_seed: int) -> float:
    rng = mk_rand(sub_seed)
    hi = rng()
    lo = rng()
    v = (hi + lo / 0x100000000) % 1.0
    return min(0.999, max(0.001, v))


def normalize_platform(value: Any) -> str:
    key = re.sub(r"[\s_-]+", "", str(value or "").strip().lower())
    if key in ("windows", "win"):
        return "windows"
    if key == "android":
        return "android"
    return ""


def normalize_browser_name(value: Any) -> str:
    key = str(value or "").strip().lower()
    if key in ("chrome", "chromium"):
        return "Chrome"
    if key in ("edge", "edg"):
        return "Edge"
    return ""


def pick_impersonate(
    platform: str = "windows",
    browser: str = "chrome",
    major: int | None = None,
    seed: int | None = None,
) -> str:
    norm_platform = normalize_platform(platform) or "windows"
    norm_browser = (normalize_browser_name(browser) or "Chrome").lower()
    if norm_platform == "android" and norm_browser == "edge":
        norm_browser = "chrome"

    candidates = [
        name
        for name, meta in IMPERSONATE_TARGETS.items()
        if meta["platform"] == norm_platform and meta["browser"] == norm_browser
    ]
    if not candidates:
        candidates = _DEFAULT_IMPERSONATE_POOLS[("windows", "chrome")]

    if major is not None:
        exact = [name for name in candidates if IMPERSONATE_TARGETS[name]["major"] == major]
        if exact:
            return exact[0]
        return min(candidates, key=lambda name: abs(IMPERSONATE_TARGETS[name]["major"] - major))

    pool = _DEFAULT_IMPERSONATE_POOLS.get((norm_platform, norm_browser)) or candidates
    if seed is not None:
        return Rng(seed).item(pool)
    return secrets.choice(pool)


_GREASEY_CHARS = (" ", "(", ":", "-", ".", "/", ")", ";", "=", "?", "_")
_GREASED_VERSIONS = ("8", "99", "24")
_BRAND_PERMS = ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0))


def grease_brands(browser_name: str, major_ver: int, rng: Rng | None = None) -> list[dict[str, str]] | None:
    if browser_name == "Chrome":
        product_brand = {"brand": "Google Chrome", "version": str(major_ver)}
    elif browser_name == "Edge":
        product_brand = {"brand": "Microsoft Edge", "version": str(major_ver)}
    else:
        return None

    seed = int(major_ver or 0)
    grease = {
        "brand": f"Not{_GREASEY_CHARS[seed % 11]}A{_GREASEY_CHARS[(seed + 1) % 11]}Brand",
        "version": _GREASED_VERSIONS[seed % 3],
    }
    order = _BRAND_PERMS[seed % len(_BRAND_PERMS)]
    out: list[dict[str, str]] = [{}, {}, {}]
    out[order[0]] = grease
    out[order[1]] = {"brand": "Chromium", "version": str(major_ver)}
    out[order[2]] = product_brand
    return out


def reduce_chromium_version(ver: str) -> str:
    if not ver:
        return ver
    major = str(ver).split(".")[0]
    return f"{major}.0.0.0" if major else ver


def build_platform_str(os_name: str, os_version: str = "") -> str:
    os_lower = os_name.lower()
    if os_lower == "windows":
        return "Windows NT 10.0; Win64; x64"
    if os_lower == "android":
        return "Linux; Android 10; K"
    return f"{os_name} {os_version}"


def build_engine_str(os_name: str, browser_name: str, browser_version: str) -> str:
    is_mobile = os_name.lower() == "android"
    br = browser_name.lower()
    wk = "537.36"
    mobile = "Mobile " if is_mobile else ""
    reduced_ver = reduce_chromium_version(browser_version)
    suffix = f" Edg/{reduced_ver}" if br == "edge" else ""
    return f"AppleWebKit/{wk} (KHTML, like Gecko) Chrome/{reduced_ver} {mobile}Safari/{wk}{suffix}"


def build_ua(opts: dict[str, Any], rng: Rng) -> str:
    os_name = opts.get("osName", "")
    os_version = opts.get("osVersion")
    browser_name = opts.get("browserName", "")
    browser_version = opts.get("browserVersion", "")
    os_lower = str(os_name or "").lower()
    if not os_version:
        if os_lower == "windows":
            os_version = rng.item(["10", "11"])
        elif os_lower == "android":
            os_version = f"{rng.int(12, 16)}.0"
    platform = build_platform_str(os_name, os_version or "")
    engine = build_engine_str(os_name, browser_name, browser_version)
    return f"Mozilla/5.0 ({platform}) {engine}"


def random_chromium_config(rng: Rng, lo: int = 150, hi: int = 159) -> tuple[int, str]:
    major = rng.int(lo, hi + 1)
    info = CHROMIUM_VERSIONS.get(major, CHROMIUM_VERSIONS[159])
    patch_variant = rng.int(0, 5)
    full_ver = f"{major}.{info['minor']}.{info['build']}.{info['patch'] + patch_variant}"
    return major, full_ver


def choose_platform_context(platform: str, devices: dict[str, Any], rng: Rng) -> dict[str, str]:
    definition = PLATFORM_DEFINITIONS.get(platform, PLATFORM_DEFINITIONS["windows"])
    device_type = definition["deviceTypes"][0]
    os_name = definition["os"]
    items = (devices.get(device_type) or {}).get(os_name) or []
    device_model = rng.item(items) or ""
    return {
        "platform": platform,
        "deviceType": device_type,
        "osName": os_name,
        "deviceModel": device_model,
    }


def parse_ua(ua: str = "") -> dict[str, Any]:
    r: dict[str, Any] = {"browser": {}, "os": {}, "device": {}, "cpu": {}, "engine": {}}
    wk = re.search(r"applewebkit/([\d.]+)", ua, re.I)
    if wk:
        r["engine"]["name"] = "Blink"
        r["engine"]["version"] = wk.group(1)
    elif re.search(r"webkit", ua, re.I):
        r["engine"]["name"] = "Blink"

    edge_match = re.search(r"edg[ea]?/([\d.]+)", ua, re.I)
    chrome_match = None if edge_match else re.search(r"chrome/([\d.]+)", ua, re.I)
    if edge_match:
        r["browser"]["name"] = "Edge"
        r["browser"]["version"] = edge_match.group(1)
    elif chrome_match:
        r["browser"]["name"] = "Chrome"
        r["browser"]["version"] = chrome_match.group(1)
    r["browser"]["major"] = (r["browser"].get("version") or "").split(".")[0]
    r["product"] = r["browser"]

    win_match = re.search(r"windows nt ([\d.]+)", ua, re.I)
    android_match = None if win_match else re.search(r"android ([\d.]+)", ua, re.I)
    if win_match:
        r["os"]["name"] = "Windows"
        r["os"]["version"] = "10" if win_match.group(1) == "10.0" else win_match.group(1)
    elif android_match:
        r["os"]["name"] = "Android"
        r["os"]["version"] = android_match.group(1)
        r["device"]["type"] = "mobile"

    if re.search(r"win64|x64|amd64", ua, re.I):
        r["cpu"]["architecture"] = "amd64"
    elif re.search(r"arm|aarch64", ua, re.I):
        r["cpu"]["architecture"] = "arm64"
    else:
        r["cpu"]["architecture"] = "ia32"
    return r


def _resolve_option(value: Any, options: list[int], rng: Rng) -> int:
    try:
        numeric_value = int(value) if isinstance(value, str) else value
    except (ValueError, TypeError):
        numeric_value = None
    return rng.item(options) if (is_auto(value) or numeric_value not in options) else int(numeric_value)


_DEFAULT_WEBGPU_LIMITS: dict[str, int] = {
    "maxTextureDimension1D": 16384,
    "maxTextureDimension2D": 16384,
    "maxTextureDimension3D": 2048,
    "maxTextureArrayLayers": 2048,
    "maxBindGroups": 4,
    "maxBindGroupsPlusVertexBuffers": 24,
    "maxDynamicUniformBuffersPerPipelineLayout": 8,
    "maxDynamicStorageBuffersPerPipelineLayout": 4,
    "maxSampledTexturesPerShaderStage": 16,
    "maxSamplersPerShaderStage": 16,
    "maxStorageBuffersPerShaderStage": 8,
    "maxStorageTexturesPerShaderStage": 4,
    "maxUniformBuffersPerShaderStage": 12,
    "maxUniformBufferBindingSize": 65536,
    "maxStorageBufferBindingSize": 134217728,
    "maxVertexBuffers": 16,
    "maxVertexAttributes": 16,
    "maxVertexBufferArrayStride": 2048,
    "maxInterStageShaderVariables": 16,
    "maxComputeWorkgroupStorageSize": 32768,
    "maxComputeInvocationsPerWorkgroup": 1024,
    "maxComputeWorkgroupSizeX": 1024,
    "maxComputeWorkgroupSizeY": 1024,
    "maxComputeWorkgroupSizeZ": 64,
    "maxComputeWorkgroupsPerDimension": 65535,
}

_VENDOR_BY_FAMILY: dict[str, str] = {
    "nvidia": "NVIDIA",
    "amd": "AMD",
    "intel": "Intel",
    "apple": "Apple",
    "qualcomm": "Qualcomm",
    "arm": "ARM",
}

_ARCH_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"RTX\s*[45]\d{2}", re.I), "Ada Lovelace"),
    (re.compile(r"RTX\s*30", re.I), "Ampere"),
    (re.compile(r"RTX\s*20|GTX\s*16", re.I), "Turing"),
]


def renderer_family(renderer: str = "") -> str:
    value = str(renderer)
    if re.search(r"nvidia", value, re.I):
        return "nvidia"
    if re.search(r"amd|radeon", value, re.I):
        return "amd"
    if re.search(r"intel", value, re.I):
        return "intel"
    if re.search(r"apple", value, re.I):
        return "apple"
    if re.search(r"qualcomm|adreno", value, re.I):
        return "qualcomm"
    if re.search(r"mali|arm|immortalis", value, re.I):
        return "arm"
    return "other"


def make_gpu_profile(renderer: str, webgl_vendor: str = "") -> dict[str, Any]:
    raw = str(renderer or "").strip()
    family = renderer_family(raw)
    vendor_name = _VENDOR_BY_FAMILY.get(family, "Unknown")
    model_match = re.search(r"(?:NVIDIA\s+GeForce\s+)?((?:RTX|GTX)\s+\d{3,4}(?:\s+(?:Ti|SUPER))?)", raw, re.I)
    model = re.sub(r"\s+", " ", model_match.group(1)).strip() if model_match else ""

    architecture = vendor_name
    for pattern, arch in _ARCH_RULES:
        if pattern.search(model):
            architecture = arch
            break

    device = f"{vendor_name} {model}" if model else (raw or vendor_name)
    return {
        "webglVendor": webgl_vendor or f"Google Inc. ({vendor_name})",
        "renderer": raw,
        "vendor": vendor_name,
        "architecture": architecture,
        "device": device,
        "description": f"{device} WebGPU adapter",
        "features": ["texture-compression-bc", "depth-clip-control", "float32-filterable"],
        "limits": dict(_DEFAULT_WEBGPU_LIMITS),
    }


def get_platform_webgl_source(rng: Rng, gpus: dict[str, Any], platform: str) -> dict[str, Any]:
    infos = DATASETS.get("webglInfos") or []
    google_gpus = gpus.get("Google Inc.") or {}
    allowed = ("arm", "qualcomm") if platform == "android" else ("nvidia", "amd", "intel")

    compatible_entries = []
    for entry in infos:
        raw_renderers = entry.get("UNMASKED_RENDERER_WEBGL")
        renderers = raw_renderers if isinstance(raw_renderers, list) else [raw_renderers]
        compatible = [r for r in renderers if renderer_family(r) in allowed]
        if compatible:
            compatible_entries.append({"entry": entry, "renderers": compatible})

    if compatible_entries and platform != "android":
        source = rng.item(compatible_entries)
        return {"entry": source["entry"], "renderer": rng.item(source["renderers"])}

    if platform == "android":
        mobile_pool = [
            *(gpus.get("Qualcomm") if isinstance(gpus.get("Qualcomm"), list) else []),
            *(gpus.get("ARM") if isinstance(gpus.get("ARM"), list) else []),
        ]
        raw = rng.item(mobile_pool) or "Adreno(TM) 730"
        vendor = "ARM" if renderer_family(raw) == "arm" else "Qualcomm"
        return {
            "entry": infos[0] if infos else {},
            "renderer": f"ANGLE ({vendor}, {raw}, OpenGL ES 3.2)",
        }

    fallback = [
        r
        for val in google_gpus.values()
        if isinstance(val, list)
        for r in val
        if renderer_family(r) in allowed
    ]
    return {
        "entry": infos[0] if infos else {},
        "renderer": rng.item(fallback) or "ANGLE (Intel, Intel(R) UHD Graphics 770, OpenGL 4.6)",
    }


_ANDROID_WEBGL_BASE_PARAMS: dict[str, Any] = {
    "ALIASED_POINT_SIZE_RANGE": [1, 1024],
    "ALIASED_LINE_WIDTH_RANGE": [1, 1],
    "STENCIL_VALUE_MASK": 4294967295,
    "STENCIL_WRITEMASK": 4294967295,
    "STENCIL_BACK_VALUE_MASK": 4294967295,
    "STENCIL_BACK_WRITEMASK": 4294967295,
    "MAX_TEXTURE_SIZE": 16384,
    "MAX_VIEWPORT_DIMS": [32767, 32767],
    "SUBPIXEL_BITS": 4,
    "MAX_VERTEX_ATTRIBS": 16,
    "MAX_VERTEX_UNIFORM_VECTORS": 4096,
    "MAX_VARYING_VECTORS": 30,
    "MAX_COMBINED_TEXTURE_IMAGE_UNITS": 32,
    "MAX_VERTEX_TEXTURE_IMAGE_UNITS": 16,
    "MAX_TEXTURE_IMAGE_UNITS": 16,
    "MAX_FRAGMENT_UNIFORM_VECTORS": 1024,
    "MAX_CUBE_MAP_TEXTURE_SIZE": 16384,
    "MAX_RENDERBUFFER_SIZE": 16384,
    "MAX_3D_TEXTURE_SIZE": 2048,
    "MAX_TEXTURE_LOD_BIAS": 2,
    "MAX_DRAW_BUFFERS": 8,
    "MAX_FRAGMENT_UNIFORM_COMPONENTS": 4096,
    "MAX_VERTEX_UNIFORM_COMPONENTS": 16384,
    "MAX_ARRAY_TEXTURE_LAYERS": 2048,
    "MAX_PROGRAM_TEXEL_OFFSET": 7,
    "MAX_VARYING_COMPONENTS": 120,
    "MAX_TRANSFORM_FEEDBACK_SEPARATE_COMPONENTS": 4,
    "MAX_TRANSFORM_FEEDBACK_INTERLEAVED_COMPONENTS": 120,
    "MAX_TRANSFORM_FEEDBACK_SEPARATE_ATTRIBS": 4,
    "MAX_COLOR_ATTACHMENTS": 8,
    "MAX_SAMPLES": 16,
    "MAX_VERTEX_UNIFORM_BLOCKS": 12,
    "MAX_FRAGMENT_UNIFORM_BLOCKS": 12,
    "MAX_COMBINED_UNIFORM_BLOCKS": 24,
    "MAX_UNIFORM_BUFFER_BINDINGS": 24,
    "MAX_UNIFORM_BLOCK_SIZE": 65536,
    "MAX_COMBINED_VERTEX_UNIFORM_COMPONENTS": 212992,
    "MAX_COMBINED_FRAGMENT_UNIFORM_COMPONENTS": 200704,
    "MAX_VERTEX_OUTPUT_COMPONENTS": 120,
    "MAX_FRAGMENT_INPUT_COMPONENTS": 120,
    "MAX_SERVER_WAIT_TIMEOUT": 0,
    "MAX_ELEMENT_INDEX": 4294967294,
    "MAX_CLIENT_WAIT_TIMEOUT_WEBGL": 0,
    "MAX_TEXTURE_MAX_ANISOTROPY_EXT": 16,
    "MAX_DRAW_BUFFERS_WEBGL": 8,
}

_ANDROID_WEBGL_TUNED_ELEMENTS: dict[str, tuple[int, int]] = {
    "ADRENO": (1804209372, 1805338594),
    "MALI": (1192636144, 1192753063),
    "OTHER": (1390118622, 1390369824),
}

_FAMILY_WEBGL_VENDOR: dict[str, str] = {
    "nvidia": "Google Inc. (NVIDIA)",
    "amd": "Google Inc. (AMD)",
    "intel": "Google Inc. (Intel)",
    "qualcomm": "Qualcomm",
    "arm": "ARM",
}


def _get_webgl_brand_from_renderer(renderer: str) -> str:
    if not renderer:
        return ""
    if re.search(r"radeon", renderer, re.I):
        return "AMD"
    if re.search(r"geforce", renderer, re.I):
        return "NVIDIA"
    m = re.search(
        r"(adreno|amd|apple|intel|llvm|mali|microsoft|nvidia|parallels|powervr|samsung|swiftshader|virtualbox|vmware)",
        renderer,
        re.I,
    )
    return m.group(1).upper() if m else "OTHER"


def _build_android_webgl_param_overrides(renderer: str) -> dict[str, Any] | None:
    tuned = _ANDROID_WEBGL_TUNED_ELEMENTS.get(_get_webgl_brand_from_renderer(renderer))
    if not tuned:
        return None
    return {
        **_ANDROID_WEBGL_BASE_PARAMS,
        "MAX_ELEMENTS_VERTICES": tuned[0],
        "MAX_ELEMENTS_INDICES": tuned[1],
    }


def resolve_webgl_info(
    profile: dict[str, Any],
    rng: Rng,
    gpus: dict[str, Any],
    os_name: str,
    platform: str = "",
) -> dict[str, Any]:
    is_android = str(platform or "").lower() == "android" or normalize_platform(os_name) == "android"
    webgl_cfg = profile.get("webglInfo")
    info: dict[str, Any] | None = None
    renderer = ""

    if not webgl_cfg or is_auto(webgl_cfg):
        webgl_infos = DATASETS.get("webglInfos") or []
        if not webgl_infos:
            return {}
        source = get_platform_webgl_source(rng, gpus, platform or normalize_platform(os_name))
        info = dict(source.get("entry") or {})
        renderer = source.get("renderer") or rng.item(webgl_infos)["UNMASKED_RENDERER_WEBGL"]
        info["UNMASKED_RENDERER_WEBGL"] = renderer
        vendor = (
            _FAMILY_WEBGL_VENDOR.get(renderer_family(renderer))
            or info.get("UNMASKED_VENDOR_WEBGL")
            or "Google Inc."
        )
        gpu_profile = make_gpu_profile(renderer, vendor)
        info["gpuProfile"] = gpu_profile
        info["UNMASKED_VENDOR_WEBGL"] = gpu_profile["webglVendor"]
    elif isinstance(webgl_cfg, dict):
        info = dict(webgl_cfg)
        renderer = info.get("UNMASKED_RENDERER_WEBGL") or info.get("RENDERER") or info.get("renderer") or ""
        vendor = info.get("UNMASKED_VENDOR_WEBGL") or info.get("VENDOR") or info.get("vendor") or ""
        if not renderer and not vendor:
            return {}
        gpu_profile = make_gpu_profile(renderer, vendor)
        info["gpuProfile"] = gpu_profile
        info["UNMASKED_VENDOR_WEBGL"] = gpu_profile["webglVendor"]

    if not info:
        return {}
    if is_android and not info.get("paramOverrides"):
        overrides = _build_android_webgl_param_overrides(renderer)
        if overrides:
            info["paramOverrides"] = overrides
    return info


def enforce_hardware_consistency(
    profile: dict[str, Any],
    rng: Rng,
    webgl_info: dict[str, Any],
    ua: str,
    ua_info: dict[str, Any],
    os_name: str,
    platform: str = "",
) -> dict[str, Any]:
    renderer = str(
        webgl_info.get("UNMASKED_RENDERER_WEBGL")
        or (webgl_info.get("gpuProfile") or {}).get("renderer")
        or ""
    )
    lower_renderer = renderer.lower()
    is_intel = bool(re.search(r"intel\s*(?:core|iris|uhd)|\bi[3579]\b", lower_renderer))
    is_amd = bool(re.search(r"amd|radeon|ryzen", lower_renderer))
    core_options = [6, 8] if (is_intel or (is_amd and re.search(r"ryzen\s*[57]", renderer, re.I))) else None

    processors = _resolve_option(profile.get("processors"), _PROCESSOR_CORE_OPTIONS, rng)
    if platform == "android":
        if processors < 4 or processors > 8:
            processors = rng.item([4, 6, 8])
    elif core_options:
        if processors not in core_options:
            processors = rng.item(core_options)
    elif processors < 6:
        processors = rng.item(_PROCESSOR_CORE_OPTIONS)

    memory_capacity = _resolve_option(profile.get("memoryCapacity"), _MEMORY_CAPACITY_OPTIONS, rng)
    if memory_capacity > 8:
        memory_capacity = 8

    return {
        "ua": ua,
        "uaInfo": ua_info,
        "osName": os_name,
        "memoryCapacity": memory_capacity,
        "processors": processors,
    }


_VALID_COLOR_DEPTHS = (8, 16, 24, 30)


def resolve_screen(profile: dict[str, Any], rng: Rng, device_type: str) -> dict[str, Any]:
    s = dict(profile.get("screen") or {})
    picked = rng.item(_MOBILE_VIEWPORTS if device_type == "mobile" else _DESKTOP_VIEWPORTS)

    def _positive_num(val: Any) -> float | int | None:
        try:
            n = float(val)
            if n > 0:
                return int(n) if n.is_integer() else n
        except (TypeError, ValueError):
            pass
        return None

    s["width"] = _positive_num(s.get("width")) or picked["width"]
    s["height"] = _positive_num(s.get("height")) or picked["height"]
    s["noise"] = _positive_num(s.get("noise")) or 0

    if not s.get("dpr") or is_auto(s.get("dpr")):
        s["dpr"] = rng.item([1, 1.25, 1.5, 2]) if device_type == "desktop" else rng.item([2, 3])
    if s.get("maxTouchPoints") is None or is_auto(s.get("maxTouchPoints")):
        s["maxTouchPoints"] = 0 if device_type == "desktop" else rng.int(2, 10)

    depth = 24
    for candidate in (s.get("colorDepth"), s.get("pixelDepth")):
        try:
            val = float(candidate)
            if val.is_integer() and int(val) in _VALID_COLOR_DEPTHS:
                depth = int(val)
                break
        except (TypeError, ValueError):
            continue
    s["colorDepth"] = depth
    s["pixelDepth"] = depth

    if not s.get("scheme") or is_auto(s.get("scheme")):
        s["scheme"] = rng.item(["no-preference", "light", "dark"])
    return s


def resolve_factors(profile: dict[str, Any], profile_seed: str) -> dict[str, float]:
    f = dict(profile.get("factors") or {})
    for k, rotation in _FACTOR_SEED_ROTATIONS.items():
        raw = f.get(k)
        val: float | None = None
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            val = float(raw)
        elif isinstance(raw, str) and raw.strip():
            try:
                val = float(raw)
            except ValueError:
                val = None

        if is_auto(raw) or raw is None or val is None or val <= 0:
            f[k] = _factor_from_seed(_derive_factor_seed(profile_seed, rotation))
        else:
            f[k] = val
    return f


_COUNTRY_PROFILES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "US": ("United States", "en-US,en;q=0.9", ("America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles")),
    "GB": ("United Kingdom", "en-GB,en;q=0.9", ("Europe/London",)),
    "UK": ("United Kingdom", "en-GB,en;q=0.9", ("Europe/London",)),
    "CA": ("Canada", "en-CA,en;q=0.9", ("America/Toronto", "America/Vancouver")),
    "AU": ("Australia", "en-AU,en;q=0.9", ("Australia/Sydney", "Australia/Melbourne")),
    "NZ": ("New Zealand", "en-NZ,en;q=0.9", ("Pacific/Auckland",)),
    "DE": ("Germany", "de-DE,de;q=0.9,en;q=0.8", ("Europe/Berlin",)),
    "FR": ("France", "fr-FR,fr;q=0.9,en;q=0.8", ("Europe/Paris",)),
    "NL": ("Netherlands", "nl-NL,nl;q=0.9,en;q=0.8", ("Europe/Amsterdam",)),
    "ES": ("Spain", "es-ES,es;q=0.9,en;q=0.8", ("Europe/Madrid",)),
    "IT": ("Italy", "it-IT,it;q=0.9,en;q=0.8", ("Europe/Rome",)),
    "PL": ("Poland", "pl-PL,pl;q=0.9,en;q=0.8", ("Europe/Warsaw",)),
    "VN": ("Vietnam", "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7", ("Asia/Ho_Chi_Minh",)),
    "JP": ("Japan", "ja-JP,ja;q=0.9,en-US;q=0.8,en;q=0.7", ("Asia/Tokyo",)),
    "KR": ("South Korea", "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7", ("Asia/Seoul",)),
    "SG": ("Singapore", "en-SG,en;q=0.9,zh-CN;q=0.8", ("Asia/Singapore",)),
    "TH": ("Thailand", "th-TH,th;q=0.9,en-US;q=0.8,en;q=0.7", ("Asia/Bangkok",)),
    "ID": ("Indonesia", "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7", ("Asia/Jakarta",)),
    "IN": ("India", "en-IN,en;q=0.9,hi;q=0.8", ("Asia/Kolkata",)),
    "BR": ("Brazil", "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7", ("America/Sao_Paulo",)),
    "TW": ("Taiwan", "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7", ("Asia/Taipei",)),
    "HK": ("Hong Kong", "zh-HK,zh-TW;q=0.9,en-US;q=0.8,en;q=0.7", ("Asia/Hong_Kong",)),
    "CN": ("China", "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7", ("Asia/Shanghai",)),
    "RU": ("Russia", "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7", ("Europe/Moscow",)),
}


def resolve_geo_profile(country: str | None, rng: Rng | None = None) -> dict[str, str]:
    raw = str(country or "").strip()
    if not raw:
        return {"country": "", "timezone": "America/New_York", "language": "en-US,en;q=0.9"}

    upper = raw.upper()
    if upper in _COUNTRY_PROFILES:
        _, lang, tz_pool = _COUNTRY_PROFILES[upper]
        tz = rng.item(tz_pool) if rng else tz_pool[0]
        return {"country": upper, "timezone": tz, "language": lang}

    region_lower = raw.lower()
    regions_map = DATASETS.get("regions") or {}
    matches: list[str] = []
    if isinstance(regions_map, dict):
        for region_name, tzs in regions_map.items():
            if region_name.lower() == region_lower and tzs:
                matches = list(tzs)
                break
        if not matches:
            for region_name, tzs in regions_map.items():
                if region_lower in region_name.lower() and tzs:
                    matches.extend(tzs)
    tz = (rng.item(matches) if rng else matches[0]) if matches else "America/New_York"
    return {"country": raw, "timezone": tz, "language": "en-US,en;q=0.9"}


def build_profile_payload(opts: dict[str, Any]) -> dict[str, Any]:
    profile = opts["profile"]
    ua = opts["ua"]
    ua_info = opts["uaInfo"]
    brands = opts["brands"]
    major = opts["major"]
    rng: Rng = opts["rng"]
    device_type = opts["deviceType"]
    webgl_info = opts["webglInfo"]
    screen = opts["screen"]
    os_name = opts["osName"]
    selected_platform = opts["selectedPlatform"]
    full_browser_version = opts.get("fullBrowserVersion", "")

    is_mobile = device_type == "mobile"
    normalized_platform = normalize_platform(selected_platform) or normalize_platform(os_name) or "windows"
    platform = "Android" if normalized_platform == "android" else "Windows"

    if normalized_platform == "android":
        platform_version = rng.item(["13.0.0", "14.0.0", "15.0.0"])
    else:
        platform_version = rng.item(["10.0.0", "15.0.0"])

    is_win64 = bool(re.search(r"Win64|x64|WOW64", ua))
    is_arm = not is_win64 and (bool(re.search(r"arm|aarch64", ua, re.I)) or normalized_platform == "android")
    arch = "arm" if is_arm else "x86"
    bitness = "64"

    browser_ver = (ua_info.get("browser") or {}).get("version") or ""
    if full_browser_version and (not major or str(full_browser_version).startswith(f"{major}.")):
        ua_full_version = full_browser_version
    elif browser_ver and not browser_ver.endswith(".0.0.0") and (not major or browser_ver.startswith(f"{major}.")):
        ua_full_version = browser_ver
    elif major and major in CHROMIUM_VERSIONS:
        cv = CHROMIUM_VERSIONS[major]
        ua_full_version = f"{major}.{cv['minor']}.{cv['build']}.{cv['patch'] + rng.int(0, 5)}"
    else:
        ua_full_version = browser_ver or f"{major or 150}.0.7640.38"

    full_version_list = (
        [
            {
                "brand": b["brand"],
                "version": ua_full_version if b["version"] == str(major) else f"{b['version']}.0.0.0",
            }
            for b in brands
        ]
        if brands
        else []
    )

    raw_device_model = str(opts.get("deviceModel") or (ua_info.get("device") or {}).get("model") or "")
    model = raw_device_model.split(" Build/")[0].strip() if normalized_platform == "android" else ""

    browser_name = (ua_info.get("browser") or {}).get("name") or "Chrome"
    return {
        "id": profile.get("id") or f"inoosdk-{profile['seed']}",
        "name": profile.get("name") or f"iNooSDK ({platform} / {browser_name})",
        "seed": profile["seed"],
        "factorSeed": profile["factorSeed"],
        "impersonate": opts["impersonate"],
        "country": opts.get("country") or "",
        "os": normalized_platform,
        "deviceType": device_type,
        "browser": browser_name,
        "major": major,
        "userAgent": ua,
        "webglInfo": webgl_info or {},
        "gpuProfile": webgl_info.get("gpuProfile") if webgl_info else None,
        "timezone": opts["timezone"],
        "timezoneAuto": bool(opts["timezoneAuto"]),
        "language": opts["language"],
        "location": opts["location"],
        "factors": opts.get("factors") or {},
        "screen": screen or {},
        "viewport": {"width": screen["width"], "height": screen["height"]},
        "memoryCapacity": opts.get("memoryCapacity") if opts.get("memoryCapacity") is not None else 8,
        "processors": opts.get("processors") if opts.get("processors") is not None else 8,
        "uaInfo": ua_info,
        "brands": brands,
        "fullVersionList": full_version_list,
        "uaFullVersion": ua_full_version,
        "platform": platform,
        "platformVersion": platform_version,
        "arch": arch,
        "bitness": bitness,
        "mobile": is_mobile,
        "model": model,
    }


def _resolve_browser_identity(options: dict[str, Any], ctx: dict[str, str], rng: Rng) -> dict[str, Any]:
    browser_name = normalize_browser_name(options.get("browser")) or "Chrome"
    raw_ua = options.get("userAgent")
    ua = str(raw_ua) if raw_ua and not is_auto(raw_ua) else ""
    full_browser_version = ""
    major = 0
    brands = None

    if not ua:
        raw_ver = options.get("browserVersion")
        requested_version = raw_ver.strip() if isinstance(raw_ver, str) and not is_auto(raw_ver) else ""
        version_match = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\.(\d+))?$", requested_version)
        if version_match:
            major = int(version_match.group(1))
            info = CHROMIUM_VERSIONS.get(major) or {}
            minor = version_match.group(2) if version_match.group(2) is not None else str(info.get("minor", 0))
            build = version_match.group(3) if version_match.group(3) is not None else str(info.get("build", 0))
            patch = version_match.group(4) if version_match.group(4) is not None else str(info.get("patch", 0))
            full_browser_version = f"{major}.{minor}.{build}.{patch}"
        else:
            major, full_browser_version = random_chromium_config(rng)

        ua = build_ua(
            {"osName": ctx["osName"], "browserName": browser_name, "browserVersion": full_browser_version},
            rng,
        )
        brands = grease_brands(browser_name, major, rng)

    ua_info = parse_ua(ua)
    if not major:
        major = int((ua_info.get("browser") or {}).get("major") or 0)
    if not brands:
        br = (ua_info.get("browser") or {}).get("name") or browser_name
        if br in ("Chrome", "Edge"):
            brands = grease_brands(br, major or 150, rng)

    return {
        "ua": ua,
        "uaInfo": ua_info,
        "major": major,
        "brands": brands,
        "fullBrowserVersion": full_browser_version,
    }


def generate_profile(
    options: dict[str, Any] | None = None,
    *,
    platform: str | None = None,
    browser: str | None = None,
    impersonate: str | None = None,
    country: str | None = None,
    language: str | None = None,
    timezone: str | None = None,
    location: dict[str, float] | None = None,
    seed: int | None = None,
    identity_key: str | None = None,
) -> dict[str, Any]:
    opts = dict(options or {})
    if platform is not None:
        opts["platform"] = platform
    if browser is not None:
        opts["browser"] = browser
    if impersonate is not None:
        opts["impersonate"] = impersonate
    if country is not None:
        opts["country"] = country
    if language is not None:
        opts["language"] = language
    if timezone is not None:
        opts["timezone"] = timezone
    if location is not None:
        opts["location"] = location
    if seed is not None:
        opts["seed"] = seed
    if identity_key is not None:
        opts["identityKey"] = identity_key

    raw_seed = opts.get("seed")
    raw_identity = opts.get("identityKey")
    if isinstance(raw_seed, (int, float)) and not isinstance(raw_seed, bool):
        resolved_seed = _u32(int(raw_seed))
    elif raw_identity:
        resolved_seed = _u32(hashcode(str(raw_identity)))
    else:
        resolved_seed = crypto_seed32()

    rng = Rng(resolved_seed)
    raw_factor_seed = opts.get("factorSeed")
    factor_seed = (
        raw_factor_seed
        if isinstance(raw_factor_seed, str) and raw_factor_seed
        else rng.str(32, "0123456789abcdef")
    )

    chosen_impersonate = opts.get("impersonate")
    if chosen_impersonate and chosen_impersonate in IMPERSONATE_TARGETS:
        target = IMPERSONATE_TARGETS[chosen_impersonate]
        selected_platform = target["platform"]
        opts["browser"] = target["browser"]
        if not opts.get("userAgent") and not opts.get("browserVersion"):
            opts["browserVersion"] = str(target["major"])
    else:
        selected_platform = normalize_platform(opts.get("platform")) or "windows"
        browser_key = (normalize_browser_name(opts.get("browser")) or "Chrome").lower()
        raw_ver = opts.get("browserVersion")
        req_major = int(raw_ver.split(".")[0]) if isinstance(raw_ver, str) and raw_ver.split(".")[0].isdigit() else None
        if not chosen_impersonate:
            chosen_impersonate = pick_impersonate(selected_platform, browser_key, major=req_major, seed=resolved_seed)

    ctx = choose_platform_context(selected_platform, DATASETS["devices"], rng)
    identity = _resolve_browser_identity(opts, ctx, rng)

    webgl_info = resolve_webgl_info(
        {"webglInfo": opts.get("webglInfo") if "webglInfo" in opts else "auto"},
        rng,
        DATASETS["gpus"],
        ctx["osName"],
        selected_platform,
    )

    hw = enforce_hardware_consistency(
        {
            "memoryCapacity": opts.get("memoryCapacity") if "memoryCapacity" in opts else "auto",
            "processors": opts.get("processors") if "processors" in opts else "auto",
        },
        rng,
        webgl_info,
        identity["ua"],
        identity["uaInfo"],
        ctx["osName"],
        selected_platform,
    )

    screen = resolve_screen({"screen": opts.get("screen")}, rng, ctx["deviceType"])
    factors = resolve_factors({"factors": opts.get("factors")}, factor_seed)

    geo = resolve_geo_profile(opts.get("country"), rng) if opts.get("country") else None

    resolved_language = opts.get("language")
    if not resolved_language or is_auto(resolved_language):
        resolved_language = geo["language"] if geo else "en-US,en;q=0.9"

    timezone_auto = bool(opts.get("timezoneAuto"))
    resolved_timezone = opts.get("timezone")
    if (not resolved_timezone or is_auto(resolved_timezone)) and not timezone_auto:
        resolved_timezone = geo["timezone"] if geo else "America/New_York"

    resolved_location = opts.get("location") if isinstance(opts.get("location"), dict) else {"lat": 0, "lng": 0}

    return build_profile_payload({
        "profile": {**opts, "seed": resolved_seed, "factorSeed": factor_seed},
        "impersonate": chosen_impersonate,
        "country": geo["country"] if geo else "",
        "deviceModel": ctx["deviceModel"],
        "ua": hw["ua"],
        "uaInfo": hw["uaInfo"],
        "brands": identity["brands"],
        "major": identity["major"],
        "language": resolved_language,
        "timezone": resolved_timezone or "",
        "timezoneAuto": timezone_auto,
        "location": resolved_location,
        "rng": rng,
        "deviceType": ctx["deviceType"],
        "webglInfo": webgl_info,
        "screen": screen,
        "factors": factors,
        "memoryCapacity": hw["memoryCapacity"],
        "processors": hw["processors"],
        "osName": hw["osName"],
        "selectedPlatform": selected_platform,
        "fullBrowserVersion": identity["fullBrowserVersion"],
    })
