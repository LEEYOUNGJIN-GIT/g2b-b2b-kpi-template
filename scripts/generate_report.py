#!/usr/bin/env python3
"""G2B·B2B 주간 KPI 대시보드 생성기 (표준 라이브러리만 사용) — v0.7.

`data/sample_kpi.csv` 를 읽어 `docs/index.html` 대시보드를 생성한다.
외부 패키지·네트워크 접근 없이 동작한다.

v0.3 추가
  · 권역 필터 칩(전체/권역별) — 선택 권역만으로 카드·차트·표를 다시 집계
  · WoW(전주 대비) 델타 배지 — 전주 대비 매출 증감률 카드 + 주차별 달성률 변화(%p)
  · 브라우저 내 CSV 파일 선택/드래그&드롭 — 같은 컬럼의 CSV를 고르면
    업로드 없이 그 자리에서 카드·SVG 차트·표를 다시 그린다 (100% 클라이언트, 요청 0건)

v0.4 추가
  · 인쇄 / PDF 저장 버튼 + @media print 스타일 — 툴바·관련 데모 바를 숨긴 깔끔한 보고서 PDF
  · Related Open-Source Demos 바닥글 — 6개 공개 데모 상호 링크
  · 모바일(≤480px) 레이아웃 보정

v0.5 추가
  · 샘플 CSV 템플릿 다운로드 버튼 — 헤더와 합성 샘플 행(2주×4권역=8행)을
    브라우저에서 바로 CSV로 만들어 내려받고, 그대로 다시 업로드해 검증할 수 있다

v0.6 추가
  · 현재 권역 필터 결과를 CSV/JSON 파일로 내려받기 (결과 CSV 내보내기 · 결과 JSON 내보내기)
  · 잘못된 CSV 업로드 시 행·컬럼·받은 헤더를 짚어 주는 친절한 오류 안내 상자

v0.7 추가
  · 요약 카드별 목표 달성률·전주 대비(Δ/%) 배지 — 매출·수량·예산·OTD·기말 재고에
    목표 대비 배지와 직전 주 대비 증감(▲/▼ %·%p·units)을 붙여 준다
  · 페이지 어디에나 CSV를 끌어다 놓을 수 있는 전체 화면 드롭 오버레이 + 드롭존 안내 문구
    · 버튼 이름을 ‘샘플 데이터로 초기화’로 정리
  · @media print 요약 카드 인쇄 레이아웃 정돈 (A4 · 4열 카드 · 배지 색상 유지 · 표 머리글 반복)

사용 예:
    python3 scripts/generate_report.py
    python3 scripts/generate_report.py --input data/sample_kpi.csv --output docs/index.html
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = REPO_ROOT / "data" / "sample_kpi.csv"
DEFAULT_OUTPUT = REPO_ROOT / "docs" / "index.html"

REQUIRED_COLUMNS = [
    "week", "week_start", "region", "channel",
    "revenue_target_krw", "revenue_actual_krw",
    "units_target", "units_sold",
    "inventory_end_units",
    "budget_planned_krw", "budget_spent_krw",
    "on_time_delivery_pct",
]
INT_COLUMNS = [
    "revenue_target_krw", "revenue_actual_krw",
    "units_target", "units_sold", "inventory_end_units",
    "budget_planned_krw", "budget_spent_krw",
]
FLOAT_COLUMNS = ["on_time_delivery_pct"]

BLUE = "#2f5df5"
GREEN = "#12b76a"
AMBER = "#f79009"
RED = "#f04438"

DEMO_BASE = "https://leeyoungjin-git.github.io/"
SISTER_DEMOS = [
    ("g2b-b2b-kpi-template", "G2B·B2B KPI Dashboard", "주간 KPI·실적 대시보드 템플릿"),
    ("icfr-control-tester", "ICFR Control Tester", "전표 이상치·SoD 내부통제 테스트"),
    ("cognitive-ledger", "Cognitive Ledger", "의사결정 감사로그·인지편향 분석"),
    ("personal-stress-engine", "Personal Stress Engine", "금리·환율·물가 → 현금흐름 스트레스 테스트"),
    ("saksin-motion-diff", "Sākṣin Motion Diff", "프라이버시 우선 모션 델타 라이브러리"),
    ("yoga-pose-check-poc", "Yoga Pose Check PoC", "온디바이스 요가 자세 각도 PoC"),
]


def related_demos_nav(current: str) -> str:
    """모든 공개 데모가 공유하는 'Related Open-Source Demos' 바닥글."""
    items = []
    for slug, name, desc in SISTER_DEMOS:
        cur = ' aria-current="page"' if slug == current else ""
        items.append(
            f'<li><a href="{DEMO_BASE}{slug}/"{cur} title="{html.escape(desc)}">{html.escape(name)}</a></li>'
        )
    return (
        '<nav class="related-demos" aria-label="Related Open-Source Demos">\n'
        '    <p class="rd-title">Related Open-Source Demos</p>\n'
        '    <p class="rd-sub">같은 시리즈의 다른 오픈소스 데모 6종 — 모두 표준 라이브러리만 쓰는 무의존(zero-dependency) 데모입니다.</p>\n'
        '    <ul class="rd-list">' + "".join(items) + '</ul>\n'
        '  </nav>'
    )


class ReportError(Exception):
    """사용자에게 그대로 보여 줄 입력/생성 오류."""


# ---------------------------------------------------------------------------
# 데이터 로딩
# ---------------------------------------------------------------------------

def filter_rows(rows: list[dict], region: str = "all") -> list[dict]:
    """권역 필터 적용 — 브라우저의 currentFilteredRows() 와 같은 규칙."""
    if not region or region == "all":
        return list(rows)
    return [r for r in rows if r["region"] == region]


def rows_to_result_csv(rows: list[dict]) -> str:
    """필터된 행을 REQUIRED_COLUMNS 순서의 CSV 텍스트로 내보낸다 (UTF-8 BOM은 저장 시)."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=REQUIRED_COLUMNS, extrasaction="ignore", lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in REQUIRED_COLUMNS})
    return buf.getvalue()


