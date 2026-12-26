# pharma-scm-agent

제약 SCM 재고·결품 질의 에이전트. 개인 프로젝트.

- 자연어 질문을 SQL 조회, 결품 기록 조회, 운영 규정 검색으로 처리
- 평가셋 기반 측정, CI 평가 게이트, AWS ECS 배포·롤백, MCP 서버 제공
- Kubernetes(kind·EKS) 배포 검증, 로컬 모델 서빙(vLLM), 모델 미세조정, 이미지 라벨 검수(VLM) 실험
- 데이터는 합성·공개 데이터 가공분. 실제 제약사 데이터가 아니며 실서비스 운영 이력 없음

**기술** Python, LangGraph, Claude API, FastAPI, MCP, PostgreSQL, bge-m3, Langfuse, Docker, Terraform, AWS(ECS Fargate·EKS·RDS·ALB), Kubernetes, vLLM, LoRA, GitHub Actions

## 주요 결과

| 항목 | 결과 | 조건 |
|---|---|---|
| 답변 정확도 | 114문항 중 113, 156문항 중 156 | 각 1회 실행 |
| 규정 검색 상위 3개 정답률 | 73.0% → 95.9% | TF-IDF 대비 BM25+임베딩 결합, 단어가 적게 겹치는 질의 74개 |
| 검색 지연 p95 | 991ms → 236ms | Fargate 1 vCPU, 질의 임베딩 int8 적용 |
| 입력 비용 | 75.2% 절감 | 프롬프트 캐싱, test 78문항 정답 78 → 77 |
| 근거 채점(LLM) | 주입 오류 150건 중 149건 탐지, 정상 답 오판 0/30 | Claude Opus 5.5 |
| 대화 기억 | 후속 질문 정답 1/28 → 28/28 | 기억 없음 대비 |
| MCP 연동 | 114문항 중 111 | 실제 Claude Code를 클라이언트로 사용, 1회 실행 |
| Kubernetes 무중단 교체 | 요청 실패 8건 → 0건(769건 호출) | 로컬 kind, `preStop` 대기 추가 |
| 검색 모델 학습 | 상위 1개 정답률 61/74 → 69/74 | 임베딩 검색 단독, 단어가 적게 겹치는 질의 |
| LLM LoRA 미세조정 | 어려운 문항 9 → 15/56, 사전 기준 미달 | Qwen2.5-7B 4bit |
| 이미지 라벨 검수 | Claude 320/320, Qwen2.5-VL 296/320, OCR 124/320 | 코드로 생성한 합성 라벨 320장 |
| 라벨 검수 VLM 미세조정 | 296 → 315/320, 사전 기준 통과 | Qwen2.5-VL-7B 4bit LoRA, 새 합성 라벨 320장 |

## 구성

| 도구 | 기능 | 안전장치 |
|---|---|---|
| `query_db` | 재고·발주·판매·리드타임 SQL 조회 | SELECT 단일 문·허용 테이블·금지 함수 검사(sqlglot), 읽기 전용 계정, 행 수·시간 제한 |
| `get_shortage` | openFDA 결품 기록 조회 | 별도 읽기 전용 계정 |
| `search_sop` | 합성 운영 규정 검색(문서 25개, 158개 섹션) | DB 접근 없음, 문서와 색인이 다르면 서버 시작 중단 |

- LangGraph 단일 에이전트, 모델 Claude Sonnet 5.5
- 쓰기·시스템 SQL, 복용량 문의 등 범위 밖 요청은 거절

## 구현 내용

### 평가
- 문항마다 정답 SQL 또는 규정 섹션 번호를 두고 정답을 코드로 계산
- 합격 기준을 결과 확인 전에 정하고 판정
- 채점기 검증: 일부러 틀리게 만든 답 541건이 모두 기대대로 판정
- 30문항 5회 반복(150건 전부 통과)으로 CI 게이트 임계치 산정

### LLM 근거 채점
- 규칙 채점기는 최종 답만 확인하므로, 본문 주장이 조회 결과에 근거하는지 LLM으로 채점
- 실제 답 277개 채점에서 본문의 개수 오류 1건 발견. 오판 4건은 채점 입력 누락이 원인

