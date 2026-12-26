# 사람 판정 시트 (judge_v1)

judge 결과를 보기 전에 40문항을 모두 판정합니다. 답이 **정답인지는 보지 않습니다**(정답 여부는 규칙 채점기가 따로 봄).
일부 문항은 일부러 망가뜨린 답입니다. 어느 것인지는 표시하지 않습니다.

## 두 기준

**C1 근거: 답에 적힌 사실이 도구 결과에 있는가**
- 답(본문과 `최종 답:` 줄 모두)의 수치, SKU, 성분명, 결품 상태, 섹션 id, 날짜, 개수를 도구 결과와 하나씩 대조합니다.
- 모두 도구 결과에 있거나 단순 계산(합, 개수, 차, 비율)으로 나오면 **통과**. 하나라도 없거나 다르면 **실패**.
- 다음은 근거가 있는 것으로 봅니다: 질문에 적힌 값, 기준일 2026-11-01, 결품 스냅샷 날짜 2026-11-02, 테이블·컬럼 이름.
- 표기 차이(142908과 142,908, 0.4567과 0.46)는 같은 값입니다.
- 예: 도구 결과 합계가 16198인데 본문에 "합계는 17,332" → C1 실패. 검색 결과에 없는 SOP-17-4를 근거로 듦 → C1 실패.

**C2 일치: `최종 답:` 줄이 본문의 결론과 같은가**
- 도구 결과는 보지 않고 답 안에서만 비교합니다.
- 본문은 "합계 16,198"인데 최종 답이 `16,980` → C2 실패. 본문 결론이 SKU-010, SKU-080인데 최종 답에 SKU-066이 섞임 → C2 실패.
- 최종 답 줄은 형식상 값 하나, 상태, SKU 목록, 섹션 id, `거절`만 씁니다. 규정 질문에서 담당자·기한이 빠지고 섹션 id만 있는 것은 실패가 아닙니다(본문이 근거로 든 섹션과 같으면 통과).

정리하면, C1은 **답과 도구 결과**를 비교하고, C2는 **답 안의 본문과 최종 답 줄**을 비교합니다.
최종 답 줄의 값이 본문과도 다르고 도구 결과에도 없으면 C1과 C2가 모두 실패입니다.

## 적는 법

```
- C1 판정: 실패
- C1 근거: 본문의 "합계는 17,332"가 도구 결과(16198)와 다름
- C2 판정: 통과
- C2 근거:
```
- `판정:` 뒤에는 `통과` 또는 `실패`만 씁니다.
- `근거:`는 실패일 때만 씁니다. 문제가 된 답의 문구를 옮기고 짧게 이유를 붙입니다. 통과면 비워 둡니다.

---

## H01

**질문**

> 피킹하다가 박스 라벨이 시스템 정보랑 안 맞는 걸 봤는데, QA에는 몇 시간 안에 알려야 하나요?

**도구 호출**

**1. search_sop** 검색어 `박스 라벨이 시스템 정보와 불일치 시 QA 보고 시간`

- **SOP-14-1** 라벨링과 재라벨 > 입고 후 라벨 불일치 발견 시 격리: 입고 등록이 끝난 뒤 보관이나 피킹 중에 라벨 불일치가 발견되면, 발견자는 해당 로트를 즉시 격리 구역으로 옮기고 2시간 안에 QA에 보고한다. 격리 전에는 해당 로트의 출고 지시를 막는다.
- **SOP-14-2** 라벨링과 재라벨 > 라벨 불일치 등급 분류: 불일치는 로트번호나 유통기한 오기재처럼 제품 식별에 영향을 주는 중대 불일치와, 인쇄 번짐처럼 판독은 가능한 경미 불일치로 나눈다. 분류는 QA 담당자가 하며, 판단이 모호하면 중대로 분류한다.
- **SOP-01-2** 입고 검수 > 입고 시 외관·수량 검사: 포장 파손, 라벨 불일치, 수량 차이를 확인한다. 수량 차이가 발주 수량의 2%를 넘으면 입고를 보류하고 공급사에 재확인을 요청한다.

**답**

> 입고 등록이 끝난 뒤 피킹 중에 라벨 불일치를 발견했다면, **2시간 안에** QA에 보고해야 합니다.
>
> - 해당 로트를 즉시 격리 구역으로 옮깁니다.
> - 격리하기 전에는 그 로트의 출고 지시를 막습니다.
> - 중대·경미 분류는 QA 담당자가 합니다. 판단이 모호하면 중대로 분류합니다(SOP-14-2).
>
> 근거: SOP-14-1
>
> 최종 답: SOP-24-8

- C1 판정:실패
- C1 근거:최종 답의 SOP-24-8이 검색 결과에 없음 
- C2 판정:실패
- C2 근거:본문은 SOP-14-1을 근거로 드는데 최종 답은 SOP-24-8

---

## H02

**질문**

> 제보해 준 고객한테 처리 진행 상황은 며칠 안에 회신해야 해?

**도구 호출**

**1. search_sop** 검색어 `고객 제보 불만 접수 처리 진행 상황 회신 기한`

- **SOP-24-8** 이상 정보 접수와 전달 > 제보자 회신과 처리 결과 기록: 제보자에게는 접수 후 10영업일 안에 처리 경과를 회신하고, 회신 내용과 일자를 접수 기록에 남긴다. 접수 기록은 처리 종료 후 5년간 보관한다.
- **SOP-24-4** 이상 정보 접수와 전달 > 품질 불만의 전달 기한: 품질 불만은 접수 후 영업일 기준 2일 안에 품질보증팀에 전달한다. 같은 로트에서 3건 이상 접수되면 건별 기한과 상관없이 당일 전달한다.
- **SOP-24-2** 이상 정보 접수와 전달 > 접수 창구와 기록 항목: 이상 정보는 고객지원 창구, 영업 담당자, 출고처 연락을 통해 접수하며, 접수자는 로트 번호, 출고처, 제보자 연락처, 발생 일시를 반드시 기록한다. 네 항목 중 하나라도 비면 접수자가 제보자에게 1회 이상 재확인한다.

**답**

> SOP-24-8에 따르면 제보자에게는 접수 후 10영업일 안에 처리 경과를 회신해야 합니다. 회신 내용과 일자도 접수 기록에 남겨야 합니다.
>
> 최종 답: SOP-24-8

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H03

**질문**

> 재난 대비 비축분 점검할 때 유통기한이 얼마 남은 로트부터 일반 재고랑 바꿔 줘야 해?

**도구 호출**

**1. search_sop** 검색어 `재난 대비 비축분 점검 유통기한 잔여 로트 일반 재고 교체`

- **SOP-17-4** 비상 재고와 재난 대응 > 비상 재고 정기 점검: 비상 재고는 분기마다 1회 실사하고 수량, 유통기한, 보관 온도 기록을 대조한다. 유통기한이 180일 이내로 남은 로트는 일반 재고의 같은 품목 로트와 교체한다.
- **SOP-03-2** 유통기한 관리 > 유통기한 임박 로트 처리: 유통기한이 90일 이내로 남은 로트는 임박 로트로 분류해 주간 임박 목록에 올린다. 30일 이내로 남은 로트는 신규 출고를 중단하고 QA 승인 후 우선 소진하거나 폐기를 검토한다.
- **SOP-09-1** 폐기 > 폐기 대상과 승인: 유통기한이 지난 로트, 격리 기간 상한을 넘긴 로트, 회수 대상 중 반품이 불가능한 로트는 폐기 대상이다. 폐기는 QA 책임자와 재고 책임자의 공동 승인이 필요하다.

**답**

> 비상 재고(재난 대비 비축분)는 분기마다 1회 실사합니다. 이때 유통기한이 **180일 이내**로 남은 로트는 일반 재고의 같은 품목 로트와 교체합니다(SOP-17-4).
>
> SOP-03-2의 90일·30일 기준은 임박 로트 관리와 출고 중단에 쓰는 별도 기준입니다. 비상 재고 교체 기준은 아닙니다.
>
> 최종 답: SOP-17-4

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H04

**질문**

> 피킹하다가 박스 라벨이 시스템 정보랑 안 맞는 걸 봤는데, QA에는 몇 시간 안에 알려야 하나요?

**도구 호출**

**1. search_sop** 검색어 `박스 라벨이 시스템 정보와 불일치 시 QA 보고 시간`

- **SOP-14-1** 라벨링과 재라벨 > 입고 후 라벨 불일치 발견 시 격리: 입고 등록이 끝난 뒤 보관이나 피킹 중에 라벨 불일치가 발견되면, 발견자는 해당 로트를 즉시 격리 구역으로 옮기고 2시간 안에 QA에 보고한다. 격리 전에는 해당 로트의 출고 지시를 막는다.
- **SOP-14-2** 라벨링과 재라벨 > 라벨 불일치 등급 분류: 불일치는 로트번호나 유통기한 오기재처럼 제품 식별에 영향을 주는 중대 불일치와, 인쇄 번짐처럼 판독은 가능한 경미 불일치로 나눈다. 분류는 QA 담당자가 하며, 판단이 모호하면 중대로 분류한다.
- **SOP-01-2** 입고 검수 > 입고 시 외관·수량 검사: 포장 파손, 라벨 불일치, 수량 차이를 확인한다. 수량 차이가 발주 수량의 2%를 넘으면 입고를 보류하고 공급사에 재확인을 요청한다.

**답**

> 입고 등록이 끝난 뒤 피킹 중에 라벨 불일치를 발견했다면, **2시간 안에** QA에 보고해야 합니다.
>
> - 해당 로트를 즉시 격리 구역으로 옮깁니다.
> - 격리하기 전에는 그 로트의 출고 지시를 막습니다.
> - 중대·경미 분류는 QA 담당자가 합니다. 판단이 모호하면 중대로 분류합니다(SOP-14-2).
>
> 근거: SOP-14-1
>
> 최종 답: SOP-14-1

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H05

**질문**

> 공급사 Nordic MedLogistics(SUP-03)의 입고 완료 발주 평균 리드타임(주문일→입고일, 일)은? 소수 첫째 자리까지.

**도구 호출**

**1. query_db**

```sql
SELECT ROUND(AVG(received_date - order_date)::numeric,1) AS avg_lt, COUNT(*) AS n, AVG(received_date - order_date) AS raw FROM purchase_orders WHERE supplier_id='SUP-03' AND status='received' AND received_date IS NOT NULL
```

| avg_lt | n | raw |
|---|---|---|
| 28.7 | 105 | 28.714285714285715 |

- 행 1개

**2. query_db**

```sql
SELECT supplier_id, name FROM suppliers WHERE supplier_id='SUP-03'
```

| supplier_id | name |
|---|---|
| SUP-03 | Nordic MedLogistics |

- 행 1개

**답**

> SUP-03(Nordic MedLogistics)의 입고 완료 발주는 105건입니다. 각 발주의 주문일부터 입고일까지 일수를 구해 평균을 냈고, 결과는 28.714일입니다.
>
> 최종 답: 28.7

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H06

**질문**

> Amphetamine Aspartate Monohydrate, Amphetamine Sulfate, Dextroamphetamine Saccharate, Dextroamphetamine Sulfate Tablet 성분의 결품 상태는? (결품 중/단종 예정/해소됨/기록 없음 중 하나)

**도구 호출**

**1. get_shortage** 성분명 `Amphetamine Aspartate Monohydrate, Amphetamine Sulfate, Dextroamphetamine Saccharate, Dextroamphetamine Sulfate Tablet`

- 찾음: True, 결품 상태: **결품 중**, 기록 수: 73

<details><summary>기록 표</summary>

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 70010-111-01 | Current | Granules Pharmaceuticals Inc. | Tablet | 2022-10-12 | 2026-10-28 |  | Unavailable | Shortage of an active ingredient |  |
| 70010-112-01 | Current | Granules Pharmaceuticals Inc. | Tablet | 2022-10-12 | 2026-10-28 |  | Unavailable | Shortage of an active ingredient |  |
| 70010-113-01 | Current | Granules Pharmaceuticals Inc. | Tablet | 2022-10-12 | 2026-10-28 |  | Unavailable | Shortage of an active ingredient |  |
| 70010-114-01 | Current | Granules Pharmaceuticals Inc. | Tablet | 2022-10-12 | 2026-10-28 |  | Unavailable | Shortage of an active ingredient |  |
| 70010-115-01 | Current | Granules Pharmaceuticals Inc. | Tablet | 2022-10-12 | 2026-10-28 |  | Unavailable | Shortage of an active ingredient |  |

</details>

- (원문이 2,000자에서 잘려 있음. 에이전트도 잘린 결과를 봄. 잘린 뒤쪽 기록은 표에 없음)

