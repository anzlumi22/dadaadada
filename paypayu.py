import asyncio
import datetime
import json
import os

import aiohttp

try:
    import secure_storage as _secure_storage
except Exception:
    _secure_storage = None


def _open_text(path, mode, **kwargs):
    if _secure_storage is not None:
        return _secure_storage.open(path, mode, **kwargs)
    return open(path, mode, **kwargs)


try:
    from useragent_changer import UserAgent
    ua = UserAgent("iphone")
except Exception:
    class _FallbackUA:
        def set(self):
            return ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 "
                    "Mobile/15E148 Safari/604.1")
    ua = _FallbackUA()

PROXY_FILE = "proxy_data.json"


LOGIN_URL = "https://www.paypay.ne.jp/app/v1/oauth/token"
SELF_URL = "https://www.paypay.ne.jp/app/v2/users/self"
LINK_INFO_URL = "https://www.paypay.ne.jp/app/v2/p2p-api/getP2PLinkInfo"


import base64
import hashlib
import itertools
import random
import re
import time

WAF_COOKIE = "aws-waf-token"
WAF_UA = (
    "Mozilla/5.0 (Linux; Android 16; Pixel 6a Build/CP1A.260305.018; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
    "Chrome/136.0.0.0 Mobile Safari/537.36"
)
_WAF_ORIGIN = "https://www.paypay.ne.jp/"
_WAF_CHALLENGE_PAGE = (
    "https://www.paypay.ne.jp/portal/oauth2/sign-in"
    "?client_id=pay2-mobile-app-client&mode=landing"
)
_WAF_AES_KEY = bytes.fromhex(
    "6f71a512b1e035eaab53d8be73120d3fb68a0ca346b9560aab3e5cdf753d5e98")


class WafChallenge(RuntimeError):
    pass


def _aes_encrypt(plaintext: bytes) -> str:

    iv = os.urandom(12)
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        blob = AESGCM(_WAF_AES_KEY).encrypt(iv, plaintext, None)
        tag, cipher_bytes = blob[-16:], blob[:-16]
    except ImportError:
        from Crypto.Cipher import AES
        cipher = AES.new(_WAF_AES_KEY, AES.MODE_GCM, nonce=iv)
        cipher_bytes, tag = cipher.encrypt_and_digest(plaintext)
    return "%s::%s::%s" % (base64.b64encode(iv).decode(), tag.hex(), cipher_bytes.hex())


def _check_pow(difficulty, hex_hash):
    return int(hex_hash, 16) >> (len(hex_hash) * 4 - difficulty) == 0


def _check_scrypt(digest, difficulty):
    full, rem = divmod(difficulty, 8)
    if digest[:full] != b"\x00" * full:
        return False
    return not (rem and (digest[full] >> (8 - rem)))


def _scrypt_nonce(challenge_input, checksum, difficulty):
    salt = checksum.encode("utf-8")
    for nonce in itertools.count(0):
        password = (challenge_input + checksum + str(nonce)).encode("utf-8")
        digest = hashlib.scrypt(password, salt=salt, n=128, r=8, p=1, dklen=16)
        if _check_scrypt(digest, difficulty):
            return str(nonce)


def _sha256_pow(challenge_input, checksum, difficulty):
    base = challenge_input + checksum
    nonce = 0
    while True:
        digest = hashlib.sha256((base + str(nonce)).encode("utf-8")).digest()
        hex_hash = "".join(
            "%08x" % int.from_bytes(digest[i:i + 4], "big") for i in range(0, 16, 4))
        if _check_pow(difficulty, hex_hash):
            return str(nonce)
        nonce += 1


def _bandwidth(challenge_input, checksum, difficulty):
    sizes = {1: 1024, 2: 10 * 1024, 3: 100 * 1024, 4: 1048576, 5: 10 * 1048576}
    return base64.b64encode(bytes(sizes.get(difficulty, 0))).decode("utf-8")


_CHALLENGE_TYPES = {
    "h72f957df656e80ba55f5d8ce2e8c7ccb59687dba3bfb273d54b08a261b2f3002": _scrypt_nonce,
    "h7b0c470f0cfe3a80a9e26526ad185f484f6817d0832712a4a37a908786a6a67f": _sha256_pow,
    "ha9faaffd31b4d5ede2a2e19d2d7fd525f66fee61911511960dcbb52d3c48ce25": _bandwidth,
}
_MP_CHALLENGE = "ha9faaffd31b4d5ede2a2e19d2d7fd525f66fee61911511960dcbb52d3c48ce25"


_ALPHABET = "0123456789abcdef"
_IEEE_POLYNOMIAL = 0xEDB88320


def _crc_table():
    table = []
    for i in range(256):
        value = i
        for _ in range(8):
            value = (value >> 1) ^ _IEEE_POLYNOMIAL if value & 1 else value >> 1
        table.append(value)
    return table


_CRC_TABLE = _crc_table()


def _calculate_crc(data):
    value = 0 ^ 0xFFFFFFFF
    for char in data:
        value = (value & 0xFFFFFFFF) >> 8 ^ _CRC_TABLE[255 & (value ^ ord(char))]
    result = 0xFFFFFFFF ^ value
    return result - 0x100000000 if result >= 0x80000000 else result


def _encode_number(number):
    number &= 0xFFFFFFFF
    return "".join(_ALPHABET[(number >> shift) & 15]
                   for shift in (28, 24, 20, 16, 12, 8, 4, 0)).upper()


