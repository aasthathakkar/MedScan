# MedScan MCP server

MedScan's medicine logic is available to any AI agent as an
[MCP](https://modelcontextprotocol.io) server, and to any other program as a
small JSON API. Both run from the same code (`backend/medscan_mcp/`) on top of
`backend/medscan_core/`, the same logic the web app uses.

```
          AI agents (Claude, Cursor, Codex, Agensi skills)      other programs
                         │  MCP over HTTPS                          │ JSON over HTTPS
                         ▼                                          ▼
              ┌──────── AWS Lambda (Function URL, shared with the website API) ────────┐
              │  API-key check → usage log (client, tool) → tool            │
              │      /mcp                         /v1/tools/{name}          │
              │                    medscan_core                             │
              │  knowledge base · safety rules · expiry parser · label     │
              │  resolver · symptom model · EasyOCR                         │
              └──────────────────────────────────────────────────────────────┘
                         no database, no Supabase, nothing stored
```

## Tools

| Tool | What it does |
|---|---|
| `check_medicine_safety` | Age limits, interactions (incl. drug classes like blood-pressure medicines), and the same ingredient taken twice (Crocin + Dolo). Brand names resolve to their generic. |
| `get_medicine_info` | What a medicine treats, side effects, warnings, min age, interactions, brands, prescription status. |
| `search_medicines` | Search by name, brand or condition ("acidity"). |
| `check_expiry` | Finds the EXP date in label text, ignoring MFG dates and prices. |
| `analyze_label_text` | Identifies the medicine from label text and checks expiry. If the medicine isn't in the full database, it reads the composition line and prescription marking and still says what it is likely for (`identified_from: "label"`). Returns an `advice` list of next steps. Best choice for agents that can read photos themselves. |
| `scan_medicine_image` | OCR on a photo (base64 or https URL), then the same as above. |
| `suggest_medicines_for_symptoms` | Common medicines for symptoms, **limited to the curated list** (no opioids or controlled drugs), each with a `fit` score and the symptoms it `covers` and `misses`. Pass `medicines_you_have` (e.g. `["Crocin", "Combiflam"]`) to get a verdict for each medicine the person already has, plus duplicate-ingredient warnings. Emergency symptoms return `urgent` and no medicine. |

Every response carries a `disclaimer`. `safe: null` means MedScan could not
vouch for it, never "safe".

## Connect

You need the endpoint (`https://zhltxvlyl2c2p6usab5cbl7w6q0oauzw.lambda-url.ap-south-1.on.aws/mcp`) and an
API key (`msk_...`).

**Claude Code**

```bash
claude mcp add --transport http medscan https://zhltxvlyl2c2p6usab5cbl7w6q0oauzw.lambda-url.ap-south-1.on.aws/mcp \
  --header "Authorization: Bearer msk_..."
```

**Cursor / most MCP clients** (`mcp.json`)

```json
{
  "mcpServers": {
    "medscan": {
      "url": "https://zhltxvlyl2c2p6usab5cbl7w6q0oauzw.lambda-url.ap-south-1.on.aws/mcp",
      "headers": { "Authorization": "Bearer msk_..." }
    }
  }
}
```

Clients that can't set headers can append `?api_key=msk_...` to the URL.
Prefer the header: URLs end up in logs and browser history.

**Plain HTTPS (no MCP)**

```bash
curl https://zhltxvlyl2c2p6usab5cbl7w6q0oauzw.lambda-url.ap-south-1.on.aws/v1/tools -H "Authorization: Bearer msk_..."

curl -X POST https://zhltxvlyl2c2p6usab5cbl7w6q0oauzw.lambda-url.ap-south-1.on.aws/v1/tools/check_medicine_safety \
  -H "Authorization: Bearer msk_..." \
  -d '{"medicine": "Combiflam", "age": 30, "other_medicines": ["Ecosprin"]}'
```

`GET /health` needs no key.

## Run it locally

```bash
cd backend
pip install -r requirements-dev.txt          # photo OCR also needs: pip install easyocr
MEDSCAN_ALLOW_ANONYMOUS=1 python -m medscan_mcp   # http://localhost:8080/mcp
python -m pytest tests -q
```

## API keys

One key per client, so usage can be billed and a key revoked without
affecting anyone else.

```bash
python backend/scripts/manage_keys.py new agensi   # prints the key once
python backend/scripts/manage_keys.py list
```

Only SHA-256 hashes are stored (`deploy/aws/api_keys.txt`, then the
`MEDSCAN_API_KEYS` GitHub secret). To revoke a client, remove its line from
the secret and redeploy.

## Usage and billing

Each tool call writes one line to CloudWatch Logs (`/aws/lambda/medscan-api`,
kept 400 days). Only the client id and tool name are logged, never the
medicines, ages or label text in the request.

```json
{"event": "tool_call", "client": "agensi", "tool": "check_medicine_safety", "ok": true, "status": "ok", "ms": 4.1, "via": "mcp"}
```

Monthly calls per client (CloudWatch → Logs Insights → log group
`/aws/lambda/medscan-api`, pick the month as the time range):

```
filter event = "tool_call" and status = "ok"
| stats count(*) as calls by client, tool
| sort client, calls desc
```

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `MEDSCAN_API_KEYS` | none | `client:sha256,...`. With no keys every request gets 401. |
| `MEDSCAN_ALLOW_ANONYMOUS` | off | `1` disables auth. Local development only. |
| `MEDSCAN_ENABLE_OCR` | `1` | `0` hides `scan_medicine_image`. |
| `MEDSCAN_ENABLE_SYMPTOMS` | `1` | `0` hides `suggest_medicines_for_symptoms`. |
| `MEDSCAN_ALLOWED_HOSTS` | none | Turns on DNS-rebinding protection for these Host values. |
| `MEDSCAN_MODEL_DIR` | `backend/` | Folder with `symptom_model.pkl`. |

## Limits

- Full safety data covers 26 medicines (117 Indian brands, 5 combinations).
  Another ~240 active ingredients have basic information only: what it is,
  usual uses, prescription status. It is a focused tool for common (mostly
  Indian) household medicines, not a complete drug reference.
- Requests are capped at 6 MB (the Lambda limit), so photos must be under
  about 4 MB before base64.
- The first OCR call after the function has been idle takes several seconds
  while PyTorch loads. Text tools respond in milliseconds.