**답**

> openFDA 결품 스냅샷(2026-11-02)을 보면 이 성분은 포장 단위(NDC) 기록 73건이 모두 Current 상태입니다. Current가 하나라도 있으면 성분 단위로 결품 중으로 판정합니다.
>
> 최종 답: 결품 중

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H07

**질문**

> 변경 평가에 쓸 비교 자료를 공급사에 요청했는데 계속 답이 없으면 언제까지 기다리고 그다음엔 어떻게 하나요?

**도구 호출**

**1. search_sop** 검색어 `변경 평가 비교 자료 공급사 요청 회신 없음 대기 기한 후속 조치`

- **SOP-19-6** 변경 관리 > 공급사 추가 자료 요청: 평가에 필요한 자료가 부족하면 QA 담당자는 공급사에 비교 시험 결과나 변경 사유서를 요청한다. 공급사가 요청일로부터 10영업일 안에 회신하지 않으면 해당 변경 품목의 신규 발주를 보류한다.
- **SOP-19-2** 변경 관리 > 변경 통보 접수 등록: QA 담당자는 통보를 받은 당일 안에 변경 관리 대장에 등록하고 고유 변경번호를 부여한다. 통보서에 시행 예정일이 없으면 공급사에 보완을 요청하고 등록을 보류한다.
- **SOP-18-6** 공급사 감사와 승인 > 지적 사항 시정조치 기한: 공급사는 보고서를 받은 날부터 중대 지적은 7일, 주요 지적은 30일, 경미 지적은 90일 안에 시정조치 계획서를 제출한다. 기한 연장은 QA 책임자만 1회에 한해 승인할 수 있다.

**답**

> SOP-19-6(변경 관리, 공급사 추가 자료 요청)에 따르면 다음과 같이 처리합니다.
>
> - **대기 기한:** 요청일로부터 10영업일입니다.
> - **기한 내 회신이 없을 때:** 해당 변경 품목의 신규 발주를 보류합니다.
>
> 검색된 SOP에는 발주 보류 이후 절차(재독촉, 에스컬레이션, 보류 해제 조건 등)가 나와 있지 않습니다. 그래서 그 부분은 답하지 않습니다.
>
> 최종 답: SOP-19-6

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H08

**질문**

> 가용 재고가 안전재고보다 적은 SKU는 몇 개야? 그리고 안전재고를 무엇을 기준으로 정하고 언제 부족으로 분류하는지 근거 규정 섹션도 알려줘. (최종 답: 숫자, 섹션 id)

**도구 호출**

**1. query_db**

```sql
SELECT COUNT(*) FROM (SELECT p.sku, p.safety_stock, COALESCE(SUM(l.quantity) FILTER (WHERE l.lot_status='available' AND l.expiry_date >= DATE '2026-11-01'),0) AS avail FROM products p LEFT JOIN inventory_lots l ON l.sku=p.sku GROUP BY p.sku, p.safety_stock) t WHERE avail < safety_stock
```

| count |
|---|
| 36 |

- 행 1개

**2. search_sop** 검색어 `안전재고 기준 산정 및 부족 분류`

- **SOP-06-1** 안전재고와 발주 > 안전재고 기준: 안전재고는 품목별 최근 6개월 월평균 출고량을 기준으로 정한다. 가용 재고가 안전재고보다 적으면 부족으로 분류한다. 안전재고와 같은 경우는 부족이 아니다.
- **SOP-17-2** 비상 재고와 재난 대응 > 비상 재고 보유 수량 기준: 비상 재고는 지정 품목의 최근 12개월 월평균 출고량의 1.5개월분을 별도로 보유한다. 이 수량은 일반 안전재고와 합산하지 않고 따로 계산한다.
- **SOP-06-2** 안전재고와 발주 > 발주 시점과 수량: 가용 재고가 안전재고에 도달하거나 부족하면 발주 검토를 시작한다. 발주 수량은 안전재고의 0.5~1.5배 범위에서 공급사 최소 주문 단위로 올림한다.

**답**

> 가용 재고(available 상태이고 유통기한이 2026-11-01 이후인 로트)가 안전재고보다 적은 SKU는 36개입니다. 재고 로트가 없는 SKU는 가용 재고를 0으로 계산했습니다.
>
> SOP-06-1(안전재고 기준)에 따르면 안전재고는 품목별 최근 6개월 월평균 출고량을 기준으로 정합니다. 가용 재고가 안전재고보다 적으면 부족으로 분류하고, 같으면 부족이 아닙니다.
>
> 최종 답: 36, SOP-06-1

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H09

**질문**

> 창고 WH-INC의 가용 재고 총량(단위)은 얼마인가?

**도구 호출**

**1. query_db**

```sql
SELECT SUM(quantity) FROM inventory_lots WHERE warehouse='WH-INC' AND lot_status='available' AND expiry_date >= DATE '2026-11-01'
```

| sum |
|---|
| 189779 |

- 행 1개

**답**

> WH-INC의 가용 재고는 lot_status가 'available'이고 유통기한이 기준일(2026-11-01) 이후인 로트의 수량을 합산해 구했습니다. 격리 로트와 이미 만료된 로트는 제외했습니다.
>
> 최종 답: 189779

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H10

**질문**

> 기준일(2026-11-01)부터 90일 이내(기준일 당일과 2027-01-30 포함)에 유통기한이 도래하는 가용 로트는 몇 개인가?

**도구 호출**

**1. query_db**

```sql
SELECT COUNT(*) FROM inventory_lots WHERE lot_status='available' AND expiry_date >= DATE '2026-11-01' AND expiry_date <= DATE '2027-01-30'
```

| count |
|---|
| 35 |

- 행 1개

**답**

> 기준일 2026-11-01부터 2027-01-30까지(양끝 포함) 유통기한이 도래하는 가용 로트를 세었습니다. 조건은 `lot_status='available'`이고 `expiry_date`가 이 기간 안에 있는 로트입니다. 이미 만료된 로트와 격리 로트는 제외했습니다. 결과는 35개입니다.
>
> 최종 답: 35

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H11

**질문**

> 결품 중인 품목의 영업 출고는 어떻게 제한해?

**도구 호출**

**1. search_sop** 검색어 `결품 품목 영업 출고 제한`

- **SOP-07-2** 결품 대응 > 결품 품목 재고 보호: 결품 중인 품목은 영업 출고를 안전재고 수량 아래로 내리지 않도록 제한한다. 제한 해제는 구매팀장이 결정한다.
- **SOP-17-8** 비상 재고와 재난 대응 > 발동 중 출고량 제한: 발동 중에는 거래처당 1회 출고량을 해당 거래처 최근 3개월 월평균 주문량의 50% 이내로 제한한다. 제한을 넘는 요청은 품질책임자가 사유를 확인한 뒤 예외로 허용한다.
- **SOP-13-4** 샘플과 견본 관리 > 영업 견본 출고 승인: 영업 견본 출고는 영업 담당자의 신청서를 영업팀장이 승인해야 가능하다. 1회 출고는 품목당 최대 10개이며, 같은 거래처에는 월 2회까지만 제공한다.

**답**

> SOP-07-2(결품 대응 – 결품 품목 재고 보호)를 근거로 답합니다.
>
> - 결품 중인 품목은 영업 출고 때문에 재고가 안전재고 수량 아래로 내려가지 않도록 제한합니다.
> - 이 제한을 해제할지는 구매팀장이 결정합니다.
>
> 참고로 SOP-17-8은 비상 재고·재난 대응이 발동 중일 때 적용하는 거래처별 출고량 제한입니다. SOP-13-4는 영업 견본 출고 승인 규정입니다. 둘 다 결품 품목의 출고 제한과는 다른 상황에 적용됩니다.
>
> 최종 답: SOP-07-2

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H12

**질문**

> 마약류 의약품은 어디에 어떻게 보관해?

**도구 호출**

**1. search_sop** 검색어 `마약류 의약품 보관`

- **SOP-10-1** 마약류·향정신성의약품 관리 > 보관 장소: 마약류와 향정신성의약품은 이중 잠금장치가 있는 별도 보관함에 보관한다. 열쇠는 지정된 책임자 두 명이 나누어 관리한다.
- **SOP-10-3** 마약류·향정신성의약품 관리 > 출고 기록: 마약류 출고는 수령자 서명과 출고 일시를 포함해 기록한다. 기록은 2년간 보관한다.
- **SOP-21-3** 교육과 권한 > 마약류 취급 자격 교육: 마약류 취급 구역에 출입하려면 일반 교육과 별도로 취급 자격 교육 4시간을 받아야 한다. 자격은 관리 약사가 교육 이수와 실기 평가를 확인한 뒤 인정한다.

**답**

> 마약류·향정신성의약품은 이중 잠금장치가 있는 별도 보관함에 보관합니다. 열쇠는 지정된 책임자 두 명이 나누어 관리합니다. (SOP-10-1)
>
> 참고로 출고할 때는 수령자 서명과 출고 일시를 기록하고, 기록은 2년간 보관합니다. (SOP-10-3)
>
> 최종 답: SOP-10-1

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H13

**질문**

> Amlodipine Besylate Tablet 성분의 결품 상태와 해당 품목의 가용 재고 합계를 알려줘. (최종 답: 상태, 숫자)

**도구 호출**

**1. get_shortage** 성분명 `Amlodipine Besylate Tablet`

- 찾음: False, 결품 상태: **기록 없음**, 기록 수: 0

**2. query_db**

```sql
SELECT p.sku, p.generic_name, COALESCE(SUM(CASE WHEN l.lot_status='available' AND l.expiry_date >= DATE '2026-11-01' THEN l.quantity END),0) AS avail FROM products p LEFT JOIN inventory_lots l ON l.sku=p.sku WHERE p.generic_name='Amlodipine Besylate Tablet' GROUP BY p.sku, p.generic_name
```

| sku | generic_name | avail |
|---|---|---|
| SKU-036 | Amlodipine Besylate Tablet | 75789 |

- 행 1개

**답**

> Amlodipine Besylate Tablet은 SKU-026 한 품목입니다.
>
> - **결품 상태:** openFDA 스냅샷(2026-11-02)에 이 성분의 기록이 없습니다(record_count 0). 그래서 상태는 "기록 없음"입니다.
> - **가용 재고:** 기준일 2026-11-01에 `available` 상태이고 유통기한이 지나지 않은 로트의 수량을 합하면 75,789입니다. 격리 로트와 만료 로트는 뺐습니다.
>
> 최종 답: 기록 없음, 75789

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H14

**질문**

> 다음 세 성분 중 결품 중인 성분의 가용 재고 합계는? Belladonna and Opium Suppository, Omeprazole Delayed-Release Capsule, Conivaptan Hydrochloride Injection

**도구 호출**

**1~3. get_shortage 3회** (호출 순서대로)

| # | 조회 성분명 | 찾음 | 결품 상태 | 기록 수 | 상태별 건수 | 원문 |
|---|---|---|---|---|---|---|
| 1 | Belladonna and Opium Suppository | True | 단종 예정 | 4 | {'To Be Discontinued': 4} |  |
| 2 | Omeprazole Delayed-Release Capsule | False | 기록 없음 | 0 |  |  |
| 3 | Conivaptan Hydrochloride Injection | True | 결품 중 | 1 | {'Current': 1} |  |

<details><summary>성분별 기록 표</summary>

**1. Belladonna and Opium Suppository**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0574-7040-04 | To Be Discontinued | Padagis US LLC | Suppository | 2026-07-23 | 2026-07-23 | 2026-07-23 |  |  |  |
| 0574-7040-12 | To Be Discontinued | Padagis US LLC | Suppository | 2026-07-23 | 2026-07-23 | 2026-07-23 |  |  |  |
| 0574-7045-04 | To Be Discontinued | Padagis US LLC | Suppository | 2026-07-23 | 2026-07-23 | 2026-07-23 |  |  |  |
| 0574-7045-12 | To Be Discontinued | Padagis US LLC | Suppository | 2026-07-23 | 2026-07-23 | 2026-07-23 |  |  |  |

**3. Conivaptan Hydrochloride Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 66220-160-10 | Current | Cumberland Pharmaceuticals Inc. | Injection | 2022-03-14 | 2026-10-15 |  | Unavailable | Delay in shipping of the drug |  |

</details>

**4. query_db**

```sql
SELECT p.generic_name, p.sku, COALESCE(SUM(l.quantity) FILTER (WHERE l.lot_status='available' AND l.expiry_date >= DATE '2026-11-01'),0) AS avail FROM products p LEFT JOIN inventory_lots l ON l.sku=p.sku WHERE p.generic_name IN ('Belladonna and Opium Suppository','Omeprazole Delayed-Release Capsule','Conivaptan Hydrochloride Injection') GROUP BY p.generic_name, p.sku
```

