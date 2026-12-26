import os

DENSE_MODEL = "BAAI/bge-m3"
DENSE_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"
SKIP_FILES = ["onnx/*", "*.pt", "*.jpg", "imgs/*", "README.md"]
os.environ.setdefault("DISABLE_SAFETENSORS_CONVERSION", "1")


def pick_device():
    import torch

    if os.environ.get("PHARMA_DEVICE") == "cpu":
        return "cpu"
    if torch.cuda.is_available():
        try:
            torch.zeros(1, device="cuda") + 1
            return "cuda"
        except Exception as e:
            print(f"CUDA가 보이지만 계산에 실패해 CPU를 쓴다: {e}")
    return "cpu"


def download():
    from huggingface_hub import snapshot_download

    return snapshot_download(DENSE_MODEL, revision=DENSE_REVISION, ignore_patterns=SKIP_FILES)


def load_dense(device=None):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(DENSE_MODEL, revision=DENSE_REVISION, device=device or pick_device())


if __name__ == "__main__":
    print(f"{DENSE_MODEL}@{DENSE_REVISION[:8]} -> {download()}")
