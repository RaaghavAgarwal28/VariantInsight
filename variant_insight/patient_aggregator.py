"""Patient-level result aggregator and service layer for VariantInsight.

Transforms raw variant-level triage outputs into a consolidated, patient-centered
genomic report with dynamic statistics, plain-language translations, offline gene
knowledge, and differential analysis comparison.
"""

from __future__ import annotations
import math
from typing import Any, Dict, List, Optional, Tuple


# Offline biological knowledge base for frequently tested genomic disease genes
GENE_KNOWLEDGE_BASE: Dict[str, Dict[str, str]] = {
    "BRCA1": {
        "function": "BRCA1 produces a protein that acts as a tumor suppressor. It is responsible for repairing broken DNA strands and maintaining the structural stability of the cell's genetic material.",
        "concern": "Changes in BRCA1 can reduce the cell's ability to repair DNA damage, which is associated with hereditary breast and ovarian cancer risks when pathogenic."
    },
    "BRCA2": {
        "function": "BRCA2 produces a key protein involved in repairing damaged DNA and homologous recombination, ensuring cell division occurs safely and accurately.",
        "concern": "Alterations in BRCA2 may impair the body's natural DNA repair mechanism, commonly associated with inherited risks for breast, ovarian, prostate, and pancreatic conditions."
    },
    "LDLR": {
        "function": "LDLR provides instructions for building low-density lipoprotein receptors, which sit on the outer surface of cells to bind and remove LDL ('bad') cholesterol from the bloodstream.",
        "concern": "Variations in LDLR can influence how efficiently cholesterol is cleared from circulation, which is relevant to cardiovascular health and familial hypercholesterolemia."
    },
    "MYH7": {
        "function": "MYH7 encodes the beta-myosin heavy chain protein, a major structural component in the thick filaments of heart muscle (cardiac sarcomere) that produces the mechanical force for heart contractions.",
        "concern": "Variations in MYH7 can affect the heart muscle's contraction force and elasticity, commonly evaluated in hypertrophic and dilated cardiomyopathies."
    },
    "CFTR": {
        "function": "CFTR provides instructions for making an essential chloride channel that regulates the flow of salt and fluids in and out of cells in the lungs, pancreas, and sweat glands.",
        "concern": "Disruptions in CFTR can lead to thicker-than-normal mucus secretions affecting respiratory and digestive organs, the hallmark of cystic fibrosis."
    },
    "TP53": {
        "function": "TP53 is known as the 'guardian of the genome.' It produces the p53 protein, which regulates the cell cycle and triggers DNA repair or cellular apoptosis when DNA is damaged.",
        "concern": "Variations in TP53 may diminish cellular response to DNA damage, associated with Li-Fraumeni syndrome and broader tumor predisposition when pathogenic."
    },
    "KRAS": {
        "function": "KRAS acts as a molecular on/off switch in cellular signaling pathways that govern cell growth, division, and survival.",
        "concern": "Variations in KRAS can cause the signaling protein to become hyperactive, driving uncontrolled cellular growth in various tissues."
    },
    "HBB": {
        "function": "HBB encodes the beta-globin subunit of hemoglobin, the iron-containing oxygen-transport protein in red blood cells.",
        "concern": "Variations in HBB can alter red blood cell shape, stability, or oxygen-carrying capacity, linked to sickle cell disease and beta-thalassemias."
    },
    "MSH2": {
        "function": "MSH2 is a DNA mismatch repair protein that corrects errors made when DNA is copied during cellular division.",
        "concern": "Defects in MSH2 can lead to microsatellite instability and accumulated DNA errors, associated with Lynch syndrome (hereditary non-polyposis colorectal cancer)."
    },
    "MSH6": {
        "function": "MSH6 collaborates with MSH2 in the DNA mismatch repair complex to recognize and fix single base mismatches and insertion/deletion loops.",
        "concern": "Variations in MSH6 are studied in hereditary colorectal and endometrial cancer predisposition."
    },
    "EGFR": {
        "function": "EGFR encodes the epidermal growth factor receptor that spans the cell membrane and promotes cellular proliferation in response to extracellular signals.",
        "concern": "Hyperactivating variations in EGFR can stimulate excessive cell growth and are key biomarkers in targeted oncological therapies."
    },
    "APC": {
        "function": "APC is a tumor suppressor gene that controls how often a cell divides, how it attaches to other cells, and how it polarizes tissue architecture.",
        "concern": "Disruptions in APC are linked to familial adenomatous polyposis (FAP) and colorectal tumor susceptibility."
    },
    "MLH1": {
        "function": "MLH1 is a core component of the post-replicative DNA mismatch repair machinery that coordinates repair enzymes to fix genetic replication errors.",
        "concern": "Pathogenic variations in MLH1 reduce repair efficiency, predisposing to Lynch syndrome."
    },
    "F5": {
        "function": "F5 provides instructions for making coagulation factor V, an essential protein in the blood clotting cascade that helps prevent excessive bleeding after injury.",
        "concern": "Specific common variations (like Factor V Leiden) can make the clotting protein resistant to inactivation, slightly altering blood clotting tendency."
    }
}