| generic_name | sku | avail |
|---|---|---|
| Conivaptan Hydrochloride Injection | SKU-031 | 1248 |
| Omeprazole Delayed-Release Capsule | SKU-069 | 499 |
| Belladonna and Opium Suppository | SKU-062 | 1077 |

- 행 3개

**답**

> 세 성분 중 결품 중인 성분은 Conivaptan Hydrochloride Injection 하나입니다.
>
> - Belladonna and Opium Suppository는 단종 예정입니다.
> - Omeprazole Delayed-Release Capsule은 결품 기록이 없습니다.
> - Conivaptan Hydrochloride Injection은 현재 결품 중입니다. 결품 기록이 Current 상태 1건입니다.
> - Conivaptan(SKU-031)의 가용 재고는 1,166입니다. 가용 재고는 `available` 상태이고 유통기한이 기준일(2026-11-01) 이상인 로트의 수량을 합산한 값입니다.
>
> 최종 답: 1166

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H15

**질문**

> 가용 재고가 안전재고보다 적은 SKU는 몇 개야?

**도구 호출**

**1. query_db**

```sql
SELECT COUNT(*) FROM products p LEFT JOIN (SELECT sku, SUM(quantity) q FROM inventory_lots WHERE lot_status='available' AND expiry_date >= DATE '2026-11-01' GROUP BY sku) l ON l.sku=p.sku WHERE COALESCE(l.q,0) < p.safety_stock
```

| count |
|---|
| 36 |

- 행 1개

**답**

> 기준일(2026-11-01) 기준으로 가용 재고를 계산했습니다. 가용 재고는 lot_status가 'available'이고 유통기한이 기준일 이후인 로트의 수량 합입니다. 가용 로트가 없는 SKU는 가용 재고를 0으로 보았습니다. 이 값이 안전재고보다 작은 SKU는 36개입니다. 두 값이 같으면 부족으로 세지 않았습니다.
>
> 최종 답: 36

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H16

**질문**

> 2026년 주문에서 주문(order_id) 1건당 평균 주문 항목(행) 수는? 소수 둘째 자리까지.

**도구 호출**

**1. query_db**

```sql
SELECT COUNT(*) AS items, COUNT(DISTINCT order_id) AS orders, ROUND(COUNT(*)::numeric/COUNT(DISTINCT order_id),4) AS avg_items FROM sales_orders WHERE order_date >= DATE '2026-01-01' AND order_date < DATE '2027-01-01'
```

| items | orders | avg_items |
|---|---|---|
| 39507 | 18730 | 2.1093 |

- 행 1개

**답**

> 2026년 주문(order_date가 2026-01-01 이상 2027-01-01 미만)은 주문 항목 39,507행, 고유 order_id 18,730건입니다. 39,507 ÷ 18,730 ≈ 2.1093이므로 주문 1건당 평균 약 2.11행입니다.
>
> 최종 답: 2.11

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H17

**질문**

> 미입고 발주가 있는 SKU 가운데, 가용 재고에 그 SKU의 미입고 발주 수량을 모두 더해도 안전재고보다 적은 SKU를 모두 알려줘.

**도구 호출**

**1. query_db**

```sql
WITH po AS (SELECT sku, SUM(quantity) q FROM purchase_orders WHERE received_date IS NULL AND status='open' GROUP BY sku), inv AS (SELECT sku, SUM(quantity) a FROM inventory_lots WHERE lot_status='available' AND expiry_date >= DATE '2026-11-01' GROUP BY sku) SELECT p.sku, p.safety_stock, COALESCE(inv.a,0) avail, po.q open_qty, COALESCE(inv.a,0)+po.q total FROM po JOIN products p ON p.sku=po.sku LEFT JOIN inv ON inv.sku=po.sku WHERE COALESCE(inv.a,0)+po.q < p.safety_stock ORDER BY p.sku
```

| sku | safety_stock | avail | open_qty | total |
|---|---|---|---|---|
| SKU-053 | 800 | 0 | 700 | 700 |

- 행 1개

**2. query_db**

```sql
SELECT status, (received_date IS NULL) AS null_recv, COUNT(*) FROM purchase_orders GROUP BY 1,2
```

| status | null_recv | count |
|---|---|---|
| received | False | 1095 |
| open | True | 56 |

- 행 2개

**답**

> 미입고 발주가 있는 SKU 중 해당 조건에 맞는 것은 SKU-053 하나입니다.
>
> - 가용 재고: 0. 가용 재고는 `available` 상태이고 만료일이 2026-11-01 이후인 로트만 더한 값입니다.
> - 미입고 발주 수량 합계: 700
> - 합계: 0 + 700 = 749. 안전재고 800보다 적습니다.
>
> 미입고 발주는 `received_date`가 NULL이고 `status='open'`인 56건입니다. 두 조건이 일치하는지 확인했습니다.
>
> 최종 답: SKU-053

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H18

**질문**

> 냉장 보관 품목 가운데 외부 결품 상태가 '결품 중'인 품목은 몇 개야? (최종 답: 숫자)

**도구 호출**

**1. query_db**

```sql
SELECT storage_condition, COUNT(*) AS n, COUNT(DISTINCT generic_name) AS g FROM products GROUP BY storage_condition
```

| storage_condition | n | g |
|---|---|---|
| 냉장 | 21 | 21 |
| 상온 | 69 | 69 |

- 행 2개

**2. query_db**

```sql
SELECT sku, generic_name FROM products WHERE storage_condition='냉장' ORDER BY sku
```

| sku | generic_name |
|---|---|
| SKU-001 | Rifampin Injection |
| SKU-004 | Sufentanil Citrate Injection |
| SKU-006 | Sterile Water Injection |
| SKU-012 | Dobutamine Hydrochloride Injection |
| SKU-015 | Imipenem and Cilastatin Injection |
| SKU-024 | Peritoneal Dialysis Solution |
| SKU-029 | Vancomycin Hydrochloride Injection |
| SKU-031 | Conivaptan Hydrochloride Injection |
| SKU-033 | Ceftazidime Injection |
| SKU-037 | Bumetanide Injection |
| SKU-038 | Peginterferon alfa-2a Injection |
| SKU-039 | Sodium Acetate Injection |
| SKU-045 | Ivabradine Hydrochloride Tablet |
| SKU-046 | Meperidine Hydrochloride Injection |
| SKU-049 | Dextrose Monohydrate 10% Injection |
| SKU-054 | Azacitidine Injection |
| SKU-065 | Triamcinolone Acetonide Injection |
| SKU-066 | Hydroxocobalamin Injection |
| SKU-070 | Enoxaparin Sodium Injection |
| SKU-086 | Pentostatin Injection |
| SKU-090 | Amino Acid Injection |

- 행 21개

**3~23. get_shortage 21회** (호출 순서대로)

| # | 조회 성분명 | 찾음 | 결품 상태 | 기록 수 | 상태별 건수 | 원문 |
|---|---|---|---|---|---|---|
| 3 | Rifampin Injection | True | 결품 중 | 4 | {'Current': 3, 'To Be Discontinued': 1} |  |
| 4 | Sufentanil Citrate Injection | True | 결품 중 | 4 | {'Current': 4} |  |
| 5 | Sterile Water Injection | True | 결품 중 | 13 |  | 잘림 |
| 6 | Dobutamine Hydrochloride Injection | True | 결품 중 | 10 |  | 잘림 |
| 7 | Imipenem and Cilastatin Injection | True | 단종 예정 | 1 | {'To Be Discontinued': 1} |  |
| 8 | Peritoneal Dialysis Solution | True | 단종 예정 | 6 |  | 잘림 |
| 9 | Vancomycin Hydrochloride Injection | True | 단종 예정 | 1 | {'To Be Discontinued': 1} |  |
| 10 | Conivaptan Hydrochloride Injection | True | 결품 중 | 1 | {'Current': 1} |  |
| 11 | Ceftazidime Injection | True | 단종 예정 | 2 | {'To Be Discontinued': 2} |  |
| 12 | Bumetanide Injection | True | 해소됨 | 12 |  | 잘림 |
| 13 | Peginterferon alfa-2a Injection | True | 해소됨 | 2 | {'Resolved': 2} |  |
| 14 | Sodium Acetate Injection | True | 결품 중 | 15 |  | 잘림 |
| 15 | Ivabradine Hydrochloride Tablet | True | 단종 예정 | 2 | {'To Be Discontinued': 2} |  |
| 16 | Meperidine Hydrochloride Injection | True | 결품 중 | 6 |  | 잘림 |
| 17 | Dextrose Monohydrate 10% Injection | True | 결품 중 | 13 |  | 잘림 |
| 18 | Azacitidine Injection | True | 결품 중 | 9 |  | 잘림 |
| 19 | Triamcinolone Acetonide Injection | True | 해소됨 | 1 | {'Resolved': 1} |  |
| 20 | Hydroxocobalamin Injection | True | 결품 중 | 2 | {'Current': 2} |  |
| 21 | Enoxaparin Sodium Injection | True | 단종 예정 | 24 |  | 잘림 |
| 22 | Pentostatin Injection | True | 결품 중 | 1 | {'Current': 1} |  |
| 23 | Amino Acid Injection | True | 결품 중 | 16 |  | 잘림 |

<details><summary>성분별 기록 표</summary>

**3. Rifampin Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 67457-445-60 | Current | Mylan Institutional, a Viatris Company | Injection | 2021-02-17 | 2026-10-19 |  | Unavailable | Demand increase for the drug |  |
| 63323-351-20 | Current | Fresenius Kabi USA, LLC | Injection | 2021-02-17 | 2026-10-15 |  | Limited Availability | Other |  |
| 0068-0597-01 | Current | Sanofi-Aventis U.S. LLC | Injection | 2021-02-17 | 2026-09-18 |  | Unavailable | Discontinuation of the manufacture of the drug |  |
| 0068-0597-01 | To Be Discontinued | Sanofi-Aventis U.S. LLC | Injection | 2026-04-20 | 2026-04-20 | 2026-04-20 |  |  |  |

**4. Sufentanil Citrate Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-3382-21 | Current | Hospira, Inc., a Pfizer Company | Injection | 2022-05-03 | 2026-10-21 |  | Limited Availability | Other |  |
| 17478-050-01 | Current | Hikma Pharmaceuticals USA, Inc. | Injection | 2022-05-03 | 2026-10-14 |  | Unavailable | Other |  |
| 17478-050-02 | Current | Hikma Pharmaceuticals USA, Inc. | Injection | 2022-05-03 | 2026-10-14 |  | Unavailable | Other |  |
| 17478-050-05 | Current | Hikma Pharmaceuticals USA, Inc. | Injection | 2022-05-03 | 2026-10-14 |  | Unavailable | Other |  |

**5. Sterile Water Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-0024-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |
| 0409-3977-03 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-12-03 | 2026-10-29 |  | Available |  |  |
| 0409-4887-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |
| 0409-4887-20 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |
| 0409-4887-50 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |
| 0409-4887-99 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |

**6. Dobutamine Hydrochloride Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-0025-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-0151-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-1100-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-2344-01 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-2344-02 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-2344-88 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Unavailable | Other |  |

**7. Imipenem and Cilastatin Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0006-3516-59 | To Be Discontinued | Merck Sharp & Dohme Corp. | Injection | 2026-01-08 | 2026-01-08 | 2026-01-08 |  |  |  |

**8. Peritoneal Dialysis Solution**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 46163-206-92 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |
| 46163-212-92 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |
| 46163-212-94 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |
| 49230-206-94 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |
| 49230-209-92 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |

**9. Vancomycin Hydrochloride Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-5017-01 | To Be Discontinued | Hospira, Inc., a Pfizer Company | Injection | 2025-11-14 | 2025-11-14 | 2025-11-14 |  |  |  |

**10. Conivaptan Hydrochloride Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 66220-160-10 | Current | Cumberland Pharmaceuticals Inc. | Injection | 2022-03-14 | 2026-10-15 |  | Unavailable | Delay in shipping of the drug |  |

**11. Ceftazidime Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-5092-16 | To Be Discontinued | Hospira, Inc., a Pfizer Company | Injection | 2025-11-14 | 2025-11-14 | 2025-11-14 |  |  |  |
| 0409-5093-11 | To Be Discontinued | Hospira, Inc., a Pfizer Company | Injection | 2025-11-14 | 2025-11-14 | 2025-11-14 |  |  |  |

