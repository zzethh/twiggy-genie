"""Fail when a detect-secrets report contains a high-signal finding (private key, cloud or API token). Other findings are only listed."""
import json
import sys

HIGH = {"AWS Access Key", "Private Key", "GitHub Token", "OpenAI Token", "Slack Token", "Stripe Access Key", "JSON Web Token"}
results = {k: v for k, v in json.load(open(sys.argv[1]))["results"].items() if v}
for path, items in results.items():
    print(path, sorted({i["type"] for i in items}))
bad = [(p, i["type"]) for p, items in results.items() for i in items if i["type"] in HIGH]
print("high-signal findings:", bad or "none")
sys.exit(1 if bad else 0)