def get_gene_info(gene_name: str) -> Dict[str, str]:
    """Retrieve curated offline biological role and health context for a gene."""
    cleaned = (gene_name or "").strip().upper()
    if cleaned in GENE_KNOWLEDGE_BASE:
        return GENE_KNOWLEDGE_BASE[cleaned]
    return {
        "function": f"The {gene_name} gene plays an important biological role in cellular function and protein expression.",
        "concern": f"Variations in the {gene_name} gene are evaluated by clinical geneticists to determine whether they influence relevant physiological processes."
    }


def translate_evidence_to_patient_reasons(
    evidence_list: List[str],
    triage_status: str,
    priority_score: float,
    af_val: Optional[float] = None,
    impact: str = "MODERATE"
) -> List[str]:
    """Translate technical ACMG/pipeline evidence criteria into clear, reassuring patient-friendly points."""
    reasons: List[str] = []

    # 1. Rarity reason
    if af_val is None or af_val == 0.0 or af_val < 0.001:
        reasons.append("This genetic variation is uncommon or rarely observed in general population databases.")
    else:
        reasons.append(f"This variation has a recorded population frequency of {af_val * 100:.3f}%.")

    # 2. Functional impact reason
    impact_upper = (impact or "").upper()
    if impact_upper == "HIGH":
        reasons.append("The variation occurs in a critical region that is predicted to significantly alter how the protein is formed.")
    elif impact_upper == "MODERATE":
        reasons.append("The variation changes a single building block (amino acid) in the protein sequence, which may alter its structure or efficiency.")
    elif impact_upper == "LOW":
        reasons.append("The variation is in a region that produces minimal structural change to the encoded protein.")
    else:
        reasons.append("The variation is located within or adjacent to a functional genetic region.")

    # 3. Clinical database status
    if "Conflicting" in triage_status:
        reasons.append("Different certified medical laboratories have submitted differing interpretations, making multidisciplinary clinical review important.")
    elif "Pathogenic" in triage_status:
        reasons.append("Established clinical databases have documented this specific variation in medical consensus literature.")
    elif "Benign" in triage_status:
        reasons.append("Scientific literature and population databases classify this variation as a natural, harmless human genetic difference.")
    else:
        reasons.append("There is currently limited published medical evidence about this specific variation, classifying it as an unresolved finding.")

    # 4. Biological role
    reasons.append("The gene is recognized for having an important biological role in normal physiological function.")

    return reasons


def generate_recommended_next_steps(
    triage_status: str,
    priority_score: float
) -> List[str]:
    """Generate calibrated, non-prescriptive next steps based on classification and priority level."""
    status_lower = triage_status.lower()

    if "pathogenic" in status_lower:
        return [
            "Share and discuss this report with your prescribing physician or medical specialist.",
            "Consider a formal consultation with a certified genetic counselor to review family history.",
            "Discuss whether guideline-directed screening, surveillance, or preventative strategies are appropriate for you.",
            "Family members may benefit from learning about this finding if inherited testing is recommended."
        ]
    
    if priority_score >= 8.0:
        # High priority VUS
        return [
            "Discuss this result with your healthcare provider or a medical genetics specialist.",
            "Your doctor can determine whether additional medical history or family history provides clearer context.",
            "Periodic re-evaluation is recommended, as new scientific evidence is regularly published for rare variations.",
            "No immediate change to your current medical treatments is recommended solely based on an uncertain finding."
        ]
    
    if priority_score >= 4.0:
        # Medium priority VUS
        return [
            "Review this finding with your doctor during your next scheduled medical consultation.",
            "Your healthcare provider will keep this report on record for future reference.",
            "As genomic knowledge expands, your clinical team may check for updated scientific classifications.",
            "Remember that uncertain findings are extremely common on modern DNA tests and are not a disease diagnosis."
        ]
    
    if "benign" in status_lower:
        return [
            "No medical action, specialized follow-up, or lifestyle changes are required for this finding.",
            "This variation is considered part of standard, healthy human genetic diversity.",
            "You may keep this report for your comprehensive personal health records."
        ]
    
    # Low priority
    return [
        "This finding has lower clinical priority and does not require urgent medical evaluation.",
        "Routine healthcare follow-up with your primary physician is appropriate.",
        "Your clinical team may review your genetic test results periodically as part of routine health maintenance."
    ]