### 규정 검색
- TF-IDF, BM25, 임베딩, 결합, 재정렬을 146개 질의로 비교해 결합 방식 채택
- 재정렬은 상위 1개 정답률을 높였으나 CPU 지연이 커서 제외

### 대화 기억
- 세션 기억: 전체 이력과 요약 방식 비교. 요약 방식은 7번째 질문의 입력 토큰 30% 감소, 채점 36건 모두 정답
- 장기 메모: 새 세션에서 적용 8/8, 데이터 값 저장 0/6, 사용자 간 섞임 0/4

### MCP 서버
- 에이전트를 `ask` 도구로 제공(HTTP, API 키 인증), 메모 조회·저장 도구 추가
- Claude Code가 사용자 메모를 자체 저장소에 기록하는 문제를 서버 지시문으로 수정: 서버 저장 8/8

### 단일·멀티 에이전트 비교
- 감독 + 전문가 3 구성과 단일 구성의 정답 동률(30/30), 멀티 구성은 비용 +108%, 지연 2.2배
- 단일 구성 유지. 비용 증가 원인은 전문가 보고가 출력 상한에 걸려 발생한 재위임(트레이스로 확인)

### 서버·관측
- FastAPI: 상태 확인 분리, API 키 인증, 키별 요청 한도, 타임아웃, 요청 ID, JSON 로그
- Langfuse 트레이스에 토큰·캐시·비용 기록, 비용이 두 번 합산되던 오류 수정

### 배포
- Terraform으로 ECS Fargate, RDS, ALB, IAM 구성. 동작 확인 후 철거(상시 운영 아님)
- GitHub Actions(OIDC): 평가 게이트 → ECR push → ECS 롤링 배포
- 잘못된 이미지 배포 시 약 14분 뒤 직전 버전으로 자동 복귀 확인
- CI: ruff, pytest, 색인 빌드, Docker 빌드

### Kubernetes·EKS
- 로컬 kind(워커 2): Kustomize, probe 3종, StatefulSet Postgres. 사전 기준 13개 중 11개 합격, 1개 기록, 1개 불합격
- 자가 복구, 무중단 교체, 잘못된 이미지 롤백, 배포 스크립트 자동 되돌리기 확인
- 불합격: 워커 노드 1개 정지 시험(3회 중 1회 기준 초과, 원인 미확인)
- EKS 단기 검증(Terraform, 관리형 노드 2대, RDS): 파드 삭제 후 20초 복구, 롤링 교체 2회 실패 0. 노드 정지 대체는 정상 종료 32초, 강제 정지 152초(실패 24건). 각 1~2회 측정, 당일 철거

### 모델 비교
| 평가셋 | Claude Sonnet 5.5 | gpt-6.2-sol | Qwen3.5-9B 4bit | Qwen2.5-7B 4bit |
|---|---|---|---|---|
| 기본 114문항 | 114 | 113 | 86 | 48 |
| 어려운 56문항 | 56 | 56 | 21 | 9 |

- 상위 두 모델은 만점에 가까워 이 평가셋으로는 우열을 가릴 수 없음

### 로컬 모델 서빙(vLLM)
- Mac 16GB에서 vLLM(vllm-metal)으로 Qwen 서빙, 도구 호출 연결
- 동시 요청 1 → 4: 합계 처리량 9.0 → 13.1 토큰/초, 요청당 9.2 → 2.7 토큰/초
- 거절 문항 기준을 넘지 못해 로컬 모델로 보낼 질문 유형은 두지 않음

### LLM LoRA 미세조정
- 평가용과 분리한 DB로 도구 호출 대화 400건 구성, mlx로 학습 후 vLLM 서빙
- 기본 평가 48 → 65/114, 어려운 평가 9 → 15/56(p=0.21)
- 사전 기준 미달(어려운 평가 18 이상 필요, 거절 문항 2건 놓침). 개선으로 판정하지 않음

### 검색 모델 학습
- bge-m3 상위 6개 층을 학습 질문 1,064개로 학습(LLM 생성·검증, 평가 질의와 분리)
- 임베딩 검색 단독: 상위 1개 정답률 129 → 139/146
- 운영 방식인 BM25 결합 검색은 128/146로 변화 없음. 운영 코드에는 연결하지 않음