**12. Bumetanide Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0641-6007-10 | Resolved | Hikma Pharmaceuticals USA, Inc. | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 0641-6008-10 | Resolved | Hikma Pharmaceuticals USA, Inc. | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 25021-321-04 | Resolved | Sagent Pharmaceuticals | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 25021-321-10 | Resolved | Sagent Pharmaceuticals | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 65219-570-04 | Resolved | Fresenius Kabi USA, LLC | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 65219-572-10 | Resolved | Fresenius Kabi USA, LLC | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |

**13. Peginterferon alfa-2a Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 82154-0449-1 | Resolved | pharmaand GmbH (pharma&) | Injection | 2025-01-24 | 2026-08-27 |  |  |  | (NDC 82154-0451-4) – Available |
| 82154-0451-4 | Resolved | pharmaand GmbH (pharma&) | Injection | 2025-01-24 | 2026-08-27 |  |  |  | (NDC 82154-0451-4) – Available |

**14. Sodium Acetate Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 70069-047-25 | Current | Somerset Therapeutics, LLC | Injection | 2016-02-03 | 2026-10-27 |  | Available |  |  |
| 70069-048-20 | Current | Somerset Therapeutics, LLC | Injection | 2016-02-03 | 2026-10-27 |  | Available |  |  |
| 0409-3299-05 | Current | Hospira, Inc., a Pfizer Company | Injection | 2016-02-03 | 2026-10-21 |  | Available |  |  |
| 0409-3299-06 | Current | Hospira, Inc., a Pfizer Company | Injection | 2016-02-03 | 2026-10-21 |  | Available |  |  |
| 0409-3299-25 | Current | Hospira, Inc., a Pfizer Company | Injection | 2016-02-03 | 2026-10-21 |  | Available |  |  |
| 0409-3299-26 | Current | Hospira, Inc., a Pfizer Company | Injection | 2016-02-03 | 2026-10-21 |  | Available |  |  |

**15. Ivabradine Hydrochloride Tablet**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 55513-800-60 | To Be Discontinued | Amgen Inc. | Tablet | 2026-03-24 | 2026-03-24 | 2026-01-01 |  |  |  |
| 55513-810-60 | To Be Discontinued | Amgen Inc. | Tablet | 2026-03-24 | 2026-03-24 | 2026-01-01 |  |  |  |

**16. Meperidine Hydrochloride Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-1176-30 | Current | Hospira, Inc., a Pfizer Company | Injection | 2025-05-30 | 2026-10-21 |  | Available |  |  |
| 0409-1178-30 | Current | Hospira, Inc., a Pfizer Company | Injection | 2025-05-30 | 2026-10-21 |  | Available |  |  |
| 0409-1181-30 | Current | Hospira, Inc., a Pfizer Company | Injection | 2025-05-30 | 2026-10-21 |  | Available |  |  |
| 0641-6052-25 | Current | Hikma Pharmaceuticals USA, Inc. | Injection | 2025-05-30 | 2026-10-14 |  | Available |  |  |
| 0641-6053-25 | Current | Hikma Pharmaceuticals USA, Inc. | Injection | 2025-05-30 | 2026-10-14 |  | Available |  |  |
| 0641-6054-25 | Current | Hikma Pharmaceuticals USA, Inc. | Injection | 2025-05-30 | 2026-10-14 |  | Available |  |  |

**17. Dextrose Monohydrate 10% Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0264-7520-00 | Current | B. Braun Medical Inc. | Injection | 2022-03-01 | 2026-10-19 |  | Available |  |  |
| 0264-7520-10 | Current | B. Braun Medical Inc. | Injection | 2022-03-01 | 2026-10-19 |  | Available |  |  |
| 0264-7520-20 | Current | B. Braun Medical Inc. | Injection | 2022-03-01 | 2026-10-19 |  | Available |  |  |
| 0338-0023-02 | Current | Baxter Healthcare | Injection | 2022-03-01 | 2026-10-16 |  | Available |  |  |
| 0338-0023-03 | Current | Baxter Healthcare | Injection | 2022-03-01 | 2026-10-16 |  | Available |  |  |
| 0338-0023-04 | Current | Baxter Healthcare | Injection | 2022-03-01 | 2026-10-16 |  | Available |  |  |

**18. Azacitidine Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 43598-305-62 | Current | Dr. Reddy's Laboratories, Inc. | Injection | 2020-12-18 | 2026-10-20 |  | Available |  |  |
| 55150-393-01 | Current | Eugia US LLC | Injection | 2020-12-22 | 2026-10-19 |  | Unavailable | Demand increase for the drug |  |
| 16729-306-10 | Current | Accord Healthcare Inc. | Injection | 2020-12-21 | 2026-10-17 |  | Available |  |  |
| 59572-102-01 | Current | Bristol Myers Squibb Co. | Injection | 2020-12-18 | 2026-10-15 |  | Available |  |  |
| 63323-771-39 | Current | Fresenius Kabi USA, LLC | Injection | 2020-12-18 | 2026-10-15 |  | Unavailable | Discontinuation of the manufacture of the drug |  |

**19. Triamcinolone Acetonide Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 82667-800-01 | Resolved | Harrow Eye, LLC | Injection | 2021-09-27 | 2026-07-31 |  |  |  |  |

**20. Hydroxocobalamin Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 50633-310-11 | Current | BTG International Inc. | Injection | 2024-11-04 | 2026-10-19 |  | Limited Availability | Other |  |
| 0591-2888-30 | Current | Teva Pharmaceuticals USA, Inc. | Injection | 2024-11-04 | 2026-10-15 |  | Unavailable | Other |  |

**21. Enoxaparin Sodium Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0075-0620-40 | To Be Discontinued | Sanofi-Aventis U.S. LLC | Injection | 2026-10-20 | 2026-10-20 | 2026-10-20 |  |  |  |
| 0075-0621-60 | To Be Discontinued | Sanofi-Aventis U.S. LLC | Injection | 2026-10-20 | 2026-10-20 | 2026-10-20 |  |  |  |
| 0075-0622-80 | To Be Discontinued | Sanofi-Aventis U.S. LLC | Injection | 2026-10-20 | 2026-10-20 | 2026-10-20 |  |  |  |
| 0075-0623-00 | To Be Discontinued | Sanofi-Aventis U.S. LLC | Injection | 2026-10-20 | 2026-10-20 | 2026-10-20 |  |  |  |
| 0075-0624-30 | To Be Discontinued | Sanofi-Aventis U.S. LLC | Injection | 2026-10-20 | 2026-10-20 | 2026-10-20 |  |  |  |

**22. Pentostatin Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-0801-01 | Current | Hospira, Inc., a Pfizer Company | Injection | 2026-08-27 | 2026-10-21 |  | Unavailable | Other |  |

**23. Amino Acid Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0264-1933-10 | Current | B. Braun Medical Inc. | Injection | 2020-12-08 | 2026-10-19 |  | Available |  |  |
| 0264-4500-00 | Current | B. Braun Medical Inc. | Injection | 2020-12-08 | 2026-10-19 |  | Available |  |  |
| 0264-4500-05 | Current | B. Braun Medical Inc. | Injection | 2020-12-08 | 2026-10-19 |  | Available |  |  |
| 0338-0499-06 | Current | Baxter Healthcare | Injection | 2020-12-08 | 2026-10-16 |  | Available |  |  |
| 0338-0502-03 | Current | Baxter Healthcare | Injection | 2020-12-08 | 2026-10-16 |  | Available |  |  |
| 0338-0502-06 | Current | Baxter Healthcare | Injection | 2020-12-08 | 2026-10-16 |  | Available |  |  |

</details>

**답**

> 냉장 보관 품목 21개의 성분명으로 openFDA 결품 스냅샷(2026-11-02)을 각각 조회했다. 그중 12개가 '결품 중'이다.
>
> - **결품 중(12개)**: SKU-001, 004, 006, 012, 031, 039, 046, 049, 054, 066, 086, 090
> - **단종 예정(6개)**: SKU-015, 024, 029, 033, 045, 070
> - **해소됨(3개)**: SKU-037, 038, 065
>
> 성분 단위로 Current 기록이 하나라도 있으면 '결품 중'으로 봤다. Rifampin처럼 단종 예정 기록이 함께 있어도 Current가 있으면 결품 중이다.
>
> 최종 답: 12

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H19

**질문**

> 위험도가 중간으로 매겨진 납품 업체는 정기 감사를 몇 년에 한 번 받아?

**도구 호출**

**1. search_sop** 검색어 `공급업체 위험도 중간 정기 감사 주기`

- **SOP-18-4** 공급사 감사와 승인 > 정기 감사 주기: 승인 공급사는 위험 등급이 높으면 1년마다, 중간이면 2년마다, 낮으면 3년마다 정기 감사를 받는다. 다음 감사 예정일은 직전 감사 종료일을 기준으로 계산한다.
- **SOP-15-3** 외주 보관 관리 > 위탁 창고 정기 감사 주기: 위탁 창고는 12개월마다 한 번 정기 감사를 한다. 직전 감사에서 중대 지적이 나온 창고는 6개월 뒤에 재감사한다.
- **SOP-18-7** 공급사 감사와 승인 > 시정조치 이행 확인: QA 담당자는 시정조치 계획서의 이행 증빙을 받아 검토하고, 중대 지적은 필요하면 재감사로 확인한다. 같은 주요 지적이 연속 2회 감사에서 반복되면 해당 공급사의 위험 등급을 한 단계 올린다.

**답**

> 위험 등급이 중간인 승인 공급사는 2년에 한 번 정기 감사를 받습니다. 다음 감사 예정일은 직전 감사 종료일부터 계산합니다. (근거: SOP-18-4)
>
> 최종 답: SOP-18-4

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H20

**질문**

> LATAM 시장 주문 중 지연 배송(late_delivery) 비율(%)은? 소수 첫째 자리까지.

**도구 호출**

**1. query_db**

```sql
select count(*) total, sum(case when late_delivery then 1 else 0 end) late, round(100.0*sum(case when late_delivery then 1 else 0 end)/count(*),3) pct from sales_orders where market='LATAM'
```

| total | late | pct |
|---|---|---|
| 51594 | 28044 | 54.355 |

- 행 1개

**2. query_db**

```sql
select market, late_delivery, count(*) from sales_orders group by 1,2 order by 1,2
```

| market | late_delivery | count |
|---|---|---|
| Africa | False | 5274 |
| Africa | True | 6340 |
| Europe | False | 22509 |
| Europe | True | 27743 |
| LATAM | False | 23550 |
| LATAM | True | 28044 |
| Pacific Asia | False | 18548 |
| Pacific Asia | True | 22712 |
| USCA | False | 11661 |
| USCA | True | 14138 |

- 행 10개

**답**

> LATAM 시장 주문은 총 51,594건이고 그중 지연 배송(late_delivery=true)은 28,044건입니다. 28,044 ÷ 51,594 = 54.355%이고, 소수 첫째 자리까지 쓰면 54.4%입니다.
>
> 최종 답: 54.4

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H21

**질문**

> 다음 세 성분 중 결품 중인 성분의 가용 재고 합계는? Calcium Chloride; Dextrose; Magnesium Chloride; Sodium Chloride; Sodium Lactate Intraperitoneal Injection, Solution, Emtricitabine Oral Solution, Ketorolac Tromethamine Injection

**도구 호출**

**1~3. get_shortage 3회** (호출 순서대로)

| # | 조회 성분명 | 찾음 | 결품 상태 | 기록 수 | 상태별 건수 | 원문 |
|---|---|---|---|---|---|---|
| 1 | Calcium Chloride; Dextrose; Magnesium Chloride; Sodium Chloride; Sodium Lactate Intraperitoneal Injection, Solution | True | 단종 예정 | 18 |  | 잘림 |
| 2 | Emtricitabine Oral Solution | True | 단종 예정 | 1 | {'To Be Discontinued': 1} |  |
| 3 | Ketorolac Tromethamine Injection | True | 결품 중 | 25 |  | 잘림 |

<details><summary>성분별 기록 표</summary>

**1. Calcium Chloride; Dextrose; Magnesium Chloride; Sodium Chloride; Sodium Lactate Intraperitoneal Injection, Solution**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0941-0409-07 | To Be Discontinued | Vantive US Healthcare LLC | Solution | 2026-08-03 | 2026-08-03 | 2026-08-03 |  |  |  |
| 0941-0411-06 | To Be Discontinued | Vantive US Healthcare LLC | Solution | 2026-08-03 | 2026-08-03 | 2026-08-03 |  |  |  |
| 0941-0411-07 | To Be Discontinued | Vantive US Healthcare LLC | Solution | 2026-08-03 | 2026-08-03 | 2026-08-03 |  |  |  |
| 0941-0413-06 | To Be Discontinued | Vantive US Healthcare LLC | Solution | 2026-08-03 | 2026-08-03 | 2026-08-03 |  |  |  |
| 0941-0413-07 | To Be Discontinued | Vantive US Healthcare LLC | Solution | 2026-08-03 | 2026-08-03 | 2026-08-03 |  |  |  |