_GPUS = [
    {
        "vendor": 'Google Inc. (Apple)',
        "model": 'ANGLE (Apple, ANGLE Metal Renderer: Apple M2 Pro, Unspecified Version)',
        "extensions": [
            'ANGLE_instanced_arrays',
            'EXT_blend_minmax',
            'EXT_clip_control',
            'EXT_color_buffer_half_float',
            'EXT_depth_clamp',
            'EXT_disjoint_timer_query',
            'EXT_float_blend',
            'EXT_frag_depth',
            'EXT_polygon_offset_clamp',
            'EXT_shader_texture_lod',
            'EXT_texture_compression_bptc',
            'EXT_texture_compression_rgtc',
            'EXT_texture_filter_anisotropic',
            'EXT_texture_mirror_clamp_to_edge',
            'EXT_sRGB',
            'KHR_parallel_shader_compile',
            'OES_element_index_uint',
            'OES_fbo_render_mipmap',
            'OES_standard_derivatives',
            'OES_texture_float',
            'OES_texture_float_linear',
            'OES_texture_half_float',
            'OES_texture_half_float_linear',
            'OES_vertex_array_object',
            'WEBGL_blend_func_extended',
            'WEBGL_color_buffer_float',
            'WEBGL_compressed_texture_astc',
            'WEBGL_compressed_texture_etc',
            'WEBGL_compressed_texture_etc1',
            'WEBGL_compressed_texture_pvrtc',
            'WEBGL_compressed_texture_s3tc',
            'WEBGL_compressed_texture_s3tc_srgb',
            'WEBGL_debug_renderer_info',
            'WEBGL_debug_shaders',
            'WEBGL_depth_texture',
            'WEBGL_draw_buffers',
            'WEBGL_lose_context',
            'WEBGL_multi_draw',
            'WEBGL_polygon_mode',
        ],
    },
    {
        "vendor": 'Google Inc. (AMD)',
        "model": 'ANGLE (AMD, AMD Radeon(TM) Graphics (0x00001681) Direct3D11 vs_5_0 ps_5_0, D3D11)',
        "extensions": [
            'ANGLE_instanced_arrays',
            'EXT_blend_minmax',
            'EXT_clip_control',
            'EXT_color_buffer_half_float',
            'EXT_depth_clamp',
            'EXT_disjoint_timer_query',
            'EXT_float_blend',
            'EXT_frag_depth',
            'EXT_polygon_offset_clamp',
            'EXT_shader_texture_lod',
            'EXT_texture_compression_bptc',
            'EXT_texture_compression_rgtc',
            'EXT_texture_filter_anisotropic',
            'EXT_texture_mirror_clamp_to_edge',
            'EXT_sRGB',
            'KHR_parallel_shader_compile',
            'OES_element_index_uint',
            'OES_fbo_render_mipmap',
            'OES_standard_derivatives',
            'OES_texture_float',
            'OES_texture_float_linear',
            'OES_texture_half_float',
            'OES_texture_half_float_linear',
            'OES_vertex_array_object',
            'WEBGL_blend_func_extended',
            'WEBGL_color_buffer_float',
            'WEBGL_compressed_texture_s3tc',
            'WEBGL_compressed_texture_s3tc_srgb',
            'WEBGL_debug_renderer_info',
            'WEBGL_debug_shaders',
            'WEBGL_depth_texture',
            'WEBGL_draw_buffers',
            'WEBGL_lose_context',
            'WEBGL_multi_draw',
            'WEBGL_polygon_mode',
        ],
    },
    {
        "vendor": 'Google Inc. (Intel)',
        "model": 'ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x00009A49) Direct3D11 vs_5_0 ps_5_0, D3D11)',
        "extensions": [
            'ANGLE_instanced_arrays',
            'EXT_blend_minmax',
            'EXT_clip_control',
            'EXT_color_buffer_half_float',
            'EXT_depth_clamp',
            'EXT_disjoint_timer_query',
            'EXT_float_blend',
            'EXT_frag_depth',
            'EXT_polygon_offset_clamp',
            'EXT_shader_texture_lod',
            'EXT_texture_compression_bptc',
            'EXT_texture_compression_rgtc',
            'EXT_texture_filter_anisotropic',
            'EXT_texture_mirror_clamp_to_edge',
            'EXT_sRGB',
            'KHR_parallel_shader_compile',
            'OES_element_index_uint',
            'OES_fbo_render_mipmap',
            'OES_standard_derivatives',
            'OES_texture_float',
            'OES_texture_float_linear',
            'OES_texture_half_float',
            'OES_texture_half_float_linear',
            'OES_vertex_array_object',
            'WEBGL_blend_func_extended',
            'WEBGL_color_buffer_float',
            'WEBGL_compressed_texture_s3tc',
            'WEBGL_compressed_texture_s3tc_srgb',
            'WEBGL_debug_renderer_info',
            'WEBGL_debug_shaders',
            'WEBGL_depth_texture',
            'WEBGL_draw_buffers',
            'WEBGL_lose_context',
            'WEBGL_multi_draw',
            'WEBGL_polygon_mode',
        ],
    },
    {
        "vendor": 'Google Inc. (Intel)',
        "model": 'ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x000046A6) Direct3D11 vs_5_0 ps_5_0, D3D11)',
        "extensions": [
            'ANGLE_instanced_arrays',
            'EXT_blend_minmax',
            'EXT_clip_control',
            'EXT_color_buffer_half_float',
            'EXT_depth_clamp',
            'EXT_disjoint_timer_query',
            'EXT_float_blend',
            'EXT_frag_depth',
            'EXT_polygon_offset_clamp',
            'EXT_shader_texture_lod',
            'EXT_texture_compression_bptc',
            'EXT_texture_compression_rgtc',
            'EXT_texture_filter_anisotropic',
            'EXT_texture_mirror_clamp_to_edge',
            'EXT_sRGB',
            'KHR_parallel_shader_compile',
            'OES_element_index_uint',
            'OES_fbo_render_mipmap',
            'OES_standard_derivatives',
            'OES_texture_float',
            'OES_texture_float_linear',
            'OES_texture_half_float',
            'OES_texture_half_float_linear',
            'OES_vertex_array_object',
            'WEBGL_blend_func_extended',
            'WEBGL_color_buffer_float',
            'WEBGL_compressed_texture_s3tc',
            'WEBGL_compressed_texture_s3tc_srgb',
            'WEBGL_debug_renderer_info',
            'WEBGL_debug_shaders',
            'WEBGL_depth_texture',
            'WEBGL_draw_buffers',
            'WEBGL_lose_context',
            'WEBGL_multi_draw',
            'WEBGL_polygon_mode',
        ],
    },
]


