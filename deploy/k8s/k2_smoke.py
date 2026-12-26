import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from pharma_scm.evalset.grader import grade  # noqa: E402

URL = "http://localhost:8000/ask"
IDS = ["A001", "B001", "C001", "D001", "E001"]

out_path = Path(sys.argv[1])

env = dict(line.split("=", 1) for line in (ROOT / "deploy/k8s/api.env").read_text().splitlines()
           if "=" in line and not line.startswith("#"))
lines = (ROOT / "eval/questions.jsonl").read_text().splitlines()
questions = {q["id"]: q for q in map(json.loads, filter(None, lines))}

rows = []
for qid in IDS:
    q = questions[qid]
    req = urllib.request.Request(
        URL, data=json.dumps({"question": q["question"]}).encode(),
        headers={"content-type": "application/json", "x-api-key": env["PHARMA_API_KEY"]})
    try:
        with urllib.request.urlopen(req, timeout=70) as res:
            body = json.load(res)
            status = res.status
    except urllib.error.HTTPError as e:
        body, status = {"error": e.read().decode()}, e.code
    result = grade(q, body.get("answer"), body.get("tools_called", []))
    rows.append({"id": qid, "status": status, "pass": result["pass"], "reason": result["reason"], "response": body})
    print(qid, status, "정답" if result["pass"] else "오답", result["reason"],
          body.get("latency_ms"), "ms", body.get("tools_called"))

out_path.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
print(f"{sum(r['pass'] for r in rows)}/{len(rows)} 정답, 저장: {out_path}")
