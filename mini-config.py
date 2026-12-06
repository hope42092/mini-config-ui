#!/usr/bin/env python3
"""mini-swe-agent 供应商配置命令行工具。

用法：
  ./mini-config.py list
  ./mini-config.py add --id my-provider --name "我的中转" --format openai \
      --base-url https://api.example.com/v1 --key sk-xxx --model gpt-5.4
  ./mini-config.py apply my-provider
  ./mini-config.py test my-provider
  ./mini-config.py env
  ./mini-config.py serve --port 8765
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402


def cmd_list(_args) -> int:
    providers = core.load_providers()
    env = core.read_env()
    active = env.get("MSWEA_MODEL_NAME", "")
    if not providers:
        print("还没有供应商")
        return 0
    for p in providers:
        models = ", ".join(m.get("id", "") for m in (p.get("models") or []))
        mark = " *" if models and active.endswith(models.split(",")[0].strip()) else ""
        print(f"{p['id']:<20} {p['name']:<20} {p.get('apiFormat',''):<10} {models}{mark}")
    print(f"\n当前模型: {active or '未配置'}")
    print(f"配置文件: {core.MINI_ENV}")
    return 0


def cmd_add(args) -> int:
    provider = core.upsert_provider(
        {
            "id": args.id,
            "name": args.name,
            "notes": args.notes or "",
            "websiteUrl": args.website or "",
            "apiFormat": args.format,
            "apiKey": args.key or "",
            "baseUrl": args.base_url or "",
            "official": args.official,
            "models": [{"id": m, "name": ""} for m in (args.model or [])],
        }
    )
    print(f"已保存供应商: {provider['id']} ({provider['name']})")
    if args.apply:
        result = core.apply_provider(provider)
        print(f"已写入配置: {result['model']}")
        print(f"配置文件: {result['envFile']}")
    return 0


def cmd_apply(args) -> int:
    provider = core.find_provider(args.id)
    if provider is None:
        print(f"找不到供应商: {args.id}", file=sys.stderr)
        return 2
    result = core.apply_provider(provider)
    print(f"已写入配置: {result['model']}")
    print(f"配置文件: {result['envFile']}")
    return 0


def cmd_test(args) -> int:
    provider = core.find_provider(args.id)
    if provider is None:
        print(f"找不到供应商: {args.id}", file=sys.stderr)
        return 2
    try:
        result = core.test_provider(provider)
        print(f"连接正常 · {result['latencyMs']} ms · {result['modelCount']} 个模型")
        return 0
    except Exception as exc:
        print(f"连接失败: {exc}", file=sys.stderr)
        return 1


def cmd_env(_args) -> int:
    env = core.read_env()
    print(f"# {core.MINI_ENV}")
    for key, value in env.items():
        shown = core.mask_key(value) if "KEY" in key or "TOKEN" in key else value
        print(f"{key}={shown}")
    return 0


def cmd_serve(args) -> int:
    import server

    sys.argv = [sys.argv[0], "--port", str(args.port), "--host", args.host]
    server.main()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mini-config", description="mini-swe-agent 供应商配置工具")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="列出所有供应商").set_defaults(func=cmd_list)

    add = sub.add_parser("add", help="添加或更新供应商")
    add.add_argument("--id", required=True, help="供应商标识（小写字母、数字、连字符）")
    add.add_argument("--name", required=True, help="显示名称")
    add.add_argument("--format", default="openai", choices=sorted(core.FORMATS), help="接口格式")
    add.add_argument("--base-url", dest="base_url", default="", help="Base URL")
    add.add_argument("--key", default="", help="API Key")
    add.add_argument("--model", action="append", help="模型 ID，可重复")
    add.add_argument("--website", default="", help="官网链接")
    add.add_argument("--notes", default="", help="备注")
    add.add_argument("--official", action="store_true", help="标记为官方")
    add.add_argument("--apply", action="store_true", help="保存后立即写入配置")
    add.set_defaults(func=cmd_add)

    apply_p = sub.add_parser("apply", help="把供应商写入 mini-swe-agent 配置")
    apply_p.add_argument("id")
    apply_p.set_defaults(func=cmd_apply)

    test_p = sub.add_parser("test", help="测试供应商连接")
    test_p.add_argument("id")
    test_p.set_defaults(func=cmd_test)

    sub.add_parser("env", help="查看当前配置").set_defaults(func=cmd_env)

    serve = sub.add_parser("serve", help="启动网页 UI")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--host", default="127.0.0.1")
    serve.set_defaults(func=cmd_serve)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
