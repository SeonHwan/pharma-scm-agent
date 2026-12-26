import argparse
import re
import subprocess
import time

from .common import RESULT_DIR, UNREADABLE, append_jsonl, image_path, pending

FIELD_NAMES = r"(?:SKU|LOT|EXP|QTY|품목\s*코드|제조\s*번호|사용\s*기한|수량|제품\s*명)"
DATE = r"\d{4}[-.]\d{2}[-.]\d{2}|\d{4}년\s*\d{1,2}월\s*\d{1,2}일|[A-Z]{3} \d{2} \d{4}"


def tesseract(path):
    return subprocess.run(["tesseract", str(path), "stdout", "-l", "kor+eng"],
                          capture_output=True, text=True, check=True).stdout


def after(text, names):
    m = re.search(rf"(?:{names})\s*[:：]?[ \t]*([^\n]+)", text, re.I)
    return m.group(1).strip() if m else None


def lot_code(value):
    value = value.replace(" ", "").replace("©", "C")
    head, sep, tail = value.partition("-")
    return head[:1] + head[1:].replace("O", "0").replace("I", "1") + sep + tail


def extract(text):
    out = dict.fromkeys(["product", "sku", "lot", "expiry", "quantity"], UNREADABLE)
    if m := re.search(r"S\s*K\s*U?\s*-\s*(\d\s*\d\s*\d)", text, re.I):
        out["sku"] = "SKU-" + re.sub(r"\s", "", m.group(1))
    if value := after(text, r"LOT|제조\s*번호"):
        out["lot"] = lot_code(value)
    elif m := re.search(r"\b[A-H©]\d{4}-\w{4}", text):
        out["lot"] = lot_code(m.group(0))
    if value := after(text, r"EXP|사용\s*기한"):
        out["expiry"] = value
    elif m := re.search(DATE, text):
        out["expiry"] = m.group(0)
    if (value := after(text, r"QTY|수량")) and (m := re.search(r"\d[\d,]*", value)):
        out["quantity"] = m.group(0).replace(",", "")
    if value := after(text, r"제품\s*명"):
        out["product"] = value
    else:
        for line in text.splitlines():
            line = line.strip()
            if len(line) > 5 and re.search(r"[A-Za-z]{4}", line) and not re.match(FIELD_NAMES, line, re.I):
                out["product"] = line
                break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=["dev", "test"])
    ap.add_argument("--pilot", action="store_true")
    a = ap.parse_args()
    out = RESULT_DIR / f"ocr_{a.split}{'_pilot' if a.pilot else ''}.jsonl"
    for row in pending(a.split, a.pilot, out):
        started = time.time()
        text = tesseract(image_path(a.split, row))
        append_jsonl(out, {"id": row["id"], "fields": extract(text), "raw": text,
                           "seconds": round(time.time() - started, 2)})
    print(f"저장: {out}")


if __name__ == "__main__":
    main()
