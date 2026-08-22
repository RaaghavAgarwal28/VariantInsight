"""Unit tests for Clinician and Patient explanation generators."""

import pytest
from variant_insight.explanations import clinician_summary, patient_summary
from variant_insight.models import Annotation, Variant


def test_clinician_summary_structure():
    var = Variant(chrom="17", pos=43045705, ref="G", alt="A", gene="BRCA1")
    ann = Annotation(
        gene="BRCA1",
        consequence="missense_variant",
        consequence_impact="MODERATE",
        amino_acid_change="p.Cys61Gly",
        cdna_change="c.181T>G",
        gnomad_af=0.000021,
        clinvar_status="Pathogenic",
        clinvar_review_status="criteria_provided",
        clinvar_disease="Hereditary Breast Cancer",
    )
    evidence = [
        "ClinVar Resolved: Classified as 'Pathogenic'",
        "Rarity: gnomAD AF = 0.0021%"
    ]

    summary = clinician_summary(var, ann, "Pathogenic", 0.0, evidence)
    
    assert "CLINICAL EVIDENCE SUMMARY" in summary
    assert "BRCA1" in summary
    assert "p.Cys61Gly" in summary
    assert "missense_variant" in summary
    assert "Pathogenic" in summary
    assert "Hereditary Breast Cancer" in summary
    assert "CLINICAL ACTION" in summary


def test_patient_summary_tones():
    var = Variant(chrom="17", pos=43045705, ref="G", alt="A", gene="BRCA1")
    
    # 1. Pathogenic tone (serious, clear, constructive)
    ann_path = Annotation(gene="BRCA1", clinvar_disease="Hereditary Breast Cancer")
    p_path = patient_summary(var, ann_path, "Pathogenic", 0.0, ["Pathogenic evidence"])
    assert "What this test found" in p_path
    assert "meaningful genetic variation" in p_path
    assert "genetic counselor" in p_path

    # 2. VUS tone (uncertain, reassuring, non-alarming)
    ann_vus = Annotation(gene="BRCA1", gnomad_af=0.00001)
    p_vus = patient_summary(var, ann_vus, "VUS", 8.5, ["VUS evidence"])
    assert "Variant of Uncertain Significance" in p_vus
    assert "does NOT mean you have a disease" in p_vus
    assert "spelling differences" in p_vus

    # 3. Benign tone (reassuring, clear)
    ann_benign = Annotation(gene="BRCA1", gnomad_af=0.05)
    p_benign = patient_summary(var, ann_benign, "Benign", 0.0, ["Benign evidence"])
    assert "harmless genetic variation" in p_benign
    assert "does not cause disease" in p_benign
    assert "No medical action" in p_benign
