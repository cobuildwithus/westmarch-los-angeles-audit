import json
from pathlib import Path

inputs = json.loads(Path("/inputs/manifest.json").read_text())
count = sum(len(Path(item["path"]).read_text().splitlines()) for item in inputs)
Path("/out/result.json").write_text(json.dumps({"count": count}) + "\n")
