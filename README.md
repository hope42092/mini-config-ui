# mini-config-ui

A lightweight local UI for managing [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent) model providers. Add / edit providers, switch the active model, and write the config to `mini-swe-agent`'s `.env` — without hand-editing environment variables.

> This is an **unofficial third-party tool**, not affiliated with the SWE-agent team, Princeton, or Stanford. It does not bundle or modify mini-swe-agent source code; it only writes the config file that mini-swe-agent reads.

## Features

- Card-based provider list (styled after [cc-switch](https://github.com/farion1231/cc-switch))
- Add / edit providers: ID, name, notes, website, API format, API key, Base URL, models
- Fetch the available model list from the provider's `/models` endpoint
- Test connectivity (latency + model count)
- **Save = apply**: saving a provider writes it straight into mini-swe-agent's config and makes it active
- Multiple providers coexist with no conflicts — switch any time without losing other configs
- Remove the active config (`⊖`) without deleting the provider; delete a provider via the `⋯` menu
- CLI for scripting (`mini-config.py list/add/apply/test/env/serve`)

## Requirements

- Python 3.10+
- mini-swe-agent installed (with its config directory present). The tool writes to `~/Library/Application Support/mini-swe-agent/.env` on macOS (platform-dependent via `platformdirs`).

## Quick start

```bash
cd mini-config-ui
./start.sh                 # starts the local server and opens http://127.0.0.1:8765
```

Or start the server manually:

```bash
python3 server.py --port 8765
```

Then open <http://127.0.0.1:8765> in a browser. The server binds to `127.0.0.1` only.

### CLI

```bash
./mini-config.py list                          # list providers
./mini-config.py add --id my-relay --name "My Relay" \
  --format openai --base-url https://api.example.com/v1 \
  --key sk-xxx --model gpt-5.4 --apply           # add + apply
./mini-config.py apply --id my-relay            # switch active provider
./mini-config.py test  --id my-relay            # test connectivity
./mini-config.py env                           # show current .env (keys masked)
```

## How config is written

The tool writes the following to mini-swe-agent's `.env`:

- `MSWEA_MODEL_NAME` — the active model, with the provider prefix (e.g. `anthropic/claude-opus-4-6-20260205`)
- `MSWEA_CONFIGURED=true`
- The API key and Base URL variables for the selected format (`OPENAI_API_KEY` / `OPENAI_API_BASE`, `ANTHROPIC_API_KEY` / `ANTHROPIC_API_BASE`, `GEMINI_*`, `OPENROUTER_*`)

When switching providers, stale key/base lines of the same format are removed so an old relay key cannot leak through. Each provider's full config is stored independently in `~/.mini-config-ui/providers.json`; switching only rewrites the active entry in `.env`.

## Files

| File | Purpose |
|------|---------|
| `server.py` | stdlib HTTP server (127.0.0.1:8765) and API routes |
| `core.py` | config read/write, provider normalization, `.env` generation |
| `index.html` | the dark-themed UI (no build step, no dependencies) |
| `mini-config.py` | CLI equivalent of the UI |
| `start.sh` | start the server and open the browser |

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `MINI_CONFIG_HOME` | `~/.mini-config-ui` | directory for `providers.json` |
| `MINI_ENV_PATH` | mini-swe-agent's `.env` | override the config file path (useful for testing) |

## Attribution

- Upstream: [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent) — MIT, Copyright (c) 2025 Kilian A. Lieret and Carlos E. Jimenez.
- UI inspiration: [cc-switch](https://github.com/farion1231/cc-switch).
- This tool is independently written and contains no source code from either project.

## Contributors

- WorkBuddy

## License

MIT — see [LICENSE](LICENSE).
