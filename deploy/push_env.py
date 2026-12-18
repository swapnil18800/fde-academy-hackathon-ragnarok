"""Copy the settings in app/.env to AWS Parameter Store, encrypted, for the deployed service.

Run it yourself, from the repository folder, after app/.env has the keys for the DEPLOYED service:
    python3 deploy/push_env.py

Each NAME=value line becomes the SecureString parameter /ragnarok/NAME. It prints names only.
The instance reads them at every deploy (deploy/remote_deploy.sh). Nothing goes to GitHub.
"""
import json
import os
import subprocess
import sys
import tempfile

PROFILE, REGION, PREFIX = "ragnarok", "ap-south-1", "/ragnarok/"
ENV = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", ".env"))
KEY_NAMES = ("_API_KEY", "DATABASE_URL")

if not os.path.exists(ENV):
    sys.exit(f"{ENV} does not exist. Create it with:  cp app/.env.example app/.env\n"
             "then paste the deployed service's keys into it and run this again.")
filled = [l.split("=", 1)[0].strip() for l in open(ENV, encoding="utf-8-sig")
          if "=" in l and not l.lstrip().startswith("#") and l.split("=", 1)[1].strip()]
if not any(n.endswith(KEY_NAMES) for n in filled):
    sys.exit(f"{ENV} has no key filled in yet (set so far: {', '.join(filled) or 'nothing'}).\n"
             "Paste at least one model key, such as GROQ_API_KEY=..., and run this again.")

sent = []
for line in open(ENV, encoding="utf-8-sig"):
    name, eq, value = line.strip().partition("=")
    name, value = name.strip(), value.strip()
    if not eq or not name or name.startswith("#") or not value:
        continue
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:  # value kept off the command line
        os.chmod(f.name, 0o600)
        json.dump({"Name": PREFIX + name, "Value": value, "Type": "SecureString", "Overwrite": True}, f)
    try:
        subprocess.run(["aws", "ssm", "put-parameter", "--cli-input-json", "file://" + f.name,
                        "--profile", PROFILE, "--region", REGION], check=True, capture_output=True)
        sent.append(name)
    finally:
        os.unlink(f.name)
print("stored:", ", ".join(sent) if sent else "nothing (app/.env has no values)")
