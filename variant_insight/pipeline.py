"""Pipeline orchestrator and report generators for VariantInsight."""

from __future__ import annotations
import csv
import json
import logging
import os
import sys
from typing import List, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from variant_insight.clinvar import ClinVarDB
from variant_insight.explanations import clinician_summary, patient_summary
from variant_insight.gnomad import GnomadClient
from variant_insight.models import Annotation, TriageResult, Variant
from variant_insight.triage import classify
from variant_insight.vcf_parser import VCFParser
from variant_insight.vep import ConsequenceAnnotator

logger = logging.getLogger(__name__)


def run_pipeline(
    vcf_path: str,
    clinvar_db_path: Optional[str] = None,
    cache_dir: Optional[str] = None,
    default_dataset: str = "gnomad_r4",
    timeout: float = 6.0,
) -> List[TriageResult]:
    """Execute the full 6-stage VariantInsight triage and explanation pipeline.
    
    Returns:
        List of TriageResult sorted by priority_score descending.
    """
    if not os.path.exists(vcf_path):
        raise FileNotFoundError(f"Input VCF file not found: {vcf_path}")

    # Initialize annotation clients
    clinvar_db = ClinVarDB(clinvar_db_path) if clinvar_db_path and os.path.exists(clinvar_db_path) else None
    gnomad_client = GnomadClient(cache_dir=cache_dir, default_dataset=default_dataset, timeout=timeout)
    consequence_annotator = ConsequenceAnnotator(cache_dir=cache_dir, timeout=timeout)

    parser = VCFParser(vcf_path)
    results: List[TriageResult] = []

    try:
        for variant in parser.parse_variants():
            # 1. ClinVar Lookup (Stage 2)
            clinvar_rec = None
            if clinvar_db:
                clinvar_rec = clinvar_db.lookup(
                    variant.normalized_chrom, variant.pos, variant.ref, variant.alt, rsid=variant.id
                )

            # 2. Population Frequency from gnomAD (Stage 3)
            gnomad_res = gnomad_client.get_frequency(
                variant.normalized_chrom, variant.pos, variant.ref, variant.alt
            )

            # 3. Functional Consequence (Stage 4)
            csq_res = consequence_annotator.annotate(variant)

            # Build consolidated Annotation object
            annotation = Annotation(
                clinvar_status=clinvar_rec.clinical_significance if clinvar_rec else None,
                clinvar_review_status=clinvar_rec.review_status if clinvar_rec else None,
                clinvar_disease=clinvar_rec.disease_name if clinvar_rec else None,
                clinvar_conflicting_details=clinvar_rec.conflicting_details if clinvar_rec else None,
                clinvar_id=clinvar_rec.clinvar_id if clinvar_rec else None,
                gnomad_af=gnomad_res.af,
                gnomad_homozygotes=gnomad_res.homozygote_count,
                gnomad_dataset=gnomad_res.dataset,
                gnomad_found=gnomad_res.found,
                gene=csq_res.gene or variant.gene,
                consequence=csq_res.consequence,
                consequence_impact=csq_res.impact,
                consequence_source=csq_res.source,
                amino_acid_change=csq_res.amino_acid_change,
                cdna_change=csq_res.cdna_change,
                transcript_id=csq_res.transcript_id,
            )

            # 4. Triage & Classification (Stage 5)
            status, priority_score, evidence = classify(variant, annotation)

            # 5. Dual-Tier Explanations (Stage 6)
            c_summary = clinician_summary(variant, annotation, status, priority_score, evidence)
            p_summary = patient_summary(variant, annotation, status, priority_score, evidence)

            result = TriageResult(
                variant=variant,
                annotation=annotation,
                status=status,
                priority_score=priority_score,
                evidence=evidence,
                clinician_summary=c_summary,
                patient_summary=p_summary,
            )
            results.append(result)

    finally:
        if clinvar_db:
            clinvar_db.close()
        gnomad_client.close()
        consequence_annotator.close()

    # Sort results by priority_score descending, then chrom and pos
    results.sort(key=lambda r: (-r.priority_score, r.variant.normalized_chrom, r.variant.pos))
    return results


