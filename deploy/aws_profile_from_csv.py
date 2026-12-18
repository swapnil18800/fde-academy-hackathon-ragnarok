"""Load an AWS access key from the CSV the console gave you into a local CLI profile.

Run it yourself, on your own laptop:
    python3 deploy/aws_profile_from_csv.py ~/Downloads/rootkey.csv

It never prints the key. It writes to ~/.aws/credentials (profile "ragnarok") and then asks AWS who
the key belongs to, so you can see it works. Nothing is sent anywhere except to AWS.
"""
import csv
import subprocess
import sys

PROFILE, REGION = "ragnarok", "ap-south-1"

row = next(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig")))
for name, value in (("aws_access_key_id", row["Access key ID"]),
                    ("aws_secret_access_key", row["Secret access key"]),
                    ("region", REGION), ("output", "json")):
    subprocess.run(["aws", "configure", "set", name, value.strip(), "--profile", PROFILE], check=True)
print(f'profile "{PROFILE}" saved; asking AWS who this key is...')
subprocess.run(["aws", "sts", "get-caller-identity", "--profile", PROFILE, "--query", "Arn", "--output", "text"], check=True)
