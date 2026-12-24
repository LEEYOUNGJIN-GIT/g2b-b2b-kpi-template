"""tests/test_generate.py — g2b-b2b-kpi-template 생성기 단위 테스트 (표준 unittest)."""
from __future__ import annotations

import contextlib
import csv
import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "generate_report.py"
SAMPLE = REPO_ROOT / "data" / "sample_kpi.csv"


def _load_module():
    spec = importlib.util.spec_from_file_location("generate_report", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


gr = _load_module()


def _write_csv(path: Path, rows: list[dict], header: list[str] | None = None) -> None:
    header = header or gr.REQUIRED_COLUMNS
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _row(**kw):
    base = {
        "week": "W01", "week_start": "2026-01-05", "region": "수도권", "channel": "온라인",
        "revenue_target_krw": 1000000, "revenue_actual_krw": 900000,
        "units_target": 100, "units_sold": 90, "inventory_end_units": 50,
        "budget_planned_krw": 100000, "budget_spent_krw": 80000, "on_time_delivery_pct": 95.0,
    }
    base.update(kw)
    return base


class TestLoadRows(unittest.TestCase):
    def test_loads_sample(self):
        rows = gr.load_rows(SAMPLE)
        self.assertEqual(len(rows), 48)
        self.assertEqual(rows[0]["week"], "W41")
        self.assertIsInstance(rows[0]["revenue_actual_krw"], int)
        self.assertIsInstance(rows[0]["on_time_delivery_pct"], float)
        weeks = sorted({r["week"] for r in rows})
        self.assertEqual(weeks, [f"W{n}" for n in range(41, 53)])
        self.assertEqual(sorted({r["region"] for r in rows}), ["수도권", "영남권", "충청권", "호남권"])

    def test_handles_commas_and_bom(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "k.csv"
            p.write_text("\ufeff" + ",".join(gr.REQUIRED_COLUMNS) + "\n" +
                         "W01,2026-01-05,수도권,온라인,\"1,000,000\",\"900,000\",100,90,50,"
                         "\"100,000\",\"80,000\",95.5\n", encoding="utf-8")
            rows = gr.load_rows(p)
            self.assertEqual(rows[0]["revenue_target_krw"], 1000000)
            self.assertEqual(rows[0]["on_time_delivery_pct"], 95.5)

    def test_missing_column_raises(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.csv"
            header = [c for c in gr.REQUIRED_COLUMNS if c != "region"]
            _write_csv(p, [_row()], header=header)
            with self.assertRaises(gr.ReportError) as ctx:
                gr.load_rows(p)
            self.assertIn("region", str(ctx.exception))

    def test_non_numeric_raises_with_line(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.csv"
            _write_csv(p, [_row(revenue_actual_krw="abc")])
            with self.assertRaises(gr.ReportError) as ctx:
                gr.load_rows(p)
            self.assertIn("2행", str(ctx.exception))
            self.assertIn("revenue_actual_krw", str(ctx.exception))

    def test_empty_rows_raises(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "empty.csv"
            _write_csv(p, [])
            with self.assertRaises(gr.ReportError):
                gr.load_rows(p)

    def test_missing_file_raises(self):
        with self.assertRaises(gr.ReportError):
            gr.load_rows(Path("/no/such/file.csv"))


class TestAggregate(unittest.TestCase):
    def setUp(self):
        self.rows = gr.load_rows(SAMPLE)
        self.data = gr.aggregate(self.rows)

    def test_totals(self):
        d = self.data
        self.assertEqual(d["n_weeks"], 12)
        self.assertEqual(d["n_regions"], 4)
        self.assertEqual(d["first_week"], "W41")
        self.assertEqual(d["last_week"], "W52")
        self.assertEqual(d["totals"]["actual"], sum(r["revenue_actual_krw"] for r in self.rows))
        self.assertEqual(d["totals"]["target"], sum(r["revenue_target_krw"] for r in self.rows))
        self.assertEqual(d["totals"]["inventory_end"],
                         sum(r["inventory_end_units"] for r in self.rows if r["week"] == "W52"))
        self.assertAlmostEqual(d["totals"]["otd"],
                               sum(r["on_time_delivery_pct"] for r in self.rows) / len(self.rows))

    def test_region_ranking_by_actual(self):
        actuals = [r["actual"] for r in self.data["regions"]]
        self.assertEqual(actuals, sorted(actuals, reverse=True))
        self.assertEqual(len(self.data["regions"][0]["weekly_ach"]), 12)

    def test_wow_deltas(self):
        weekly = self.data["weekly"]
        self.assertIsNone(weekly[0]["wow_pp"])
        self.assertIsNone(weekly[0]["wow_actual_pct"])
        for i in range(1, len(weekly)):
            expected_pp = gr.pct(weekly[i]["actual"], weekly[i]["target"]) - \
                gr.pct(weekly[i - 1]["actual"], weekly[i - 1]["target"])
            self.assertAlmostEqual(weekly[i]["wow_pp"], expected_pp)
            expected_pct = (weekly[i]["actual"] - weekly[i - 1]["actual"]) / weekly[i - 1]["actual"] * 100
            self.assertAlmostEqual(weekly[i]["wow_actual_pct"], expected_pct)
        self.assertAlmostEqual(self.data["last_actual_wow_pct"], weekly[-1]["wow_actual_pct"])

    def test_single_region_filter_matches_manual(self):
        one = [r for r in self.rows if r["region"] == "수도권"]
        d = gr.aggregate(one)
        self.assertEqual(d["n_regions"], 1)
        self.assertEqual(d["totals"]["actual"], sum(r["revenue_actual_krw"] for r in one))
        self.assertEqual(d["totals"]["inventory_end"],
                         sum(r["inventory_end_units"] for r in one if r["week"] == "W52"))


class TestRenderHtml(unittest.TestCase):
    def setUp(self):
        self.rows = gr.load_rows(SAMPLE)
        self.data = gr.aggregate(self.rows)
        self.doc = gr.render_html(self.data, self.rows)

    def test_contains_svg_and_core_sections(self):
        for needle in ("<svg", "주차별 매출", "권역별 비교", "주차별 상세", "권역별 매출 달성률"):
            self.assertIn(needle, self.doc)

    def test_contains_v03_interactive_parts(self):
        for needle in ('id="regionChips"', 'id="csvInput"', 'type="file"',
                       'id="dropZone"', 'id="resetBtn"', 'class="chip',
                       'id="weekChart"', 'id="regionBars"', 'id="cards"',
                       "전주 대비", "WoW", "wowBadge", "rowsFromCsv", "aggregate("):
            self.assertIn(needle, self.doc)

    def test_embedded_rows_roundtrip(self):
        m = re.search(r'<script id="initialRows" type="application/json">(.*?)</script>',
                      self.doc, re.S)
        self.assertIsNotNone(m)
        payload = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertEqual(len(payload), 48)
        self.assertEqual(payload[0]["region"], "수도권")
        self.assertEqual(payload[0]["revenue_target_krw"], 39740000)

    def test_wow_badge_present_in_week_table(self):
        self.assertIn("▲", self.doc)
        self.assertIn("%p</span>", self.doc)

    def test_region_chip_per_region(self):
        for region in ("수도권", "충청권", "영남권", "호남권"):
            self.assertIn(f'data-region="{region}"', self.doc)

    def test_html_escapes_title(self):
        doc = gr.render_html(self.data, self.rows, title="<script>x</script>")
        self.assertNotIn("<script>x</script>", doc)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", doc)

    def test_v04_print_pdf_and_related_demos(self):
        for needle in ('id="printBtn"', "window.print()", "@media print",
                       "related-demos", "Related Open-Source Demos"):
            self.assertIn(needle, self.doc)
        # self-link marked, and the 5 sister demos linked over https
        self.assertIn('href="https://leeyoungjin-git.github.io/g2b-b2b-kpi-template/" aria-current="page"',
                      self.doc)
        for slug in ("icfr-control-tester", "cognitive-ledger", "personal-stress-engine",
                     "saksin-motion-diff", "yoga-pose-check-poc"):
            self.assertIn(f"https://leeyoungjin-git.github.io/{slug}/", self.doc)


class TestV05TemplateDownload(unittest.TestCase):
    def setUp(self):
        self.rows = gr.load_rows(SAMPLE)
        self.data = gr.aggregate(self.rows)
        self.doc = gr.render_html(self.data, self.rows)

    def test_template_button_and_client_js_present(self):
        for needle in ('id="templateBtn"', "샘플 CSV 템플릿 다운로드", "buildTemplateCsv",
                       "sample_kpi_template.csv", "URL.createObjectURL", "downloadText"):
            self.assertIn(needle, self.doc)
        # v0.5 badge bumped
        self.assertIn("v0.5", self.doc)

    def test_build_template_csv_roundtrips_through_loader(self):
        text = gr.build_template_csv(self.rows, limit=8)
        header = text.splitlines()[0]
        self.assertEqual(header, ",".join(gr.REQUIRED_COLUMNS))
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sample_kpi_template.csv"
            p.write_text("\ufeff" + text, encoding="utf-8")
            loaded = gr.load_rows(p)
        self.assertEqual(len(loaded), 8)
        self.assertEqual(loaded[0]["week"], "W41")
        self.assertEqual(loaded[0]["region"], "수도권")
        self.assertEqual(loaded[0]["revenue_target_krw"], 39740000)
        self.assertIsInstance(loaded[0]["on_time_delivery_pct"], float)
        # two weeks x four regions so WoW delta and region chart both render
        self.assertEqual(len({r["week"] for r in loaded}), 2)
        self.assertEqual(len({r["region"] for r in loaded}), 4)

    def test_template_aggregates_without_error(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.csv"
            p.write_text(gr.build_template_csv(self.rows, limit=8), encoding="utf-8")
            loaded = gr.load_rows(p)
        agg = gr.aggregate(loaded)
        self.assertEqual(agg["n_weeks"], 2)
        self.assertEqual(agg["n_regions"], 4)
        self.assertIsNotNone(agg["last_actual_wow_pct"])


class TestV06FilteredExportAndCsvErrors(unittest.TestCase):
    def setUp(self):
        self.rows = gr.load_rows(SAMPLE)
        self.data = gr.aggregate(self.rows)
        self.doc = gr.render_html(self.data, self.rows)

    def test_export_buttons_and_v06_js_present(self):
        for needle in ('id="exportCsvBtn"', 'id="exportJsonBtn"', "결과 CSV 내보내기",
                       "결과 JSON 내보내기", "currentFilteredRows", "buildResultCsv",
                       "buildResultJson", "kpi_result_", 'id="csvError"', "role=\"alert\"",
                       "csvError(", "renderCsvError", "clearCsvError", "err.hint",
                       "기존 데이터는 그대로 유지합니다", "받은 헤더", "쉼표 없는 숫자",
                       "v0.6"):
            self.assertIn(needle, self.doc)

    def test_filter_rows_matches_region_selection(self):
        self.assertEqual(len(gr.filter_rows(self.rows, "all")), 48)
        one = gr.filter_rows(self.rows, "수도권")
        self.assertEqual(len(one), 12)
        self.assertTrue(all(r["region"] == "수도권" for r in one))
        self.assertEqual(gr.filter_rows(self.rows, "없는권역"), [])

    def test_result_csv_roundtrips_through_loader(self):
        one = gr.filter_rows(self.rows, "영남권")
        text = gr.rows_to_result_csv(one)
        self.assertEqual(text.splitlines()[0], ",".join(gr.REQUIRED_COLUMNS))
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "filtered.csv"
            p.write_text("\ufeff" + text, encoding="utf-8")
            loaded = gr.load_rows(p)
        self.assertEqual(len(loaded), len(one))
        self.assertEqual(loaded[0], one[0])
        self.assertEqual(loaded[-1], one[-1])
        agg = gr.aggregate(loaded)
        self.assertEqual(agg["n_regions"], 1)

    def test_python_loader_errors_include_header_and_numeric_hint(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.csv"
            header = [c for c in gr.REQUIRED_COLUMNS if c != "region"]
            _write_csv(p, [_row()], header=header)
            with self.assertRaises(gr.ReportError) as ctx:
                gr.load_rows(p)
            self.assertIn("받은 헤더", str(ctx.exception))
            self.assertIn("필요 컬럼", str(ctx.exception))
            p2 = Path(td) / "bad2.csv"
            _write_csv(p2, [_row(revenue_actual_krw="abc")])
            with self.assertRaises(gr.ReportError) as ctx2:
                gr.load_rows(p2)
            self.assertIn("쉼표 없는 숫자", str(ctx2.exception))


class TestV07CardBadgesDropOverlayPrint(unittest.TestCase):
    def setUp(self):
        self.rows = gr.load_rows(SAMPLE)
        self.data = gr.aggregate(self.rows)
        self.doc = gr.render_html(self.data, self.rows)

    def test_weekly_delta_fields(self):
        weekly = self.data["weekly"]
        for key in ("wow_units_pct", "wow_otd_pp", "wow_inventory_delta", "wow_budget_pp"):
            self.assertIsNone(weekly[0][key])
        last, prev = weekly[-1], weekly[-2]
        self.assertAlmostEqual(last["wow_units_pct"],
                               (last["units_sold"] - prev["units_sold"]) / prev["units_sold"] * 100)
        self.assertAlmostEqual(last["wow_otd_pp"], last["otd"] - prev["otd"])
        self.assertEqual(last["wow_inventory_delta"], last["inventory_end"] - prev["inventory_end"])
        self.assertAlmostEqual(last["wow_budget_pp"],
                               gr.pct(last["budget_spent"], last["budget_planned"]) -
                               gr.pct(prev["budget_spent"], prev["budget_planned"]))

    def test_v07_markers_and_card_badges(self):
        for needle in ("v0.7", "목표 대비", "pctChangeBadge", "unitsDeltaBadge", "otdBadge",
                       "budgetBadge", "wow_units_pct", "wow_otd_pp", "wow_inventory_delta",
                       "wow_budget_pp", 'id="cardsNote"'):
            self.assertIn(needle, self.doc)
        # SSR 카드에 목표 달성률·전주 대비 배지가 실제로 렌더된다
        self.assertIn("목표 95%", self.doc)
        self.assertIn("units</span>", self.doc)
        self.assertIn("예산", self.doc)

    def test_badge_helpers(self):
        self.assertIn('wow up">▲ +3.2%', gr.pct_change_badge(3.21))
        self.assertIn('wow down">▼ -1.5%', gr.pct_change_badge(-1.5))
        self.assertIn('wow flat">■ 0.0%', gr.pct_change_badge(0.0))
        self.assertIn('wow flat">—</span>', gr.pct_change_badge(None))
        self.assertIn("+120 units", gr.units_delta_badge(120))
        self.assertIn("-35 units", gr.units_delta_badge(-35))
        self.assertIn("0 units", gr.units_delta_badge(0))
        self.assertIn("—</span>", gr.units_delta_badge(None))
        self.assertEqual(gr.otd_tone(95.0), "good")
        self.assertEqual(gr.otd_tone(94.9), "warn")
        self.assertEqual(gr.otd_tone(89.9), "bad")
        self.assertEqual(gr.budget_tone(100.0), "good")
        self.assertEqual(gr.budget_tone(101.0), "warn")
        self.assertEqual(gr.budget_tone(106.0), "bad")
        self.assertIn("예산 내", gr.budget_badge(99.2))
        self.assertIn("예산 초과", gr.budget_badge(120.0))
        self.assertIn("목표 95% 충족", gr.otd_badge(96.0))
        self.assertIn("목표 95% 미달", gr.otd_badge(80.0))

    def test_drop_overlay_fullpage_and_reset_label(self):
        for needle in ('id="dropOverlay"', "drop-overlay-box", "hasFiles", "readDroppedFile",
                       'window.addEventListener("dragenter"', 'window.addEventListener("drop"',
                       "샘플 데이터로 초기화", "drop-hint", 'data-dropzone="csv"',
                       "CSV 파일만 불러올 수 있습니다"):
            self.assertIn(needle, self.doc)
        self.assertNotIn("샘플로 되돌리기", self.doc)

    def test_print_card_layout(self):
        self.assertIn("@page{size:A4 portrait", self.doc)
        m = re.search(r"@media print\{(.*)", self.doc)
        self.assertIsNotNone(m)
        block = m.group(1)
        for needle in (".cards{grid-template-columns:repeat(4,1fr)", "print-color-adjust:exact",
                       "thead{display:table-header-group}", ".drop-hint,.drop-overlay",
                       ".card .value{font-size:18px"):
            self.assertIn(needle, block)

    def test_client_render_keeps_v07_badges(self):
        for needle in ("pctChangeBadge(ach - 100)", "budgetBadge(budgetRate)", "otdBadge(t.otd)",
                       "unitsDeltaBadge(orNull(lastW.wow_inventory_delta))",
                       "pctChangeBadge(orNull(lastW.wow_units_pct))",
                       "wowBadge(orNull(lastW.wow_otd_pp))",
                       "wowBadge(orNull(lastW.wow_budget_pp))"):
            self.assertIn(needle, self.doc)


class TestCLI(unittest.TestCase):
    def test_end_to_end_writes_file(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "sub" / "index.html"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = gr.main(["--input", str(SAMPLE), "--output", str(out)])
            self.assertEqual(rc, 0)
            self.assertTrue(out.is_file())
            text = out.read_text(encoding="utf-8")
            self.assertIn("regionChips", text)
            self.assertIn("생성 완료", buf.getvalue())

    def test_bad_input_returns_2(self):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            rc = gr.main(["--input", "/no/such/file.csv", "--output", "/tmp/x.html"])
        self.assertEqual(rc, 2)
        self.assertIn("오류", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
