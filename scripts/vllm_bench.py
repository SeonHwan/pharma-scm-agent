import json
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from langchain_core.utils.function_calling import convert_to_openai_tool

from pharma_scm import config
from pharma_scm.agent.prompt import SYSTEM_PROMPT
from pharma_scm.agent.tools import TOOLS

IDS = ["A002", "A004", "A012", "A022", "A033", "A041", "B002", "B005", "B007", "B012",
       "B017", "C002", "C006", "C011", "C016", "C019", "D002", "D006", "D011", "D014"]
URL = "http://127.0.0.1:8001/v1/chat/completions"
TOOL_SPECS = [convert_to_openai_tool(t) for t in TOOLS]


def mem():
    swap = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout.strip()
    pid = subprocess.run(["lsof", "-nP", "-iTCP:8001", "-sTCP:LISTEN", "-t"], capture_output=True, text=True).stdout.split()
    rss = None
    if pid:
        out = subprocess.run(["ps", "-o", "rss=", "-p", pid[0]], capture_output=True, text=True).stdout.strip()
        rss = round(int(out) / 1024) if out else None
    return {"swap": swap, "server_rss_mb": rss}


def one(model, question):
    body = {"model": model, "tools": TOOL_SPECS, "max_tokens": 2048, "temperature": 0, "stream": True,
            "stream_options": {"include_usage": True},
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}],
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"content-type": "application/json"})
    t0 = time.time()
    first = None
    usage = {}
    called = False
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            line = raw.decode().strip()
            if not line.startswith("data:") or line.endswith("[DONE]"):
                continue
            d = json.loads(line[5:])
            if d.get("usage"):
                usage = d["usage"]
            for ch in d.get("choices", []):
                delta = ch.get("delta", {})
                if delta.get("tool_calls"):
                    called = True
                if first is None and (delta.get("content") or delta.get("tool_calls")):
                    first = time.time() - t0
    total = time.time() - t0
    out = usage.get("completion_tokens", 0)
    return {"ttft": first, "total": total, "out_tokens": out, "in_tokens": usage.get("prompt_tokens", 0),
            "tool_call": called}


def main(model, path):
    qs = {}
    for line in config.ROOT.joinpath("eval", "questions.jsonl").read_text(encoding="utf-8").splitlines():
        q = json.loads(line)
        qs[q["id"]] = q["question"]
    result = {"model": model, "ids": IDS, "before": mem(), "levels": {}}
    for c in (1, 2, 4):
        peak = {"rss": 0}
        stop = threading.Event()

        def sample():
            while not stop.is_set():
                m = mem()
                peak["rss"] = max(peak["rss"], m["server_rss_mb"] or 0)
                peak["swap"] = m["swap"]
                time.sleep(5)

        th = threading.Thread(target=sample)
        th.start()
        t0 = time.time()
        with ThreadPoolExecutor(c) as ex:
            rows = list(ex.map(lambda i: one(model, qs[i]), IDS))
        wall = time.time() - t0
        stop.set()
        th.join()
        out = sum(r["out_tokens"] for r in rows)
        result["levels"][str(c)] = {
            "wall_s": round(wall, 1), "out_tokens": out, "agg_tok_per_s": round(out / wall, 2),
            "ttft_median": round(statistics.median(r["ttft"] for r in rows), 2),
            "total_median": round(statistics.median(r["total"] for r in rows), 2),
            "total_max": round(max(r["total"] for r in rows), 2),
            "per_req_tok_per_s_median": round(statistics.median(r["out_tokens"] / r["total"] for r in rows), 2),
            "tool_calls": sum(r["tool_call"] for r in rows), "peak_server_rss_mb": peak["rss"],
            "swap_last": peak.get("swap"), "rows": rows}
        print(c, {k: v for k, v in result["levels"][str(c)].items() if k != "rows"}, flush=True)
    result["after"] = mem()
    config.ROOT.joinpath(path).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
