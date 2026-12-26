import argparse
import gzip
import hashlib
import random
from datetime import date, timedelta

from .common import ROOT, UNREADABLE, append_jsonl, read_jsonl, split_dir

SEED = 20261223
REF_DATE = date(2026, 11, 1)
BASE_CONDITIONS = ["clear", "blur", "rotate", "lowres", "layout", "occlude"]
CONDITIONS = BASE_CONDITIONS + ["scene", "combo"]
COUNTS = {"dev": [7, 7, 7, 7, 6, 6, 7, 7], "test": [40] * 8,
          "train": [200] * 8, "val": [30] * 8, "test2": [40] * 8}
FAULTS = ["mismatch_sku", "mismatch_product", "qty_diff", "expired"]
FAULT_SHARE = 0.15
SIZE = (800, 600)
BLUR_RADIUS = 2.0
ROTATE_DEG = (5, 15)
LOWRES_SCALE = 0.45
NOISE_SIGMA = 18
CARDBOARD = (150, 122, 88)
PERSPECTIVE = 0.10
SHADOW = 0.45
GLARE = 0.7
SMALL_FONT, COMBO_DEG, COMBO_BLUR, COMBO_SCALE, COMBO_SIGMA = 24, (5, 12), 1.0, 0.65, 10
WRAP_UNDER = 24
FONT_EN = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_KO = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def products():
    out, inside = [], False
    with gzip.open(ROOT / "deploy" / "pharma.sql.gz", "rt", encoding="utf-8") as f:
        for line in f:
            if line.startswith("COPY public.products "):
                inside = True
            elif inside and line.startswith("\\."):
                break
            elif inside:
                out.append(tuple(line.split("\t")[:2]))
    return out


def lot_number(rng):
    tail = "".join(rng.choice("0O1I8B234579AKM") for _ in range(4))
    return f"{rng.choice('ABCDEFGH')}{rng.randint(24, 26)}{rng.randint(1, 12):02d}-{tail}"


def make_record(rng, items, fault):
    sku, name = rng.choice(items)
    qty = rng.randrange(100, 2000, 10)
    if fault == "expired":
        exp = REF_DATE - timedelta(days=rng.randint(1, 300))
    else:
        exp = REF_DATE + timedelta(days=rng.randint(60, 1100))
    label = {"product": name, "sku": sku, "lot": lot_number(rng), "expiry": exp.isoformat(), "quantity": str(qty)}
    expected = {"product": name, "sku": sku, "quantity": str(qty)}
    other = rng.choice([x for x in items if x[0] != sku and x[1] != name])
    if fault == "mismatch_sku":
        expected["sku"] = other[0]
    elif fault == "mismatch_product":
        expected["product"] = other[1]
    elif fault == "qty_diff":
        expected["quantity"] = str(round(qty * rng.choice([0.92, 0.95, 1.05, 1.08])))
    elif rng.random() < 0.2:
        expected["quantity"] = str(qty + qty // 100)
    return label, expected


def plan(split):
    rng = random.Random(f"{SEED}-{split}")
    items = products()
    rows, fault_no = [], 0
    for c, cond in enumerate(CONDITIONS):
        count = COUNTS[split][c]
        n_fault = 0 if cond == "occlude" else max(round(count * FAULT_SHARE), 1)
        faults = [FAULTS[(fault_no + i) % len(FAULTS)] for i in range(n_fault)] + [None] * (count - n_fault)
        fault_no += n_fault
        rng.shuffle(faults)
        for i, fault in enumerate(faults):
            label, expected = make_record(rng, items, fault)
            hidden = ["product", "sku", "lot", "expiry", "quantity"][i % 5] if cond == "occlude" else None
            truth = {**label, hidden: UNREADABLE} if hidden else label
            rows.append({"id": f"{split}-{cond}-{i:03d}", "condition": cond, "fault": fault, "hidden": hidden,
                         "label": label, "truth": truth, "expected": expected})
    return rows


def date_text(iso, style):
    d = date.fromisoformat(iso)
    return [iso, f"{d:%Y.%m.%d}", f"{d.year}년 {d.month:02d}월 {d.day:02d}일",
            f"{MONTHS[d.month - 1]} {d.day:02d} {d.year}"][style]


def lines_for(row, rng):
    v = row["label"]
    if row["condition"] != "layout":
        return [("product", "", v["product"]), ("sku", "SKU", v["sku"]), ("lot", "LOT", v["lot"]),
                ("expiry", "EXP", v["expiry"]), ("quantity", "QTY", v["quantity"])]
    rest = [("sku", "품목코드", v["sku"]), ("lot", "제조번호", v["lot"]),
            ("expiry", "사용기한", date_text(v["expiry"], rng.randint(1, 3))), ("quantity", "수량", v["quantity"])]
    rng.shuffle(rest)
    rest.insert(rng.randint(0, len(rest)), ("product", "제품명", v["product"]))
    return rest


def two_lines(text, font):
    words = text.split(" ")
    splits = [[" ".join(words[:i]), " ".join(words[i:])] for i in range(1, len(words))]
    return min(splits, key=lambda s: max(map(font.getlength, s))) if splits else [text]


def render(row):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    rng = random.Random(f"{SEED}-{row['id']}")
    img = Image.new("RGB", SIZE, "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, SIZE[0] - 40, SIZE[1] - 40], outline="black", width=4)
    path = FONT_KO if row["condition"] == "layout" else FONT_EN
    y, boxes = 90, {}
    for key, name, value in lines_for(row, rng):
        text = f"{name}  {value}" if name else value
        size = SMALL_FONT if row["condition"] == "combo" else 40
        while ImageFont.truetype(path, size).getlength(text) > SIZE[0] - 160:
            size -= 2
        parts = [text]
        if key == "product" and size < WRAP_UNDER:
            parts = two_lines(text, ImageFont.truetype(path, 40))
            size = SMALL_FONT if row["condition"] == "combo" else 40
            while max(ImageFont.truetype(path, size).getlength(s) for s in parts) > SIZE[0] - 160:
                size -= 2
        font = ImageFont.truetype(path, size)
        for i, part in enumerate(parts):
            draw.text((80, y + i * (size + 8)), part, font=font, fill="black")
        x = 80 + (font.getlength(f"{name}  ") if name else 0)
        right = x + font.getlength(value) if len(parts) == 1 else 80 + max(font.getlength(s) for s in parts)
        boxes[key] = [x, y - 6, right, y + (len(parts) - 1) * (size + 8) + size + 12]
        y += 90

    cond = row["condition"]
    if cond == "occlude":
        x0, y0, x1, y1 = boxes[row["hidden"]]
        draw.rounded_rectangle([x0 - 8, y0, x1 + 8, y1], radius=12, fill=(120, 90, 60))
    elif cond == "blur":
        img = img.filter(ImageFilter.GaussianBlur(BLUR_RADIUS))
    elif cond == "rotate":
        angle = rng.uniform(*ROTATE_DEG) * rng.choice([-1, 1])
        img = img.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor="white")
    elif cond == "lowres":
        img = degrade(img, LOWRES_SCALE, NOISE_SIGMA, rng)
    elif cond == "scene":
        img = scene(img, rng)
    elif cond == "combo":
        angle = rng.uniform(*COMBO_DEG) * rng.choice([-1, 1])
        img = img.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor="white")
        img = degrade(img.filter(ImageFilter.GaussianBlur(COMBO_BLUR)), COMBO_SCALE, COMBO_SIGMA, rng)
    return img