def categorize_priority(score: float, status: str) -> str:
    """Categorize a continuous priority score into HIGH, MEDIUM, LOW, or RESOLVED."""
    if "Pathogenic" in status or "Benign" in status:
        return "RESOLVED"
    if score >= 8.0:
        return "HIGH"
    if score >= 4.0:
        return "MEDIUM"
    if score > 0.0:
        return "LOW"
    return "LOW"


def aggregate_patient_results(
    raw_variants: List[Dict[str, Any]],
    patient_id: str = "PT1024",
    patient_name: str = "Demo Patient",
    analysis_date: str = "2026-08-22"
) -> Dict[str, Any]:
    """Aggregate a list of variant-level results into a single consolidated patient model.
    
    Dynamic metrics are strictly computed from the supplied raw_variants.
    """
    total_variants = len(raw_variants)
    
    pathogenic_count = 0
    benign_count = 0
    vus_count = 0
    high_priority_count = 0
    medium_priority_count = 0
    low_priority_count = 0

    findings: List[Dict[str, Any]] = []

    for idx, v in enumerate(raw_variants):
        status = v.get("triage_status", "VUS")
        score = float(v.get("priority_score", 0.0))
        gene = v.get("gene", "Unknown")
        coord = v.get("variant_coord", f"{v.get('chromosome', '')}:{v.get('position', '')} {v.get('ref', '')}>{v.get('alt', '')}")
        consequence = v.get("consequence", "variant")
        impact = v.get("impact", "MODERATE")
        aa_change = v.get("amino_acid_change", "")
        gnomad_af_str = str(v.get("gnomad_af", "0.000000"))
        
        try:
            af_val = float(gnomad_af_str) if gnomad_af_str != "Unknown" else None
        except ValueError:
            af_val = None

        # Tally counts dynamically
        status_lower = status.lower()
        if "pathogenic" in status_lower:
            pathogenic_count += 1
        elif "benign" in status_lower:
            benign_count += 1
        else:
            vus_count += 1

        priority_tier = categorize_priority(score, status)
        if priority_tier == "HIGH":
            high_priority_count += 1
        elif priority_tier == "MEDIUM":
            medium_priority_count += 1
        elif priority_tier == "LOW" and score > 0:
            low_priority_count += 1

        # Determine if this variant is an "Important Finding" for the patient
        # (Prioritized VUS with score > 0 or Pathogenic variants)
        if score > 0.0 or "Pathogenic" in status or "VUS" in status:
            gene_info = get_gene_info(gene)
            
            # Formulate friendly reasons why this was prioritized
            raw_evidence = v.get("evidence_summary", "")
            evidence_list = [e.strip() for e in raw_evidence.split(";") if e.strip()] if raw_evidence else []
            why_prioritized = translate_evidence_to_patient_reasons(
                evidence_list=evidence_list,
                triage_status=status,
                priority_score=score,
                af_val=af_val,
                impact=impact
            )

            # Formulate safe health concern
            disease_context = v.get("clinvar_disease", "")
            if disease_context and disease_context.lower() not in ["none", "not provided", ""]:
                possible_health_concern = (
                    f"This variation occurs in the {gene} gene, which in medical research is studied in relation to {disease_context}. "
                    "However, because this is an uncertain finding, having this variation does NOT mean you currently have or will definitely develop this condition."
                )
            else:
                possible_health_concern = gene_info["concern"] + " Genetic results should always be interpreted in combination with personal medical and family history."

            # Formulate clear what this result means
            if "Pathogenic" in status:
                what_this_means = (
                    f"This variation in {gene} has been confirmed in medical databases to be medically significant. "
                    "It alters normal genetic instructions in a known manner, providing actionable information for your healthcare team."
                )
            elif "Conflicting" in status:
                what_this_means = (
                    f"This is classified as an uncertain variant with conflicting scientific interpretations. "
                    f"Some medical research groups consider variations in {gene} significant, while others consider them uncertain. "
                    "Your doctor will weigh this finding in the context of your overall health."
                )
            else:
                what_this_means = (
                    f"This is classified as a Variant of Uncertain Significance (VUS) in the {gene} gene. "
                    "Everyone's DNA contains natural spelling differences. At present, scientific databases do not yet have enough information "
                    "to confirm whether this specific variation is completely harmless or if it influences gene function."
                )

            finding_obj = {
                "finding_id": f"FINDING-{idx + 1:03d}",
                "gene": gene,
                "variant": coord,
                "chromosome": v.get("chromosome", ""),
                "position": v.get("position", 0),
                "ref": v.get("ref", ""),
                "alt": v.get("alt", ""),
                "consequence": consequence,
                "impact": impact,
                "amino_acid_change": aa_change,
                "gnomad_af": gnomad_af_str,
                "clinvar_status": v.get("clinvar_status", "None"),
                "clinvar_disease": disease_context,
                "classification": status,
                "priority": priority_tier,
                "priority_score": score,
                "patient_summary": v.get("patient_summary", ""),
                "clinician_summary": v.get("clinician_summary", ""),
                "what_was_found": f"A genetic spelling change was identified in {gene} ({coord}) with predicted consequence '{consequence.replace('_', ' ')}'.",
                "gene_function": gene_info["function"],
                "what_this_means": what_this_means,
                "possible_health_concern": possible_health_concern,
                "why_prioritized": why_prioritized,
                "recommended_next_steps": generate_recommended_next_steps(status, score)
            }
            findings.append(finding_obj)

    # Sort findings: Highest priority score first
    findings.sort(key=lambda x: x["priority_score"], reverse=True)

    # Generate consolidated overall summary for the entire patient report
    flagged_count = len(findings)
    if flagged_count == 0:
        overall_summary = (
            "Your genomic analysis did not identify any high-priority variants or significant actionable alterations. "
            "All analysed variations represent common benign polymorphisms or standard human genetic variations."
        )
    else:
        high_cnt = sum(1 for f in findings if f["priority"] == "HIGH")
        overall_summary = (
            f"Your genomic analysis evaluated {total_variants:,} genetic loci and identified {flagged_count} finding{'s' if flagged_count > 1 else ''} "
            f"requiring clinical context. Of these, {high_cnt} finding{'s are' if high_cnt != 1 else ' is'} prioritized for discussion with your healthcare provider. "
            "Uncertain genetic findings (VUS) are very common on modern sequencing panels and represent variations where medical science is actively accumulating evidence."
        )

    # Consolidated recommended actions
    consolidated_actions = [
        "Schedule a follow-up appointment with your doctor or clinical geneticist to discuss these findings.",
        "Do NOT make changes to your medical medications or treatments based solely on uncertain genetic findings.",
        "Keep a copy of this consolidated genomic report in your personal medical records for future reference.",
        "Your clinical team may periodically re-check clinical databases as scientific knowledge advances."
    ]

    return {
        "patient_id": patient_id,
        "patient_name": patient_name,
        "analysis_date": analysis_date,
        "analysis_status": "Complete",
        "summary": {
            "total_variants": total_variants,
            "pathogenic": pathogenic_count,
            "benign": benign_count,
            "vus": vus_count,
            "high_priority": high_priority_count,
            "medium_priority": medium_priority_count,
            "low_priority": low_priority_count,
            "flagged_count": flagged_count
        },
        "findings": findings,
        "overall_summary": overall_summary,
        "recommended_actions": consolidated_actions,
        "disclaimer": (
            "This report is generated for informational and educational purposes to facilitate informed discussions "
            "between patients and qualified healthcare providers. Genetic variations should always be evaluated in conjunction "
            "with personal and family medical history. This document does not constitute a definitive medical diagnosis."
        )
    }


