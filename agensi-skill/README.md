# MedScan skill for Agensi

This folder is what Agensi lists. `medscan/SKILL.md` teaches an agent how to use
the MedScan tools safely: which tool to use when, what `identified_from` means
(full data, identified from the label, or not identified), and which symptoms
must go to emergency services instead of a medicine.

## Connection

| | |
|---|---|
| MCP endpoint | `https://zhltxvlyl2c2p6usab5cbl7w6q0oauzw.lambda-url.ap-south-1.on.aws/mcp` |
| Plain JSON API | `https://zhltxvlyl2c2p6usab5cbl7w6q0oauzw.lambda-url.ap-south-1.on.aws/v1/tools` |
| Auth | `Authorization: Bearer msk_...` (one key per client, issued by MedScan) |
| Health check | `GET /health` (no key) |
| Hosting | AWS Lambda, Mumbai (ap-south-1) |

The skill works in either of two setups:

- **Agensi's key:** Agensi calls MedScan with the key MedScan issued it, and
  usage is billed per call (see `docs/MCP.md`, Usage and billing).
- **Buyer's own key:** the buyer connects the MCP server directly
  (`docs/MCP.md`, Connect).

Each call is logged with the client, the tool, whether it succeeded and how long
it took. Request content (medicine names, label text, photos) is not stored.

## Package for upload

```bash
cd agensi-skill && zip -r medscan-skill.zip medscan
```