def build_template_csv(rows: list[dict], limit: int = 8) -> str:
    """샘플 CSV 템플릿 텍스트(헤더 + 합성 샘플 행) — 브라우저 JS 템플릿과 같은 규칙."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=REQUIRED_COLUMNS, extrasaction="ignore", lineterminator="\r\n")
    writer.writeheader()
    for row in rows[:limit]:
        writer.writerow(row)
    return buf.getvalue()


def load_rows(path: Path) -> list[dict]:
    if not path.is_file():
        raise ReportError(f"입력 CSV를 찾을 수 없습니다: {path}")
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            missing = [c for c in REQUIRED_COLUMNS if c not in fieldnames]
            if missing:
                raise ReportError(
                    f"CSV에 필요한 컬럼이 없습니다: {', '.join(missing)}\n"
                    f"받은 헤더: {', '.join(fieldnames) or '(없음)'}\n"
                    f"필요 컬럼: {', '.join(REQUIRED_COLUMNS)}"
                )
            rows: list[dict] = []
            for line_no, raw in enumerate(reader, start=2):
                if not raw or not (raw.get("week") or "").strip():
                    continue
                row: dict = {k: (raw.get(k) or "").strip() for k in REQUIRED_COLUMNS}
                for col in INT_COLUMNS:
                    try:
                        row[col] = int(float(row[col].replace(",", "")))
                    except ValueError as exc:
                        raise ReportError(
                            f"{path.name} {line_no}행: '{col}' 값이 숫자가 아닙니다: {raw.get(col)!r} "
                            "— 쉼표 없는 숫자(예: 1000000)로 적어 주세요."
                        ) from exc
                for col in FLOAT_COLUMNS:
                    try:
                        row[col] = float(row[col].replace(",", ""))
                    except ValueError as exc:
                        raise ReportError(
                            f"{path.name} {line_no}행: '{col}' 값이 숫자가 아닙니다: {raw.get(col)!r} "
                            "— 0~100 사이 숫자(예: 95.5)로 적어 주세요."
                        ) from exc
                rows.append(row)
    except OSError as exc:
        raise ReportError(f"CSV를 읽을 수 없습니다: {path} ({exc})") from exc

    if not rows:
        raise ReportError(f"CSV에 데이터 행이 없습니다: {path}")
    return rows


# ---------------------------------------------------------------------------
# 집계
# ---------------------------------------------------------------------------

def aggregate(rows: list[dict]) -> dict:
    weeks: dict[str, str] = {}
    for r in rows:
        weeks.setdefault(r["week"], r["week_start"])
    ordered_weeks = sorted(weeks, key=lambda w: (weeks[w], w))

    weekly_src: dict[str, list[dict]] = defaultdict(list)
    region_src: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        weekly_src[r["week"]].append(r)
        region_src[r["region"]].append(r)

    weekly = []
    for w in ordered_weeks:
        rs = weekly_src[w]
        weekly.append({
            "week": w,
            "week_start": weeks[w],
            "target": sum(r["revenue_target_krw"] for r in rs),
            "actual": sum(r["revenue_actual_krw"] for r in rs),
            "units_target": sum(r["units_target"] for r in rs),
            "units_sold": sum(r["units_sold"] for r in rs),
            "inventory_end": sum(r["inventory_end_units"] for r in rs),
            "budget_planned": sum(r["budget_planned_krw"] for r in rs),
            "budget_spent": sum(r["budget_spent_krw"] for r in rs),
            "otd": sum(r["on_time_delivery_pct"] for r in rs) / len(rs),
        })

    # WoW (전주 대비) 델타: 달성률 변화(%p)와 매출·수량 증감률(%), OTD(%p)·예산(%p)·재고(units)
    for i, w in enumerate(weekly):
        w["ach"] = pct(w["actual"], w["target"])
        if i == 0:
            w["wow_pp"] = None
            w["wow_actual_pct"] = None
            w["wow_units_pct"] = None
            w["wow_otd_pp"] = None
            w["wow_inventory_delta"] = None
            w["wow_budget_pp"] = None
        else:
            prev = weekly[i - 1]
            w["wow_pp"] = w["ach"] - prev["ach"]
            w["wow_actual_pct"] = pct(w["actual"] - prev["actual"], prev["actual"])
            w["wow_units_pct"] = pct(w["units_sold"] - prev["units_sold"], prev["units_sold"])
            w["wow_otd_pp"] = w["otd"] - prev["otd"]
            w["wow_inventory_delta"] = w["inventory_end"] - prev["inventory_end"]
            w["wow_budget_pp"] = pct(w["budget_spent"], w["budget_planned"]) - pct(prev["budget_spent"], prev["budget_planned"])

    regions = []
    for name in sorted(region_src, key=lambda n: -sum(x["revenue_actual_krw"] for x in region_src[n])):
        rs = region_src[name]
        by_week = {r["week"]: r for r in rs}
        series = [
            (by_week[w]["revenue_actual_krw"] / by_week[w]["revenue_target_krw"] * 100)
            if w in by_week and by_week[w]["revenue_target_krw"] else None
            for w in ordered_weeks
        ]
        regions.append({
            "region": name,
            "channel": rs[0]["channel"] if rs else "",
            "target": sum(r["revenue_target_krw"] for r in rs),
            "actual": sum(r["revenue_actual_krw"] for r in rs),
            "units_target": sum(r["units_target"] for r in rs),
            "units_sold": sum(r["units_sold"] for r in rs),
            "budget_planned": sum(r["budget_planned_krw"] for r in rs),
            "budget_spent": sum(r["budget_spent_krw"] for r in rs),
            "otd": sum(r["on_time_delivery_pct"] for r in rs) / len(rs),
            "weekly_ach": [v if v is not None else 0.0 for v in series],
        })

    totals = {
        "target": sum(r["revenue_target_krw"] for r in rows),
        "actual": sum(r["revenue_actual_krw"] for r in rows),
        "units_target": sum(r["units_target"] for r in rows),
        "units_sold": sum(r["units_sold"] for r in rows),
        "inventory_end": weekly[-1]["inventory_end"] if weekly else 0,
        "budget_planned": sum(r["budget_planned_krw"] for r in rows),
        "budget_spent": sum(r["budget_spent_krw"] for r in rows),
        "otd": sum(r["on_time_delivery_pct"] for r in rows) / len(rows),
    }
    return {"weekly": weekly, "regions": regions, "totals": totals,
            "n_weeks": len(ordered_weeks), "n_regions": len(regions),
            "first_week": ordered_weeks[0] if ordered_weeks else "",
            "last_week": ordered_weeks[-1] if ordered_weeks else "",
            "last_actual_wow_pct": weekly[-1]["wow_actual_pct"] if weekly else None}


# ---------------------------------------------------------------------------
# 포맷 / SVG 헬퍼
# ---------------------------------------------------------------------------

def esc(value) -> str:
    return html.escape(str(value), quote=True)


def pct(num: float, den: float) -> float:
    return (num / den * 100.0) if den else 0.0


def fmt_won_compact(n: float) -> str:
    sign = "-" if n < 0 else ""
    n = abs(n)
    if n >= 100_000_000:
        return f"{sign}{n / 100_000_000:,.1f}억 원"
    if n >= 10_000:
        return f"{sign}{n / 10_000:,.0f}만 원"
    return f"{sign}{n:,.0f}원"


def fmt_won_full(n: float) -> str:
    return f"{n:,.0f}원"


def fmt_axis_won(v: float) -> str:
    if v == 0:
        return "0"
    if v >= 100_000_000:
        return f"{v / 100_000_000:g}억"
    if v >= 10_000:
        return f"{v / 10_000:g}만"
    return f"{v:g}"


def nice_max(v: float) -> float:
    if v <= 0:
        return 1.0
    exp = math.floor(math.log10(v))
    base = 10 ** exp
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if v <= m * base:
            return m * base
    return 10 * base


def tone_for(value_pct: float) -> str:
    if value_pct >= 100:
        return "good"
    if value_pct >= 95:
        return "warn"
    return "bad"


def svg_grouped_bars(labels: list[str], series_a: list[float], series_b: list[float],
                     width: int = 960, height: int = 340) -> str:
    """주차별 목표 vs 실적 그룹 막대 차트."""
    n = max(1, len(labels))
    ml, mr, mt, mb = 72, 16, 40, 40
    pw, ph = width - ml - mr, height - mt - mb
    vmax = nice_max(max(max(series_a, default=0), max(series_b, default=0)) * 1.05)
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
           f'aria-label="주차별 매출 목표 대비 실적 막대 차트" xmlns="http://www.w3.org/2000/svg">']
    for i in range(5):
        val = vmax * i / 4
        y = mt + ph - (ph * i / 4)
        out.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{width - mr}" y2="{y:.1f}" '
                   f'stroke="#e4e7ec" stroke-width="1"/>')
        out.append(f'<text x="{ml - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="11" '
                   f'fill="#667085">{esc(fmt_axis_won(val))}</text>')
    gw = pw / n
    bw = min(24.0, gw / 3.4)
    for i, lab in enumerate(labels):
        cx = ml + gw * i + gw / 2
        for j, (series, color) in enumerate(((series_a, BLUE), (series_b, GREEN))):
            h = ph * (series[i] / vmax if i < len(series) else 0)
            x = cx - bw - 2 + j * (bw + 4)
            y = mt + ph - h
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" '
                       f'height="{max(h, 0):.1f}" rx="3" fill="{color}"/>')
        out.append(f'<text x="{cx:.1f}" y="{height - mb + 20}" text-anchor="middle" '
                   f'font-size="11" fill="#475467">{esc(lab)}</text>')
    # legend
    out.append(f'<rect x="{ml}" y="10" width="12" height="12" rx="2" fill="{BLUE}"/>')
    out.append(f'<text x="{ml + 18}" y="20" font-size="12" fill="#344054">목표</text>')
    out.append(f'<rect x="{ml + 58}" y="10" width="12" height="12" rx="2" fill="{GREEN}"/>')
    out.append(f'<text x="{ml + 76}" y="20" font-size="12" fill="#344054">실적</text>')
    out.append("</svg>")
    return "".join(out)


def svg_region_bars(regions: list[dict], width: int = 560) -> str:
    """권역별 매출 달성률 가로 막대 차트 (100% 기준선 포함)."""
    row_h = 42
    ml, mr, mt, mb = 96, 60, 20, 28
    height = mt + mb + row_h * max(1, len(regions))
    scale_max = max(120.0, math.ceil(max((pct(r["actual"], r["target"]) for r in regions), default=100) / 10) * 10)
    pw = width - ml - mr
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
           f'aria-label="권역별 매출 달성률" xmlns="http://www.w3.org/2000/svg">']
    # gridlines 0/50/100/scale_max
    for gv in (0, 50, 100, scale_max):
        x = ml + pw * gv / scale_max
        dash = ' stroke-dasharray="4 4"' if gv == 100 else ""
        out.append(f'<line x1="{x:.1f}" y1="{mt - 4}" x2="{x:.1f}" y2="{height - mb}" '
                   f'stroke="#d0d5dd" stroke-width="1"{dash}/>')
        out.append(f'<text x="{x:.1f}" y="{height - mb + 16}" text-anchor="middle" '
                   f'font-size="11" fill="#667085">{gv}%</text>')
    for i, r in enumerate(regions):
        y = mt + i * row_h
        v = pct(r["actual"], r["target"])
        color = GREEN if v >= 100 else (AMBER if v >= 95 else RED)
        bw = pw * min(v, scale_max) / scale_max
        out.append(f'<text x="{ml - 10}" y="{y + 22}" text-anchor="end" font-size="13" '
                   f'fill="#344054">{esc(r["region"])}</text>')
        out.append(f'<rect x="{ml}" y="{y + 8}" width="{max(bw, 2):.1f}" height="22" rx="4" fill="{color}"/>')
        out.append(f'<text x="{ml + bw + 8:.1f}" y="{y + 24}" font-size="12" font-weight="600" '
                   f'fill="#344054">{v:.1f}%</text>')
    out.append("</svg>")
    return "".join(out)


def svg_sparkline(values: list[float], width: int = 120, height: int = 30,
                  color: str = BLUE) -> str:
    if not values:
        return ""
    lo, hi = min(values), max(values)
    pad = (hi - lo) * 0.15 or 2.0
    lo -= pad
    hi += pad
    pts = []
    n = len(values)
    for i, v in enumerate(values):
        x = 3 + (width - 6) * (i / (n - 1) if n > 1 else 0.5)
        y = height - 3 - (height - 6) * (v - lo) / (hi - lo)
        pts.append(f"{x:.1f},{y:.1f}")
    baseline = ""
    if lo <= 100 <= hi:
        yb = height - 3 - (height - 6) * (100 - lo) / (hi - lo)
        baseline = (f'<line x1="2" y1="{yb:.1f}" x2="{width - 2}" y2="{yb:.1f}" '
                    f'stroke="#98a2b3" stroke-width="1" stroke-dasharray="2 2"/>')
    return (f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="주간 달성률 추이">'
            f'{baseline}<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')


# ---------------------------------------------------------------------------
# HTML 렌더
# ---------------------------------------------------------------------------

CSS = """
*{box-sizing:border-box}
body{margin:0;font-family:"Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;background:#f5f7fb;color:#101828;line-height:1.5}
.top{background:linear-gradient(135deg,#0b1a3a 0%,#16337a 60%,#2f5df5 100%);color:#fff;padding:32px 0 28px}
.wrap{width:min(1140px,92vw);margin:0 auto}
.eyebrow{margin:0 0 6px;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#a9c1ff;font-weight:600}
.top h1{margin:0;font-size:28px;letter-spacing:-.01em}
.top .sub{margin:8px 0 0;color:#c9d7ff;font-size:14px}
main{padding:24px 0 48px;display:flex;flex-direction:column;gap:16px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.card{background:#fff;border:1px solid #e4e7ec;border-radius:14px;padding:16px 18px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.card .label{margin:0;font-size:12px;color:#667085;font-weight:600}
.card .value{margin:6px 0 2px;font-size:24px;font-weight:700;letter-spacing:-.02em}
.card .sub{margin:0;font-size:12px;color:#667085}
.card .sub .pill,.card .sub .wow{margin-left:5px}
.cards-note{margin:-4px 2px 0;font-size:12px;color:#667085}
.pill{display:inline-block;margin-left:6px;padding:1px 8px;border-radius:999px;font-size:11px;font-weight:700;vertical-align:middle}
.pill.good{background:#e7f6ee;color:#067647}
.pill.warn{background:#fef4e6;color:#b54708}
.pill.bad{background:#fdecea;color:#b42318}
.pill.neutral{background:#eef2f7;color:#475467}
.wow{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap}
.wow.up{background:#e7f6ee;color:#067647}
.wow.down{background:#fdecea;color:#b42318}
.wow.flat{background:#f2f4f7;color:#667085}
.panel{background:#fff;border:1px solid #e4e7ec;border-radius:16px;padding:20px 22px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.panel h2{margin:0 0 12px;font-size:16px;letter-spacing:-.01em}
.note{margin:10px 0 0;font-size:12px;color:#667085}
.grid2{display:grid;grid-template-columns:1.1fr .9fr;gap:16px}
@media (max-width:860px){.grid2{grid-template-columns:1fr}}
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:9px 10px;border-bottom:1px solid #eaecf0;text-align:right;white-space:nowrap}
th{font-size:12px;color:#667085;font-weight:600;background:#f9fafb}
th:first-child,td:first-child{text-align:left}
tbody tr:hover{background:#f8faff}
tfoot td{font-weight:700;border-top:2px solid #d0d5dd;border-bottom:none;background:#f9fafb}
.num-good{color:#067647;font-weight:600}
.num-warn{color:#b54708;font-weight:600}
.num-bad{color:#b42318;font-weight:700}
.kv{display:grid;grid-template-columns:1fr auto;gap:8px 12px;font-size:13px}
.kv dt{color:#667085}
.kv dd{margin:0;font-weight:600;font-variant-numeric:tabular-nums}
footer{margin-top:4px;color:#667085;font-size:12px}
.tag{display:inline-block;padding:2px 8px;border-radius:6px;background:#eef2ff;color:#3538cd;font-size:11px;font-weight:600}
.toolbar{background:#fff;border:1px solid #e4e7ec;border-radius:16px;padding:14px 18px;box-shadow:0 1px 2px rgba(16,24,40,.04);display:flex;flex-direction:column;gap:10px}
.row-flex{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.tb-label{font-size:12px;font-weight:700;color:#667085;margin-right:4px}
.chip{border:1px solid #d0d5dd;background:#fff;color:#344054;border-radius:999px;padding:5px 13px;font-size:12.5px;font-weight:600;cursor:pointer}
.chip:hover{border-color:#2f5df5;color:#2f5df5}
.chip.active{background:#2f5df5;border-color:#2f5df5;color:#fff}
.dropzone{margin-left:auto;display:flex;align-items:center;gap:8px;border:1.5px dashed #98a2b3;border-radius:12px;padding:6px 12px;font-size:12.5px;color:#475467;background:#f8faff;transition:background .15s,border-color .15s}
.dropzone.drag{border-color:#2f5df5;background:#eef3ff}
.drop-hint{margin:0;font-size:11.5px;color:#667085}
.drop-overlay{position:fixed;inset:0;z-index:50;display:flex;align-items:center;justify-content:center;background:rgba(47,93,245,.10);border:3px dashed #2f5df5;pointer-events:none}
.drop-overlay[hidden]{display:none}
.drop-overlay-box{background:#fff;border:1px solid #2f5df5;border-radius:14px;padding:18px 26px;font-size:16px;font-weight:700;color:#1d3fbf;box-shadow:0 8px 24px rgba(16,24,40,.14)}
@page{size:A4 portrait;margin:12mm}
.dropzone button,.btn{border:1px solid #2f5df5;background:#2f5df5;color:#fff;border-radius:8px;padding:6px 12px;font-size:12.5px;font-weight:600;cursor:pointer}
.btn.ghost{background:#fff;color:#344054;border-color:#d0d5dd}
.btn:hover{filter:brightness(1.05)}
.status{margin:0;font-size:12px;color:#667085}
.status.err{color:#b42318;font-weight:600}
.status.ok{color:#067647;font-weight:600}
.csv-error{margin:8px 0 0;padding:10px 12px;border:1px solid #fecdca;background:#fffbfa;border-radius:10px;font-size:12.5px;color:#b42318}
.csv-error[hidden]{display:none}
.csv-error ul{margin:4px 0 0;padding-left:18px}
.csv-error .hint{color:#667085;font-weight:500}
.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.related-demos{margin:4px 0 0;padding:14px 16px;border:1px solid #e4e7ec;border-radius:14px;background:#fff}
.related-demos .rd-title{margin:0;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#667085}
.related-demos .rd-sub{margin:4px 0 10px;font-size:12px;color:#667085}
.related-demos .rd-list{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:6px}
.related-demos a{display:inline-block;text-decoration:none;color:#344054;border:1px solid #e4e7ec;border-radius:999px;padding:5px 11px;font-size:12px;font-weight:600;line-height:1.35}
.related-demos a:hover{border-color:#475467;color:#101828}
.related-demos a[aria-current="page"]{background:#101828;border-color:#101828;color:#fff}
@media (max-width:480px){.top h1{font-size:22px}.panel{padding:16px 14px}.card .value{font-size:21px}.dropzone{margin-left:0;width:100%;flex-wrap:wrap}}
@media (max-width:420px){.related-demos{padding:12px}.related-demos .rd-sub{font-size:11.5px}.related-demos a{font-size:11.5px;padding:4px 9px}}
@media print{body{background:#fff}.top{background:#fff;color:#101828;padding:10px 0 8px;border-bottom:2px solid #101828}.top .eyebrow,.top .sub{color:#475467}.top h1{font-size:20px}.toolbar,.related-demos,.drop-hint,.drop-overlay,#csvStatus,#csvError,.cards-note{display:none!important}.panel,.card{box-shadow:none;border-color:#98a2b3;break-inside:avoid}main{padding:8px 0;gap:8px}.table-wrap{overflow:visible}.cards{grid-template-columns:repeat(4,1fr);gap:8px}.card{padding:9px 11px;border-radius:8px}.card .label{font-size:10.5px}.card .value{font-size:18px;margin:2px 0 0}.card .sub{font-size:10px}.pill,.wow,.tag{-webkit-print-color-adjust:exact;print-color-adjust:exact}.panel{padding:12px 14px}.panel h2{font-size:14px;margin-bottom:8px}thead{display:table-header-group}tr{break-inside:avoid}footer{font-size:10px}}
"""

REPORT_JS = r"""
(function () {
  "use strict";
  var REQUIRED = ["week","week_start","region","channel","revenue_target_krw","revenue_actual_krw",
    "units_target","units_sold","inventory_end_units","budget_planned_krw","budget_spent_krw","on_time_delivery_pct"];
  var INT_COLS = ["revenue_target_krw","revenue_actual_krw","units_target","units_sold",
    "inventory_end_units","budget_planned_krw","budget_spent_krw"];
  var FLOAT_COLS = ["on_time_delivery_pct"];
  var BLUE = "#2f5df5", GREEN = "#12b76a", AMBER = "#f79009", RED = "#f04438";

  var initialRows = JSON.parse(document.getElementById("initialRows").textContent);
  var state = { rows: initialRows, region: "all", dataset: "샘플(합성) 데이터" };

  function esc(v) {
    return String(v).replace(/[&<>"']/g, function (c) {
      return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
    });
  }
  function pct(num, den) { return den ? num / den * 100.0 : 0.0; }
  function fmtWonCompact(n) {
    var sign = n < 0 ? "-" : ""; n = Math.abs(n);
    if (n >= 100000000) return sign + (n / 100000000).toFixed(1) + "억 원";
    if (n >= 10000) return sign + Math.round(n / 10000).toLocaleString("ko-KR") + "만 원";
    return sign + Math.round(n).toLocaleString("ko-KR") + "원";
  }
  function fmtWonFull(n) { return Math.round(n).toLocaleString("ko-KR") + "원"; }
  function fmtAxisWon(v) {
    if (v === 0) return "0";
    if (v >= 100000000) return (v / 100000000) + "억";
    if (v >= 10000) return (v / 10000) + "만";
    return String(v);
  }
  function niceMax(v) {
    if (v <= 0) return 1.0;
    var exp = Math.floor(Math.log10(v));
    var base = Math.pow(10, exp);
    var muls = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (var i = 0; i < muls.length; i++) {
      if (v <= muls[i] * base) return muls[i] * base;
    }
    return 10 * base;
  }
  function toneFor(v) { return v >= 100 ? "good" : (v >= 95 ? "warn" : "bad"); }
  function badge(v) { return '<span class="pill ' + toneFor(v) + '">' + v.toFixed(1) + '%</span>'; }
  function cellTone(v) {
    var cls = {good: "num-good", warn: "num-warn", bad: "num-bad"}[toneFor(v)];
    return '<td class="' + cls + '">' + v.toFixed(1) + '%</td>';
  }
  function wowBadge(pp) {
    if (pp === null || pp === undefined) return '<span class="wow flat">—</span>';
    var cls = pp > 0.05 ? "up" : (pp < -0.05 ? "down" : "flat");
    var arrow = pp > 0.05 ? "▲" : (pp < -0.05 ? "▼" : "■");
    var sign = pp > 0 ? "+" : "";
    return '<span class="wow ' + cls + '">' + arrow + " " + sign + pp.toFixed(1) + "%p</span>";
  }
  // ---------- v0.7: 목표·전주 대비 배지 ----------
  function pctChangeBadge(v) {
    if (v === null || v === undefined) return '<span class="wow flat">—</span>';
    var cls = v > 0.05 ? "up" : (v < -0.05 ? "down" : "flat");
    var arrow = v > 0.05 ? "▲" : (v < -0.05 ? "▼" : "■");
    var sign = v > 0 ? "+" : "";
    return '<span class="wow ' + cls + '">' + arrow + " " + sign + v.toFixed(1) + "%</span>";
  }
  function unitsDeltaBadge(v) {
    if (v === null || v === undefined) return '<span class="wow flat">—</span>';
    if (v === 0) return '<span class="wow flat">■ 0 units</span>';
    var arrow = v > 0 ? "▲" : "▼";
    var sign = v > 0 ? "+" : "";
    return '<span class="wow flat">' + arrow + " " + sign + Math.round(v).toLocaleString("ko-KR") + " units</span>";
  }
  function otdTone(v) { return v >= 95 ? "good" : (v >= 90 ? "warn" : "bad"); }
  function otdBadge(v) {
    var tone = otdTone(v);
    var label = {good: "목표 95% 충족", warn: "목표 95% 근접", bad: "목표 95% 미달"}[tone];
    return '<span class="pill ' + tone + '">' + label + '</span>';
  }
  function budgetTone(rate) { return rate <= 100 ? "good" : (rate <= 105 ? "warn" : "bad"); }
  function budgetBadge(rate) {
    var tone = budgetTone(rate);
    var label = {good: "예산 내", warn: "소폭 초과", bad: "예산 초과"}[tone];
    return '<span class="pill ' + tone + '">' + label + '</span>';
  }

  // ---------- CSV 파싱 (RFC 4180 인용부호 지원) ----------
  function parseCsv(text) {
    if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1);
    var rows = [], row = [], field = "", inQ = false, i = 0, c;
    while (i < text.length) {
      c = text[i];
      if (inQ) {
        if (c === '"') {
          if (text[i + 1] === '"') { field += '"'; i += 2; continue; }
          inQ = false; i++; continue;
        }
        field += c; i++; continue;
      }
      if (c === '"') { inQ = true; i++; continue; }
      if (c === ",") { row.push(field); field = ""; i++; continue; }
      if (c === "\r") { i++; continue; }
      if (c === "\n") { row.push(field); rows.push(row); row = []; field = ""; i++; continue; }
      field += c; i++;
    }
    if (field.length > 0 || row.length > 0) { row.push(field); rows.push(row); }
    return rows.filter(function (r) { return r.length > 1 || (r.length === 1 && r[0].trim() !== ""); });
  }

  function csvError(message, row, col, hint) {
    var err = new Error(message);
    err.row = row || null; err.col = col || null; err.hint = hint || "";
    return err;
  }
  function rowsFromCsv(text) {
    var table = parseCsv(text);
    if (!table.length) {
      throw csvError("CSV가 비어 있습니다.", null, null, "1행에 헤더(12개 컬럼), 2행부터 데이터를 넣어 주세요. 헤더와 예시 행은 ‘샘플 CSV 템플릿 다운로드’로 받을 수 있습니다.");
    }
    var header = table[0].map(function (h) { return h.trim(); });
    if (header.length === 1 && header[0].indexOf(";") !== -1) {
      throw csvError("헤더가 세미콜론(;)으로 구분되어 있습니다.", 1, null, "쉼표(,)로 구분된 CSV로 저장한 뒤 다시 올려 주세요.");
    }
    if (table.length < 2) {
      throw csvError("헤더 행만 있고 데이터 행이 없습니다.", 1, null, "2행부터 최소 1건의 주차 데이터를 채워 주세요.");
    }
    var missing = REQUIRED.filter(function (c) { return header.indexOf(c) === -1; });
    if (missing.length) {
      throw csvError("필수 컬럼 " + missing.length + "개가 없습니다: " + missing.join(", "), 1, missing.join(", "),
        "받은 헤더: " + header.join(", ") + " — 필요한 12개 컬럼: " + REQUIRED.join(", "));
    }
    var idx = {};
    REQUIRED.forEach(function (c) { idx[c] = header.indexOf(c); });
    var out = [], lines = [], skipped = [];
    for (var r = 1; r < table.length; r++) {
      var raw = table[r];
      var week = (raw[idx.week] || "").trim();
      if (!week) { skipped.push(r + 1); continue; }
      var row = {};
      REQUIRED.forEach(function (c) { row[c] = (raw[idx[c]] || "").trim(); });
      for (var a = 0; a < INT_COLS.length; a++) {
        var col = INT_COLS[a];
        var num = Number(row[col].replace(/,/g, ""));
        if (!isFinite(num) || row[col] === "") {
          throw csvError((r + 1) + "행 '" + col + "' 값이 숫자가 아닙니다: '" + row[col] + "'", r + 1, col,
            "쉼표 없는 숫자(예: 1000000 · 1,000,000도 허용)로 적어 주세요. 컬럼 순서가 템플릿과 같은지도 확인하세요.");
        }
        row[col] = Math.round(num);
      }
      for (var b = 0; b < FLOAT_COLS.length; b++) {
        var fc = FLOAT_COLS[b];
        var fn = Number(row[fc].replace(/,/g, ""));
        if (!isFinite(fn) || row[fc] === "") {
          throw csvError((r + 1) + "행 '" + fc + "' 값이 숫자가 아닙니다: '" + row[fc] + "'", r + 1, fc,
            "0~100 사이 숫자(예: 95.5)로 적어 주세요.");
        }
        row[fc] = fn;
      }
      out.push(row);
      lines.push(r);
    }
    if (!out.length) {
      throw csvError("CSV에 데이터 행이 없습니다.", null, "week", "week 값이 비어 있지 않은 행이 최소 1건 필요합니다.");
    }
    return out;
  }

  // ---------- 집계 (Python aggregate 와 동일 로직) ----------
  function aggregate(rows) {
    var weeks = {}, order = [];
    rows.forEach(function (r) {
      if (!(r.week in weeks)) { weeks[r.week] = r.week_start; order.push(r.week); }
    });
    order.sort(function (a, b) {
      if (weeks[a] < weeks[b]) return -1;
      if (weeks[a] > weeks[b]) return 1;
      return a < b ? -1 : (a > b ? 1 : 0);
    });
    var weeklySrc = {}, regionSrc = {};
    rows.forEach(function (r) {
      (weeklySrc[r.week] = weeklySrc[r.week] || []).push(r);
      (regionSrc[r.region] = regionSrc[r.region] || []).push(r);
    });
    var weekly = order.map(function (w) {
      var rs = weeklySrc[w];
      function sum(k) { return rs.reduce(function (s, r) { return s + r[k]; }, 0); }
      return {
        week: w, week_start: weeks[w],
        target: sum("revenue_target_krw"), actual: sum("revenue_actual_krw"),
        units_target: sum("units_target"), units_sold: sum("units_sold"),
        inventory_end: sum("inventory_end_units"),
        budget_planned: sum("budget_planned_krw"), budget_spent: sum("budget_spent_krw"),
        otd: rs.reduce(function (s, r) { return s + r.on_time_delivery_pct; }, 0) / rs.length
      };
    });
    weekly.forEach(function (w, i) {
      w.ach = pct(w.actual, w.target);
      if (i === 0) {
        w.wow_pp = null; w.wow_actual_pct = null; w.wow_units_pct = null;
        w.wow_otd_pp = null; w.wow_inventory_delta = null; w.wow_budget_pp = null;
      } else {
        var prev = weekly[i - 1];
        w.wow_pp = w.ach - prev.ach;
        w.wow_actual_pct = pct(w.actual - prev.actual, prev.actual);
        w.wow_units_pct = pct(w.units_sold - prev.units_sold, prev.units_sold);
        w.wow_otd_pp = w.otd - prev.otd;
        w.wow_inventory_delta = w.inventory_end - prev.inventory_end;
        w.wow_budget_pp = pct(w.budget_spent, w.budget_planned) - pct(prev.budget_spent, prev.budget_planned);
      }
    });
    var regionNames = Object.keys(regionSrc).sort(function (a, b) {
      var sa = regionSrc[a].reduce(function (s, r) { return s + r.revenue_actual_krw; }, 0);
      var sb = regionSrc[b].reduce(function (s, r) { return s + r.revenue_actual_krw; }, 0);
      return sb - sa;
    });
    var regions = regionNames.map(function (name) {
      var rs = regionSrc[name], byWeek = {};
      rs.forEach(function (r) { byWeek[r.week] = r; });
      var series = order.map(function (w) {
        var r = byWeek[w];
        return (r && r.revenue_target_krw) ? r.revenue_actual_krw / r.revenue_target_krw * 100 : null;
      });
      function sum(k) { return rs.reduce(function (s, r) { return s + r[k]; }, 0); }
      return {
        region: name, channel: rs.length ? rs[0].channel : "",
        target: sum("revenue_target_krw"), actual: sum("revenue_actual_krw"),
        units_target: sum("units_target"), units_sold: sum("units_sold"),
        budget_planned: sum("budget_planned_krw"), budget_spent: sum("budget_spent_krw"),
        otd: rs.reduce(function (s, r) { return s + r.on_time_delivery_pct; }, 0) / rs.length,
        weekly_ach: series.map(function (v) { return v === null ? 0.0 : v; })
      };
    });
    function total(k) { return rows.reduce(function (s, r) { return s + r[k]; }, 0); }
    var totals = {
      target: total("revenue_target_krw"), actual: total("revenue_actual_krw"),
      units_target: total("units_target"), units_sold: total("units_sold"),
      inventory_end: weekly.length ? weekly[weekly.length - 1].inventory_end : 0,
      budget_planned: total("budget_planned_krw"), budget_spent: total("budget_spent_krw"),
      otd: rows.reduce(function (s, r) { return s + r.on_time_delivery_pct; }, 0) / rows.length
    };
    return {
      weekly: weekly, regions: regions, totals: totals,
      n_weeks: order.length, n_regions: regions.length,
      first_week: order.length ? order[0] : "", last_week: order.length ? order[order.length - 1] : "",
      last_actual_wow_pct: weekly.length ? weekly[weekly.length - 1].wow_actual_pct : null
    };
  }

  // ---------- SVG (Python 렌더와 동일 모양) ----------
  function svgGroupedBars(labels, sa, sb, width, height) {
    width = width || 960; height = height || 340;
    var n = Math.max(1, labels.length);
    var ml = 72, mr = 16, mt = 40, mb = 40;
    var pw = width - ml - mr, ph = height - mt - mb;
    var maxV = 0;
    sa.forEach(function (v) { if (v > maxV) maxV = v; });
    sb.forEach(function (v) { if (v > maxV) maxV = v; });
    var vmax = niceMax(maxV * 1.05);
    var out = ['<svg viewBox="0 0 ' + width + " " + height + '" width="100%" role="img" ' +
      'aria-label="주차별 매출 목표 대비 실적 막대 차트" xmlns="http://www.w3.org/2000/svg">'];
    for (var i = 0; i < 5; i++) {
      var val = vmax * i / 4, y = mt + ph - (ph * i / 4);
      out.push('<line x1="' + ml + '" y1="' + y.toFixed(1) + '" x2="' + (width - mr) + '" y2="' + y.toFixed(1) +
        '" stroke="#e4e7ec" stroke-width="1"/>');
      out.push('<text x="' + (ml - 8) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="#667085">' +
        esc(fmtAxisWon(val)) + '</text>');
    }
    var gw = pw / n, bw = Math.min(24.0, gw / 3.4);
    for (var k = 0; k < labels.length; k++) {
      var cx = ml + gw * k + gw / 2;
      var pairs = [[sa, BLUE], [sb, GREEN]];
      for (var j = 0; j < 2; j++) {
        var series = pairs[j][0], color = pairs[j][1];
        var h = ph * ((k < series.length ? series[k] : 0) / vmax);
        var x = cx - bw - 2 + j * (bw + 4), yy = mt + ph - h;
        out.push('<rect x="' + x.toFixed(1) + '" y="' + yy.toFixed(1) + '" width="' + bw.toFixed(1) +
          '" height="' + Math.max(h, 0).toFixed(1) + '" rx="3" fill="' + color + '"/>');
      }
      out.push('<text x="' + cx.toFixed(1) + '" y="' + (height - mb + 20) + '" text-anchor="middle" font-size="11" fill="#475467">' +
        esc(labels[k]) + "</text>");
    }
    out.push('<rect x="' + ml + '" y="10" width="12" height="12" rx="2" fill="' + BLUE + '"/>');
    out.push('<text x="' + (ml + 18) + '" y="20" font-size="12" fill="#344054">목표</text>');
    out.push('<rect x="' + (ml + 58) + '" y="10" width="12" height="12" rx="2" fill="' + GREEN + '"/>');
    out.push('<text x="' + (ml + 76) + '" y="20" font-size="12" fill="#344054">실적</text>');
    out.push("</svg>");
    return out.join("");
  }

  function svgRegionBars(regions, width) {
    width = width || 560;
    var rowH = 42, ml = 96, mr = 60, mt = 20, mb = 28;
    var height = mt + mb + rowH * Math.max(1, regions.length);
    var maxPct = 100;
    regions.forEach(function (r) { var v = pct(r.actual, r.target); if (v > maxPct) maxPct = v; });
    var scaleMax = Math.max(120.0, Math.ceil(maxPct / 10) * 10);
    var pw = width - ml - mr;
    var out = ['<svg viewBox="0 0 ' + width + " " + height + '" width="100%" role="img" ' +
      'aria-label="권역별 매출 달성률" xmlns="http://www.w3.org/2000/svg">'];
    [0, 50, 100, scaleMax].forEach(function (gv) {
      var x = ml + pw * gv / scaleMax;
      var dash = gv === 100 ? ' stroke-dasharray="4 4"' : "";
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + (mt - 4) + '" x2="' + x.toFixed(1) + '" y2="' + (height - mb) +
        '" stroke="#d0d5dd" stroke-width="1"' + dash + "/>");
      out.push('<text x="' + x.toFixed(1) + '" y="' + (height - mb + 16) + '" text-anchor="middle" font-size="11" fill="#667085">' +
        gv + "%</text>");
    });
    regions.forEach(function (r, i) {
      var y = mt + i * rowH, v = pct(r.actual, r.target);
      var color = v >= 100 ? GREEN : (v >= 95 ? AMBER : RED);
      var bw = pw * Math.min(v, scaleMax) / scaleMax;
      out.push('<text x="' + (ml - 10) + '" y="' + (y + 22) + '" text-anchor="end" font-size="13" fill="#344054">' + esc(r.region) + "</text>");
      out.push('<rect x="' + ml + '" y="' + (y + 8) + '" width="' + Math.max(bw, 2).toFixed(1) + '" height="22" rx="4" fill="' + color + '"/>');
      out.push('<text x="' + (ml + bw + 8).toFixed(1) + '" y="' + (y + 24) + '" font-size="12" font-weight="600" fill="#344054">' + v.toFixed(1) + "%</text>");
    });
    out.push("</svg>");
    return out.join("");
  }

  function svgSparkline(values) {
    if (!values || !values.length) return "";
    var width = 120, height = 30;
    var lo = Math.min.apply(null, values), hi = Math.max.apply(null, values);
    var pad = (hi - lo) * 0.15 || 2.0;
    lo -= pad; hi += pad;
    var pts = [], n = values.length;
    for (var i = 0; i < n; i++) {
      var x = 3 + (width - 6) * (n > 1 ? i / (n - 1) : 0.5);
      var y = height - 3 - (height - 6) * (values[i] - lo) / (hi - lo);
      pts.push(x.toFixed(1) + "," + y.toFixed(1));
    }
    var baseline = "";
    if (lo <= 100 && 100 <= hi) {
      var yb = height - 3 - (height - 6) * (100 - lo) / (hi - lo);
      baseline = '<line x1="2" y1="' + yb.toFixed(1) + '" x2="' + (width - 2) + '" y2="' + yb.toFixed(1) +
        '" stroke="#98a2b3" stroke-width="1" stroke-dasharray="2 2"/>';
    }
    return '<svg viewBox="0 0 ' + width + " " + height + '" width="' + width + '" height="' + height +
      '" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="주간 달성률 추이">' + baseline +
      '<polyline points="' + pts.join(" ") + '" fill="none" stroke="' + BLUE +
      '" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  }

  // ---------- 렌더 ----------
  var $ = function (id) { return document.getElementById(id); };

  function render() {
    var allRows = state.rows;
    var filtered = state.region === "all" ? allRows : allRows.filter(function (r) { return r.region === state.region; });
    if (!filtered.length) filtered = allRows;
    var data = aggregate(filtered);
    var t = data.totals;
    var ach = pct(t.actual, t.target), unitsAch = pct(t.units_sold, t.units_target);
    var budgetRate = pct(t.budget_spent, t.budget_planned);

    // 헤더 부제
    $("subline").innerHTML = esc(data.first_week) + " ~ " + esc(data.last_week) + " · " + data.n_weeks + "주 · " +
      data.n_regions + "개 권역 · <span class=\"tag\">" + esc(state.dataset) + "</span>" +
      (state.region !== "all" ? " · <span class=\"tag\">필터: " + esc(state.region) + "</span>" : "");

    // 권역 칩
    var names = [];
    allRows.forEach(function (r) { if (names.indexOf(r.region) === -1) names.push(r.region); });
    var chips = '<span class="tb-label">권역 필터</span>' +
      '<button type="button" class="chip' + (state.region === "all" ? " active" : "") + '" data-region="all">전체 (' + names.length + ')</button>';
    names.forEach(function (n) {
      chips += '<button type="button" class="chip' + (state.region === n ? " active" : "") + '" data-region="' + esc(n) + '">' + esc(n) + "</button>";
    });
    $("regionChips").innerHTML = chips;

    // 카드
    var wow = data.last_actual_wow_pct;
    var wowCls = wow === null ? "neutral" : (wow >= 0 ? "good" : "bad");
    var wowText = wow === null ? "—" : ((wow >= 0 ? "+" : "") + wow.toFixed(1) + "%");
    var lastW = data.weekly.length ? data.weekly[data.weekly.length - 1] : {};
    function orNull(v) { return v === undefined ? null : v; }
    $("cards").innerHTML =
      '<div class="card"><p class="label">총 매출 실적</p><p class="value">' + esc(fmtWonCompact(t.actual)) +
        '</p><p class="sub">목표 ' + esc(fmtWonCompact(t.target)) + " · 목표 대비 " + pctChangeBadge(ach - 100) + "</p></div>" +
      '<div class="card"><p class="label">매출 달성률</p><p class="value">' + ach.toFixed(1) +
        '%</p><p class="sub">목표 대비 실적' + badge(ach) + "</p></div>" +
      '<div class="card"><p class="label">전주 대비 매출 (WoW)</p><p class="value">' + wowText +
        '</p><p class="sub">직전 주 실적 대비<span class="pill ' + wowCls + '">WoW</span></p></div>' +
      '<div class="card"><p class="label">수량 달성률</p><p class="value">' + unitsAch.toFixed(1) +
        '%</p><p class="sub">' + t.units_sold.toLocaleString("ko-KR") + " / " + t.units_target.toLocaleString("ko-KR") + " units" + badge(unitsAch) + pctChangeBadge(orNull(lastW.wow_units_pct)) + "</p></div>" +
      '<div class="card"><p class="label">예산 집행률</p><p class="value">' + budgetRate.toFixed(1) +
        '%</p><p class="sub">' + esc(fmtWonCompact(t.budget_spent)) + " / " + esc(fmtWonCompact(t.budget_planned)) + budgetBadge(budgetRate) + wowBadge(orNull(lastW.wow_budget_pp)) + "</p></div>" +
      '<div class="card"><p class="label">평균 정시 납품(OTD)</p><p class="value">' + t.otd.toFixed(1) +
        '%</p><p class="sub">권역별 단순 평균' + otdBadge(t.otd) + wowBadge(orNull(lastW.wow_otd_pp)) + "</p></div>" +
      '<div class="card"><p class="label">기말 재고</p><p class="value">' + t.inventory_end.toLocaleString("ko-KR") +
        '</p><p class="sub">최종 주차 합계 (units)' + unitsDeltaBadge(orNull(lastW.wow_inventory_delta)) + "</p></div>";

    // 주차별 차트
    var labels = data.weekly.map(function (w) { return w.week; });
    $("weekChart").innerHTML = svgGroupedBars(labels,
      data.weekly.map(function (w) { return w.target; }),
      data.weekly.map(function (w) { return w.actual; }));
    $("regionBars").innerHTML = svgRegionBars(data.regions);

    // 주요 지표 요약
    var kv = [
      ["분석 기간", data.first_week + " ~ " + data.last_week + " (" + data.n_weeks + "주)"],
      ["권역 수", data.n_regions + "개"],
      ["총 매출 목표", fmtWonFull(t.target)],
      ["총 매출 실적", fmtWonFull(t.actual)],
      ["목표 대비 차액", (t.actual - t.target >= 0 ? "+" : "") + Math.round(t.actual - t.target).toLocaleString("ko-KR") + "원"],
      ["예산 집행 잔액", fmtWonFull(t.budget_planned - t.budget_spent)],
      ["평균 OTD", t.otd.toFixed(1) + "%"],
      ["최근 주 WoW 달성률 변화", data.weekly.length && data.weekly[data.weekly.length - 1].wow_pp !== null
        ? (data.weekly[data.weekly.length - 1].wow_pp >= 0 ? "+" : "") + data.weekly[data.weekly.length - 1].wow_pp.toFixed(1) + "%p"
        : "—"]
    ];
    $("kvList").innerHTML = kv.map(function (it) {
      return "<dt>" + esc(it[0]) + "</dt><dd>" + esc(it[1]) + "</dd>";
    }).join("");

    // 권역별 표
    $("regionBody").innerHTML = data.regions.map(function (r) {
      return "<tr><td><strong>" + esc(r.region) + "</strong></td><td>" + esc(r.channel) + "</td>" +
        "<td>" + fmtWonFull(r.target) + "</td><td>" + fmtWonFull(r.actual) + "</td>" +
        cellTone(pct(r.actual, r.target)) + cellTone(pct(r.units_sold, r.units_target)) +
        cellTone(pct(r.budget_spent, r.budget_planned)) + "<td>" + r.otd.toFixed(1) + "%</td>" +
        "<td>" + svgSparkline(r.weekly_ach) + "</td></tr>";
    }).join("");

    // 주차별 표 (WoW 포함)
    $("weekBody").innerHTML = data.weekly.map(function (w) {
      return "<tr><td><strong>" + esc(w.week) + "</strong></td><td>" + esc(w.week_start) + "</td>" +
        "<td>" + fmtWonFull(w.target) + "</td><td>" + fmtWonFull(w.actual) + "</td>" +
        cellTone(w.ach) + "<td>" + wowBadge(w.wow_pp) + "</td>" +
        "<td>" + w.units_sold.toLocaleString("ko-KR") + " / " + w.units_target.toLocaleString("ko-KR") + "</td>" +
        "<td>" + w.inventory_end.toLocaleString("ko-KR") + "</td>" + cellTone(pct(w.budget_spent, w.budget_planned)) +
        "<td>" + w.otd.toFixed(1) + "%</td></tr>";
    }).join("");
    $("totalRow").innerHTML = "<tr><td><strong>합계</strong></td><td>—</td><td>" + fmtWonFull(t.target) +
      "</td><td>" + fmtWonFull(t.actual) + "</td>" + cellTone(ach) +
      "<td>" + (wow === null ? "—" : wowBadge(wow)) + "</td><td>" + t.units_sold.toLocaleString("ko-KR") + " / " +
      t.units_target.toLocaleString("ko-KR") + "</td><td>" + t.inventory_end.toLocaleString("ko-KR") + "</td>" +
      cellTone(budgetRate) + "<td>" + t.otd.toFixed(1) + "%</td></tr>";
  }

  // ---------- 이벤트 ----------
  $("regionChips").addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("button.chip") : null;
    if (!btn) return;
    state.region = btn.getAttribute("data-region") || "all";
    render();
  });

  function setStatus(msg, cls) {
    var el = $("csvStatus");
    el.textContent = msg;
    el.className = "status" + (cls ? " " + cls : "");
  }

  function clearCsvError() {
    var box = $("csvError");
    if (!box) return;
    box.hidden = true;
    box.innerHTML = "";
  }

  function renderCsvError(err) {
    var box = $("csvError");
    if (!box) return;
    var where = [];
    if (err && err.row) where.push("행: " + err.row + "행");
    if (err && err.col) where.push("컬럼: " + err.col);
    box.innerHTML = "<strong>CSV를 불러오지 못했습니다 — 기존 데이터는 그대로 유지합니다.</strong>" +
      "<ul><li>" + esc(err && err.message ? err.message : err) + "</li>" +
      (where.length ? "<li>" + esc(where.join(" · ")) + "</li>" : "") +
      (err && err.hint ? "<li class='hint'>" + esc(err.hint) + "</li>" : "") + "</ul>";
    box.hidden = false;
  }

  function loadCsvText(text, name) {
    try {
      var rows = rowsFromCsv(text);
      state.rows = rows;
      state.region = "all";
      state.dataset = name + " (" + rows.length + "행)";
      clearCsvError();
      render();
      setStatus("불러옴: " + name + " — " + rows.length + "행을 브라우저에서 다시 집계했습니다 (업로드 없음).", "ok");
    } catch (err) {
      renderCsvError(err);
      setStatus("CSV 오류: " + (err && err.message ? err.message : err), "err");
    }
  }

  var csvInput = $("csvInput");
  $("csvPickBtn").addEventListener("click", function () { csvInput.click(); });
  csvInput.addEventListener("change", function () {
    var f = csvInput.files && csvInput.files[0];
    if (!f) return;
    var reader = new FileReader();
    reader.onload = function () { loadCsvText(String(reader.result), f.name); };
    reader.readAsText(f, "utf-8");
    csvInput.value = "";
  });

  // ---------- 드래그 앤 드롭 (v0.7: 페이지 어디에나 끌어다 놓기) ----------
  var dz = $("dropZone");
  var dropOverlay = $("dropOverlay");
  var dragDepth = 0;
  function hasFiles(ev) {
    var dt = ev.dataTransfer;
    if (!dt) return false;
    if (dt.types && Array.prototype.indexOf.call(dt.types, "Files") !== -1) return true;
    return !!(dt.files && dt.files.length);
  }
  function showOverlay(show) {
    if (!dropOverlay) return;
    if (show) dropOverlay.removeAttribute("hidden"); else dropOverlay.setAttribute("hidden", "");
  }
  function readDroppedFile(f) {
    if (!f) return;
    if (!/\.csv$/i.test(f.name) && String(f.type || "").indexOf("csv") === -1) {
      var err = csvError("CSV 파일만 불러올 수 있습니다: " + f.name, null, null,
        "확장자가 .csv 인 파일을 끌어다 놓아 주세요.");
      renderCsvError(err);
      setStatus("CSV 오류: " + f.name + " 은(는) CSV 파일이 아닙니다.", "err");
      return;
    }
    var reader = new FileReader();
    reader.onload = function () { loadCsvText(String(reader.result), f.name); };
    reader.readAsText(f, "utf-8");
  }
  ["dragenter", "dragover"].forEach(function (evName) {
    dz.addEventListener(evName, function (ev) { ev.preventDefault(); dz.classList.add("drag"); });
  });
  ["dragleave", "drop"].forEach(function (evName) {
    dz.addEventListener(evName, function (ev) { ev.preventDefault(); dz.classList.remove("drag"); });
  });
  dz.addEventListener("drop", function (ev) {
    dragDepth = 0; showOverlay(false);
    var f = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
    if (f) readDroppedFile(f);
  });
  window.addEventListener("dragenter", function (ev) {
    if (!hasFiles(ev)) return;
    ev.preventDefault(); dragDepth++; showOverlay(true);
  });
  window.addEventListener("dragover", function (ev) {
    if (!hasFiles(ev)) return;
    ev.preventDefault(); showOverlay(true);
  });
  window.addEventListener("dragleave", function (ev) {
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) showOverlay(false);
  });
  window.addEventListener("drop", function (ev) {
    ev.preventDefault();
    dragDepth = 0; showOverlay(false);
    if (dz.contains(ev.target)) return;
    var f = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
    if (f) readDroppedFile(f);
  });

  $("resetBtn").addEventListener("click", function () {
    state.rows = initialRows;
    state.region = "all";
    state.dataset = "샘플(합성) 데이터";
    clearCsvError();
    render();
    setStatus("샘플 데이터로 초기화했습니다 — 샘플(합성) 데이터 48행으로 되돌아왔습니다.", "");
  });

  // 인쇄 / PDF 저장 (v0.4) — @media print 에서 툴바·관련 데모 바를 숨긴다
  var printBtn = $("printBtn");
  if (printBtn) printBtn.addEventListener("click", function () { window.print(); });

  // ---------- 샘플 CSV 템플릿 다운로드 (v0.5) ----------
  function csvCell(v) {
    var s = String(v === null || v === undefined ? "" : v);
    return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function buildTemplateCsv(rows, limit) {
    var out = [REQUIRED.join(",")];
    rows.slice(0, limit || 8).forEach(function (r) {
      out.push(REQUIRED.map(function (c) { return csvCell(r[c]); }).join(","));
    });
    return out.join("\r\n") + "\r\n";
  }
  function downloadText(name, text, mime, omitBom) {
    var blob = new Blob([omitBom ? text : "\ufeff" + text], { type: mime || "text/csv;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }
  var templateBtn = $("templateBtn");
  if (templateBtn) templateBtn.addEventListener("click", function () {
    downloadText("sample_kpi_template.csv", buildTemplateCsv(initialRows, 8));
    setStatus("샘플 CSV 템플릿(sample_kpi_template.csv)을 내려받았습니다 — 헤더와 8개 샘플 행이 들어 있어 그대로 다시 업로드해 볼 수 있습니다.", "ok");
  });

  // ---------- v0.6: 현재 필터 결과 CSV/JSON 내보내기 ----------
  function currentFilteredRows() {
    if (state.region === "all") return state.rows.slice();
    return state.rows.filter(function (r) { return r.region === state.region; });
  }
  function buildResultCsv(rows) {
    var out = [REQUIRED.join(",")];
    rows.forEach(function (r) {
      out.push(REQUIRED.map(function (c) { return csvCell(r[c]); }).join(","));
    });
    return out.join("\r\n") + "\r\n";
  }
  function buildResultJson(rows) {
    return JSON.stringify({
      exported_at: new Date().toISOString(),
      dataset: state.dataset,
      filter: { region: state.region },
      row_count: rows.length,
      summary: aggregate(rows),
      rows: rows
    }, null, 2) + "\n";
  }
  function exportStamp() {
    var d = new Date();
    function p(n) { return n < 10 ? "0" + n : String(n); }
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "_" + p(d.getHours()) + p(d.getMinutes());
  }
  function exportBaseName() {
    var tag = state.region === "all" ? "all" : String(state.region).replace(/\s+/g, "_");
    return "kpi_result_" + tag + "_" + exportStamp();
  }
  var exportCsvBtn = $("exportCsvBtn");
  if (exportCsvBtn) exportCsvBtn.addEventListener("click", function () {
    var rows = currentFilteredRows();
    var name = exportBaseName() + ".csv";
    downloadText(name, buildResultCsv(rows), "text/csv;charset=utf-8");
    setStatus("현재 필터 결과 " + rows.length + "행을 " + name + " 로 내보냈습니다 (UTF-8 BOM — Excel에서 바로 열립니다).", "ok");
  });
  var exportJsonBtn = $("exportJsonBtn");
  if (exportJsonBtn) exportJsonBtn.addEventListener("click", function () {
    var rows = currentFilteredRows();
    var name = exportBaseName() + ".json";
    downloadText(name, buildResultJson(rows), "application/json;charset=utf-8", true);
    setStatus("현재 필터 결과 " + rows.length + "행과 요약 지표를 " + name + " 로 내보냈습니다.", "ok");
  });

  render();
  setStatus("샘플 데이터 표시 중 — 같은 컬럼의 CSV를 선택하거나 여기로 끌어다 놓으면 업로드 없이 바로 다시 집계합니다.", "");
})();
"""


def badge(v: float) -> str:
    return f'<span class="pill {tone_for(v)}">{v:.1f}%</span>'


def cell_tone(v: float) -> str:
    cls = {"good": "num-good", "warn": "num-warn", "bad": "num-bad"}[tone_for(v)]
    return f'<td class="{cls}">{v:.1f}%</td>'


def wow_badge(pp) -> str:
    if pp is None:
        return '<span class="wow flat">—</span>'
    cls = "up" if pp > 0.05 else ("down" if pp < -0.05 else "flat")
    arrow = "▲" if pp > 0.05 else ("▼" if pp < -0.05 else "■")
    sign = "+" if pp > 0 else ""
    return f'<span class="wow {cls}">{arrow} {sign}{pp:.1f}%p</span>'


def pct_change_badge(value) -> str:
    """v0.7: 전주·목표 대비 % 변화 배지 (▲/▼)."""
    if value is None:
        return '<span class="wow flat">—</span>'
    cls = "up" if value > 0.05 else ("down" if value < -0.05 else "flat")
    arrow = "▲" if value > 0.05 else ("▼" if value < -0.05 else "■")
    sign = "+" if value > 0 else ""
    return f'<span class="wow {cls}">{arrow} {sign}{value:.1f}%</span>'


def units_delta_badge(value) -> str:
    """v0.7: 재고 등 단위(units) 증감 배지 — 색상 중립."""
    if value is None:
        return '<span class="wow flat">—</span>'
    if value == 0:
        return '<span class="wow flat">■ 0 units</span>'
    arrow = "▲" if value > 0 else "▼"
    sign = "+" if value > 0 else ""
    return f'<span class="wow flat">{arrow} {sign}{value:,.0f} units</span>'


def otd_tone(v: float) -> str:
    return "good" if v >= 95 else ("warn" if v >= 90 else "bad")


def otd_badge(v: float) -> str:
    tone = otd_tone(v)
    label = {"good": "목표 95% 충족", "warn": "목표 95% 근접", "bad": "목표 95% 미달"}[tone]
    return f'<span class="pill {tone}">{label}</span>'


def budget_tone(rate: float) -> str:
    return "good" if rate <= 100 else ("warn" if rate <= 105 else "bad")


def budget_badge(rate: float) -> str:
    tone = budget_tone(rate)
    label = {"good": "예산 내", "warn": "소폭 초과", "bad": "예산 초과"}[tone]
    return f'<span class="pill {tone}">{label}</span>'


def render_html(data: dict, rows: list[dict], title: str = "주간 KPI·실적 대시보드") -> str:
    t = data["totals"]
    weekly = data["weekly"]
    regions = data["regions"]

    ach = pct(t["actual"], t["target"])
    units_ach = pct(t["units_sold"], t["units_target"])
    budget_rate = pct(t["budget_spent"], t["budget_planned"])
    inv_last = t["inventory_end"]

    wow = data["last_actual_wow_pct"]
    wow_cls = "neutral" if wow is None else ("good" if wow >= 0 else "bad")
    wow_text = "—" if wow is None else f"{'+' if wow >= 0 else ''}{wow:.1f}%"
    last_week = weekly[-1] if weekly else {}
    units_wow = last_week.get("wow_units_pct")
    otd_wow = last_week.get("wow_otd_pp")
    inv_wow = last_week.get("wow_inventory_delta")
    budget_wow = last_week.get("wow_budget_pp")

    cards = f"""
    <section class="cards" id="cards">
      <div class="card"><p class="label">총 매출 실적</p><p class="value">{esc(fmt_won_compact(t['actual']))}</p><p class="sub">목표 {esc(fmt_won_compact(t['target']))} · 목표 대비 {pct_change_badge(ach - 100)}</p></div>
      <div class="card"><p class="label">매출 달성률</p><p class="value">{ach:.1f}%</p><p class="sub">목표 대비 실적{badge(ach)}</p></div>
      <div class="card"><p class="label">전주 대비 매출 (WoW)</p><p class="value">{wow_text}</p><p class="sub">직전 주 실적 대비<span class="pill {wow_cls}">WoW</span></p></div>
      <div class="card"><p class="label">수량 달성률</p><p class="value">{units_ach:.1f}%</p><p class="sub">{t['units_sold']:,} / {t['units_target']:,} units{badge(units_ach)}{pct_change_badge(units_wow)}</p></div>
      <div class="card"><p class="label">예산 집행률</p><p class="value">{budget_rate:.1f}%</p><p class="sub">{esc(fmt_won_compact(t['budget_spent']))} / {esc(fmt_won_compact(t['budget_planned']))}{budget_badge(budget_rate)}{wow_badge(budget_wow)}</p></div>
      <div class="card"><p class="label">평균 정시 납품(OTD)</p><p class="value">{t['otd']:.1f}%</p><p class="sub">권역별 단순 평균{otd_badge(t['otd'])}{wow_badge(otd_wow)}</p></div>
      <div class="card"><p class="label">기말 재고</p><p class="value">{inv_last:,}</p><p class="sub">최종 주차 합계 (units){units_delta_badge(inv_wow)}</p></div>
    </section>
    <p class="cards-note" id="cardsNote">배지: 매출·수량 달성률 초록 ≥100% · 주황 95~100% · 빨강 &lt;95% · 예산 집행률 100% 이하는 ‘예산 내’ · OTD 95% 이상 ‘목표 충족’. % / %p / units 배지는 가장 최근 주와 직전 주의 전주 대비 변화입니다.</p>"""

    weeks_labels = [w["week"] for w in weekly]
    chart = svg_grouped_bars(weeks_labels, [w["target"] for w in weekly], [w["actual"] for w in weekly])
    hbar = svg_region_bars(regions)

    region_rows = []
    for r in regions:
        ra = pct(r["actual"], r["target"])
        ru = pct(r["units_sold"], r["units_target"])
        rb = pct(r["budget_spent"], r["budget_planned"])
        region_rows.append(
            "<tr>"
            f"<td><strong>{esc(r['region'])}</strong></td>"
            f"<td>{esc(r['channel'])}</td>"
            f"<td>{fmt_won_full(r['target'])}</td>"
            f"<td>{fmt_won_full(r['actual'])}</td>"
            f"{cell_tone(ra)}"
            f"{cell_tone(ru)}"
            f"{cell_tone(rb)}"
            f"<td>{r['otd']:.1f}%</td>"
            f"<td>{svg_sparkline(r['weekly_ach'])}</td>"
            "</tr>"
        )

    week_rows = []
    for w in weekly:
        wa = w["ach"]
        wu = pct(w["units_sold"], w["units_target"])
        wb = pct(w["budget_spent"], w["budget_planned"])
        week_rows.append(
            "<tr>"
            f"<td><strong>{esc(w['week'])}</strong></td>"
            f"<td>{esc(w['week_start'])}</td>"
            f"<td>{fmt_won_full(w['target'])}</td>"
            f"<td>{fmt_won_full(w['actual'])}</td>"
            f"{cell_tone(wa)}"
            f"<td>{wow_badge(w['wow_pp'])}</td>"
            f"<td>{w['units_sold']:,} / {w['units_target']:,}</td>"
            f"<td>{w['inventory_end']:,}</td>"
            f"{cell_tone(wb)}"
            f"<td>{w['otd']:.1f}%</td>"
            "</tr>"
        )

    last_wow_pp = weekly[-1]["wow_pp"] if weekly else None
    last_wow_text = "—" if last_wow_pp is None else f"{'+' if last_wow_pp >= 0 else ''}{last_wow_pp:.1f}%p"

    total_row = (
        "<tr>"
        "<td><strong>합계</strong></td><td>—</td>"
        f"<td>{fmt_won_full(t['target'])}</td><td>{fmt_won_full(t['actual'])}</td>"
        f"{cell_tone(ach)}"
        f"<td>{'—' if wow is None else wow_badge(wow)}</td>"
        f"<td>{t['units_sold']:,} / {t['units_target']:,}</td>"
        f"<td>{inv_last:,}</td>"
        f"{cell_tone(budget_rate)}"
        f"<td>{t['otd']:.1f}%</td></tr>"
    )

    kv_items = "".join(
        f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>"
        for k, v in [
            ("분석 기간", f"{data['first_week']} ~ {data['last_week']} ({data['n_weeks']}주)"),
            ("권역 수", f"{data['n_regions']}개"),
            ("총 매출 목표", fmt_won_full(t["target"])),
            ("총 매출 실적", fmt_won_full(t["actual"])),
            ("목표 대비 차액", f"+{t['actual'] - t['target']:,}원" if t["actual"] >= t["target"] else f"{t['actual'] - t['target']:,}원"),
            ("예산 집행 잔액", fmt_won_full(t["budget_planned"] - t["budget_spent"])),
            ("평균 OTD", f"{t['otd']:.1f}%"),
            ("최근 주 WoW 달성률 변화", last_wow_text),
        ]
    )

    # 권역 필터 칩 (초기 SSR)
    region_names = []
    for r in rows:
        if r["region"] not in region_names:
            region_names.append(r["region"])
    chips = '<span class="tb-label">권역 필터</span><button type="button" class="chip active" data-region="all">전체 (%d)</button>' % len(region_names)
    chips += "".join(
        f'<button type="button" class="chip" data-region="{esc(n)}">{esc(n)}</button>' for n in region_names
    )

    payload = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} — 샘플 리포트</title>
<style>{CSS}</style>
</head>
<body>
<header class="top">
  <div class="wrap">
    <p class="eyebrow">G2B · B2B Weekly KPI Template · v0.7</p>
    <h1>{esc(title)}</h1>
    <p class="sub" id="subline">{esc(data['first_week'])} ~ {esc(data['last_week'])} · {data['n_weeks']}주 · {data['n_regions']}개 권역 · <span class="tag">샘플(합성) 데이터</span></p>
  </div>
</header>
<main class="wrap">
  <section class="toolbar" aria-label="필터 및 CSV 파일 선택">
    <div class="row-flex" id="regionChips">{chips}</div>
    <div class="row-flex">
      <div class="dropzone" id="dropZone" data-dropzone="csv">
        <span>CSV를 여기로 끌어다 놓거나 (페이지 어디에나 드롭 가능)</span>
        <button type="button" class="btn" id="csvPickBtn">CSV 파일 선택</button>
        <button type="button" class="btn ghost" id="resetBtn" title="불러온 CSV를 버리고 초기 샘플(합성) 데이터로 되돌립니다">샘플 데이터로 초기화</button>
        <button type="button" class="btn ghost" id="templateBtn" title="헤더와 합성 샘플 행이 든 CSV를 내려받아 바로 다시 업로드해 볼 수 있습니다">샘플 CSV 템플릿 다운로드</button>
        <button type="button" class="btn ghost" id="exportCsvBtn" title="현재 권역 필터에 표시된 행만 CSV(UTF-8 BOM)로 내보냅니다">결과 CSV 내보내기</button>
        <button type="button" class="btn ghost" id="exportJsonBtn" title="현재 권역 필터의 요약 지표와 행을 JSON으로 내보냅니다">결과 JSON 내보내기</button>
        <button type="button" class="btn ghost" id="printBtn">인쇄 / PDF 저장</button>
        <input type="file" id="csvInput" class="sr-only" accept=".csv,text/csv" aria-label="KPI CSV 파일 선택">
      </div>
    </div>
    <p class="status" id="csvStatus">샘플 데이터 표시 중 — 같은 컬럼의 CSV를 선택하거나 끌어다 놓으면 업로드 없이 바로 다시 집계합니다.</p>
    <p class="drop-hint" id="dropHint">.csv 파일을 이 영역 또는 페이지 어디에나 끌어다 놓으면 브라우저 안에서 바로 검증·재집계합니다 (파일은 어디로도 전송되지 않음).</p>
    <div class="csv-error" id="csvError" role="alert" hidden></div>
  </section>
{cards}
  <section class="panel">
    <h2>주차별 매출 — 목표 vs 실적</h2>
    <div id="weekChart">{chart}</div>
    <p class="note">단위: 원(축약 표기). 파랑 = 목표, 초록 = 실적.</p>
  </section>
  <div class="grid2">
    <section class="panel">
      <h2>권역별 매출 달성률</h2>
      <div id="regionBars">{hbar}</div>
      <p class="note">점선 = 100% 기준선. 초록 ≥100% · 주황 95~100% · 빨강 &lt;95%.</p>
    </section>
    <section class="panel">
      <h2>주요 지표 요약</h2>
      <dl class="kv" id="kvList">{kv_items}</dl>
    </section>
  </div>
  <section class="panel">
    <h2>권역별 비교</h2>
    <div class="table-wrap">
      <table>
        <thead><tr>
          <th>권역</th><th>채널</th><th>매출 목표</th><th>매출 실적</th>
          <th>매출 달성률</th><th>수량 달성률</th><th>예산 집행률</th><th>평균 OTD</th><th>주간 달성률 추이</th>
        </tr></thead>
        <tbody id="regionBody">{''.join(region_rows)}</tbody>
      </table>
    </div>
    <p class="note">스파크라인 점선 = 100% 기준선. 모든 수치는 샘플(합성) 데이터입니다.</p>
  </section>
  <section class="panel">
    <h2>주차별 상세</h2>
    <div class="table-wrap">
      <table>
        <thead><tr>
          <th>주차</th><th>시작일</th><th>매출 목표</th><th>매출 실적</th><th>달성률</th>
          <th>전주 대비 달성률 (WoW)</th>
          <th>수량 (실적 / 목표)</th><th>기말 재고</th><th>예산 집행률</th><th>OTD</th>
        </tr></thead>
        <tbody id="weekBody">{''.join(week_rows)}</tbody>
        <tfoot id="totalRow">{total_row}</tfoot>
      </table>
    </div>
  </section>
  {related_demos_nav("g2b-b2b-kpi-template")}
  <footer>
    <p>본 리포트는 <code>scripts/generate_report.py</code> 가 <code>data/sample_kpi.csv</code> 로부터 자동 생성했습니다(표준 라이브러리만 사용, 외부 요청 없음). 데이터는 합성 샘플입니다. CSV 파일 선택 기능은 브라우저 안에서만 동작하며 파일을 어디로도 보내지 않습니다. <strong>샘플 CSV 템플릿 다운로드</strong> 버튼으로 헤더와 샘플 행이 든 CSV를 받아 바로 다시 업로드해 볼 수 있고, <strong>인쇄 / PDF 저장</strong> 버튼으로 브라우저 인쇄 대화상자에서 PDF로 내보낼 수 있습니다.</p>
  </footer>
</main>
<script id="initialRows" type="application/json">{payload}</script>
<div class="drop-overlay" id="dropOverlay" hidden aria-hidden="true"><div class="drop-overlay-box">CSV 파일을 놓으면 바로 불러옵니다 (.csv)</div></div>
<script>{REPORT_JS}</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="주간 KPI CSV를 읽어 docs/index.html 대시보드를 생성합니다.",
    )
    parser.add_argument("--input", "-i", default=str(DEFAULT_INPUT),
                        help=f"입력 CSV 경로 (기본: {DEFAULT_INPUT.relative_to(REPO_ROOT)})")
    parser.add_argument("--output", "-o", default=str(DEFAULT_OUTPUT),
                        help=f"출력 HTML 경로 (기본: {DEFAULT_OUTPUT.relative_to(REPO_ROOT)})")
    parser.add_argument("--title", default="주간 KPI·실적 대시보드", help="대시보드 제목")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    in_path = Path(args.input)
    out_path = Path(args.output)
    try:
        rows = load_rows(in_path)
        data = aggregate(rows)
        doc = render_html(data, rows, title=args.title)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(doc, encoding="utf-8")
    except ReportError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"오류: 출력 파일을 쓸 수 없습니다: {out_path} ({exc})", file=sys.stderr)
        return 2

    t = data["totals"]
    print(f"데이터: {len(rows)}행 · {data['n_weeks']}주 · {data['n_regions']}개 권역")
    print(f"매출: {fmt_won_full(t['actual'])} / 목표 {fmt_won_full(t['target'])} "
          f"(달성률 {pct(t['actual'], t['target']):.1f}%)")
    print(f"수량 달성률 {pct(t['units_sold'], t['units_target']):.1f}% · "
          f"예산 집행률 {pct(t['budget_spent'], t['budget_planned']):.1f}% · "
          f"평균 OTD {t['otd']:.1f}%")
    if data["last_actual_wow_pct"] is not None:
        print(f"최근 주 WoW 매출 증감률 {data['last_actual_wow_pct']:+.1f}%")
    print(f"생성 완료: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
