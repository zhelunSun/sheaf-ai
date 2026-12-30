# MCP Setup Guide

To give an assistant access to a single connection between selected excerpts,
use the [dedicated read-only idea thread server](idea-threads.md). The general
server below has access to the broader collection.

Sheaf exposes its full knowledge layer via the **MCP (Model Context Protocol)**, enabling any MCP-compatible Agent to search, collect, and crystallize knowledge.

## Quick Start

### One-command setup (recommended)

```bash
# Auto-detect your platform and write config
sheaf setup

# Or specify a target
sheaf setup --target cursor
sheaf setup --target claude
sheaf setup --target workbuddy
sheaf setup --target windsurf
```

### Preview without writing

```bash
sheaf setup --target cursor --dry-run
```

### Resource use with multiple stdio sessions

Each stdio connection starts its own Sheaf process. On Windows, new stdio
servers default to one OpenBLAS thread for vector operations. Set
`OPENBLAS_NUM_THREADS` in the server environment to choose another count.
Tool discovery, listing entries, and keyword search load no NumPy runtime.
Clients can limit startup to the tasks that use Sheaf.

For the import trace, memory measurements and vector workload, see the
[Windows stdio memory investigation](windows-stdio-memory.md).

For a Codex CLI session with an existing `mcp_servers.sheaf` registration,
use `codex -c mcp_servers.sheaf.enabled=false` for a task that has no need
for Sheaf. If the registration defaults to disabled, use
`codex -c mcp_servers.sheaf.enabled=true` for a knowledge task.
The override applies to that client invocation. A server exits when its
client closes the stdio input stream.

### Print config for manual setup

```bash
sheaf setup --show-config
```

---

## Platform-Specific Guides

### Claude Code

```bash
# Option A: zero-install via uvx (recommended — no pip install needed)
claude mcp add sheaf -- uvx --from sheaf-ai sheaf-mcp

# Option B: Sheaf auto-setup (writes config + deploys the skill)
sheaf setup --target claude
```

**Config location**: `~/.claude.json`

After setup:
1. Restart Claude Code
2. Run `claude mcp list` — should show `sheaf`

### Cursor

```bash
sheaf setup --target cursor
```

**Config location**: `.cursor/mcp.json` (in your project root)

After setup:
1. Restart Cursor or reload the window (`Ctrl+Shift+P` → "Reload Window")
2. Open any chat — the Sheaf MCP tools should auto-appear

### WorkBuddy (CodeBuddy)

```bash
sheaf setup --target workbuddy
```

**Config location**: `~/.workbuddy/mcp.json`

After setup:
1. Open WorkBuddy → Settings → Custom Connectors
2. Click **Trust** on the new `sheaf` MCP server
3. Start a new conversation — Sheaf tools will be available

### Windsurf

```bash
sheaf setup --target windsurf
```

**Config location**: `.windsurf/mcp.json` (in your project root)

After setup:
1. Restart Windsurf
2. The Sheaf MCP tools should appear in the agent panel

---

## Available MCP Tools

The ordinary library server lists **4 core tools** by default. See [Issue #91](https://github.com/zhelunSun/sheaf-ai/issues/91) for the rationale.

| Core tool | Description |
|-----------|-------------|
| `sheaf_collect` | Collect a URL **or a pasted note** (`url` or `text`) |
| `sheaf_search` | Full-text + semantic search (keyword / hybrid / quick) |
| `sheaf_crystallize` | Crystallize knowledge cards from a topic |
| `sheaf_get_card` | Get full details of a knowledge card |

The published v0.7.0 server also handles `sheaf_list`, `sheaf_get`, `sheaf_correct`, `sheaf_insights`, `sheaf_crosscheck`, `sheaf_list_cards` and `sheaf_collect_batch`. The Alpha branch adds `sheaf_memory_apply`, `sheaf_memory_snapshot` and `sheaf_memory_history`. Set `SHEAF_MCP_TOOLS=all` to list all 11 or 14 tools respectively.

The default listing keeps the prompt small. Unlisted handlers remain callable via `tools/call`. To share one selected connection, use the [separate read-only Idea Threads endpoint](idea-threads.md#give-a-second-assistant-access) and isolate the host's access to the ordinary library.

---

## Manual Configuration

Prefer `sheaf setup` (above) — it writes the right format for each platform. If you configure manually, prefer the path-independent `sheaf-mcp` command (or `uvx` for zero-install) over a hard-coded Python path, which breaks when the venv moves:

```json
{
  "mcpServers": {
    "sheaf": {
      "command": "sheaf-mcp",
      "env": {
        "SHEAF_API_KEY": "your-openai-compatible-key",
        "SHEAF_DATA_DIR": "/path/to/sheaf/data"
      }
    }
  }
}
```

**Notes:**
- `command`: `sheaf-mcp` (installed by `pip install sheaf-ai`) or `uvx --from sheaf-ai sheaf-mcp` (zero-install). Fallback: `python -m sheaf_ai.mcp_server`.
- API key: any OpenAI-compatible key. `SHEAF_API_KEY` is generic; or use a provider-specific var (`OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, …) and set `DEFAULT_PROVIDER` + `OPENAI_BASE_URL` for non-OpenAI endpoints. `sheaf config setup` stores keys in `~/.sheaf/config.json` so you can omit them here.
- `SHEAF_DATA_DIR`: optional. Without it, Sheaf resolves data three-tier: `SHEAF_DATA_DIR` → `./data` (if CWD has project markers) → `~/.sheaf/data`.

## Troubleshooting

### "Sheaf command not found"

Make sure `sheaf-ai` is installed in the Python environment:
```bash
pip install sheaf-ai
sheaf --version
```

### MCP server not appearing

1. Check the config file exists at the correct path
2. Verify the Python path in the config matches your environment
3. Test manually: `python -m sheaf_ai.mcp_server` (then send `{"jsonrpc":"2.0","method":"initialize","id":1}`)

### "API Key not found"

Set your API key either:
- In `.env` file in your project root: `OPENAI_API_KEY=sk-...`
- In the MCP config `env` block
- As a system environment variable