def _waf_fingerprint(user_agent):

    ts = int(time.time() * 1000)
    gpu = random.choice(_GPUS)
    is_mobile = "Mobile" in (user_agent or "") or "Android" in (user_agent or "")
    bins = [random.randrange(0, 40) for _ in range(256)]
    bins[0], bins[-1] = random.randrange(14473, 16573), random.randrange(14473, 16573)

    fp = {
        "metrics": {
            "fp2": 1, "browser": 0, "capabilities": 1, "gpu": 7, "dnt": 0,
            "math": 0, "screen": 0, "navigator": 0, "auto": 1, "stealth": 0,
            "subtle": 0, "canvas": 5, "formdetector": 1, "be": 0,
        },
        "start": ts,
        "flashVersion": None,
        "plugins": [
            {"name": "PDF Viewer", "str": "PDF Viewer "},
            {"name": "Chrome PDF Viewer", "str": "Chrome PDF Viewer "},
            {"name": "Chromium PDF Viewer", "str": "Chromium PDF Viewer "},
            {"name": "Microsoft Edge PDF Viewer", "str": "Microsoft Edge PDF Viewer "},
            {"name": "WebKit built-in PDF", "str": "WebKit built-in PDF "},
        ],
        "dupedPlugins": (
            "PDF Viewer Chrome PDF Viewer Chromium PDF Viewer "
            "Microsoft Edge PDF Viewer WebKit built-in PDF ||"
            + ("360-780-780-24-*-*-*" if is_mobile else "1920-1080-1032-24-*-*-*")
        ),
        "screenInfo": "360-780-780-24-*-*-*" if is_mobile else "1920-1080-1032-24-*-*-*",
        "referrer": "",
        "userAgent": user_agent,
        "location": "",
        "webDriver": False,
        "capabilities": {
            "css": {
                "textShadow": 1, "WebkitTextStroke": 1, "boxShadow": 1,
                "borderRadius": 1, "borderImage": 1, "opacity": 1,
                "transform": 1, "transition": 1,
            },
            "js": {
                "audio": True,
                "geolocation": random.choice([True, False]),
                "localStorage": "supported",
                "touch": is_mobile,
                "video": True,
                "webWorker": random.choice([True, False]),
            },
            "elapsed": 1,
        },
        "gpu": {
            "vendor": gpu["vendor"],
            "model": gpu["model"],
            "extensions": gpu["extensions"],
        },
        "dnt": None,
        "math": {
            "tan": "-1.4214488238747245",
            "sin": "0.8178819121159085",
            "cos": "-0.5753861119575491",
        },
        "automation": {
            "wd": {"properties": {"document": [], "window": [], "navigator": []}},
            "phantom": {"properties": {"window": []}},
        },
        "stealth": {"t1": 0, "t2": 0, "i": 1, "mte": 0, "mtd": False},
        "crypto": {
            "crypto": 1, "subtle": 1,
            "encrypt": True, "decrypt": True, "wrapKey": True, "unwrapKey": True,
            "sign": True, "verify": True, "digest": True,
            "deriveBits": True, "deriveKey": True,
            "getRandomValues": True, "randomUUID": True,
        },
        "canvas": {
            "hash": random.randrange(645172295, 735192295),
            "emailHash": None,
            "histogramBins": bins,
        },
        "formDetected": False,
        "numForms": 0,
        "numFormElements": 0,
        "be": {"si": False},
        "end": ts + random.randint(1, 5),
        "errors": [],
        "version": "2.4.0",
        "id": str(__import__("uuid").uuid4()),
    }

    payload = json.dumps(fp, separators=(",", ":"))
    checksum = _encode_number(_calculate_crc(payload))
    return checksum, _aes_encrypt(("%s#%s" % (checksum, payload)).encode("utf-8"))