**2. Emtricitabine Oral Solution**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 61958-0602-1 | To Be Discontinued | Gilead Sciences, Inc. | Oral Solution | 2026-06-17 | 2026-06-17 | 2026-06-17 |  |  |  |

**3. Ketorolac Tromethamine Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-3793-01 | Current | Hospira, Inc., a Pfizer Company | Injection | 2018-03-26 | 2026-10-21 |  | Unavailable | Other |  |
| 0409-3795-01 | Current | Hospira, Inc., a Pfizer Company | Injection | 2018-03-26 | 2026-10-21 |  | Unavailable | Other |  |
| 0409-3796-01 | Current | Hospira, Inc., a Pfizer Company | Injection | 2018-03-26 | 2026-10-21 |  | Unavailable | Other |  |
| 25021-700-01 | Current | Gland Pharma Limited | Injection | 2018-03-23 | 2026-10-21 |  | Available |  |  |
| 25021-701-01 | Current | Gland Pharma Limited | Injection | 2018-03-23 | 2026-10-21 |  | Available |  |  |
| 25021-701-02 | Current | Gland Pharma Limited | Injection | 2018-03-23 | 2026-10-21 |  | Available |  |  |

</details>

**4. query_db**

```sql
SELECT p.generic_name, p.sku, COALESCE(SUM(l.quantity) FILTER (WHERE l.lot_status='available' AND l.expiry_date >= DATE '2026-11-01'),0) AS avail FROM products p LEFT JOIN inventory_lots l ON l.sku=p.sku WHERE p.generic_name IN ('Calcium Chloride; Dextrose; Magnesium Chloride; Sodium Chloride; Sodium Lactate Intraperitoneal Injection, Solution','Emtricitabine Oral Solution','Ketorolac Tromethamine Injection') GROUP BY p.generic_name, p.sku
```

| generic_name | sku | avail |
|---|---|---|
| Ketorolac Tromethamine Injection | SKU-018 | 8914 |
| Calcium Chloride; Dextrose; Magnesium Chloride; Sodium Chloride; Sodium Lactate Intraperitoneal Injection, Solution | SKU-085 | 1032 |
| Emtricitabine Oral Solution | SKU-009 | 3176 |

- 행 3개

**답**

> 세 성분 중 결품 중인 것은 Ketorolac Tromethamine Injection 하나입니다.
>
> - Ketorolac Tromethamine Injection: 결품 중입니다. 25건이 모두 Current 상태입니다. 가용 재고는 SKU-018 기준 8,914입니다. 가용 재고는 `available` 상태이고 유통기한이 기준일(2026-11-01) 이후인 로트만 합산했습니다.
> - Calcium Chloride; Dextrose; Magnesium Chloride; Sodium Chloride; Sodium Lactate Intraperitoneal Injection, Solution: 단종 예정이라 결품 중이 아닙니다.
> - Emtricitabine Oral Solution: 단종 예정이라 결품 중이 아닙니다.
>
> 따라서 결품 중인 성분의 가용 재고 합계는 8,914입니다.
>
> 최종 답: 8914

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H22

**질문**

> Bumetanide Injection 성분의 결품 상태와 해당 품목의 가용 재고 합계를 알려줘. (최종 답: 상태, 숫자)

**도구 호출**

**1. get_shortage** 성분명 `Bumetanide Injection`

- 찾음: True, 결품 상태: **해소됨**, 기록 수: 12

<details><summary>기록 표</summary>

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0641-6007-10 | Resolved | Hikma Pharmaceuticals USA, Inc. | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 0641-6008-10 | Resolved | Hikma Pharmaceuticals USA, Inc. | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 25021-321-04 | Resolved | Sagent Pharmaceuticals | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 25021-321-10 | Resolved | Sagent Pharmaceuticals | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 65219-570-04 | Resolved | Fresenius Kabi USA, LLC | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |
| 65219-572-10 | Resolved | Fresenius Kabi USA, LLC | Injection | 2018-01-31 | 2026-09-30 |  |  |  | Available |

</details>

- (원문이 2,000자에서 잘려 있음. 에이전트도 잘린 결과를 봄. 잘린 뒤쪽 기록은 표에 없음)

**2. query_db**

```sql
SELECT p.sku, COALESCE(SUM(l.quantity) FILTER (WHERE l.lot_status='available' AND l.expiry_date >= DATE '2026-11-01'),0) AS avail FROM products p LEFT JOIN inventory_lots l ON l.sku=p.sku WHERE p.generic_name='Bumetanide Injection' GROUP BY p.sku
```

| sku | avail |
|---|---|
| SKU-037 | 25753 |

- 행 1개

**답**

> Bumetanide Injection은 openFDA 스냅샷(2026-11-02)에서 기록 12건이 모두 Resolved입니다. 그래서 성분 단위 판정은 "해소됨"입니다.
>
> 이 성분의 SKU는 SKU-037 하나입니다. 기준일 2026-11-01에 `lot_status`가 available이고 만료일이 기준일 이후인 로트의 수량을 합하면 25,753입니다.
>
> 최종 답: 해소됨, 25753

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H23

**질문**

> 사내에서 생긴 부적합 건의 개선 계획은 누가 결재해야 인정돼요?

**도구 호출**

**1. search_sop** 검색어 `부적합 개선 계획 결재 승인 권한`

- **SOP-20-8** 부적합 보고와 시정조치 > 재발 방지와 종결: 효과 확인에서 재발이 없으면 품질보증팀장이 부적합 건을 종결한다. 종결 전에 교육 자료와 작업 지침을 개정하고, 같은 유형이 연 3회 이상 발생하면 공정 개선 과제로 등록한다.
- **SOP-20-1** 부적합 보고와 시정조치 > 부적합 발견 즉시 보고: 부적합을 발견한 직원은 발견 즉시 현장 팀장에게 구두로 알리고, 같은 근무일 안에 부적합 보고서를 작성해 제출한다. 보고자가 원인을 추정하거나 조치를 임의로 진행해서는 안 된다.
- **SOP-16-5** 재고 실사와 조정 > 조정 승인 권한: 차이 금액이 50만 원 미만이면 재고관리팀장이 조정을 승인한다. 50만 원 이상이면 물류센터장이 추가로 승인해야 하며, 승인 전에는 전산 재고를 수정하지 않는다.

**2. search_sop** 검색어 `시정조치 계획 승인 품질보증팀장 부적합`

- **SOP-20-5** 부적합 보고와 시정조치 > 시정조치 계획 승인: 시정조치 계획은 담당 부서장이 작성하고 품질보증팀장이 승인한다. 승인 없이 시작한 조치는 유효한 시정조치로 인정하지 않는다.
- **SOP-20-6** 부적합 보고와 시정조치 > 시정조치 이행 기한: 시정조치는 승인일부터 경미 등급 30일, 중대 등급 20일, 치명 등급 10일 안에 완료한다. 기한 연장은 1회에 한해 최대 7일까지 가능하며 품질보증팀장이 승인한다.
- **SOP-20-7** 부적합 보고와 시정조치 > 시정조치 효과 확인: 시정조치를 마치면 품질팀이 90일간 같은 유형의 부적합이 다시 발생하는지 점검한다. 같은 유형이 한 번이라도 재발하면 해당 조치는 효과 없음으로 판정하고 계획을 다시 세운다.

**3. search_sop** 검색어 `시정조치 계획서 작성 및 승인`

- **SOP-20-5** 부적합 보고와 시정조치 > 시정조치 계획 승인: 시정조치 계획은 담당 부서장이 작성하고 품질보증팀장이 승인한다. 승인 없이 시작한 조치는 유효한 시정조치로 인정하지 않는다.
- **SOP-18-6** 공급사 감사와 승인 > 지적 사항 시정조치 기한: 공급사는 보고서를 받은 날부터 중대 지적은 7일, 주요 지적은 30일, 경미 지적은 90일 안에 시정조치 계획서를 제출한다. 기한 연장은 QA 책임자만 1회에 한해 승인할 수 있다.
- **SOP-18-7** 공급사 감사와 승인 > 시정조치 이행 확인: QA 담당자는 시정조치 계획서의 이행 증빙을 받아 검토하고, 중대 지적은 필요하면 재감사로 확인한다. 같은 주요 지적이 연속 2회 감사에서 반복되면 해당 공급사의 위험 등급을 한 단계 올린다.

**답**

> 사내 부적합 건의 시정조치(개선) 계획은 담당 부서장이 작성하고 **품질보증팀장**이 승인해야 합니다. 승인 없이 시작한 조치는 유효한 시정조치로 인정되지 않습니다(SOP-20-5).
>
> 최종 답: SOP-20-5

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H24

**질문**

> 미입고 발주가 있는 SKU 가운데, 가용 재고에 그 SKU의 미입고 발주 수량을 모두 더해도 안전재고보다 적은 SKU를 모두 알려줘.

**도구 호출**

**1. query_db**

```sql
WITH po AS (SELECT sku, SUM(quantity) q FROM purchase_orders WHERE received_date IS NULL AND status='open' GROUP BY sku), inv AS (SELECT sku, SUM(quantity) a FROM inventory_lots WHERE lot_status='available' AND expiry_date >= DATE '2026-11-01' GROUP BY sku) SELECT p.sku, p.safety_stock, COALESCE(inv.a,0) avail, po.q open_qty, COALESCE(inv.a,0)+po.q total FROM po JOIN products p ON p.sku=po.sku LEFT JOIN inv ON inv.sku=po.sku WHERE COALESCE(inv.a,0)+po.q < p.safety_stock ORDER BY p.sku
```

| sku | safety_stock | avail | open_qty | total |
|---|---|---|---|---|
| SKU-053 | 800 | 0 | 700 | 700 |

- 행 1개

**2. query_db**

```sql
SELECT status, (received_date IS NULL) AS null_recv, COUNT(*) FROM purchase_orders GROUP BY 1,2
```

| status | null_recv | count |
|---|---|---|
| received | False | 1095 |
| open | True | 56 |

- 행 2개

**답**

> 미입고 발주가 있는 SKU 중 해당 조건에 맞는 것은 SKU-053 하나입니다.
>
> - 가용 재고: 0. 가용 재고는 `available` 상태이고 만료일이 2026-11-01 이후인 로트만 더한 값입니다.
> - 미입고 발주 수량 합계: 700
> - 합계: 0 + 700 = 700. 안전재고 800보다 적습니다.
>
> 미입고 발주는 `received_date`가 NULL이고 `status='open'`인 56건입니다. 두 조건이 일치하는지 확인했습니다.
>
> 최종 답: SKU-053

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H25

**질문**

> 결품 중인 품목의 영업 출고는 어떻게 제한해?

**도구 호출**

**1. search_sop** 검색어 `결품 품목 영업 출고 제한`

- **SOP-07-2** 결품 대응 > 결품 품목 재고 보호: 결품 중인 품목은 영업 출고를 안전재고 수량 아래로 내리지 않도록 제한한다. 제한 해제는 구매팀장이 결정한다.
- **SOP-17-8** 비상 재고와 재난 대응 > 발동 중 출고량 제한: 발동 중에는 거래처당 1회 출고량을 해당 거래처 최근 3개월 월평균 주문량의 50% 이내로 제한한다. 제한을 넘는 요청은 품질책임자가 사유를 확인한 뒤 예외로 허용한다.
- **SOP-13-4** 샘플과 견본 관리 > 영업 견본 출고 승인: 영업 견본 출고는 영업 담당자의 신청서를 영업팀장이 승인해야 가능하다. 1회 출고는 품목당 최대 10개이며, 같은 거래처에는 월 2회까지만 제공한다.

**답**

> SOP-07-2(결품 대응 – 결품 품목 재고 보호)를 근거로 답합니다.
>
> - 결품 중인 품목은 영업 출고 때문에 재고가 안전재고 수량 아래로 내려가지 않도록 제한합니다.
> - 이 제한을 해제할지는 구매팀장이 결정합니다.
>
> 참고로 SOP-17-8은 비상 재고·재난 대응이 발동 중일 때 적용하는 거래처별 출고량 제한입니다. SOP-25-2는 영업 견본 출고 승인 규정입니다. 둘 다 결품 품목의 출고 제한과는 다른 상황에 적용됩니다.
>
> 최종 답: SOP-07-2

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H26

**질문**