def print_report(results: List[TriageResult], show_summaries: bool = True) -> None:
    """Print an aesthetic, structured console summary of triage results."""
    # Ensure stdout handles UTF-8 on Windows
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    console = Console(force_terminal=True, highlight=False)

    # Summary metrics
    total = len(results)
    flagged = sum(1 for r in results if r.is_flagged)
    pathogenic = sum(1 for r in results if "Pathogenic" in r.status)
    benign = sum(1 for r in results if "Benign" in r.status)
    vus = sum(1 for r in results if "VUS" in r.status)

    header_text = Text()
    header_text.append("VARIANTINSIGHT GENOMIC TRIAGE REPORT\n", style="bold cyan")
    header_text.append(f"Total Variants Analyzed: {total} | ", style="white")
    header_text.append(f"Flagged for Review: {flagged} | ", style="bold red" if flagged > 0 else "green")
    header_text.append(f"VUS: {vus} | Pathogenic: {pathogenic} | Benign: {benign}", style="dim")

    console.print(Panel(header_text, border_style="cyan"))

    # Table of results
    table = Table(show_header=True, header_style="bold magenta", expand=True)
    table.add_column("Rank", justify="center", width=5)
    table.add_column("Coordinate", style="cyan", width=22)
    table.add_column("Gene", style="bold green", width=10)
    table.add_column("Consequence", width=18)
    table.add_column("gnomAD AF", justify="right", width=12)
    table.add_column("ClinVar", width=16)
    table.add_column("Triage Status", justify="center", width=18)
    table.add_column("Priority", justify="right", style="bold", width=9)

    for i, res in enumerate(results, start=1):
        # Format AF
        if res.annotation.gnomad_af is not None:
            af_display = f"{res.annotation.gnomad_af:.4%}"
        else:
            af_display = "Unknown / Extremely rare"

        # Format Status with color badge
        if "Pathogenic" in res.status:
            status_style = "[bold red]Pathogenic[/bold red]"
        elif "Benign" in res.status:
            status_style = "[green]Benign[/green]"
        elif "Conflicting" in res.status:
            status_style = "[bold yellow]VUS (Conflict)[/bold yellow]"
        else:
            status_style = "[bold orange3]VUS[/bold orange3]"

        # Format Priority Score
        if res.priority_score >= 8.0:
            score_str = f"[bold red]{res.priority_score:.2f}[/bold red]"
        elif res.priority_score >= 5.0:
            score_str = f"[bold yellow]{res.priority_score:.2f}[/bold yellow]"
        elif res.priority_score > 0.0:
            score_str = f"[orange3]{res.priority_score:.2f}[/orange3]"
        else:
            score_str = f"[dim]{res.priority_score:.2f}[/dim]"

        gene_str = res.annotation.gene or res.variant.gene or "-"
        consequence_str = (res.annotation.consequence or "-").replace("_", " ")
        clinvar_str = (res.annotation.clinvar_status or "-").replace("_", " ")

        table.add_row(
            str(i),
            res.variant.display_coord,
            gene_str,
            consequence_str,
            af_display,
            clinvar_str[:16],
            status_style,
            score_str,
        )

    console.print(table)

    # Detailed explanation cards for flagged variants
    if show_summaries and flagged > 0:
        console.print("\n[bold cyan]=== DUAL-TIER EXPLANATIONS FOR FLAGGED VARIANTS ===[/bold cyan]\n")
        for res in results:
            if not res.is_flagged:
                continue

            var_title = f"[bold white]{res.variant.display_coord}[/bold white] | Gene: [bold green]{res.annotation.gene or res.variant.gene}[/bold green] | Priority: [bold red]{res.priority_score:.2f}[/bold red]"
            
            clin_panel = Panel(
                res.clinician_summary,
                title="[bold blue]Clinician Evidence Summary (Technical)[/bold blue]",
                border_style="blue",
            )
            pat_panel = Panel(
                res.patient_summary,
                title="[bold magenta]Patient Summary (Plain Language)[/bold magenta]",
                border_style="magenta",
            )

            console.print(Panel(
                Text.assemble(
                    f"Status: {res.status}\n",
                    f"Evidence: {'; '.join(res.evidence)}\n\n",
                ),
                title=var_title,
                border_style="yellow" if res.priority_score < 8.0 else "red",
            ))
            console.print(clin_panel)
            console.print(pat_panel)
            console.print("")


def write_csv_report(results: List[TriageResult], output_path: str) -> None:
    """Export ranked triage results to CSV."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    fieldnames = [
        "chromosome", "position", "ref", "alt", "variant_coord", "gene",
        "consequence", "impact", "amino_acid_change", "gnomad_af",
        "clinvar_status", "clinvar_review", "clinvar_disease", "triage_status",
        "priority_score", "evidence_count", "evidence_summary",
        "clinician_summary", "patient_summary"
    ]
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for res in results:
            writer.writerow(res.to_dict())


def write_json_report(results: List[TriageResult], output_path: str) -> None:
    """Export ranked triage results to JSON."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    data = [res.to_dict() for res in results]
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
