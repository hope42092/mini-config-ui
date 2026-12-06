#!/usr/bin/env python3
"""mini-swe-agent 供应商配置 UI 的本地服务。

只监听 127.0.0.1，无第三方依赖。
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

HERE = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):
    server_version = "mini-config-ui/0.1"

    def log_message(self, fmt, *args):  # 简化日志
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    # ---------- helpers ----------
    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload) -> None:
        self._send(code, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    def _state(self) -> dict:
        providers = core.load_providers()
        env = core.read_env()
        public = []
        for p in providers:
            item = {k: v for k, v in p.items() if k != "apiKey"}
            item["hasKey"] = bool((p.get("apiKey") or "").strip())
            public.append(item)
        return {
            "providers": public,
            "activeModel": env.get("MSWEA_MODEL_NAME", ""),
            "envFile": str(core.MINI_ENV),
            "formats": [
                {"id": k, "label": v["label"]} for k, v in core.FORMATS.items()
            ],
        }

    # ---------- routes ----------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            if path in ("/", "/index.html"):
                body = (HERE / "index.html").read_bytes()
                self._send(200, body, "text/html; charset=utf-8")
            elif path == "/api/state":
                self._json(200, self._state())
            elif path == "/api/provider":
                qs = urllib.parse.parse_qs(parsed.query)
                pid = (qs.get("id") or [""])[0]
                provider = core.find_provider(pid)
                if provider is None:
                    self._json(404, {"error": "供应商不存在"})
                else:
                    self._json(200, provider)
            elif path == "/api/env":
                env = core.read_env()
                masked = {
                    k: (core.mask_key(v) if "KEY" in k or "TOKEN" in k else v)
                    for k, v in env.items()
                }
                self._json(200, {"path": str(core.MINI_ENV), "values": masked})
            else:
                self._json(404, {"error": "not found"})
        except Exception:
            traceback.print_exc()
            self._json(500, {"error": "internal error"})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/provider/save":
                data = self._read_json()
                provider = core.upsert_provider(data)
                # 保存即生效：有模型就自动写入 .env（等价于点 □）
                applied, apply_error = None, None
                if provider.get("models"):
                    try:
                        applied = core.apply_provider(provider)
                    except Exception as exc:
                        apply_error = str(exc)
                self._json(200, {"ok": True, "provider": provider,
                                 "applied": applied, "applyError": apply_error,
                                 "state": self._state()})
            elif path == "/api/provider/delete":
                data = self._read_json()
                ok = core.delete_provider((data.get("id") or "").strip())
                self._json(200 if ok else 404,
                           {"ok": ok, "state": self._state()})
            elif path == "/api/provider/apply":
                data = self._read_json()
                provider = core.find_provider((data.get("id") or "").strip())
                if provider is None:
                    self._json(404, {"error": "供应商不存在"})
                else:
                    result = core.apply_provider(provider)
                    self._json(200, {"ok": True, **result, "state": self._state()})
            elif path == "/api/provider/unapply":
                result = core.unapply_config()
                self._json(200, {"ok": True, **result, "state": self._state()})
            elif path == "/api/provider/test":
                data = self._read_json()
                provider = core.find_provider((data.get("id") or "").strip())
                if provider is None:
                    self._json(404, {"error": "供应商不存在"})
                else:
                    try:
                        self._json(200, core.test_provider(provider))
                    except Exception as exc:
                        self._json(400, {"ok": False, "error": str(exc)})
            elif path == "/api/provider/models":
                data = self._read_json()
                if data.get("id"):
                    provider = core.find_provider((data.get("id") or "").strip())
                else:
                    provider = data.get("provider") or {}
                if provider is None:
                    self._json(404, {"error": "供应商不存在"})
                else:
                    try:
                        models = core.fetch_models(provider)
                        self._json(200, {"ok": True, "models": models})
                    except Exception as exc:
                        self._json(400, {"ok": False, "error": str(exc)})
            else:
                self._json(404, {"error": "not found"})
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
        except Exception:
            traceback.print_exc()
            self._json(500, {"error": "internal error"})


def main() -> None:
    parser = argparse.ArgumentParser(description="mini-swe-agent 供应商配置 UI")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"mini-config-ui 运行中: http://{args.host}:{args.port}", flush=True)
    print(f"配置文件: {core.MINI_ENV}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
