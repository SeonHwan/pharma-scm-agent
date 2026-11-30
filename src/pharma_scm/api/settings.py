import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    api_keys: tuple[str, ...]
    ask_timeout_s: float = 60.0
    rate_limit_per_min: int = 30
    max_concurrency: int = 8
    memory_enabled: bool = False  # 대화 기억(session_id, 사용자 메모). Postgres 기억 스키마가 준비돼야 켬
    mcp_enabled: bool = False  # MCP 서버(/mcp, 도구 ask). 사용자 Claude가 이 서버를 거쳐 조회

    @classmethod
    def from_env(cls):
        keys = tuple(k.strip() for k in os.environ.get("PHARMA_API_KEY", "").split(",") if k.strip())
        return cls(api_keys=keys,
                   ask_timeout_s=float(os.environ.get("PHARMA_ASK_TIMEOUT_S", 60)),
                   rate_limit_per_min=int(os.environ.get("PHARMA_RATE_LIMIT_PER_MIN", 30)),
                   max_concurrency=int(os.environ.get("PHARMA_MAX_CONCURRENCY", 8)),
                   memory_enabled=os.environ.get("PHARMA_MEMORY_ENABLED", "") == "1",
                   mcp_enabled=os.environ.get("PHARMA_MCP_ENABLED", "") == "1")
