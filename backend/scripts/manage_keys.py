"""
Create API keys for MedScan MCP clients.

    python scripts/manage_keys.py new agensi
    python scripts/manage_keys.py list

`new` prints the key ONCE (give it to the client) and appends
`client:sha256` to deploy/aws/api_keys.txt, which the deploy reads into the
MEDSCAN_API_KEYS environment variable. Only hashes are stored, so a leaked
api_keys.txt or Lambda config does not leak usable keys. To revoke a client,
delete its line and redeploy.
"""

import hashlib
import re
import secrets
import sys
from pathlib import Path

KEYS_FILE = Path(__file__).resolve().parents[2] / "deploy" / "aws" / "api_keys.txt"


def main(argv):
    if len(argv) >= 2 and argv[0] == "new":
        client = argv[1]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,39}", client):
            sys.exit("client id: 2-40 chars, lowercase letters, digits, - or _")
        existing = KEYS_FILE.read_text().splitlines() if KEYS_FILE.exists() else []
        if any(line.split(":", 1)[0] == client for line in existing):
            sys.exit(f"{client} already has a key. Delete its line in {KEYS_FILE} first to rotate.")
        key = "msk_" + secrets.token_urlsafe(32)
        digest = hashlib.sha256(key.encode()).hexdigest()
        KEYS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with KEYS_FILE.open("a") as fh:
            fh.write(f"{client}:{digest}\n")
        print(f"API key for {client} (shown once, store it somewhere safe):\n\n  {key}\n")
        print(f"Hash saved to {KEYS_FILE}. Redeploy for it to take effect.")
    elif argv[:1] == ["list"]:
        lines = KEYS_FILE.read_text().splitlines() if KEYS_FILE.exists() else []
        print("\n".join(line.split(":", 1)[0] for line in lines if line.strip()) or "(no keys)")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