class _AwsWaf:
    def __init__(self, goku_props, endpoint, domain, user_agent=WAF_UA, proxy=None):
        try:
            from curl_cffi import requests as _requests
            self._cffi = True
        except ImportError:
            import requests as _requests
            self._cffi = False
        self.session = (_requests.Session(impersonate="chrome")
                        if self._cffi else _requests.Session())

        if isinstance(proxy, str) and proxy.strip():
            value = proxy.strip()
            if "://" not in value:
                value = "http://" + value
            self.proxies = {"http": value, "https": value}
        elif isinstance(proxy, dict):
            self.proxies = proxy
        else:
            self.proxies = None

        is_android = "Android" in (user_agent or "")
        is_mobile = is_android or "Mobile" in (user_agent or "")
        self.session.headers.update({
            "connection": "keep-alive",
            "sec-ch-ua-platform": '"Android"' if is_android else '"Windows"',
            "user-agent": user_agent,
            "sec-ch-ua": ('"Not.A/Brand";v="99", "Chromium";v="136", "Android WebView";v="136"'
                          if is_android else
                          '"Chromium";v="136", "Google Chrome";v="136", "Not.A/Brand";v="99"'),
            "sec-ch-ua-mobile": "?1" if is_mobile else "?0",
            "accept": "*/*",
            "sec-fetch-site": "cross-site",
            "sec-fetch-mode": "cors",
            "sec-fetch-dest": "empty",
            "accept-encoding": "gzip, deflate, br, zstd",
            "accept-language": "ja-JP,ja;q=0.9,en-US;q=0.8,en;q=0.7",
        })
        self.goku_props = goku_props
        self.user_agent = user_agent
        self.domain = domain
        self.endpoint = endpoint

    def _kwargs(self):
        kwargs = {"timeout": 15}
        if self.proxies:
            kwargs["proxies"] = self.proxies
        return kwargs

    def get_inputs(self):
        return self.session.get(
            "https://%s/inputs?client=browser" % self.endpoint, **self._kwargs()).json()

    def build_payload(self, inputs):
        verify_func = _CHALLENGE_TYPES[inputs["challenge_type"]]
        checksum, fingerprint = _waf_fingerprint(self.user_agent)
        is_mp = inputs["challenge_type"] == _MP_CHALLENGE

        if is_mp:
            solution_data = verify_func(inputs["challenge"]["input"], checksum, inputs["difficulty"])
            solution_in_metadata = None
        else:
            solution_data = None
            solution_in_metadata = verify_func(
                inputs["challenge"]["input"], checksum, inputs["difficulty"])

        payload = {
            "challenge": inputs["challenge"],
            "checksum": checksum,
            "solution": solution_in_metadata,
            "signals": [{"name": "Zoey", "value": {"Present": fingerprint}}],
            "existing_token": None,
            "client": "Browser",
            "domain": self.domain,
            "metrics": [
                {"name": "2", "value": round(random.uniform(0.5, 3.0), 13), "unit": "2"},
                {"name": "100", "value": 1, "unit": "2"},
                {"name": "101", "value": 1, "unit": "2"},
                {"name": "102", "value": 1, "unit": "2"},
                {"name": "103", "value": random.randint(8, 12), "unit": "2"},
                {"name": "104", "value": 0, "unit": "2"},
                {"name": "105", "value": 0, "unit": "2"},
                {"name": "106", "value": 0, "unit": "2"},
                {"name": "107", "value": 0, "unit": "2"},
                {"name": "108", "value": 1, "unit": "2"},
                {"name": "undefined", "value": 1, "unit": "2"},
                {"name": "110", "value": 0, "unit": "2"},
                {"name": "111", "value": random.randint(20, 35), "unit": "2"},
                {"name": "112", "value": random.randint(1, 3), "unit": "2"},
                {"name": "undefined", "value": 1, "unit": "2"},
                {"name": "3", "value": round(random.uniform(8.0, 16.0), 15), "unit": "2"},
                {"name": "7", "value": 0, "unit": "4"},
                {"name": "1", "value": round(random.uniform(50.0, 90.0), 1), "unit": "2"},
                {"name": "4", "value": round(random.uniform(4.0, 8.0), 13), "unit": "2"},
                {"name": "5", "value": round(random.uniform(0.3, 1.5), 13), "unit": "2"},
                {"name": "6", "value": round(random.uniform(60.0, 90.0), 14), "unit": "2"},
                {"name": "8", "value": 1, "unit": "4"},
            ],
            "goku_props": self.goku_props,
        }
        return payload, solution_data, is_mp

    def verify(self, payload, solution_data=None, is_mp=False):
        return self._mp_verify(payload, solution_data) if is_mp else self._legacy_verify(payload)

    def _mp_verify(self, payload, solution_data):
        self.session.headers.update({
            "origin": "https://%s" % self.domain,
            "referer": "https://%s/" % self.domain,
        })
        if "content-type" in self.session.headers:
            del self.session.headers["content-type"]

        metadata = json.dumps(payload, separators=(",", ":"))
        kwargs = self._kwargs()
        if self._cffi:
            from curl_cffi import CurlMime
            multipart = CurlMime()
            multipart.addpart(name="solution_data", content_type="text/plain",
                              data=solution_data.encode("utf-8"))
            multipart.addpart(name="solution_metadata", content_type="application/json",
                              data=metadata.encode("utf-8"))
            response = self.session.post("https://%s/mp_verify" % self.endpoint,
                                         multipart=multipart, **kwargs)
        else:
            files = [
                ("solution_data", (None, solution_data.encode("utf-8"), "text/plain")),
                ("solution_metadata", (None, metadata.encode("utf-8"), "application/json")),
            ]
            response = self.session.post("https://%s/mp_verify" % self.endpoint,
                                         files=files, **kwargs)

        result = response.json()
        if result.get("token"):
            return result["token"]
        if result.get("inputs"):
            raise WafChallenge("mp_verify: トークン取得失敗、新しいチャレンジが返りました")
        raise WafChallenge("mp_verify: 予期しないレスポンス")

    def _legacy_verify(self, payload):
        self.session.headers.update({
            "content-type": "text/plain;charset=UTF-8",
            "origin": "https://%s" % self.domain,
            "referer": "https://%s/" % self.domain,
        })
        result = self.session.post("https://%s/verify" % self.endpoint,
                                   json=payload, **self._kwargs()).json()
        if not isinstance(result, dict) or not result.get("token"):
            raise WafChallenge("verify: トークンが返りませんでした")
        return result["token"]

    def __call__(self, max_retries=3):
        last = None
        try:
            for attempt in range(max_retries):
                try:
                    inputs = self.get_inputs()
                    payload, solution_data, is_mp = self.build_payload(inputs)
                    return self.verify(payload, solution_data, is_mp)
                except Exception as exc:
                    last = exc
                    if attempt == max_retries - 1:
                        raise
        finally:
            try:
                self.session.close()
            except Exception:
                pass
        raise WafChallenge(str(last) if last else "unknown error")


def _waf_is_challenge(response):

    if response.status != 202:
        return False
    action = (response.headers.get("x-amzn-waf-action") or "").lower()
    return action in {"challenge", "captcha"}


def _waf_nav_headers(user_agent):
    return {
        "User-Agent": user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                  "image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "ja-JP,ja;q=0.9,en-US;q=0.8",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Upgrade-Insecure-Requests": "1",
        "Cache-Control": "no-cache",
    }


def _waf_parse(html):

    matches = re.search(r"window\.gokuProps\s*=\s*({.*?});", html or "", re.DOTALL)
    if not matches:
        raise WafChallenge("gokuProps が見つかりません")
    endpoints = re.search(r"""src=["']https://([^"']+)/challenge\.js""", html or "")
    if not endpoints:
        raise WafChallenge("challenge.js の endpoint が見つかりません")
    return json.loads(matches.group(1)), endpoints.group(1)


def _waf_solve_sync(html, user_agent, proxy):
    goku_props, endpoint = _waf_parse(html)
    return _AwsWaf(goku_props=goku_props, endpoint=endpoint, domain="www.paypay.ne.jp",
                   user_agent=user_agent, proxy=proxy)()


def _async_inner(session):
    return getattr(session, "session", session)


async def _waf_fetch_page(session, proxy, user_agent):
    try:
        async with _async_inner(session).request(
                "GET", _WAF_CHALLENGE_PAGE, headers=_waf_nav_headers(user_agent),
                proxy=proxy, allow_redirects=False) as page:
            html = await page.text()
            status = page.status
    except Exception as exc:
        raise WafChallenge("チャレンジページ取得失敗: %s" % type(exc).__name__) from exc
    if "gokuProps" not in html:
        raise WafChallenge("チャレンジページに gokuProps がありません (HTTP %s, %d bytes)"
                           % (status, len(html)))
    return html