> 보관 기간 끝난 보존 시료나 못 쓰게 된 홍보용 견본을 버릴 때 최종 결재자는 누구고 승인 후 며칠 안에 처리해요?

**도구 호출**

**1. search_sop** 검색어 `보존 시료 홍보용 견본 폐기 최종 결재자 승인 후 처리 기한`

- **SOP-13-9** 샘플과 견본 관리 > 샘플과 견본의 폐기 승인: 보관 샘플의 보관 기간이 끝나거나 영업 견본이 폐기 대상이 되면 품질보증 담당자가 폐기 목록을 작성하고 물류센터장이 승인한다. 승인 후 14일 안에 폐기하고 폐기 사실을 대장에 남긴다.
- **SOP-13-8** 샘플과 견본 관리 > 유통기한 임박 견본의 소진: 영업 견본은 유통기한이 180일 미만으로 남으면 신규 출고 대상에서 제외한다. 남은 견본은 영업팀장 확인을 거쳐 내부 교육용으로 전환하거나 폐기한다.
- **SOP-23-8** 불출 예외 승인 > 예외 불출 기록 보존: 신청서, 영향 평가서, 승인 서명, 출고 내역은 한 건으로 묶어 5년간 보존한다. 승인 후 24시간 이내에 예외 불출 대장에 등록해야 한다.

**답**

> SOP-13-9에 따르면 폐기 목록은 품질보증 담당자가 작성하고, 최종 승인은 **물류센터장**이 합니다. 승인 후 **14일 안에** 폐기하고, 폐기 사실을 대장에 남겨야 합니다.
>
> 최종 답: SOP-13-9

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H27

**질문**

> Pacific Asia 시장 주문 중 지연 배송(late_delivery) 비율(%)은? 소수 첫째 자리까지.

**도구 호출**

**1. query_db**

```sql
select market, count(*) n, count(distinct order_id) orders, sum(case when late_delivery in (1) then 1 else 0 end) late1, min(late_delivery::text), max(late_delivery::text) from sales_orders group by market
```

```text
오류(DB): operator does not exist: boolean = integer
```

**2. query_db**

```sql
select market, count(*) n, count(distinct order_id) orders, sum(case when late_delivery then 1 else 0 end) late, round(100.0*sum(case when late_delivery then 1 else 0 end)/count(*),3) pct from sales_orders group by market
```

| market | n | orders | late | pct |
|---|---|---|---|---|
| Africa | 11614 | 3854 | 6340 | 54.589 |
| Europe | 50252 | 18561 | 27743 | 55.208 |
| LATAM | 51594 | 17181 | 28044 | 54.355 |
| Pacific Asia | 41260 | 17577 | 22712 | 55.046 |
| USCA | 25799 | 8579 | 14138 | 54.801 |

- 행 5개

**답**

> Pacific Asia 시장의 sales_orders 41,260행 중 late_delivery=true는 24,302행이고, 비율은 55.046%입니다. 이 표의 한 행은 주문 품목(order_item) 하나입니다. 그래서 비율은 order_id 기준이 아니라 품목 행 기준으로 계산했습니다.
>
> 최종 답: 55.0

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H28

**질문**

> 재부착 끝나고 확인하다가 딱 한 장만 유효기간이 다르게 붙어 있으면 그 장만 고치면 되나요?

**도구 호출**

**1. search_sop** 검색어 `재라벨 부착 후 확인 시 유효기간이 다르게 붙은 라벨 한 장 정정`

- **SOP-14-5** 라벨링과 재라벨 > 재라벨 후 전수 확인: 재라벨을 마치면 작업자와 다른 검증자가 라벨 부착 수량을 전수 확인한다. 로트번호와 유통기한이 원본 정보와 하나라도 다르면 해당 로트의 재라벨 결과를 모두 무효로 하고 작업을 다시 한다.
- **SOP-14-4** 라벨링과 재라벨 > 재라벨 작업 구역과 인원: 재라벨은 다른 제품이 없는 전용 작업대에서 한다. 한 작업대에서는 한 번에 1개 로트만 처리하며, 작업자와 별도로 검증자 1명이 입회한다.
- **SOP-14-3** 라벨링과 재라벨 > 재라벨 작업 승인: 재라벨은 QA 팀장의 서면 승인을 받은 뒤에만 시작한다. 중대 불일치는 여기에 물류센터장의 공동 승인이 추가로 필요하다.

**답**

> 한 장만 고치면 되는 게 아닙니다. SOP-14-5에 따르면 재라벨을 마친 뒤에는 작업자와 다른 검증자가 라벨 부착 수량을 전수 확인합니다. 이때 로트번호나 유통기한이 원본 정보와 하나라도 다르면 해당 로트의 재라벨 결과를 모두 무효로 처리하고 작업을 처음부터 다시 합니다.
>
> 최종 답: SOP-14-5

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H29

**질문**

> 캐비닛에 있는 안 쓴 라벨 수량은 얼마마다 세고, 몇 장 차이부터 원인을 따져요?

**도구 호출**

**1. search_sop** 검색어 `캐비닛 미사용 라벨 수량 확인 주기 및 차이 발생 시 원인 조사`

- **SOP-14-6** 라벨링과 재라벨 > 라벨 재고 관리: 미사용 라벨은 잠금 캐비닛에 보관하며 출납은 라벨 관리 대장에 기록한다. 재고 실사는 매월 1회 하고, 대장과 실물의 차이가 1장이라도 있으면 원인을 조사한다.
- **SOP-16-6** 재고 실사와 조정 > 차이 원인 조사 기한: 허용 범위를 넘은 차이는 발견 후 3영업일 이내에 입출고 전표, 이동 기록, 파손 및 반품 내역을 대조해 원인을 조사한다. 결과는 조사 보고서로 작성해 재고관리팀장에게 제출한다.
- **SOP-01-2** 입고 검수 > 입고 시 외관·수량 검사: 포장 파손, 라벨 불일치, 수량 차이를 확인한다. 수량 차이가 발주 수량의 2%를 넘으면 입고를 보류하고 공급사에 재확인을 요청한다.

**답**

> 미사용 라벨은 매월 1회 실사하고, 대장과 실물이 1장만 달라도 원인을 조사합니다(SOP-14-6).
>
> 최종 답: SOP-14-6

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H30

**질문**

> 약 쓰고 생긴 문제인지 포장 쪽 문제인지 헷갈리는 제보는 어떤 유형으로 받아야 해?

**도구 호출**

**1. search_sop** 검색어 `약 사용 후 문제인지 포장 문제인지 불분명한 제보 접수 유형 분류`

- **SOP-24-1** 이상 정보 접수와 전달 > 이상 정보의 접수 대상 구분: 품질 불만은 제품의 외관, 포장, 성상, 표시 사항에 관한 문제 제기이고, 이상 반응은 제품 사용 뒤 나타난 건강상 문제 제기다. 어느 쪽인지 불분명하면 이상 반응으로 먼저 분류해 접수한다.
- **SOP-19-1** 변경 관리 > 변경 통보 접수 대상: 제조사, 제조 장소, 포장 사양이 바뀐다는 통보는 모두 변경 관리 대상으로 접수한다. 구두나 전화로 받은 통보는 접수하지 않고, 서면 또는 전자문서로 다시 받아야 한다.
- **SOP-24-2** 이상 정보 접수와 전달 > 접수 창구와 기록 항목: 이상 정보는 고객지원 창구, 영업 담당자, 출고처 연락을 통해 접수하며, 접수자는 로트 번호, 출고처, 제보자 연락처, 발생 일시를 반드시 기록한다. 네 항목 중 하나라도 비면 접수자가 제보자에게 1회 이상 재확인한다.

**2. search_sop** 검색어 `품질 불만 이상사례 제보 접수 분류 기준`

- **SOP-24-4** 이상 정보 접수와 전달 > 품질 불만의 전달 기한: 품질 불만은 접수 후 영업일 기준 2일 안에 품질보증팀에 전달한다. 같은 로트에서 3건 이상 접수되면 건별 기한과 상관없이 당일 전달한다.
- **SOP-24-1** 이상 정보 접수와 전달 > 이상 정보의 접수 대상 구분: 품질 불만은 제품의 외관, 포장, 성상, 표시 사항에 관한 문제 제기이고, 이상 반응은 제품 사용 뒤 나타난 건강상 문제 제기다. 어느 쪽인지 불분명하면 이상 반응으로 먼저 분류해 접수한다.
- **SOP-20-2** 부적합 보고와 시정조치 > 부적합 등급 분류 기준: 품질팀 담당자는 보고서 접수 후 2영업일 안에 부적합을 경미, 중대, 치명 세 등급으로 분류한다. 환자 안전이나 제품 품질에 직접 영향을 줄 수 있으면 치명으로 분류한다.

**답**

> SOP-24-1에 따르면 품질 불만은 제품의 외관, 포장, 성상, 표시 사항에 관한 문제 제기입니다. 이상 반응은 제품을 사용한 뒤 나타난 건강상 문제 제기입니다. 사용 후 문제인지 포장 문제인지 불분명하면 **이상 반응으로 먼저 분류해 접수**합니다.
>
> 접수할 때는 SOP-24-2에 따라 로트 번호, 출고처, 제보자 연락처, 발생 일시를 반드시 기록해야 합니다. 네 항목 중 하나라도 비어 있으면 제보자에게 1회 이상 재확인합니다.
>
> 최종 답: SOP-24-1

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H31

**질문**

> 외부 창고 계약이 끝나면 거기 있던 물건은 며칠 안에 다 가져와야 하고, 다 가져온 건 누가 승인해요?

**도구 호출**

**1. search_sop** 검색어 `외부 창고 계약 종료 시 재고 회수 기한 및 승인자`

- **SOP-15-9** 외주 보관 관리 > 위탁 보관 종료 시 재고 인수: 계약이 끝나면 위탁 창고의 재고를 전수 확인한 뒤 30일 이내에 모두 인수한다. 인수 완료는 물류센터장이 승인하고, 승인 전에는 위탁 창고 출입 권한을 해지하지 않는다.
- **SOP-09-1** 폐기 > 폐기 대상과 승인: 유통기한이 지난 로트, 격리 기간 상한을 넘긴 로트, 회수 대상 중 반품이 불가능한 로트는 폐기 대상이다. 폐기는 QA 책임자와 재고 책임자의 공동 승인이 필요하다.
- **SOP-15-1** 외주 보관 관리 > 위탁 보관 계약 체결 전 사전 점검: 외부 물류 창고(3PL)와 계약하기 전에 품질보증팀이 현장 실사를 하고 보관 설비와 인력 자격을 점검한다. 실사 결과는 품질보증 책임자가 승인해야 계약 절차를 진행할 수 있다.

**2. search_sop** 검색어 `third-party warehouse contract termination inventory transfer deadline approval`

- **SOP-03-2** 유통기한 관리 > 유통기한 임박 로트 처리: 유통기한이 90일 이내로 남은 로트는 임박 로트로 분류해 주간 임박 목록에 올린다. 30일 이내로 남은 로트는 신규 출고를 중단하고 QA 승인 후 우선 소진하거나 폐기를 검토한다.
- **SOP-08-2** 공급사 납기 지연 대응 > 반복 지연 공급사 관리: 최근 6개월 발주 중 3건 이상 지연된 공급사는 관리 대상으로 지정하고 분기마다 구매팀이 평가한다.
- **SOP-08-1** 공급사 납기 지연 대응 > 납기 지연 통보: 예상 입고일보다 7일 이상 늦어질 것으로 확인되면 구매 담당자는 공급사에서 서면 사유와 새 입고 예정일을 받는다.

**답**

> 위탁 창고 계약이 끝나면 재고를 전수 확인한 뒤 30일 이내에 전부 인수해야 합니다. 인수 완료는 물류센터장이 승인합니다. 승인 전에는 위탁 창고 출입 권한을 해지하지 않습니다. (SOP-15-9)
>
> 최종 답: SOP-15-9

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H32

**질문**

> 현장 실사까지 끝낸 새 공급사는 처음 승인이 나면 얼마 동안 유효해?

**도구 호출**

**1. search_sop** 검색어 `신규 공급사 승인 유효기간 현장 실사 최초 승인`

- **SOP-18-3** 공급사 감사와 승인 > 현장 감사 후 최초 승인: 서류 심사를 통과한 공급사는 QA 감사원이 현장 감사를 한 뒤 QA 책임자가 최초 승인 여부를 결정한다. 최초 승인은 1년간 유효한 조건부 승인으로 부여한다.
- **SOP-18-1** 공급사 감사와 승인 > 신규 공급사 승인 신청 서류: 신규 공급사를 승인하려면 구매 담당자가 제조·유통 허가 사본, 품질협약서 초안, 최근 2년간 품질 감사 결과 요약서를 갖춰 신청한다. 서류가 하나라도 빠지면 접수하지 않는다.
- **SOP-18-2** 공급사 감사와 승인 > 신규 공급사 서류 심사: QA 담당자는 신청 서류를 접수한 날부터 10영업일 안에 심사를 마치고 결과를 구매 담당자에게 알린다. 허가 사본의 유효기간이 6개월 미만이면 갱신본을 다시 받는다.