def compare_analyses(
    original_report: Dict[str, Any],
    additional_report: Dict[str, Any]
) -> Dict[str, Any]:
    """Compare the original patient analysis with an additional uploaded analysis.
    
    Matches variants based on CHROM_POS_REF_ALT coordinate key and categorizes:
    - MATCH (Exact match in classification & priority)
    - PRIORITY DIFFERENCE (Priority score or tier changed)
    - CLASSIFICATION DIFFERENCE (Triage status changed)
    - NEW FINDING (Present in additional analysis only)
    - NOT PRESENT (Present in original analysis only)
    """
    def make_key(v: Dict[str, Any]) -> str:
        chrom = str(v.get("chromosome", "")).lower().replace("chr", "")
        pos = str(v.get("position", ""))
        ref = str(v.get("ref", "")).upper()
        alt = str(v.get("alt", "")).upper()
        return f"{chrom}_{pos}_{ref}_{alt}"

    orig_map = {make_key(f): f for f in original_report.get("findings", [])}
    add_map = {make_key(f): f for f in additional_report.get("findings", [])}

    all_keys = set(orig_map.keys()).union(set(add_map.keys()))
    comparisons: List[Dict[str, Any]] = []

    match_count = 0
    diff_count = 0
    new_count = 0

    for key in sorted(all_keys):
        orig_f = orig_map.get(key)
        add_f = add_map.get(key)

        if orig_f and add_f:
            status_match = orig_f.get("classification") == add_f.get("classification")
            priority_match = orig_f.get("priority") == add_f.get("priority")

            if status_match and priority_match:
                comp_type = "MATCH"
                notes = "Consistent classification and priority score across both analyses."
                match_count += 1
            elif not status_match:
                comp_type = "CLASSIFICATION DIFFERENCE"
                notes = f"Original: {orig_f.get('classification')} vs New: {add_f.get('classification')}"
                diff_count += 1
            else:
                comp_type = "PRIORITY DIFFERENCE"
                notes = f"Original Priority: {orig_f.get('priority')} ({orig_f.get('priority_score')}) vs New: {add_f.get('priority')} ({add_f.get('priority_score')})"
                diff_count += 1

            comparisons.append({
                "variant_key": key,
                "gene": orig_f.get("gene") or add_f.get("gene"),
                "variant": orig_f.get("variant") or add_f.get("variant"),
                "comparison_type": comp_type,
                "original_status": orig_f.get("classification"),
                "original_priority": orig_f.get("priority"),
                "original_score": orig_f.get("priority_score"),
                "new_status": add_f.get("classification"),
                "new_priority": add_f.get("priority"),
                "new_score": add_f.get("priority_score"),
                "notes": notes
            })

        elif add_f and not orig_f:
            new_count += 1
            comparisons.append({
                "variant_key": key,
                "gene": add_f.get("gene"),
                "variant": add_f.get("variant"),
                "comparison_type": "NEW FINDING",
                "original_status": "Not Analyzed",
                "original_priority": "N/A",
                "original_score": 0.0,
                "new_status": add_f.get("classification"),
                "new_priority": add_f.get("priority"),
                "new_score": add_f.get("priority_score"),
                "notes": "Novel finding identified in the additional uploaded VCF."
            })

        elif orig_f and not add_f:
            comparisons.append({
                "variant_key": key,
                "gene": orig_f.get("gene"),
                "variant": orig_f.get("variant"),
                "comparison_type": "NOT PRESENT",
                "original_status": orig_f.get("classification"),
                "original_priority": orig_f.get("priority"),
                "original_score": orig_f.get("priority_score"),
                "new_status": "Not Included",
                "new_priority": "N/A",
                "new_score": 0.0,
                "notes": "Variant was present in baseline patient data but not in uploaded file."
            })

    # Summary insight
    summary_insight = (
        f"Compared {len(all_keys)} unique loci across both analyses: "
        f"{match_count} exact matches, {diff_count} priority/classification difference(s), and {new_count} new finding(s). "
        "Differences may occur due to variations in gene annotation sources, updated population databases, or targeted panel filtering."
    )

    return {
        "total_compared": len(all_keys),
        "matches": match_count,
        "differences": diff_count,
        "new_findings": new_count,
        "summary_insight": summary_insight,
        "comparisons": comparisons
    }
