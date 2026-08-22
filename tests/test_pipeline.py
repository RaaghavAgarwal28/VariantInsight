"""End-to-end integration tests for the full VariantInsight pipeline."""

import csv
import json
import os
import tempfile
import pytest
from variant_insight.cli import main
from variant_insight.pipeline import run_pipeline, write_csv_report, write_json_report

TEST_VCF = os.path.join(os.path.dirname(__file__), "..", "variant_insight", "data", "test_variants.vcf")
SAMPLE_CLINVAR_DB = os.path.join(os.path.dirname(__file__), "..", "variant_insight", "data", "clinvar.db")


def test_run_pipeline_end_to_end():
    assert os.path.exists(TEST_VCF)
    assert os.path.exists(SAMPLE_CLINVAR_DB)

    with tempfile.TemporaryDirectory() as tmp_dir:
        results = run_pipeline(
            vcf_path=TEST_VCF,
            clinvar_db_path=SAMPLE_CLINVAR_DB,
            cache_dir=tmp_dir,
        )

        assert len(results) >= 8

        # Verify sorting: highest priority first
        scores = [r.priority_score for r in results]
        assert scores == sorted(scores, reverse=True)

        # Top variant should be high-impact loss of function or high priority VUS
        top = results[0]
        assert top.is_flagged is True
        assert top.priority_score >= 8.0
        assert top.clinician_summary != ""
        assert top.patient_summary != ""

        # Test CSV export
        csv_path = os.path.join(tmp_dir, "report.csv")
        write_csv_report(results, csv_path)
        assert os.path.exists(csv_path)
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            assert len(rows) == len(results)
            assert "clinician_summary" in rows[0]
            assert "patient_summary" in rows[0]
            assert "priority_score" in rows[0]

        # Test JSON export
        json_path = os.path.join(tmp_dir, "report.json")
        write_json_report(results, json_path)
        assert os.path.exists(json_path)
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            assert len(data) == len(results)
            assert data[0]["variant_coord"] == results[0].variant.display_coord


def test_cli_demo_invocation():
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_csv = os.path.join(tmp_dir, "demo_out.csv")
        exit_code = main(["demo", "--output", out_csv])
        assert exit_code == 0
        assert os.path.exists(out_csv)
