import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
SOP_DIR = ROOT / "sop"

AS_OF = date(2026, 11, 1)
DEFAULT_SEED = 20261101
SEED = int(os.environ.get("PHARMA_SEED", DEFAULT_SEED))

SHORTAGE_SNAPSHOT = "2026-11-02"

DATACO_LAST_ORDER = date(2018, 1, 31)
DATE_SHIFT_DAYS = (AS_OF - DATACO_LAST_ORDER).days - 1
QUANTITY_SCALE = 100

N_SKU_SHORTAGE = 80
N_SKU_NO_RECORD = 10

ADMIN_DSN = os.environ.get(
    "PHARMA_ADMIN_DSN", "postgresql://pharma_admin:local-dev-only@localhost:5433/pharma"
)
RO_DSN = os.environ.get(
    "PHARMA_RO_DSN", "postgresql://pharma_ro:local-dev-only@localhost:5433/pharma"
)
EXT_DSN = os.environ.get(
    "PHARMA_EXT_DSN", "postgresql://pharma_ext:local-dev-only@localhost:5433/pharma"
)
MEM_DSN = os.environ.get(
    "PHARMA_MEM_DSN", "postgresql://pharma_mem:local-dev-only@localhost:5433/pharma"
)

AGENT_MODEL = "claude-sonnet-5-5"
JUDGE_MODEL = "gpt-5.6-terra"


def load_env():
    from dotenv import dotenv_values

    vals = dotenv_values(ROOT / ".env")
    for k, v in vals.items():
        if v:
            os.environ[k] = v
