#!/usr/bin/env python3
"""G2B·B2B 주간 KPI 대시보드 생성기 (표준 라이브러리만 사용).

`data/sample_kpi.csv` 를 읽어 `docs/index.html` 대시보드를 생성한다.
외부 패키지·네트워크 접근 없이 동작한다.

사용 예:
    python3 scripts/generate_report.py
    python3 scripts/generate_report.py --input data/sample_kpi.csv --output docs/index.html
"""
from __future__ import annotations

import argparse
import csv
import html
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


class ReportError(Exception):
    """사용자에게 그대로 보여 줄 입력/생성 오류."""


# ---------------------------------------------------------------------------
# 데이터 로딩
# ---------------------------------------------------------------------------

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
                            f"{path.name} {line_no}행: '{col}' 값이 숫자가 아닙니다: {raw.get(col)!r}"
                        ) from exc
                for col in FLOAT_COLUMNS:
                    try:
                        row[col] = float(row[col].replace(",", ""))
                    except ValueError as exc:
                        raise ReportError(
                            f"{path.name} {line_no}행: '{col}' 값이 숫자가 아닙니다: {raw.get(col)!r}"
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
            "last_week": ordered_weeks[-1] if ordered_weeks else ""}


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
.pill{display:inline-block;margin-left:6px;padding:1px 8px;border-radius:999px;font-size:11px;font-weight:700;vertical-align:middle}
.pill.good{background:#e7f6ee;color:#067647}
.pill.warn{background:#fef4e6;color:#b54708}
.pill.bad{background:#fdecea;color:#b42318}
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
"""


def badge(v: float) -> str:
    return f'<span class="pill {tone_for(v)}">{v:.1f}%</span>'


def cell_tone(v: float) -> str:
    cls = {"good": "num-good", "warn": "num-warn", "bad": "num-bad"}[tone_for(v)]
    return f'<td class="{cls}">{v:.1f}%</td>'


def render_html(data: dict, title: str = "주간 KPI·실적 대시보드") -> str:
    t = data["totals"]
    weekly = data["weekly"]
    regions = data["regions"]

    ach = pct(t["actual"], t["target"])
    units_ach = pct(t["units_sold"], t["units_target"])
    budget_rate = pct(t["budget_spent"], t["budget_planned"])
    inv_last = t["inventory_end"]

    cards = f"""
    <section class="cards">
      <div class="card"><p class="label">총 매출 실적</p><p class="value">{esc(fmt_won_compact(t['actual']))}</p><p class="sub">목표 {esc(fmt_won_compact(t['target']))}</p></div>
      <div class="card"><p class="label">매출 달성률</p><p class="value">{ach:.1f}%</p><p class="sub">목표 대비 실적{badge(ach)}</p></div>
      <div class="card"><p class="label">수량 달성률</p><p class="value">{units_ach:.1f}%</p><p class="sub">{t['units_sold']:,} / {t['units_target']:,} units</p></div>
      <div class="card"><p class="label">예산 집행률</p><p class="value">{budget_rate:.1f}%</p><p class="sub">{esc(fmt_won_compact(t['budget_spent']))} / {esc(fmt_won_compact(t['budget_planned']))}</p></div>
      <div class="card"><p class="label">평균 정시 납품(OTD)</p><p class="value">{t['otd']:.1f}%</p><p class="sub">권역별 단순 평균</p></div>
      <div class="card"><p class="label">기말 재고</p><p class="value">{inv_last:,}</p><p class="sub">최종 주차 합계 (units)</p></div>
    </section>"""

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
        wa = pct(w["actual"], w["target"])
        wu = pct(w["units_sold"], w["units_target"])
        wb = pct(w["budget_spent"], w["budget_planned"])
        week_rows.append(
            "<tr>"
            f"<td><strong>{esc(w['week'])}</strong></td>"
            f"<td>{esc(w['week_start'])}</td>"
            f"<td>{fmt_won_full(w['target'])}</td>"
            f"<td>{fmt_won_full(w['actual'])}</td>"
            f"{cell_tone(wa)}"
            f"<td>{w['units_sold']:,} / {w['units_target']:,}</td>"
            f"<td>{w['inventory_end']:,}</td>"
            f"{cell_tone(wb)}"
            f"<td>{w['otd']:.1f}%</td>"
            "</tr>"
        )

    total_row = (
        "<tr>"
        "<td><strong>합계</strong></td><td>—</td>"
        f"<td>{fmt_won_full(t['target'])}</td><td>{fmt_won_full(t['actual'])}</td>"
        f"{cell_tone(ach)}"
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
        ]
    )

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
    <p class="eyebrow">G2B · B2B Weekly KPI Template</p>
    <h1>{esc(title)}</h1>
    <p class="sub">{esc(data['first_week'])} ~ {esc(data['last_week'])} · {data['n_weeks']}주 · {data['n_regions']}개 권역 · <span class="tag">샘플(합성) 데이터</span></p>
  </div>
</header>
<main class="wrap">
{cards}
  <section class="panel">
    <h2>주차별 매출 — 목표 vs 실적</h2>
    {chart}
    <p class="note">단위: 원(축약 표기). 파랑 = 목표, 초록 = 실적.</p>
  </section>
  <div class="grid2">
    <section class="panel">
      <h2>권역별 매출 달성률</h2>
      {hbar}
      <p class="note">점선 = 100% 기준선. 초록 ≥100% · 주황 95~100% · 빨강 &lt;95%.</p>
    </section>
    <section class="panel">
      <h2>주요 지표 요약</h2>
      <dl class="kv">{kv_items}</dl>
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
        <tbody>{''.join(region_rows)}</tbody>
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
          <th>수량 (실적 / 목표)</th><th>기말 재고</th><th>예산 집행률</th><th>OTD</th>
        </tr></thead>
        <tbody>{''.join(week_rows)}</tbody>
        <tfoot>{total_row}</tfoot>
      </table>
    </div>
  </section>
  <footer>
    <p>본 리포트는 <code>scripts/generate_report.py</code> 가 <code>data/sample_kpi.csv</code> 로부터 자동 생성했습니다(표준 라이브러리만 사용, 외부 요청 없음). 데이터는 합성 샘플입니다.</p>
  </footer>
</main>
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
        doc = render_html(data, title=args.title)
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
    print(f"생성 완료: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
