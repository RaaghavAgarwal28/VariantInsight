"""Dual-tier explanation generator for clinicians and patients."""

from __future__ import annotations
from typing import List, Optional
from variant_insight.models import Annotation, Variant


def clinician_summary(
    variant: Variant,
    annotation: Annotation,
    status: str,
    priority_score: float,
    evidence: List[str]
) -> str:
    """Generate a factual, structured, evidence-grounded technical summary for clinicians."""
    gene_name = annotation.gene or variant.gene or "Intergenic / Unknown"
    coord = variant.display_coord
    consequence = annotation.consequence or "unannotated_variant"
    impact = annotation.consequence_impact or "UNKNOWN"
    aa_change = annotation.amino_acid_change or "N/A"
    cdna_change = annotation.cdna_change or "N/A"
    
    af = annotation.gnomad_af
    if af is not None:
        af_str = f"{af:.6f} ({af * 100:.4f}%)"
    else:
        af_str = "Not observed / Unknown"
        
    hom_count = f", Homozygotes: {annotation.gnomad_homozygotes}" if annotation.gnomad_homozygotes is not None else ""
    clinvar_str = annotation.clinvar_status or "None (No submissions)"
    review_str = f" [Review: {annotation.clinvar_review_status}]" if annotation.clinvar_review_status else ""
    disease_str = f" | Condition: {annotation.clinvar_disease}" if annotation.clinvar_disease else ""

    evidence_lines = "\n".join(f"  • {e}" for e in evidence) if evidence else "  • Standard criteria evaluated."

    # Actionable clinical recommendations based on triage status
    if "Pathogenic" in status:
        recommendation = (
            "Established pathogenic alteration. Correlate with patient phenotypic presentation, "
            "review family history, and initiate guideline-directed surveillance or management."
        )
    elif priority_score >= 6.0:
        recommendation = (
            "High-priority actionable VUS. Urgent manual curation, literature review, parental/segregation "
            "analysis, and multi-disciplinary molecular tumor/genetics board discussion recommended."
        )
    elif priority_score > 0.0:
        recommendation = (
            "Moderate-priority VUS. Periodic re-evaluation against emerging ClinVar and functional data; "
            "do not use as standalone basis for major clinical interventions."
        )
    else:
        recommendation = (
            "Clinically resolved or common benign polymorphism. No diagnostic follow-up or intervention required."
        )

    summary = f"""================================================================================
CLINICAL EVIDENCE SUMMARY
--------------------------------------------------------------------------------
Variant:         {coord} (Gene: {gene_name})
HGVS:            cDNA: {cdna_change} | Protein: {aa_change}
Consequence:     {consequence} (Predicted Impact: {impact})
gnomAD Pop AF:   {af_str}{hom_count}
ClinVar Record:  {clinvar_str}{review_str}{disease_str}
Triage Status:   {status}
Priority Score:  {priority_score:.2f} / 10.00
--------------------------------------------------------------------------------
EVIDENCE CRITERIA:
{evidence_lines}
--------------------------------------------------------------------------------
CLINICAL ACTION:
  {recommendation}
================================================================================"""
    return summary.strip()


def patient_summary(
    variant: Variant,
    annotation: Annotation,
    status: str,
    priority_score: float,
    evidence: List[str]
) -> str:
    """Generate an empathetic, jargon-free plain language explanation for patients."""
    gene_name = annotation.gene or variant.gene or "your DNA"
    coord = f"Chromosome {variant.normalized_chrom}, position {variant.pos:,}"
    disease = annotation.clinvar_disease or "a specific genetic condition"

    # Tone 1: Pathogenic / Likely Pathogenic (Serious-but-calm tone)
    if "Pathogenic" in status:
        return f"""What this test found:
A meaningful genetic variation was identified in the {gene_name} gene ({coord}).

What this means:
Medical databases and scientific research have confirmed that this specific genetic change is linked with {disease}. Genes provide essential instructions for how the body grows and functions; this variation alters those instructions in a way that can impact your health.

What you should know:
Finding a confirmed genetic variant provides clear answers and helps your healthcare team make proactive decisions tailored to you.

Recommended Next Steps:
We recommend discussing this result with a genetic counselor or your physician. They can help you understand what this means for your personal health and discuss screening or prevention strategies."""

    # Tone 2: VUS / Conflicting / Flagged (Uncertain-but-not-alarming tone)
    if priority_score > 0.0 or "VUS" in status or "Uncertain" in status:
        rarity_note = (
            "This change is rare in the general population, which means scientists have only seen it in a small number of people."
            if annotation.gnomad_af is None or annotation.gnomad_af < 0.001
            else "This change has been observed in population databases, but researchers are still evaluating its exact role."
        )

        conflict_note = ""
        if "Conflicting" in status or (annotation.clinvar_conflicting_details):
            conflict_note = (
                "\n\nNote on medical consensus: Different scientific laboratories currently have differing opinions on this variant. "
                "Some view it as potentially significant, while others view it as uncertain. Your doctor will weigh all the evidence."
            )

        return f"""What this test found:
A genetic variation was noted in the {gene_name} gene ({coord}).

What this means (Variant of Uncertain Significance):
This is classified as a "Variant of Uncertain Significance" (VUS). Think of DNA like a book with millions of words. Everyone has natural spelling differences in their DNA. Right now, medical science does not yet have enough information to know whether this specific spelling variation is harmless or if it affects how the gene works.
{rarity_note}{conflict_note}

Important reassurance:
Finding an uncertain variant is very common on genetic tests. It does NOT mean you have a disease or will definitely get sick.

Recommended Next Steps:
Doctors generally do not recommend changing your medical treatments based solely on an uncertain finding. Your healthcare provider will keep this on record and check for future scientific updates as medical knowledge expands."""

    # Tone 3: Benign / Likely Benign (Reassuring and clear tone)
    return f"""What this test found:
A common, harmless genetic variation was identified in the {gene_name} gene ({coord}).

What this means:
This variation is a standard, natural difference found across many healthy people around the world. Extensive scientific research has established that it does not cause disease or impair health.

Recommended Next Steps:
No medical action, special check-ups, or lifestyle adjustments are needed for this finding."""