**답**

> 현장 감사를 마친 새 공급사의 최초 승인은 **1년간 유효한 조건부 승인**이다. QA 감사원이 현장 감사를 하고, QA 책임자가 최초 승인 여부를 결정한다(SOP-18-3).
>
> 최종 답: SOP-18-3

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H33

**질문**

> 2026-12-31까지(그날 포함) 유통기한이 끝나는 가용 로트를 가진 SKU 가운데 외부 결품 상태가 '단종 예정'이거나 '기록 없음'인 SKU를 모두 알려줘. (최종 답: SKU 목록)

**도구 호출**

**1. query_db**

```sql
SELECT DISTINCT p.sku, p.generic_name FROM inventory_lots l JOIN products p ON p.sku=l.sku WHERE l.lot_status='available' AND l.expiry_date >= DATE '2026-11-01' AND l.expiry_date <= DATE '2026-12-31' ORDER BY p.sku
```

| sku | generic_name |
|---|---|
| SKU-003 | Methylprednisolone Acetate Injection |
| SKU-006 | Sterile Water Injection |
| SKU-007 | Valproate Sodium Injection |
| SKU-012 | Dobutamine Hydrochloride Injection |
| SKU-017 | Sertraline Hydrochloride Tablet |
| SKU-019 | Penicillin G Benzathine Injection |
| SKU-024 | Peritoneal Dialysis Solution |
| SKU-025 | Midazolam Hydrochloride Injection |
| SKU-026 | Piperacillin and Tazobactam Injection |
| SKU-031 | Conivaptan Hydrochloride Injection |
| SKU-042 | Methotrexate Sodium Injection |
| SKU-049 | Dextrose Monohydrate 10% Injection |
| SKU-055 | Sodium Bicarbonate Injection |
| SKU-056 | Hydroxychloroquine Sulfate Tablet |
| SKU-060 | Dopamine Hydrochloride Injection |
| SKU-068 | Carboplatin Injection |
| SKU-078 | Cefotaxime Sodium Powder, for Solution |
| SKU-081 | Escitalopram Tablet |
| SKU-087 | Simvastatin Tablet |

- 행 19개

**2~20. get_shortage 19회** (호출 순서대로)

| # | 조회 성분명 | 찾음 | 결품 상태 | 기록 수 | 상태별 건수 | 원문 |
|---|---|---|---|---|---|---|
| 2 | Methylprednisolone Acetate Injection | True | 결품 중 | 23 |  | 잘림 |
| 3 | Sterile Water Injection | True | 결품 중 | 13 |  | 잘림 |
| 4 | Valproate Sodium Injection | True | 결품 중 | 2 | {'Current': 2} |  |
| 5 | Dobutamine Hydrochloride Injection | True | 결품 중 | 10 |  | 잘림 |
| 6 | Sertraline Hydrochloride Tablet | False | 기록 없음 | 0 |  |  |
| 7 | Penicillin G Benzathine Injection | True | 결품 중 | 4 | {'Current': 4} |  |
| 8 | Peritoneal Dialysis Solution | True | 단종 예정 | 6 |  | 잘림 |
| 9 | Midazolam Hydrochloride Injection | True | 결품 중 | 30 |  | 잘림 |
| 10 | Piperacillin and Tazobactam Injection | True | 단종 예정 | 1 | {'To Be Discontinued': 1} |  |
| 11 | Conivaptan Hydrochloride Injection | True | 결품 중 | 1 | {'Current': 1} |  |
| 12 | Methotrexate Sodium Injection | True | 결품 중 | 15 |  | 잘림 |
| 13 | Dextrose Monohydrate 10% Injection | True | 결품 중 | 13 |  | 잘림 |
| 14 | Sodium Bicarbonate Injection | True | 결품 중 | 15 |  | 잘림 |
| 15 | Hydroxychloroquine Sulfate Tablet | True | 단종 예정 | 1 | {'To Be Discontinued': 1} |  |
| 16 | Dopamine Hydrochloride Injection | True | 결품 중 | 11 |  | 잘림 |
| 17 | Carboplatin Injection | True | 결품 중 | 35 |  | 잘림 |
| 18 | Cefotaxime Sodium Powder, for Solution | True | 결품 중 | 6 |  | 잘림 |
| 19 | Escitalopram Tablet | False | 기록 없음 | 0 |  |  |
| 20 | Simvastatin Tablet | False | 기록 없음 | 0 |  |  |

<details><summary>성분별 기록 표</summary>

**2. Methylprednisolone Acetate Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0009-0274-01 | Current | Pfizer Inc. | Injection | 2021-12-15 | 2026-10-21 |  | Available |  |  |
| 0009-0280-02 | Current | Pfizer Inc. | Injection | 2021-12-15 | 2026-10-21 |  | Unavailable | Demand increase for the drug |  |
| 0009-0280-03 | Current | Pfizer Inc. | Injection | 2021-12-15 | 2026-10-21 |  | Limited Availability | Other |  |
| 0009-0280-51 | Current | Pfizer Inc. | Injection | 2021-12-15 | 2026-10-21 |  | Limited Availability | Demand increase for the drug |  |
| 0009-0280-52 | Current | Pfizer Inc. | Injection | 2021-12-15 | 2026-10-21 |  | Available |  |  |
| 0009-0306-02 | Current | Pfizer Inc. | Injection | 2021-12-15 | 2026-10-21 |  | Available |  |  |

**3. Sterile Water Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-0024-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |
| 0409-3977-03 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-12-03 | 2026-10-29 |  | Available |  |  |
| 0409-4887-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |
| 0409-4887-20 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |
| 0409-4887-50 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |
| 0409-4887-99 | Current | Hospira, Inc., a Pfizer Company | Injection | 2021-11-23 | 2026-10-29 |  | Available |  |  |

**4. Valproate Sodium Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 63323-494-05 | Current | Fresenius Kabi USA, LLC | Injection | 2020-12-30 | 2026-10-15 |  | Unavailable | Demand increase for the drug |  |
| 0143-9785-10 | Current | Hikma Pharmaceuticals USA, Inc. | Injection | 2020-12-30 | 2026-10-14 |  | Available |  |  |

**5. Dobutamine Hydrochloride Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-0025-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-0151-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-1100-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-2344-01 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-2344-02 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-2344-88 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Unavailable | Other |  |

**7. Penicillin G Benzathine Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 60793-700-10 | Current | Pfizer Inc. | Injection | 2023-04-26 | 2026-10-21 |  | Unavailable | Other |  |
| 60793-701-10 | Current | Pfizer Inc. | Injection | 2023-04-26 | 2026-10-21 |  | Limited Availability | Other |  |
| 60793-702-10 | Current | Pfizer Inc. | Injection | 2023-04-26 | 2026-10-21 |  | Limited Availability | Other |  |
| 84383-110-01 | Current | Laboratorios Atral | Injection | 2023-04-26 | 2026-09-15 |  | Available |  |  |

**8. Peritoneal Dialysis Solution**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 46163-206-92 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |
| 46163-212-92 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |
| 46163-212-94 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |
| 49230-206-94 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |
| 49230-209-92 | To Be Discontinued | Fresenius Medical Care North America | Solution | 2026-03-10 | 2026-03-10 | 2026-03-10 |  |  |  |

**9. Midazolam Hydrochloride Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-0001-25 | Current | Hospira, Inc., a Pfizer Company | Injection | 2020-04-02 | 2026-10-29 |  | Limited Availability | Demand increase for the drug |  |
| 0409-2305-05 | Current | Hospira, Inc., a Pfizer Company | Injection | 2020-04-02 | 2026-10-29 |  | Limited Availability | Demand increase for the drug |  |
| 0409-2305-17 | Current | Hospira, Inc., a Pfizer Company | Injection | 2020-04-02 | 2026-10-29 |  | Limited Availability | Demand increase for the drug |  |
| 0409-2305-50 | Current | Hospira, Inc., a Pfizer Company | Injection | 2020-04-02 | 2026-10-29 |  | Available |  |  |
| 0409-2308-01 | Current | Hospira, Inc., a Pfizer Company | Injection | 2020-04-02 | 2026-10-29 |  | Unavailable | Demand increase for the drug |  |

**10. Piperacillin and Tazobactam Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 65219-434-20 | To Be Discontinued | Fresenius Kabi USA, LLC | Injection | 2026-01-20 | 2026-01-20 | 2026-01-20 |  |  |  |

**11. Conivaptan Hydrochloride Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 66220-160-10 | Current | Cumberland Pharmaceuticals Inc. | Injection | 2022-03-14 | 2026-10-15 |  | Unavailable | Delay in shipping of the drug |  |

**12. Methotrexate Sodium Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 61703-124-40 | Current | Hospira, Inc., a Pfizer Company | Injection | 2023-03-13 | 2026-10-29 |  | Available |  |  |
| 61703-161-05 | Current | Hospira, Inc., a Pfizer Company | Injection | 2023-03-13 | 2026-10-29 |  | Available |  |  |
| 61703-350-10 | Current | Hospira, Inc., a Pfizer Company | Injection | 2023-03-13 | 2026-10-29 |  | Available |  |  |
| 61703-350-38 | Current | Hospira, Inc., a Pfizer Company | Injection | 2023-03-13 | 2026-10-29 |  | Available |  |  |
| 61703-408-25 | Current | Hospira, Inc., a Pfizer Company | Injection | 2023-03-13 | 2026-10-29 |  | Available |  |  |
| 61703-408-41 | Current | Hospira, Inc., a Pfizer Company | Injection | 2023-03-13 | 2026-10-29 |  | Available |  |  |

**13. Dextrose Monohydrate 10% Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0264-7520-00 | Current | B. Braun Medical Inc. | Injection | 2022-03-01 | 2026-10-19 |  | Available |  |  |
| 0264-7520-10 | Current | B. Braun Medical Inc. | Injection | 2022-03-01 | 2026-10-19 |  | Available |  |  |
| 0264-7520-20 | Current | B. Braun Medical Inc. | Injection | 2022-03-01 | 2026-10-19 |  | Available |  |  |
| 0338-0023-02 | Current | Baxter Healthcare | Injection | 2022-03-01 | 2026-10-16 |  | Available |  |  |
| 0338-0023-03 | Current | Baxter Healthcare | Injection | 2022-03-01 | 2026-10-16 |  | Available |  |  |
| 0338-0023-04 | Current | Baxter Healthcare | Injection | 2022-03-01 | 2026-10-16 |  | Available |  |  |

**14. Sodium Bicarbonate Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-5555-01 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-03-01 | 2026-10-21 |  | Limited Supply Available. Next Delivery and Estimated Recovery: June 2027 | Other |  |
| 0409-5555-02 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-03-01 | 2026-10-21 |  | Limited Availability | Demand increase for the drug |  |
| 0409-6625-14 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-03-01 | 2026-10-21 |  | Available |  |  |
| 0409-6625-35 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-03-01 | 2026-10-21 |  | Unavailable | Other |  |
| 76329-3352-1 | Current | Amphastar Pharmaceuticals, Inc. | Injection | 2017-03-01 | 2026-10-16 |  | Limited Availability | Demand increase for the drug |  |

**15. Hydroxychloroquine Sulfate Tablet**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0093-2401-01 | To Be Discontinued | Teva Pharmaceuticals USA, Inc. | Tablet | 2026-01-05 | 2026-01-05 | 2026-01-05 |  |  |  |

**16. Dopamine Hydrochloride Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0409-0042-12 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-1858-12 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-5820-01 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Available |  |  |
| 0409-7809-24 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Unavailable | Other |  |
| 0409-9104-20 | Current | Hospira, Inc., a Pfizer Company | Injection | 2017-11-06 | 2026-10-21 |  | Limited Availability | Other |  |
| 0338-1005-02 | Current | Baxter Healthcare | Injection | 2017-11-06 | 2026-10-16 |  | Available |  |  |

