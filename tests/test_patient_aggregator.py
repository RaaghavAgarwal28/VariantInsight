"""Unit tests for patient result aggregator and service layer."""

import os
import json
import pytest
from variant_insight.patient_aggregator import (
    aggregate_patient_results,
    compare_analyses,
    get_gene_info,
    translate_evidence_to_patient_reasons,
    generate_recommended_next_steps,
    categorize_priority
)


@pytest.fixture
def sample_variant_results():
    return [
        {
            "chromosome": "chr13",
            "position": 32315474,
            "ref": "G",
            "alt": "A",
            "variant_coord": "chr13:32,315,474 G>A",
            "gene": "BRCA2",
            "consequence": "stop_gained",
            "impact": "HIGH",
            "amino_acid_change": "p.Ala938Ter",
            "gnomad_af": "0.000000",
            "clinvar_status": "None",
            "clinvar_disease": "",
            "triage_status": "VUS",
            "priority_score": 10.0,
            "evidence_summary": "Rarity: gnomAD frequency 0.0000%; Impact: High-impact predicted Loss-of-Function; Clinical status: No ClinVar record",
            "patient_summary": "What this test found: A genetic variation was noted in BRCA2...",
            "clinician_summary": "CLINICAL EVIDENCE SUMMARY..."
        },
        {
            "chromosome": "chr17",
            "position": 43045705,
            "ref": "G",
            "alt": "A",
            "variant_coord": "chr17:43,045,705 G>A",
            "gene": "BRCA1",
            "consequence": "missense_variant",
            "impact": "MODERATE",
            "amino_acid_change": "p.Cys61Gly",
            "gnomad_af": "0.000012",
            "clinvar_status": "Conflicting interpretations of pathogenicity",
            "clinvar_disease": "Hereditary breast and ovarian cancer",
            "triage_status": "VUS (Conflicting)",
            "priority_score": 8.5,
            "evidence_summary": "ClinVar Discordance: Multiple conflicting submissions; Rarity: gnomAD frequency 0.0012%",
            "patient_summary": "What this test found: A genetic variation was noted in BRCA1...",
            "clinician_summary": "CLINICAL EVIDENCE SUMMARY..."
        },
        {
            "chromosome": "chr14",
            "position": 23425000,
            "ref": "C",
            "alt": "T",
            "variant_coord": "chr14:23,425,000 C>T",
            "gene": "MYH7",
            "consequence": "missense_variant",
            "impact": "MODERATE",
            "amino_acid_change": "p.Arg719Trp",
            "gnomad_af": "0.000000",
            "clinvar_status": "None",
            "clinvar_disease": "",
            "triage_status": "VUS",
            "priority_score": 7.0,
            "evidence_summary": "Rarity: gnomAD frequency 0.0000%; Impact: Missense",
            "patient_summary": "What this test found: A genetic variation was noted in MYH7...",
            "clinician_summary": "CLINICAL EVIDENCE SUMMARY..."
        },
        {
            "chromosome": "chr1",
            "position": 169519049,
            "ref": "C",
            "alt": "T",
            "variant_coord": "chr1:169,519,049 C>T",
            "gene": "F5",
            "consequence": "missense_variant",
            "impact": "MODERATE",
            "amino_acid_change": "p.Arg506Gln",
            "gnomad_af": "0.000000",
            "clinvar_status": "Benign",
            "clinvar_disease": "Thrombophilia",
            "triage_status": "Benign",
            "priority_score": 0.0,
            "evidence_summary": "ClinVar Resolved Benign",
            "patient_summary": "What this test found: A common benign variation...",
            "clinician_summary": "CLINICAL EVIDENCE SUMMARY..."
        }
    ]


def test_aggregate_patient_results(sample_variant_results):
    patient_data = aggregate_patient_results(sample_variant_results, patient_id="PT1024", patient_name="Test Patient")
    
    assert patient_data["patient_id"] == "PT1024"
    assert patient_data["patient_name"] == "Test Patient"
    assert patient_data["analysis_status"] == "Complete"
    
    summary = patient_data["summary"]
    assert summary["total_variants"] == 4
    assert summary["vus"] == 3
    assert summary["benign"] == 1
    assert summary["pathogenic"] == 0
    assert summary["high_priority"] == 2  # score 10.0 and 8.5
    assert summary["medium_priority"] == 1  # score 7.0
    assert summary["low_priority"] == 0

    findings = patient_data["findings"]
    assert len(findings) == 3  # The 3 prioritized VUS findings
    
    # Check individual finding structure
    top_finding = findings[0]
    assert top_finding["gene"] == "BRCA2"
    assert top_finding["priority"] == "HIGH"
    assert "DNA" in top_finding["gene_function"] or "protein" in top_finding["gene_function"]
    assert len(top_finding["why_prioritized"]) >= 3
    assert len(top_finding["recommended_next_steps"]) >= 3
    assert "not a disease diagnosis" in top_finding["what_this_means"].lower() or "not yet have enough information" in top_finding["what_this_means"].lower()


def test_get_gene_info_fallback():
    known = get_gene_info("BRCA1")
    assert "tumor suppressor" in known["function"].lower()
    
    unknown = get_gene_info("XYZ999")
    assert "XYZ999" in unknown["function"]


def test_generate_recommended_next_steps():
    high_steps = generate_recommended_next_steps("VUS", 9.5)
    assert any("genetic" in s.lower() or "doctor" in s.lower() for s in high_steps)

    path_steps = generate_recommended_next_steps("Pathogenic", 0.0)
    assert any("physician" in s.lower() or "guideline" in s.lower() for s in path_steps)

    benign_steps = generate_recommended_next_steps("Benign", 0.0)
    assert any("no medical action" in s.lower() for s in benign_steps)


def test_compare_analyses(sample_variant_results):
    orig = aggregate_patient_results(sample_variant_results, patient_id="PT1024")
    
    # Modified sample for additional analysis:
    # 1. BRCA2 has higher/lower score
    # 2. Add novel finding
    mod_results = [
        {
            "chromosome": "chr13",
            "position": 32315474,
            "ref": "G",
            "alt": "A",
            "gene": "BRCA2",
            "consequence": "stop_gained",
            "impact": "HIGH",
            "triage_status": "VUS",
            "priority_score": 10.0,
        },
        {
            "chromosome": "chr19",
            "position": 11105436,
            "ref": "G",
            "alt": "A",
            "gene": "LDLR",
            "consequence": "stop_gained",
            "impact": "HIGH",
            "triage_status": "VUS",
            "priority_score": 10.0,
        }
    ]
    additional = aggregate_patient_results(mod_results, patient_id="PT1024-UPLOAD")
    
    comparison = compare_analyses(orig, additional)
    assert comparison["total_compared"] >= 3
    assert comparison["matches"] >= 1  # BRCA2 matched
    assert comparison["new_findings"] >= 1  # LDLR is new