async def _waf_solve(session, response, *, proxy=None, user_agent=WAF_UA):

    try:
        html = await response.text()
    except Exception as exc:
        raise WafChallenge("チャレンジ本文の読み取り失敗: %s" % type(exc).__name__) from exc

    if "gokuProps" not in html:
        html = await _waf_fetch_page(session, proxy, user_agent)

    loop = asyncio.get_running_loop()
    try:
        token = await asyncio.wait_for(
            loop.run_in_executor(None, _waf_solve_sync, html, user_agent, proxy),
            timeout=45)
    except asyncio.TimeoutError as exc:
        raise WafChallenge("solve timeout") from exc
    except WafChallenge:
        raise
    except Exception as exc:
        raise WafChallenge("solve failed: %s: %s" % (type(exc).__name__, str(exc)[:120])) from exc

    if not isinstance(token, str) or not token:
        raise WafChallenge("空のトークン")

    jar = getattr(_async_inner(session), "cookie_jar", None)
    if jar is None:
        raise WafChallenge("cookie jar が見つかりません")
    jar.update_cookies({WAF_COOKIE: token}, response_url=__import__("yarl").URL(_WAF_ORIGIN))
    print("aws-waf-token acquired (%d chars)" % len(token), flush=True)
    return token


def _effective_proxy(session, proxy):
    if proxy is not None:
        return proxy
    return getattr(session, "proxy", None)


async def _waf_request(session, method, url, *, headers=None, proxy=None, **kwargs):

    proxy = _effective_proxy(session, proxy)
    for attempt in (0, 1):
        async with _async_inner(session).request(method, url, headers=headers,
                                                 proxy=proxy, **kwargs) as response:
            if not _waf_is_challenge(response):
                response.raise_for_status()
                return await response.json()
            if attempt:
                raise WafChallenge("解決後もチャレンジされました: HTTP %s" % response.status)
            try:
                await _waf_solve(session, response, proxy=proxy)
            except WafChallenge:
                raise
    raise WafChallenge("unreachable")


