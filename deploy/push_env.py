"""Copy the settings in app/.env to AWS Parameter Store, encrypted, for the deployed service.

Run it yourself, from the repository folder, after app/.env has the keys for the DEPLOYED service:
    python3 deploy/push_env.py

Each NAME=value line becomes the SecureString parameter /ragnarok/NAME. It prints names only.
The instance reads them at every deploy (deploy/remote_deploy.sh). Nothing goes to GitHub.
"""
import json
import os
import subprocess
import tempfile

PROFILE, REGION, PREFIX = "ragnarok", "ap-south-1", "/ragnarok/"
ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", ".env")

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
