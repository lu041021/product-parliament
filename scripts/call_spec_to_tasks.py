import json, urllib.request, urllib.error
from pathlib import Path

_prd_file = Path(__file__).resolve().parent / "prd_content.txt"
if not _prd_file.exists():
    raise SystemExit(f"prd_content.txt not found — run get_prd.py first: {_prd_file}")

with open(_prd_file, encoding="utf-8") as f:
    prd = f.read()

body = json.dumps({"prd": prd}).encode("utf-8")
req = urllib.request.Request(
    "http://localhost:8000/api/v1/product-parliament/spec-to-tasks",
    data=body,
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print(json.dumps(data, ensure_ascii=False, indent=2))
except urllib.error.HTTPError as e:
    raise SystemExit(f"HTTP Error {e.code}: {e.read().decode()}")
except urllib.error.URLError as e:
    raise SystemExit(f"Connection error (is backend running?): {e.reason}")
