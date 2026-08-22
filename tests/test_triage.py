"""Unit tests for ACMG/AMP rule-based triage and priority scoring."""

import pytest
from variant_insight.models import Annotation, Variant
from variant_insight.triage import classify, compute_rarity_score


def test_triage_clinvar_pathogenic():
    var = Variant(chrom="17", pos=43045705, ref="G", alt="A", gene="BRCA1")
    ann = Annotation(
        clinvar_status="Pathogenic",
        clinvar_review_status="criteria_provided,_multiple_submitters,_no_conflicts",
        clinvar_disease="Hereditary breast cancer",
        gnomad_af=0.00002,
        consequence="missense_variant",
        consequence_impact="MODERATE",
        gene="BRCA1"
    )

    status, score, evidence = classify(var, ann)
    assert status == "Pathogenic"
    assert score == 0.0
    assert any("ClinVar Resolved" in e for e in evidence)


def test_triage_clinvar_benign():
    var = Variant(chrom="1", pos=169519049, ref="C", alt="T", gene="F5")
    ann = Annotation(
        clinvar_status="Benign/Likely_benign",
        clinvar_review_status="criteria_provided",
        gnomad_af=0.025,
        consequence="missense_variant",
        consequence_impact="MODERATE",
        gene="F5"
    )

    status, score, evidence = classify(var, ann)
    assert status == "Benign"
    assert score == 0.0
    assert any("ClinVar Resolved" in e for e in evidence)


def test_triage_clinvar_conflicting():
    var = Variant(chrom="7", pos=117559590, ref="C", alt="T", gene="CFTR")
    ann = Annotation(
        clinvar_status="Conflicting_interpretations_of_pathogenicity",
        clinvar_conflicting_details="Pathogenic(2), Uncertain significance(2)",
        gnomad_af=0.00005,
        consequence="missense_variant",
        consequence_impact="MODERATE",
        gene="CFTR"
    )

    status, score, evidence = classify(var, ann)
    assert status == "VUS (Conflicting)"
    assert score > 0.0
    # Must explicitly surface conflict in evidence
    assert any("ClinVar Discordance" in e or "conflicting" in e.lower() for e in evidence)


def test_triage_rare_nonsense_vus():
    var = Variant(chrom="19", pos=11105436, ref="G", alt="A", gene="LDLR")
    ann = Annotation(
        clinvar_status=None,
        gnomad_af=0.00001,  # very rare (0.001%)
        consequence="stop_gained",
        consequence_impact="HIGH",
        amino_acid_change="p.Trp140Ter",
        gene="LDLR"
    )

    status, score, evidence = classify(var, ann)
    assert status == "VUS"
    # High impact nonsense with very low AF should score close to 10
    assert score >= 9.5
    assert any("Loss-of-Function" in e or "nonsense" in e.lower() or "PVS1" in e for e in evidence)
    assert any("PM2" in e for e in evidence)


def test_triage_rare_missense_vus():
    var = Variant(chrom="14", pos=23425000, ref="C", alt="T", gene="MYH7")
    ann = Annotation(
        clinvar_status=None,
        gnomad_af=0.0004,  # rare missense (0.04%)
        consequence="missense_variant",
        consequence_impact="MODERATE",
        amino_acid_change="p.Arg719Trp",
        gene="MYH7"
    )

    status, score, evidence = classify(var, ann)
    assert status == "VUS"
    # Base 3.0 + 4.0 * (1 - 0.4) = 3.0 + 2.4 = 5.4
    assert 5.0 <= score <= 7.0
    assert any("missense" in e.lower() for e in evidence)


def test_triage_common_frequency_benign():
    var = Variant(chrom="11", pos=50000, ref="A", alt="G", gene="GENE1")
    ann = Annotation(
        clinvar_status=None,
        gnomad_af=0.05,  # 5% common
        consequence="missense_variant",
        consequence_impact="MODERATE",
        gene="GENE1"
    )

    status, score, evidence = classify(var, ann)
    assert status == "Likely Benign (unreviewed)"
    assert score == 0.0
    assert any("Common Polymorphism" in e or "BA1/BS1" in e for e in evidence)


def test_triage_synonymous_low_impact():
    var = Variant(chrom="2", pos=47702200, ref="G", alt="A", gene="MSH2")
    ann = Annotation(
        clinvar_status=None,
        gnomad_af=0.00002,
        consequence="synonymous_variant",
        consequence_impact="LOW",
        gene="MSH2"
    )

    status, score, evidence = classify(var, ann)
    assert status == "Likely Benign (unreviewed)"
    assert score == 0.0
    assert any("Low functional impact" in e for e in evidence)


def test_compute_rarity_score():
    assert compute_rarity_score(0.0, 5.0) == 5.0
    assert compute_rarity_score(None, 5.0) == 5.0
    assert compute_rarity_score(0.001, 5.0) == 0.0
    assert compute_rarity_score(0.002, 5.0) == 0.0
    assert compute_rarity_score(0.0005, 5.0) == pytest.approx(2.5)