def load_proxy():
    if os.path.exists(PROXY_FILE):
        try:
            with _open_text(PROXY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("proxy_url")
        except:
            pass
    return ""

def save_proxy(proxy_url: str):
    with _open_text(PROXY_FILE, "w", encoding="utf-8") as f:
        json.dump({"proxy_url": proxy_url}, f, indent=4, ensure_ascii=False)


def _login_error_code(body):
    if not isinstance(body, dict):
        return "-"
    for field, keys in (
        ("error", ("backendResultCode",)),
        ("result_info", ("result_code", "code")),
        ("header", ("resultCode",)),
    ):
        part = body.get(field)
        if not isinstance(part, dict):
            continue
        for key in keys:
            value = part.get(key)
            if not isinstance(value, str):
                continue
            if value == "INQUIRY_CUSTOMER_RESTRICTION":
                return value
            if (len(value) == 5 and value[0] in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                    and value[1:].isascii() and value[1:].isdigit()):
                return value
    return "-"


def _login_error_details(body, code):
    if body is None:
        return "unavailable", "unavailable"
    if not isinstance(body, dict):
        return "non_object", "unavailable"

    error_fields = "present" if any(key in body for key in ("error", "errors", "result_info", "header")) else "absent"
    if code != "-":
        return "recognized", error_fields

    code_keys = ("backendResultCode", "resultCode", "result_code", "code", "errorCode", "error_code")
    containers = (body, body.get("error"), body.get("result_info"), body.get("header"))
    values = [part[key] for part in containers if isinstance(part, dict) for key in code_keys if key in part]
    if not values:
        return "no_known_code_field", error_fields
    if all(value is None or (isinstance(value, str) and not value.strip()) for value in values):
        return "empty", error_fields
    return "unrecognized", error_fields


def _login_response_shape(body, depth=0):
    if depth >= 4:
        return type(body).__name__
    if isinstance(body, dict):
        safe_keys = (
            "error", "errors", "result_info", "header", "payload", "data", "details",
            "response_type", "result_status", "status", "backendResultCode", "resultCode",
            "result_code", "code", "errorCode", "error_code", "message", "description",
            "access_token", "token_type", "expires_in", "scope", "otp_reference_id",
            "otp_prefix", "otp_valid_for",
        )
        shape = {key: _login_response_shape(body[key], depth + 1) for key in safe_keys if key in body}
        unknown = len(body) - len(shape)
        if unknown:
            shape["_unlisted_fields"] = unknown
        return shape
    if isinstance(body, list):
        return {"length": len(body), "first_item": _login_response_shape(body[0], depth + 1) if body else None}
    return type(body).__name__


def _login_symbolic_result_code(body):
    result = body.get("result_info") if isinstance(body, dict) else None
    value = result.get("result_code") if isinstance(result, dict) else None
    if not isinstance(value, str) or not value.isascii() or not 2 <= len(value) <= 48:
        return "-"
    words = value.split("_")
    if not all(word.isalpha() for word in words):
        return "-"
    if len(words) == 1:
        return value if value.isupper() and len(value) <= 16 else "-"
    return value if value.isupper() or value.islower() else "-"


def _report_login_failure(reference, proxy, status, reason, *, body=None):
    if reference is not None:
        code = _login_error_code(body)
        if code == "-" and reason == "rejected":
            code = _login_symbolic_result_code(body)
        detail, error_fields = _login_error_details(body, code)
        print(f"PAYPAY_LOGIN_DIAG ref={reference} proxy={bool(proxy)} "
              f"http={status if status is not None else '-'} reason={reason} code={code} "
              f"detail={detail} error_fields={error_fields}", flush=True)
        if body is not None and (code == "-" or reason == "unexpected_response"):
            print(f"PAYPAY_LOGIN_SHAPE ref={reference} shape={_login_response_shape(body)}", flush=True)


async def login(phoneNumber: str, password: str, uuid: str, *, reference=None):
    proxy = load_proxy()
    headers = {
        'User-Agent': ua.set(),
        'Accept' : 'application/json, text/plain, */*',
        'Content-Type' : 'application/json',
        'Origin': 'https://www.paypay.ne.jp',
        'Referer':'https://www.paypay.ne.jp/app/account/sign-in',
    }
    payload = {
        "scope":"SIGN_IN",
        "client_uuid":f"{uuid}",
        "grant_type":"password",
        "username":phoneNumber,
        "password":password,
        "add_otp_prefix": True,
        "language":"ja"
    }
    status = None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as session:
            for attempt in (0, 1):
                async with session.post(LOGIN_URL, headers=headers, json=payload, proxy=proxy) as login_request_response:
                    if _waf_is_challenge(login_request_response):
                        print(f"PayPay login verification required: HTTP {login_request_response.status}", flush=True)
                        if attempt:
                            raise PublicLinkVerificationRequired(
                                f"challenge continued after solve (HTTP {login_request_response.status})")
                        try:
                            await _waf_solve(session, login_request_response, proxy=proxy)
                        except WafChallenge as solve_error:
                            print(f"PayPay WAF solve failed (login): {solve_error}", flush=True)
                            raise PublicLinkVerificationRequired(str(solve_error)) from solve_error
                        headers = {**headers, "User-Agent": WAF_UA}
                        continue
                    status = login_request_response.status
                    result = await login_request_response.json()
                break
    except PublicLinkVerificationRequired:
        _report_login_failure(reference, proxy, status, "waf")
        raise
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
        proxy_status = getattr(error, "status", None)
        if status is None and type(proxy_status) is int and 100 <= proxy_status <= 599:
            status = proxy_status
        _report_login_failure(reference, proxy, status, type(error).__name__)
        raise

    if status >= 400 or (isinstance(result, dict) and result.get("response_type") == "ErrorResponse"):
        _report_login_failure(reference, proxy, status, "rejected", body=result)
    elif not isinstance(result, dict) or not result.get("otp_reference_id") or not result.get("otp_prefix"):
        _report_login_failure(reference, proxy, status, "unexpected_response", body=result)
    return result


async def login_otp(set_uuid,otp,otpid,otp_pre):
    proxy = load_proxy()
    otp_number=otp
    headers = {
        'User-Agent': ua.set(),
        'Accept' : 'application/json, text/plain, */*',
        'Content-Type' : 'application/json',
        'Origin': 'https://www.paypay.ne.jp',
        'Referer':'https://www.paypay.ne.jp/app/account/sign-in',
    }
    payload = {
            "scope":"SIGN_IN",
            "client_uuid":f"{set_uuid}",
            "grant_type":"otp",
            "otp_prefix": str(otp_pre),
            "otp":otp_number,
            "otp_reference_id":otpid,
            "username_type":"MOBILE",
            "language":"ja"
    }
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as session:
        login_response = None
        for attempt in (0, 1):
            async with session.post(LOGIN_URL, headers=headers, json=payload, proxy=proxy) as response:
                if _waf_is_challenge(response):
                    print(f"PayPay login verification required (otp): HTTP {response.status}", flush=True)
                    if attempt:
                        return "ERR"
                    try:
                        await _waf_solve(session, response, proxy=proxy)
                    except WafChallenge as solve_error:
                        print(f"PayPay WAF solve failed (otp): {solve_error}", flush=True)
                        return "ERR"
                    headers = {**headers, "User-Agent": WAF_UA}
                    continue
                login_response = await response.json()
            break

    if isinstance(login_response, dict) and login_response.get("response_type") == "ErrorResponse":
        return "ERR"
    return "OK"

class PublicLinkVerificationRequired(RuntimeError):
    pass


class CredentialsRequired(RuntimeError):
    pass


class PayPayResultError(RuntimeError):


    def __init__(self, code, detail=""):
        self.code = str(code or "-")
        self.detail = str(detail or "")
        text = f"PayPayコード {self.code}"
        if self.detail:
            text += f" ({self.detail})"
        super().__init__(text)


def result_code(body):

    if not isinstance(body, dict):
        return "-"
    error = body.get("error")
    candidates = [body.get("header"), error, body.get("result_info")]
    if isinstance(error, dict):
        candidates.append(error.get("displayErrorResponse"))
    for part in candidates:
        if not isinstance(part, dict):
            continue
        for key in ("resultCode", "backendResultCode", "result_code"):
            value = part.get(key)
            if isinstance(value, str) and value and value != "S0000":
                return value[:40]
    return "-"


RAISE_ON_ERROR = os.environ.get("PAYPAY_RAISE_ON_ERROR", "1") != "0"


def _paypay_error(code, detail=""):
    if RAISE_ON_ERROR:
        raise PayPayResultError(code, detail)
    print(f"PayPay code={code} ({detail})", flush=True)
    return False


def _credentials_ok(credentials):

    return isinstance(credentials, dict) and all(
        isinstance(credentials.get(k), str) and credentials.get(k)
        for k in ("phone", "password", "uuid"))


DEFAULT_ACCOUNT_KEY = os.environ.get("PAYPAY_DEFAULT_ACCOUNT", "1375365636120641556")


def _vault_credentials():


    try:
        from paypay_vault import load_accounts
    except Exception:
        return None
    try:
        accounts = load_accounts()
    except Exception:
        return None
    if not isinstance(accounts, dict) or not accounts:
        return None
    entry = accounts.get(DEFAULT_ACCOUNT_KEY)
    if _credentials_ok(entry):
        return entry
    if len(accounts) == 1:
        only = next(iter(accounts.values()))
        if _credentials_ok(only):
            return only
    return None


async def check_link(cd, credentials=None, *, distinguish_verification=False, strict=False):


    if "https://" in cd:
        cd = cd.replace("https://pay.paypay.ne.jp/", "")

    if not _credentials_ok(credentials):
        credentials = _vault_credentials()

    if not _credentials_ok(credentials):
        print("PAYPAY_CHECK_LINK_CREDENTIALS_REQUIRED", flush=True)
        if strict:
            raise CredentialsRequired("PayPayの照会には認証情報が必要です（公開照会は廃止されました）")
        return False

    try:
        info = await lookup_link(cd, credentials)
    except WafChallenge as error:
        print(f"PayPay WAF solve failed (check_link): {error}", flush=True)
        if distinguish_verification:
            raise PublicLinkVerificationRequired(str(error)) from error
        return False
    except PayPayResultError as error:
        print(f"PAYPAY_CHECK_LINK_FAILED code={error.code}", flush=True)
        return False
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
        print("PayPay lookup failed:", type(error).__name__, flush=True)
        return False

    if not isinstance(info, dict) or not isinstance(info.get("header"), dict):
        return False
    if info["header"].get("resultCode") != "S0000":
        print(f"PAYPAY_CHECK_LINK_FAILED code={(info['header'] or {}).get('resultCode')}", flush=True)
        return False

    return info

async def lookup_link(cd: str, credentials: dict, *, require_pending: bool = False):


    if "https://" in cd:
        cd = cd.replace("https://pay.paypay.ne.jp/", "")
    proxy = load_proxy()
    uuid = credentials["uuid"]

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as session:
        try:
            login_json = await _waf_request(
                session, "POST", LOGIN_URL,
                headers={'User-Agent': ua.set(), 'Accept': 'application/json, text/plain, */*',
                         'Content-Type': 'application/json',
                         'Origin': 'https://www.paypay.ne.jp',
                         'Referer': 'https://pay.paypay.ne.jp/' + cd},
                json={"scope": "SIGN_IN", "client_uuid": uuid, "grant_type": "password",
                      "username": credentials["phone"], "password": credentials["password"],
                      "add_otp_prefix": True, "language": "ja"},
                proxy=proxy)
        except WafChallenge:
            raise
        except aiohttp.ClientError as e:
            print(f"LOOKUP_LOGIN_EXC: {e}")
            raise PayPayResultError(type(e).__name__, "ログイン要求に失敗しました") from e

        token = login_json.get("access_token") if isinstance(login_json, dict) else None
        if not token:
            raise PayPayResultError(result_code(login_json), "ログインできませんでした（OTP要求の可能性）")

        try:
            info = await _waf_request(
                session, "GET",
                f"{LINK_INFO_URL}?verificationCode={cd}&client_uuid={uuid}",
                headers={"Accept": "application/json, text/plain, */*",
                         "User-Agent": ua.set(),
                         "Authorization": "Bearer " + token},
                proxy=proxy)
        except WafChallenge:
            raise
        except aiohttp.ClientError as e:
            print(f"LOOKUP_REQ_EXC: {e}")
            raise PayPayResultError(type(e).__name__, "照会に失敗しました") from e

    if not isinstance(info, dict):
        raise PayPayResultError("-", "想定外の応答")

    header_code = (info.get("header") or {}).get("resultCode")
    if header_code != "S0000":
        raise PayPayResultError(result_code(info), f"resultCode={header_code}")

    if require_pending and info.get("payload", {}).get("orderStatus") != "PENDING":
        raise PayPayResultError(
            "NOT_PENDING", f"orderStatus={info.get('payload', {}).get('orderStatus')}")
    return info


async def link_rev(cd: str, phoneNumber: str, password: str, uuid: str,link_password: str = None):
    proxy = load_proxy()
    if "https://" in cd:
        cd=cd.replace("https://pay.paypay.ne.jp/","")

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as session:
        base_headers = {
            "Accept": "application/json, text/plain, */*",
            'User-Agent': ua.set(),
            "Content-Type": "application/json"
        }


        login_payload = {
            "scope":"SIGN_IN",
            "client_uuid":f"{uuid}",
            "grant_type":"password",
            "username":phoneNumber,
            "password":password,
            "add_otp_prefix": True,
            "language":"ja"
            }

        login_headers = {
            'User-Agent': ua.set(),
            'Accept' : 'application/json, text/plain, */*',
            'Content-Type' : 'application/json',
            'Origin': 'https://www.paypay.ne.jp',
            'Referer':'https://pay.paypay.ne.jp/'+cd,
        }

        try:
            login_json = await _waf_request(
                session, "POST", LOGIN_URL,
                headers=login_headers, json=login_payload, proxy=proxy)
        except (aiohttp.ClientError, WafChallenge) as e:
            print(f"LINK_LOGIN_EXC: {e}")
            return "LOGINERR"

        access_token = login_json.get("access_token") if isinstance(login_json, dict) else None
        if not access_token:
            return "LOGINERR"

        authed_headers = {**base_headers, "Authorization": "Bearer " + access_token}
        try:
            link_info = await _waf_request(
                session, "GET",
                f"{LINK_INFO_URL}?verificationCode={cd}&client_uuid={uuid}",
                headers=authed_headers, proxy=proxy)

            if (link_info.get("header") or {}).get("resultCode") != "S0000":
                return _paypay_error(result_code(link_info),
                                     f"resultCode={(link_info.get('header') or {}).get('resultCode')}")

            if link_info.get("payload", {}).get("orderStatus") != "PENDING":
                return False

            if link_info.get("payload", {}).get("pendingP2PInfo", {}).get("isSetPasscode") and link_password is None:
                return False

        except PayPayResultError:
            raise
        except (aiohttp.ClientError, WafChallenge) as e:
            print(f"LINK_REQ_EXC: {e}")
            return False

        receive_payload = {
            "verificationCode":cd,
            "client_uuid":uuid,
            "requestAt":str(datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%dT%H:%M:%S+0900')),
            "requestId":link_info["payload"]["message"]["data"]["requestId"],
            "orderId":link_info["payload"]["message"]["data"]["orderId"],
            "senderMessageId":link_info["payload"]["message"]["messageId"],
            "senderChannelUrl":link_info["payload"]["message"]["chatRoomId"],
            "iosMinimumVersion":"3.45.0",
            "androidMinimumVersion":"3.45.0"
            }

        if link_password:
            receive_payload["passcode"]=link_password

        try:
            async with session.post("https://www.paypay.ne.jp/app/v2/p2p-api/acceptP2PSendMoneyLink", json=receive_payload, headers=authed_headers, proxy=proxy) as response:
                response.raise_for_status()
                receive_data = await response.json()

                if receive_data.get("header", {}).get("resultCode") == "S0000":
                    return True

                print(f"REVERR code={result_code(receive_data)}", flush=True)
                return _paypay_error(result_code(receive_data),
                                     f"resultCode={(receive_data.get('header') or {}).get('resultCode')}")

        except PayPayResultError:
            raise
        except aiohttp.ClientError as e:
            print(f"REVERR: {e}")
            return False


async def link_release_hold(cd: str, phoneNumber: str, password: str, uuid: str):


    proxy = load_proxy()
    if "https://" in cd:
        cd = cd.replace("https://pay.paypay.ne.jp/", "")

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as session:
        base_headers = {
            "Accept": "application/json, text/plain, */*",
            'User-Agent': ua.set(),
            "Content-Type": "application/json"
        }


        login_payload = {
            "scope": "SIGN_IN",
            "client_uuid": f"{uuid}",
            "grant_type": "password",
            "username": phoneNumber,
            "password": password,
            "add_otp_prefix": True,
            "language": "ja"
        }

        login_headers = {
            'User-Agent': ua.set(),
            'Accept': 'application/json, text/plain, */*',
            'Content-Type': 'application/json',
            'Origin': 'https://www.paypay.ne.jp',
            'Referer': 'https://pay.paypay.ne.jp/' + cd,
        }

        try:
            login_json = await _waf_request(
                session, "POST", LOGIN_URL,
                headers=login_headers, json=login_payload, proxy=proxy)
        except (aiohttp.ClientError, WafChallenge) as e:
            print(f"RELEASE_LOGIN_EXC: {e}")
            return "LOGINERR"

        access_token = login_json.get("access_token") if isinstance(login_json, dict) else None
        if not access_token:
            return "LOGINERR"

        release_headers = {**base_headers, "Authorization": f"Bearer {access_token}"}

        try:

            link_info = await _waf_request(
                session, "GET",
                f"{LINK_INFO_URL}?verificationCode={cd}&client_uuid={uuid}",
                headers=release_headers, proxy=proxy)


            order_status = link_info.get("payload", {}).get("orderStatus")
            if order_status not in ["RESERVED", "PENDING"]:

                return False

        except (aiohttp.ClientError, WafChallenge) as e:
            print(f"LINK_REQ_EXC (Release): {e}")
            return False


        release_payload = {
            "verificationCode": cd,
            "client_uuid": uuid,
            "requestAt": str(datetime.datetime.now(
                datetime.timezone(datetime.timedelta(hours=9))
            ).strftime('%Y-%m-%dT%H:%M:%S+0900')),
            "requestId": link_info["payload"]["message"]["data"]["requestId"],
            "orderId": link_info["payload"]["message"]["data"]["orderId"],
            "senderMessageId": link_info["payload"]["message"]["messageId"],
            "senderChannelUrl": link_info["payload"]["message"]["chatRoomId"],
            "iosMinimumVersion": "3.45.0",
            "androidMinimumVersion": "3.45.0"
        }

        release_headers = {**base_headers, "Authorization": f"Bearer {access_token}"}

        try:
            async with session.post(
                "https://www.paypay.ne.jp/app/v2/p2p-api/cancelP2PSendMoneyLink",
                json=release_payload,
                headers=release_headers,
                proxy=proxy
            ) as response:
                response.raise_for_status()
                release_data = await response.json()

                if release_data.get("header", {}).get("resultCode") == "S0000":
                    return True

                print(f"RELEASE_ERR code={result_code(release_data)}", flush=True)
                return _paypay_error(result_code(release_data),
                                     f"resultCode={(release_data.get('header') or {}).get('resultCode')}")

        except aiohttp.ClientError as e:
            print(f"RELEASE_ERR: {e}")
            return False


class PayPayAsync:
    def __init__(self, phone: str = None, password: str = None, uuid: str = None):
        self.phone = phone
        self.password = password
        self.uuid = uuid
        self.session = None
        self.access_token = None
        self.proxy = load_proxy()

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        if self.session:
            await self.session.close()

    async def login(self):
        headers = {'User-Agent': ua.set(), 'Content-Type': 'application/json'}
        payload = {
            "scope": "SIGN_IN", "client_uuid": self.uuid, "grant_type": "password",
            "username": self.phone, "password": self.password, "add_otp_prefix": True, "language": "ja"
        }
        async with self.session.post("https://www.paypay.ne.jp/app/v1/oauth/token",
                                     headers=headers, json=payload, proxy=self.proxy) as resp:
            data = await resp.json()
            self.access_token = data.get("access_token")
            return data

    async def check_link(self, cd):

        if "https://" in cd:
            cd = cd.replace("https://pay.paypay.ne.jp/", "")

        headers = {
            "Accept": "application/json, text/plain, */*",
            'User-Agent': ua.set(),
            "Content-Type": "application/json"
        }

        try:

            async with self.session.get(
                f"https://www.paypay.ne.jp/app/v2/p2p-api/getP2PLinkInfo?verificationCode={cd}",
                headers=headers,
                proxy=self.proxy
            ) as response:
                response.raise_for_status()
                link_info = await response.json()


                if response.status == 401:
                    print("401 Unauthorized - セッションが無効です。再ログインしてください。")
                    return False

        except aiohttp.ClientError as e:
            print(f"API_REQ_EXC: {e}")
            return False
        except Exception as e:
            print(f"API error: {e}")
            return False

        result_code = link_info.get("header", {}).get("resultCode")

        if result_code != "S0000":
            print(f"Link check failed with code: {result_code}")
            return False

        return link_info

    async def get_history(self):
        if not self.access_token:
            raise Exception("先にログインしてください")

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "User-Agent": ua.set(),
            "Content-Type": "application/json"
        }
        async with self.session.get("https://www.paypay.ne.jp/app/v2/bff/getPay2BalanceHistory",
                                    headers=headers, proxy=self.proxy) as resp:
            return await resp.json()
