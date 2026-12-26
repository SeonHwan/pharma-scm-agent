import hashlib
import json

from .. import config

REGISTERED = config.ROOT / "eval" / "rag" / "registered.json"


def corpus_files():
    return sorted(config.SOP_DIR.glob("SOP-*.md"))


def md5_map():
    return {str(p.relative_to(config.ROOT)): hashlib.md5(p.read_bytes()).hexdigest()
            for p in corpus_files()}


def main():
    data = json.loads(REGISTERED.read_text(encoding="utf-8")) if REGISTERED.exists() else {}
    data["corpus_md5"] = md5_map()
    REGISTERED.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"코퍼스 {len(data['corpus_md5'])}개 파일의 md5를 등록했다: {REGISTERED.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
