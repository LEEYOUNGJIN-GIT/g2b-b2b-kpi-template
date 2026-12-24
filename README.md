# G2B · B2B Weekly KPI Dashboard Template

> **샘플 CSV 한 장 → 주간 KPI·실적 대시보드 HTML 자동 생성** — 표준 라이브러리만 쓰는 무의존(zero-dependency) 템플릿

[![Live Demo](https://img.shields.io/badge/demo-GitHub%20Pages-2f5df5)](https://leeyoungjin-git.github.io/g2b-b2b-kpi-template/)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Dependencies](https://img.shields.io/badge/dependencies-none-12b76a)
![Tests](https://img.shields.io/badge/tests-unittest%2032%20passing-12b76a)

**라이브 데모** → <https://leeyoungjin-git.github.io/g2b-b2b-kpi-template/>
*(GitHub Pages — `main` 브랜치 `/docs` 폴더에서 자동 배포. `python3 scripts/generate_report.py` 로 `docs/index.html` 을 다시 만들고 커밋하면 사이트에 반영됩니다.)*

### v0.3 — 브라우저에서 바로 조작하는 대시보드

| 기능 | 설명 |
|---|---|
| **권역 필터 칩** | `전체` / 권역별 칩을 누르면 선택 권역만으로 카드·차트·표를 즉시 다시 집계 |
| **WoW(전주 대비) 델타 배지** | 전주 대비 매출 증감률 카드 + 주차별 달성률 변화(▲/▼ %p) 배지 |
| **CSV 파일 선택 (업로드 없음)** | 같은 컬럼의 CSV를 파일 선택 또는 드래그&드롭하면 브라우저 안에서 파싱·검증·재집계 (요청 0건, 파일 전송 없음) |
| **테스트** | `python3 -m unittest discover -s tests` — 19개 테스트 (CSV 파싱·집계·HTML 생성·CLI·v0.4 인쇄/관련 데모) |

### v0.4 — 인쇄 / PDF 저장 + Related Open-Source Demos

| 기능 | 설명 |
|---|---|
| **인쇄 / PDF 저장 버튼** | 툴바의 `인쇄 / PDF 저장` 버튼이 브라우저 인쇄 대화상자를 엽니다. `@media print` 에서 툴바·관련 데모 바를 숨겨 보고서만 깔끔하게 PDF로 나옵니다 |
| **Related Open-Source Demos 바닥글** | 같은 시리즈의 공개 데모 6종을 서로 링크하는 바닥글 (현재 페이지는 `aria-current` 로 표시) |
| **모바일 보정** | ≤480px 폭에서 툴바·CSV 드롭존이 줄바꿈되고 제목·카드 크기를 조정해 가로 스크롤이 없습니다 |

### v0.5 — 샘플 CSV 템플릿 다운로드

| 기능 | 설명 |
|---|---|
| **샘플 CSV 템플릿 다운로드** | 툴바의 `샘플 CSV 템플릿 다운로드` 버튼이 헤더 + 합성 샘플 행(2주 × 4권역 = 8행)을 브라우저 안에서 바로 `sample_kpi_template.csv` 로 만들어 내려받습니다. 받은 파일을 그대로 `CSV 파일 선택`/드래그&드롭에 다시 올리면 즉시 검증·재집계됩니다 |
| **테스트** | `python3 -m unittest discover -s tests` — 22개 테스트 (v0.5 템플릿 다운로드 3개 포함) |

### v0.6 — 필터 결과 내보내기 + 친절한 CSV 오류 안내

| 기능 | 설명 |
|---|---|
| **현재 필터 결과 CSV 내보내기** | `결과 CSV 내보내기` 버튼이 현재 선택한 권역 필터(또는 전체)의 행만 `kpi_result_<권역|all>_<시각>.csv` 로 내려받습니다 (UTF-8 BOM — Excel에서 바로 열림) |
| **현재 필터 결과 JSON 내보내기** | `결과 JSON 내보내기` 버튼이 같은 필터의 요약 지표(`summary`)와 행(`rows`)을 `kpi_result_….json` 으로 내려받습니다 |
| **잘못된 CSV 업로드 안내 강화** | 헤더만 있고 데이터가 없는 경우 · 세미콜론 구분 · 필수 컬럼 누락(누락 컬럼명 + 받은 헤더 + 필요 12개 컬럼) · 숫자가 아닌 값(해당 행 번호 · 컬럼명 · 고치는 예시)을 오류 상자(`#csvError`)에 짚어 주고, 기존 데이터는 그대로 유지합니다 |
| **테스트** | `python3 -m unittest discover -s tests` — 26개 테스트 (v0.6 필터 내보내기·CSV 오류 안내 4개 포함) |

### v0.7 — 요약 카드 목표·전주 대비 배지 + 전체 화면 드롭 + 인쇄 카드 레이아웃

| 기능 | 설명 |
|---|---|
| **요약 카드 목표 달성률·전주 대비 배지** | 총 매출(목표 대비 ▲/▼ %)·수량 달성률·예산 집행률(100% 이하 `예산 내` / `소폭 초과` / `예산 초과`)·OTD(95% 이상 `목표 95% 충족`)·기말 재고(전주 대비 ▲/▼ units) 카드에 목표·전주 대비 배지를 붙였습니다. 수량·예산·OTD·재고에는 가장 최근 주와 직전 주의 전주 대비 변화(%·%p·units)가 함께 표시됩니다 |
| **페이지 어디에나 CSV 드래그 앤 드롭** | CSV 파일을 창 어디에나 끌어다 놓으면 전체 화면 드롭 오버레이(`#dropOverlay`)가 뜨고 놓는 순간 브라우저 안에서 검증·재집계합니다. `.csv` 가 아닌 파일은 친절한 오류로 안내합니다 |
| **샘플 데이터로 초기화** | 버튼 이름을 `샘플 데이터로 초기화`로 정리하고, 초기화 시 상태 메시지에 되돌아온 행 수를 표시합니다 |
| **인쇄(@media print) 카드 정돈** | `@page` A4 세로 여백, 인쇄 시 요약 카드 4열 고정 그리드, 배지 색상 유지(`print-color-adjust:exact`), 표 머리글 반복(`thead{display:table-header-group}`), 행 분리 방지 |
| **테스트** | `python3 -m unittest discover -s tests` — 32개 테스트 (v0.7 배지·드롭·인쇄 스타일 6개 포함) |

**빠른 시작** — 표준 라이브러리만 사용, 설치할 것 없음:

```bash
python3 scripts/generate_report.py                # data/sample_kpi.csv → docs/index.html
python3 -m unittest discover -s tests             # 32개 테스트
```

---

## 무엇을 해결하나요?

공공(G2B)·B2B 주간 실적 보고는 매주 같은 일을 반복합니다.

- 부서·권역마다 흩어진 엑셀을 붙이고, 목표 대비 실적과 예산 집행률을 다시 계산하고,
  차트를 다시 그리고, 보고용 표를 다시 만듭니다.
- 사람이 손으로 하니 **매주 다른 양식**, **계산 실수**, **이력 단절**이 생깁니다.

이 템플릿은 **CSV 파일 하나만 갱신하면** 다음 산출물을 한 번에 만들어 줍니다.

| 산출물 | 내용 |
|---|---|
| **요약 카드 6종** | 총 매출·달성률·수량 달성률·예산 집행률·평균 OTD·기말 재고 |
| **차트 2종** | 주차별 목표 vs 실적 막대 차트, 권역별 달성률 가로 막대(100% 기준선) |
| **비교표 2종** | 권역별 비교(주간 추이 스파크라인 포함), 주차별 상세(합계 행 포함) |
| **단일 HTML** | 외부 CSS·JS·폰트 요청 0건. 그대로 이메일·NAS·GitHub Pages에 올릴 수 있음 |

---

## 3단계 사용법

```bash
# 1) 샘플 데이터를 우리 데이터로 교체 (컬럼 유지, data/sample_kpi.csv 형식)
#    → data/our_kpi_2026_w52.csv

# 2) 대시보드 생성 (표준 라이브러리만 사용 — pip install 없음)
python3 scripts/generate_report.py \
  --input data/our_kpi_2026_w52.csv \
  --output docs/index.html

# 3) 결과 확인 — docs/index.html 을 브라우저로 열거나 커밋·푸시
open docs/index.html        # Windows: start docs\index.html
```

기본값으로 그냥 실행하면 `data/sample_kpi.csv` → `docs/index.html` 로 생성됩니다.

```bash
python3 scripts/generate_report.py     # 샘플 데이터로 즉시 실행
```

---

## 아키텍처

```text
                    ┌─────────────────────────────────────────────┐
                    │            데이터 원천 (교체 가능)            │
                    │  · 엑셀 → CSV 내보내기                       │
                    │  · ERP / 회계 시스템 export                  │
                    │  · 공공데이터포털 OpenAPI (나라장터 등)        │
                    └──────────────────────┬──────────────────────┘
                                           │  data/*.csv
                                           ▼
   config (제목·기간)  ──────────────► ┌──────────────────────────────┐
                                       │  scripts/generate_report.py  │
                                       │  ① load_rows  (검증·파싱)     │
                                       │  ② aggregate  (주차·권역 집계) │
                                       │  ③ render_html (SVG 차트 생성) │
                                       └──────────────┬───────────────┘
                                                      │  docs/index.html
                                                      ▼
                          ┌───────────────────────────────────────────┐
                          │  정적 HTML 대시보드 (요청 0건, 자립형)       │
                          │  GitHub Pages · 사내 웹서버 · 이메일 첨부     │
                          └───────────────────────────────────────────┘
```

- **입력**: CSV (UTF-8) — `data/sample_kpi.csv` 스키마 참조
- **처리**: Python 3.10+ 표준 라이브러리만 (`csv`, `argparse`, `html`, `math`, `pathlib`)
- **출력**: `docs/index.html` — 인라인 CSS + 인라인 SVG, 외부 리소스 없음

---

## 데이터 스키마 (`data/sample_kpi.csv`)

| 컬럼 | 형식 | 설명 | 예시 |
|---|---|---|---|
| `week` | 문자열 | 주차 라벨 | `W41` |
| `week_start` | 날짜 | 주 시작일 (월요일) | `2026-10-05` |
| `region` | 문자열 | 권역 | `수도권` |
| `channel` | 문자열 | 판매 채널 | `온라인` |
| `revenue_target_krw` | 정수 | 매출 목표(원) | `39740000` |
| `revenue_actual_krw` | 정수 | 매출 실적(원) | `38590000` |
| `units_target` | 정수 | 판매 수량 목표 | `662` |
| `units_sold` | 정수 | 판매 수량 실적 | `729` |
| `inventory_end_units` | 정수 | 기말 재고(개) | `1700` |
| `budget_planned_krw` | 정수 | 예산 계획(원) | `6360000` |
| `budget_spent_krw` | 정수 | 예산 집행(원) | `5640000` |
| `on_time_delivery_pct` | 실수 | 정시 납품률(%) | `91.9` |

- 샘플 파일은 **12주 × 4개 권역 = 48행**의 **합성(synthetic) 데이터**입니다.
  실제 회사·개인·거래처의 매출·세금·계좌 정보는 포함되어 있지 않습니다.
- 입력 CSV의 컬럼이 빠졌거나 숫자가 아니면 **몇 행 몇 열이 문제인지**를 stderr에 출력하고 종료코드 `2`로 끝납니다.

---

## 프로젝트 구조

```text
g2b-b2b-kpi-template/
├── data/
│   └── sample_kpi.csv            # 합성 샘플 데이터 (12주 × 4권역)
├── scripts/
│   └── generate_report.py        # CSV → docs/index.html (stdlib only)
├── docs/
│   └── index.html                # 생성된 대시보드 (GitHub Pages 루트)
├── .gitignore
└── README.md
```

---

## 커스터마이징 범위 (B2B · G2B 프로젝트)

이 템플릿은 **코어가 단일 파이썬 파일**이라 고객사 환경에 맞춘 수주형 확장이 쉽습니다.

| 구분 | 확장 내용 | 소요 난이도 |
|---|---|---|
| **데이터 연동** | 나라장터·기업마당·공공데이터포털 OpenAPI 수집 스크립트 + 주 1회 스케줄러 | 중 |
| **KPI 정의** | 우리 회사/기관의 KPI(수주율, 납기 준수율, 예산 집행률, 인건비 등)로 컬럼 교체·지표 추가 | 하 |
| **목표 관리** | 권역·월별 목표 테이블(`targets.csv`)과 실적 자동 매칭 | 중 |
| **보고 자동화** | PDF 인쇄용 스타일, Slack·메일 주간 보고 발송, 이력 아카이브 | 중 |
| **배포 형태** | GitHub Pages / 사내 정적 웹서버 / 폐쇄망 폴더 공유(HTML 파일 자체 완결) | 하 |
| **보안·권한** | 데이터 마스킹(금액 구간화), 고객사 계정·연결 저장소 분리, 구조화 로그 | 중 |
| **다국어** | 한국어/영어 라벨 병기, 통화·날짜 로케일 전환 | 하 |

**적용 예시**: 지자체·공공기관 주간 실적 보고, 유통·제조 권역별 판매 KPI,
중소기업 주간 매출·예산 대시보드, 수주(입찰) 파이프라인 요약 등.

---

## 관련 오픈소스 데모 (Related Open-Source Demos)

같은 시리즈의 무의존(zero-dependency) 공개 데모 6종입니다 — 모두 GitHub Pages에서 바로 열립니다.

| 데모 | 한 줄 소개 |
|---|---|
| **G2B·B2B KPI Dashboard** (이 저장소) | 주간 KPI·실적 대시보드 템플릿 |
| [ICFR Control Tester](https://leeyoungjin-git.github.io/icfr-control-tester/) | 전표 이상치·SoD 내부통제 테스트 |
| [Cognitive Ledger](https://leeyoungjin-git.github.io/cognitive-ledger/) | 의사결정 감사로그·인지편향 분석 |
| [Personal Stress Engine](https://leeyoungjin-git.github.io/personal-stress-engine/) | 금리·환율·물가 → 현금흐름 스트레스 테스트 |
| [Sākṣin Motion Diff](https://leeyoungjin-git.github.io/saksin-motion-diff/) | 프라이버시 우선 모션 델타 라이브러리 |
| [Yoga Pose Check PoC](https://leeyoungjin-git.github.io/yoga-pose-check-poc/) | 온디바이스 요가 자세 각도 PoC |

---

## 라이선스 / 주의

- MIT License — [LICENSE](LICENSE)
- 샘플 데이터는 전부 합성이며, 실존 인물·기업·계좌·세금 정보를 담고 있지 않습니다.
- 표준 라이브러리만 사용하므로 상업적 활용·수정·재배포에 제약이 없습니다.