def degrade(img, scale, sigma, rng):
    import numpy as np
    from PIL import Image

    small = img.resize((int(SIZE[0] * scale), int(SIZE[1] * scale)), Image.Resampling.BILINEAR)
    arr = np.asarray(small.resize(SIZE, Image.Resampling.BILINEAR), dtype=np.float32)
    noise = np.random.default_rng(rng.randrange(2**32)).normal(0, sigma, arr.shape[:2])
    return Image.fromarray(np.clip(arr + noise[..., None], 0, 255).astype(np.uint8))


def scene(img, rng):
    import numpy as np
    from PIL import Image

    w, h = SIZE
    jx, jy = (lambda: rng.uniform(0.02, PERSPECTIVE) * w), (lambda: rng.uniform(0.02, PERSPECTIVE) * h)
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    dst = [(jx(), jy()), (w - jx(), jy()), (w - jx(), h - jy()), (jx(), h - jy())]
    a, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        a += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    coeffs = np.linalg.solve(np.array(a, dtype=float), np.array(b, dtype=float))
    out = img.transform(SIZE, Image.Transform.PERSPECTIVE, tuple(coeffs), Image.Resampling.BICUBIC,
                        fillcolor=CARDBOARD)
    arr = np.asarray(out, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    ramp = (xx / w) if rng.random() < 0.5 else 1 - xx / w
    arr *= (SHADOW + (1 - SHADOW) * ramp)[..., None]
    gx, gy = rng.uniform(0.2, 0.7) * w, rng.uniform(0.2, 0.8) * h
    glare = GLARE * np.exp(-(((xx - gx) / 110) ** 2 + ((yy - gy) / 70) ** 2))
    arr += (255 - arr) * glare[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=list(COUNTS))
    split = ap.parse_args().split
    out = split_dir(split)
    done = {r["id"] for r in read_jsonl(out / "truth.jsonl")}
    if done and split.startswith("test"):
        raise SystemExit(f"{out}에 이미 라벨이 있다. 평가 세트는 다시 만들지 않는다.")
    out.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5()
    rows = plan(split)
    for row in rows:
        path = out / f"{row['id']}.png"
        if row["id"] not in done:
            render(row).save(path)
            append_jsonl(out / "truth.jsonl", row)
        digest.update(path.read_bytes())
    digest.update((out / "truth.jsonl").read_bytes())
    print(f"{split} {len(rows)}장(새로 {len(rows) - len(done)}장): {out}\nmd5(이미지+정답) {digest.hexdigest()}")


if __name__ == "__main__":
    main()