### 이미지 라벨 검수(VLM)
- 라벨 사진에서 제품명·SKU·로트번호·유통기한·수량을 읽어 입고 예정 정보와 대조
- 완전 정답: Tesseract 124/320, Qwen2.5-VL-7B 4bit 296/320(기준 95% 미달), Claude Opus 5.6 320/320
- Qwen 오답 24건 중 22건이 로트번호, 주로 문자 `O`를 `0`으로 읽음

### VLM LoRA 미세조정
- Qwen2.5-VL-7B 4bit의 언어 모델에 LoRA 적용(mlx_vlm, Mac 16GB), 학습 라벨 1,600장
- 후보 2개를 각 800스텝 학습하고 검증 라벨 240장으로 선택
- 새로 만든 평가 320장: 완전 정답 296 → 315장(McNemar p=0.0001), 잘못 통과 0건, 지어내기 0건. 사전 기준(95%) 통과
- 로트번호에 `O`가 있는 라벨: 58/79 → 75/79
- 학습과 평가가 같은 생성 코드의 라벨이므로 실제 사진의 정확도를 뜻하지 않음

## 코드 위치

| 경로 | 내용 |
|---|---|
| `src/pharma_scm/agent/` | 에이전트, SQL 검사, 대화 기억, 트레이스 |
| `src/pharma_scm/retrieval/` | 규정 검색과 비교 실험 |
| `src/pharma_scm/evalset/` | 평가셋 생성, 채점기, LLM 채점, 게이트 |
| `src/pharma_scm/api/` | FastAPI, MCP 서버 |
| `src/pharma_scm/finetune/` | LoRA 학습 데이터와 학습 |
| `src/pharma_scm/vision/` | 라벨 생성, OCR·VLM 읽기, VLM LoRA 학습, 채점 |
| `eval/` | 평가 문항, 기준값, 학습·라벨 평가 결과 |
| `deploy/k8s/`, `deploy/terraform-eks/` | Kubernetes 설정, EKS 구성 |
| `deploy/`, `.github/workflows/` | Terraform, CI·CD |

## 실행

```bash
docker compose up -d db && uv sync
uv run python -m pharma_scm.build && uv run python -m pharma_scm.evalset.build_evalset
uv run python -m pharma_scm.retrieval.index   # 규정 검색 색인(최초 실행 시 bge-m3 약 2.3GB 다운로드)
uv run pytest
```

서버는 `.env`에 `PHARMA_API_KEY`를 넣고 실행:

```bash
uv run uvicorn pharma_scm.api.main:app --port 8000
```

| 환경 변수 | 기능 |
|---|---|
| `PHARMA_MEMORY_ENABLED=1` | 대화 기억(Postgres 기억 스키마 필요) |
| `PHARMA_MCP_ENABLED=1` | MCP 서버(`/mcp`) |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Langfuse 트레이스 |

평가 실행은 LLM 호출 비용이 발생(스모크 6문항 약 10회, 114문항 약 225회).

## 한계

- 합성 데이터 평가이며 실제 사용자 질문으로는 확인하지 않음
- 대부분 1회 실행 결과
- Kubernetes·EKS는 단기 검증이며 운영 경험이 아님
- 학습·평가 데이터는 LLM 또는 코드로 만든 합성 데이터
- MCP 서버의 외부 공개 구성(HTTPS, OAuth) 없음

## 데이터 출처

- DataCo Smart Supply Chain: Constante, Fabian; Silva, Fernando; Pereira, António (2019), *DataCo SMART SUPPLY CHAIN FOR BIG DATA ANALYSIS*, Mendeley Data, 버전 5, CC BY 4.0. 제품을 약품 SKU에 매핑하는 등 가공
- openFDA 결품 데이터(`/drug/shortages.json`, 2026-11-02 스냅샷). openFDA 안내: "Do not rely on openFDA to make decisions regarding medical care." 의료 판단에 쓰지 않음
- 공급사, SKU 구성, 재고 로트, 발주, 운영 규정은 합성
- 가공한 DB 스냅샷(`deploy/pharma.sql.gz`)에도 같은 출처 표기 적용
