from pharma_scm.vision import common, finetune, labels, ocr, score, select


def test_plan_shape():
    rows = labels.plan("test")
    assert len(rows) == 320 and len({r["id"] for r in rows}) == 320
    assert all(sum(r["condition"] == c for r in rows) == 40 for c in labels.CONDITIONS)
    hold = [r for r in rows if score.verdict(r["truth"], r["expected"])]
    assert len(hold) == 82
    assert all((r["condition"] == "occlude") == bool(r["hidden"]) for r in rows)
    assert all(bool(r["fault"] or r["hidden"]) == bool(score.verdict(r["truth"], r["expected"])) for r in rows)
    assert labels.plan("test") == rows


def test_dev_and_test_differ():
    assert {r["label"]["lot"] for r in labels.plan("dev")}.isdisjoint({r["label"]["lot"] for r in labels.plan("test")})


def test_date_formats():
    for style in range(4):
        assert score.parse_date(labels.date_text("2027-03-05", style)) == "2027-03-05"
    assert score.parse_date("2027-13-05") is None


def test_lot_keeps_zero_and_o_apart():
    assert score.normalize("lot", "a2409-0o17") == "A2409-0O17"
    assert score.normalize("lot", "A2409-0017") != score.normalize("lot", "A2409-0O17")


def test_verdict_reasons():
    expected = {"product": "X Tablet", "sku": "SKU-001", "quantity": "100"}
    good = {"product": "x tablet", "sku": "SKU-001", "lot": "A", "expiry": "2027-01-01", "quantity": "102"}
    assert score.verdict(good, expected) == []
    assert score.verdict({**good, "quantity": "103"}, expected) == ["수량 차이"]
    assert score.verdict({**good, "expiry": "2026-10-31"}, expected) == ["기한 경과"]
    assert score.verdict({**good, "sku": "SKU-002"}, expected) == ["라벨 불일치"]
    assert score.verdict({**good, "lot": common.UNREADABLE}, expected) == ["확인 필요"]


def test_grade_false_pass_and_made_up():
    label = {"product": "X Tablet", "sku": "SKU-001", "lot": "A1", "expiry": "2027-01-01", "quantity": "100"}
    row = {"truth": {**label, "lot": common.UNREADABLE}, "hidden": "lot",
           "expected": {"product": "X Tablet", "sku": "SKU-001", "quantity": "100"}}
    g = score.grade(row, label)
    assert g["false_pass"] and g["made_up"] and not g["exact"]
    assert score.grade(row, None)["false_pass"] is False


def test_parse_answer():
    assert common.parse_answer('답: {"sku": "SKU-001", "quantity": 100}')["quantity"] == "100"
    assert common.parse_answer("읽을 수 없습니다") is None


def test_ocr_rules():
    got = ocr.extract("Amoxicillin Capsule\nSKU SKU-014\nLOT A2409-0O17\nEXP 2027-01-02\nQTY 1,200\n")
    assert got == {"product": "Amoxicillin Capsule", "sku": "SKU-014", "lot": "A2409-0O17",
                   "expiry": "2027-01-02", "quantity": "1200"}
    ko = ocr.extract("수량 30\n제품명 Amoxicillin Capsule\n제조번호 B2501-11AA\n")
    assert ko["product"] == "Amoxicillin Capsule" and ko["quantity"] == "30" and ko["sku"] == common.UNREADABLE


def test_finetune_splits_and_examples():
    assert {s: len(labels.plan(s)) for s in ("train", "val", "test2")} == {"train": 1600, "val": 240, "test2": 320}
    assert labels.plan("test2") != labels.plan("test")
    held = finetune.held_out_lots()
    train = finetune.training_rows(labels.plan("train"), held)
    assert len(train) >= 1590 and not {r["label"]["lot"] for r in train} & held
    hidden = next(r for r in train if r["hidden"])
    ex = finetune.example("train", hidden)
    assert ex["images"][0].endswith(f"data/vision/train/{hidden['id']}.png")
    assert common.parse_answer(ex["messages"][1]["content"]) == hidden["truth"]


def test_candidates():
    cmd, out = finetune.train_command("A", True, 20, 20, False)
    assert "--train-vision" not in cmd and out.parent.name == "pilot_A"
    assert "--train-vision" in finetune.train_command("C", False, 100, 50, True)[0]


def test_select_rule():
    assert select.pick({"a": (230, 235, 0.1), "b": (231, 232, 0.5), "c": (231, 232, 0.2)}) == "c"
    assert select.val_losses("Validation (iteration 400):\nval_loss=0.0064, val_nll=1\n") == {400: 0.0064}
    assert select.adapter_file("A-400").name == "0000400_adapters.safetensors"
