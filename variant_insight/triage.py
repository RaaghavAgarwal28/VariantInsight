"""Rule-based, ACMG/AMP-inspired triage and priority classification engine."""

from __future__ import annotations
import logging
import math
from typing import List, Optional, Tuple
from variant_insight.models import Annotation, Variant

logger = logging.getLogger(__name__)

# ACMG allele frequency threshold for rare variant consideration
POPULATION_FREQUENCY_THRESHOLD = 0.001  # 0.1%


def compute_rarity_score(af: Optional[float], max_weight: float = 5.0) -> float:
    """Compute a continuous rarity sub-score [0, max_weight] that increases as AF approaches 0.
    
    If AF is unknown or 0.0 (novel), gives full score.
    If AF >= 0.001, gives 0.0.
    """
    if af is None or af <= 0.0:
        return max_weight
    if af >= POPULATION_FREQUENCY_THRESHOLD:
        return 0.0
    # Linear scaling between 0 and 0.001
    return max_weight * (1.0 - (af / POPULATION_FREQUENCY_THRESHOLD))


def classify(variant: Variant, annotation: Annotation) -> Tuple[str, float, List[str]]:
    """Triage and classify a genomic variant based on explainable ACMG-inspired rules.
    
    Returns:
        Tuple of (status, priority_score, evidence_list)
    """
    evidence: List[str] = []
    af = annotation.gnomad_af
    af_str = f"{af * 100:.4f}%" if af is not None else "Unknown (novel/unobserved)"
    gene_name = annotation.gene or variant.gene or "Unknown Gene"
    csq_term = (annotation.consequence or "unannotated_variant").lower().replace(" ", "_")
    impact = (annotation.consequence_impact or "MODIFIER").upper()

    logger.info(
        f"[TriageEngine] Classify inputs for {variant.display_coord} (rsID: {variant.id or 'None'}, Gene: {gene_name}): "
        f"ClinVar='{annotation.clinvar_status}', gnomAD_AF={af_str}, Consequence='{annotation.consequence}', Impact='{impact}'"
    )
    print(
        f"[TriageEngine] Classify inputs for {variant.display_coord} (rsID: {variant.id or 'None'}, Gene: {gene_name}): "
        f"ClinVar='{annotation.clinvar_status}', gnomAD_AF={af_str}, Consequence='{annotation.consequence}', Impact='{impact}'"
    )

    # -------------------------------------------------------------
    # 1. ClinVar Status Analysis
    # -------------------------------------------------------------
    clinvar_status = annotation.clinvar_status
    if clinvar_status:
        is_explicit_conflict = "conflict" in clinvar_status.lower()
        is_pathogenic = "pathogenic" in clinvar_status.lower() and "benign" not in clinvar_status.lower() and not is_explicit_conflict
        is_benign = "benign" in clinvar_status.lower() and "pathogenic" not in clinvar_status.lower() and not is_explicit_conflict

        # 1A. ClinVar Resolved: Pathogenic or Likely Pathogenic
        if is_pathogenic:
            review = annotation.clinvar_review_status or "criteria provided"
            disease = f" associated with {annotation.clinvar_disease}" if annotation.clinvar_disease else ""
            evidence.append(
                f"ClinVar Resolved: Classified as '{clinvar_status}' ({review}){disease}. "
                "Clinically resolved in public consensus (Priority 0: no triage review needed)."
            )
            return "Pathogenic", 0.0, evidence

        # 1B. ClinVar Resolved: Benign or Likely Benign
        if is_benign:
            review = annotation.clinvar_review_status or "criteria provided"
            evidence.append(
                f"ClinVar Resolved: Classified as '{clinvar_status}' ({review}). "
                "Established benign variation (Priority 0: no triage review needed)."
            )
            return "Benign", 0.0, evidence

        # 1C. Check for genuine Conflicting interpretations
        if is_explicit_conflict or (annotation.clinvar_conflicting_details and not is_pathogenic and not is_benign):
            conflict_msg = annotation.clinvar_conflicting_details or clinvar_status
            evidence.append(
                f"ClinVar Discordance: Multiple conflicting submissions recorded ({conflict_msg}). "
                "Requires clinical multidisciplinary team review."
            )
            # Conflicting variants are clinically unresolved VUS that require urgent curation
            # Compute score based on functional impact and rarity
            is_high_impact = impact == "HIGH" or any(t in csq_term for t in ["stop_gained", "nonsense", "frameshift", "splice"])
            is_mod_impact = impact == "MODERATE" or "missense" in csq_term or "inframe" in csq_term

            if is_high_impact:
                base_score = 5.5
                rarity_weight = 4.5
            elif is_mod_impact:
                base_score = 4.0
                rarity_weight = 4.0
            else:
                base_score = 2.0
                rarity_weight = 3.0

            rarity_score = compute_rarity_score(af, max_weight=rarity_weight)
            priority_score = min(10.0, max(1.0, base_score + rarity_score))

            evidence.append(
                f"Impact: {csq_term} in {gene_name} (Impact tier: {impact}, Amino acid change: {annotation.amino_acid_change or 'N/A'})"
            )
            evidence.append(
                f"Rarity: gnomAD population allele frequency is {af_str}"
            )
            return "VUS (Conflicting)", round(priority_score, 2), evidence

    # -------------------------------------------------------------
    # 2. Population Frequency Check (ACMG Standalone Benign Criterion)
    # -------------------------------------------------------------
    if af is not None and af >= POPULATION_FREQUENCY_THRESHOLD:
        # Common polymorphism (ACMG BA1 / BS1 criteria)
        evidence.append(
            f"Common Polymorphism: gnomAD population allele frequency is {af_str} "
            f"(>= 0.1% threshold; meets ACMG BA1/BS1 criteria for benign frequency in outbred populations)."
        )
        evidence.append(
            f"Consequence: {csq_term} in {gene_name}."
        )
        return "Likely Benign (unreviewed)", 0.0, evidence

    # -------------------------------------------------------------
    # 3. Unresolved Variants: Rare + Damaging Functional Consequence
    # -------------------------------------------------------------
    is_nonsense_or_lof = (
        impact == "HIGH" or
        any(t in csq_term for t in [
            "stop_gained", "nonsense", "frameshift_variant", "splice_acceptor_variant",
            "splice_donor_variant", "start_lost", "stop_lost", "transcript_ablation"
        ])
    )
    is_missense_or_damaging = (
        impact == "MODERATE" or
        any(t in csq_term for t in ["missense_variant", "missense", "inframe_insertion", "inframe_deletion", "protein_altering_variant"])
    )

    if is_nonsense_or_lof:
        # High impact loss-of-function candidate
        base_score = 5.0
        rarity_score = compute_rarity_score(af, max_weight=5.0)
        priority_score = min(10.0, base_score + rarity_score)

        evidence.append(
            f"Rarity: gnomAD frequency {af_str} (strictly below 0.1% threshold; satisfies ACMG PM2 rare/novel variant criterion)."
        )
        evidence.append(
            f"Impact: High-impact predicted Loss-of-Function ({csq_term}) in gene {gene_name}. "
            "Severe functional consequence meets ACMG PVS1 candidate criteria."
        )
        if annotation.amino_acid_change:
            evidence.append(f"Protein change: {annotation.amino_acid_change} (cDNA: {annotation.cdna_change or 'N/A'}).")
        evidence.append(
            "Clinical status: No definitive ClinVar resolution (unclassified novel/rare variant requiring clinician review)."
        )
        return "VUS", round(priority_score, 2), evidence

    elif is_missense_or_damaging:
        # Moderate impact missense candidate
        base_score = 3.0
        rarity_score = compute_rarity_score(af, max_weight=4.0)
        priority_score = min(10.0, base_score + rarity_score)

        evidence.append(
            f"Rarity: gnomAD frequency {af_str} (below 0.1% threshold; satisfies ACMG PM2 rare/novel variant criterion)."
        )
        evidence.append(
            f"Impact: Missense/protein-altering consequence ({csq_term}) in gene {gene_name}."
        )
        if annotation.amino_acid_change:
            evidence.append(f"Protein change: {annotation.amino_acid_change} (cDNA: {annotation.cdna_change or 'N/A'}).")
        evidence.append(
            "Clinical status: Unresolved Variant of Uncertain Significance (VUS) flagged for manual clinical triage."
        )
        return "VUS", round(priority_score, 2), evidence

    # -------------------------------------------------------------
    # 4. Everything Else (Synonymous, Intronic, Non-coding, Low Impact)
    # -------------------------------------------------------------
    evidence.append(
        f"Low functional impact: {csq_term} (Impact tier: {impact}) in {gene_name}."
    )
    if af is not None:
        evidence.append(f"Population frequency: gnomAD AF = {af_str}.")
    else:
        evidence.append("Population frequency: Not cataloged in gnomAD.")
    evidence.append("Triage recommendation: Low priority; no clinical action required.")

    return "Likely Benign (unreviewed)", 0.0, evidence