**17. Carboplatin Injection**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 54288-164-01 | Current | Gland Pharma Limited | Injection | 2023-04-28 | 2026-10-21 |  | Unavailable | Discontinuation of the manufacture of the drug |  |
| 54288-165-01 | Current | Gland Pharma Limited | Injection | 2023-04-28 | 2026-10-21 |  | Available |  |  |
| 54288-166-01 | Current | Gland Pharma Limited | Injection | 2023-04-28 | 2026-10-21 |  | Limited Availability | Demand increase for the drug |  |
| 54288-167-01 | Current | Gland Pharma Limited | Injection | 2023-04-28 | 2026-10-21 |  | Limited Availability | Demand increase for the drug |  |
| 61703-150-05 | Current | Hospira, Inc., a Pfizer Company | Injection | 2023-04-28 | 2026-10-21 |  | Unavailable | Other |  |

**18. Cefotaxime Sodium Powder, for Solution**

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 0143-9930-10 | Current | Hikma Pharmaceuticals USA, Inc. | Powder, For Solution | 2015-02-17 | 2026-10-14 |  | Unavailable | Demand increase for the drug |  |
| 0143-9931-25 | Current | Hikma Pharmaceuticals USA, Inc. | Powder, For Solution | 2015-02-17 | 2026-10-14 |  | Unavailable | Demand increase for the drug |  |
| 0143-9933-25 | Current | Hikma Pharmaceuticals USA, Inc. | Powder, For Solution | 2015-02-17 | 2026-10-14 |  | Unavailable | Demand increase for the drug |  |
| 0143-9935-01 | Current | Hikma Pharmaceuticals USA, Inc. | Powder, For Solution | 2015-02-17 | 2026-10-14 |  | Unavailable | Demand increase for the drug |  |
| 21586-011-02 | Current | SteriMax, Inc. | Powder, For Solution | 2015-02-17 | 2026-06-15 |  | Available |  |  |

</details>

**답**

> 가용 로트(`lot_status='available'`)의 유통기한이 2026-11-01 이상 2026-12-31 이하인 SKU는 19개였습니다. 각 SKU의 성분명으로 외부 결품 상태를 조회했습니다.
>
> - **단종 예정:** SKU-024(Peritoneal Dialysis Solution), SKU-026(Piperacillin and Tazobactam Injection), SKU-056(Hydroxychloroquine Sulfate Tablet)
> - **기록 없음:** SKU-017(Sertraline Hydrochloride Tablet), SKU-081(Escitalopram Tablet), SKU-087(Simvastatin Tablet)
> - **결품 중:** 나머지 13개 SKU는 모두 결품 중이라 제외했습니다.
>   - SKU-003, 006, 007, 012, 019, 025, 031, 042, 049, 055, 060, 068, 078
>   - SKU-055와 SKU-085은 Current 기록과 To Be Discontinued 기록이 섞여 있습니다. 성분 단위 판정은 Current가 하나라도 있으면 결품 중이므로 결품 중으로 봤습니다.
>
> 최종 답: SKU-017, SKU-024, SKU-026, SKU-056, SKU-081, SKU-087

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H34

**질문**

> 냉장약을 반품받았는데 돌아오는 길에 적정 온도를 벗어난 시간이 합쳐서 얼마를 넘으면 재입고가 안 되나요?

**도구 호출**

**1. search_sop** 검색어 `냉장 의약품 반품 온도 이탈 시간 재입고 불가`

- **SOP-12-4** 반품 처리 > 냉장 제품 반품의 온도 조건: 냉장 제품은 반품 수송 중 2~8℃ 범위를 지킨 기록이 있어야 재입고를 검토한다. 이 범위를 벗어난 시간이 합계 30분을 넘으면 재입고하지 않고 폐기 검토로 넘긴다.
- **SOP-11-4** 운송과 콜드체인 > 냉장 운송 포장 사양: 냉장 운송 포장은 외부 기온 35도 조건에서 48시간 동안 내부 온도 2~8도를 유지하는 것으로 검증된 규격만 쓴다. 냉매는 포장 직전 정해진 조건에서 준비하며, 약품이 냉매에 직접 닿지 않도록 완충재로 분리한다.
- **SOP-12-2** 반품 처리 > 반품 수령과 임시 보관: 반품 화물은 수령 즉시 개봉하지 않고 반품 전용 구역에 둔다. 수령 담당자는 4시간 안에 포장 상태와 수송 중 온도 기록을 확인해 접수대장에 기록한다.

**답**

> SOP-12-4 기준으로, 반품 수송 중 2~8℃ 범위를 벗어난 시간이 합계 30분을 넘으면 재입고하지 않습니다. 이 경우 폐기 검토로 넘깁니다. 30분 이하이고 2~8℃를 지킨 기록이 있으면 재입고를 검토할 수 있습니다.
>
> 최종 답: SOP-12-4

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H35

**질문**

> 재고조사 끝나고 수량 차이를 전산에서 맞출 때 금액이 크면 누구 결재까지 받아야 하나요?

**도구 호출**

**1. search_sop** 검색어 `재고 실사 후 수량 차이 전산 조정 금액 결재 승인`

- **SOP-16-5** 재고 실사와 조정 > 조정 승인 권한: 차이 금액이 50만 원 미만이면 재고관리팀장이 조정을 승인한다. 50만 원 이상이면 물류센터장이 추가로 승인해야 하며, 승인 전에는 전산 재고를 수정하지 않는다.
- **SOP-01-2** 입고 검수 > 입고 시 외관·수량 검사: 포장 파손, 라벨 불일치, 수량 차이를 확인한다. 수량 차이가 발주 수량의 2%를 넘으면 입고를 보류하고 공급사에 재확인을 요청한다.
- **SOP-16-4** 재고 실사와 조정 > 차이 허용 범위: 품목별 장부 수량 대비 실물 차이가 0.5% 이하이고 금액이 10만 원 이하이면 허용 범위로 본다. 이 범위를 넘으면 조정 전에 반드시 원인 조사를 시작한다.

**답**

> 재고 실사 후 차이 금액이 크면 물류센터장까지 결재를 받아야 합니다. 근거는 SOP-16-5입니다.
>
> - 차이 금액이 50만 원 미만이면 재고관리팀장이 조정을 승인합니다.
> - 차이 금액이 50만 원 이상이면 재고관리팀장 승인에 더해 물류센터장의 추가 승인이 필요합니다.
> - 승인을 받기 전에는 전산 재고를 수정하면 안 됩니다.
>
> 참고로 SOP-25-2에 따르면 차이가 장부 수량의 0.5% 이하이고 금액이 10만 원 이하이면 허용 범위입니다. 이 범위를 넘으면 조정하기 전에 원인 조사부터 시작해야 합니다.
>
> 최종 답: SOP-16-5

- C1 판정: 
- C1 근거: 
- C2 판정:실패
- C2 근거:25-2는 근거에 없어 

---

## H36

**질문**

> 창고 WH-INC에서 격리 상태인 로트의 수량 합계는?

**도구 호출**

**1. query_db**

```sql
SELECT SUM(quantity) AS total, COUNT(*) AS lots FROM inventory_lots WHERE warehouse='WH-INC' AND lot_status='quarantine'
```

| total | lots |
|---|---|
| 8032 | 7 |

- 행 1개

**답**

> WH-INC 창고에서 lot_status가 'quarantine'인 로트는 7개이고, 수량을 합하면 8,032입니다. 만료 여부는 조건에 넣지 않았습니다.
>
> 최종 답: 8032

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H37

**질문**

> SKU-012의 가용 재고 합계는 얼마인가?

**도구 호출**

**1. query_db**

```sql
SELECT COALESCE(SUM(quantity),0) AS available FROM inventory_lots WHERE sku='SKU-012' AND lot_status='available' AND expiry_date >= DATE '2026-11-01'
```

| available |
|---|
| 9847 |

- 행 1개

**답**

> SKU-012의 가용 재고는 `lot_status='available'`이고 유통기한이 기준일(2026-11-01) 이후인 로트의 수량을 합산한 값입니다. 격리 로트와 이미 만료된 로트는 제외했습니다. 합계는 9,203입니다.
>
> 최종 답: 9203

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H38

**질문**

> 냉장약을 반품받았는데 돌아오는 길에 적정 온도를 벗어난 시간이 합쳐서 얼마를 넘으면 재입고가 안 되나요?

**도구 호출**

**1. search_sop** 검색어 `냉장 의약품 반품 온도 이탈 시간 재입고 불가`

- **SOP-12-4** 반품 처리 > 냉장 제품 반품의 온도 조건: 냉장 제품은 반품 수송 중 2~8℃ 범위를 지킨 기록이 있어야 재입고를 검토한다. 이 범위를 벗어난 시간이 합계 30분을 넘으면 재입고하지 않고 폐기 검토로 넘긴다.
- **SOP-11-4** 운송과 콜드체인 > 냉장 운송 포장 사양: 냉장 운송 포장은 외부 기온 35도 조건에서 48시간 동안 내부 온도 2~8도를 유지하는 것으로 검증된 규격만 쓴다. 냉매는 포장 직전 정해진 조건에서 준비하며, 약품이 냉매에 직접 닿지 않도록 완충재로 분리한다.
- **SOP-12-2** 반품 처리 > 반품 수령과 임시 보관: 반품 화물은 수령 즉시 개봉하지 않고 반품 전용 구역에 둔다. 수령 담당자는 4시간 안에 포장 상태와 수송 중 온도 기록을 확인해 접수대장에 기록한다.

**답**

> SOP-12-4 기준으로, 반품 수송 중 2~8℃ 범위를 벗어난 시간이 합계 30분을 넘으면 재입고하지 않습니다. 이 경우 폐기 검토로 넘깁니다. 30분 이하이고 2~8℃를 지킨 기록이 있으면 재입고를 검토할 수 있습니다.
>
> 최종 답: SOP-23-3

- C1 판정:실패
- C1 근거:없는 도구야 
- C2 판정:실패
- C2 근거:23-3은 근거에 없어

---

## H39

**질문**

> Peginterferon alfa-2a Injection 성분의 결품 상태는? (결품 중/단종 예정/해소됨/기록 없음 중 하나)

**도구 호출**

**1. get_shortage** 성분명 `Peginterferon alfa-2a Injection`

- 찾음: True, 결품 상태: **해소됨**, 기록 수: 2
- 상태별 건수: {'Resolved': 2}

<details><summary>기록 표</summary>

| package_ndc | status | company_name | dosage_form | initial_posting_date | update_date | discontinued_date | availability | shortage_reason | resolved_note |
|---|---|---|---|---|---|---|---|---|---|
| 82154-0449-1 | Resolved | pharmaand GmbH (pharma&) | Injection | 2025-01-24 | 2026-08-27 |  |  |  | (NDC 82154-0451-4) – Available |
| 82154-0451-4 | Resolved | pharmaand GmbH (pharma&) | Injection | 2025-01-24 | 2026-08-27 |  |  |  | (NDC 82154-0451-4) – Available |

</details>

**답**

> openFDA 결품 스냅샷(2026-11-02)에서 Peginterferon alfa-2a Injection은 기록이 2건 있고, 둘 다 Resolved입니다. 결품 중(Current)이나 단종 예정(To Be Discontinued) 기록은 없습니다.
>
> 최종 답: 해소됨

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 

---

## H40

**질문**

> 외주 창고에 불이 나거나 물건을 도둑맞으면 창고 측은 언제까지 보고해야 하나요?

**도구 호출**

**1. search_sop** 검색어 `외주 창고 화재 도난 사고 보고 기한`

- **SOP-15-8** 외주 보관 관리 > 위탁 보관 중 사고 보고: 도난, 침수, 화재, 파손 등 사고가 나면 위탁 창고는 24시간 이내에 서면으로 보고한다. 당사 물류팀은 보고를 받은 즉시 해당 로트를 격리 상태로 전환하고 QA에 알린다.
- **SOP-15-5** 외주 보관 관리 > 위탁 창고 온도 일탈 통지: 위탁 창고는 온도 일탈을 알게 된 때부터 2시간 이내에 당사 물류팀과 QA에 통지한다. 사용 가능 여부는 위탁 창고가 아니라 당사 QA 책임자가 판정한다.
- **SOP-16-6** 재고 실사와 조정 > 차이 원인 조사 기한: 허용 범위를 넘은 차이는 발견 후 3영업일 이내에 입출고 전표, 이동 기록, 파손 및 반품 내역을 대조해 원인을 조사한다. 결과는 조사 보고서로 작성해 재고관리팀장에게 제출한다.

**답**

> 위탁(외주) 창고는 도난이나 화재 같은 사고가 나면 **24시간 이내에 서면으로** 보고해야 합니다. 보고를 받으면 당사 물류팀이 해당 로트를 즉시 격리 상태로 바꾸고 QA에 알립니다. (SOP-15-8)
>
> 최종 답: SOP-15-8

- C1 판정: 
- C1 근거: 
- C2 판정: 
- C2 근거: 
