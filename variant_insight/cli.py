"""Command Line Interface for VariantInsight."""

from __future__ import annotations
import argparse
import os
import sys
from typing import List, Optional
from rich.console import Console

from variant_insight import __version__
from variant_insight.clinvar import download_and_index_clinvar, index_clinvar_vcf
from variant_insight.pipeline import print_report, run_pipeline, write_csv_report, write_json_report

DEFAULT_TEST_VCF = os.path.join(os.path.dirname(__file__), "data", "test_variants.vcf")
DEFAULT_CLINVAR_DB = os.path.join(os.path.dirname(__file__), "data", "clinvar.db")


def main(args: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    if args is None:
        args = sys.argv[1:]

    parser = argparse.ArgumentParser(
        prog="variantinsight",
        description="VariantInsight: Genomic Variant Triage and Dual-Tier Explanation Pipeline",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # -------------------------------------------------------------
    # 1. triage subcommand
    # -------------------------------------------------------------
    triage_parser = subparsers.add_parser("triage", help="Run triage and dual-tier explanation on a VCF file")
    triage_parser.add_argument("--vcf", "-v", required=True, help="Path to input VCF file (.vcf or .vcf.gz)")
    triage_parser.add_argument("--clinvar", "-c", default=DEFAULT_CLINVAR_DB if os.path.exists(DEFAULT_CLINVAR_DB) else None, help="Path to local ClinVar SQLite database or indexed VCF")
    triage_parser.add_argument("--output", "-o", help="Path to export ranked CSV report (e.g. results.csv)")
    triage_parser.add_argument("--json-output", "-j", help="Path to export ranked JSON report (e.g. results.json)")
    triage_parser.add_argument("--cache-dir", help="Custom directory for local API caching")
    triage_parser.add_argument("--dataset", default="gnomad_r4", help="gnomAD dataset (gnomad_r4, gnomad_r3, gnomad_r2_1)")
    triage_parser.add_argument("--no-summaries", action="store_true", help="Print table only without detailed dual-tier summaries")

    # -------------------------------------------------------------
    # 2. setup-clinvar subcommand
    # -------------------------------------------------------------
    clinvar_parser = subparsers.add_parser("setup-clinvar", help="Download and/or index ClinVar VCF locally into SQLite")
    clinvar_parser.add_argument("--vcf", help="Path to existing downloaded ClinVar VCF file (.vcf or .vcf.gz)")
    clinvar_parser.add_argument("--download", action="store_true", help="Download NCBI ClinVar GRCh38 VCF from FTP")
    clinvar_parser.add_argument("--output-dir", default=os.path.join(os.path.expanduser("~"), ".cache", "variant_insight", "clinvar"), help="Directory to store ClinVar database")

    # -------------------------------------------------------------
    # 3. demo subcommand
    # -------------------------------------------------------------
    demo_parser = subparsers.add_parser("demo", help="Run end-to-end demo using bundled real test variants")
    demo_parser.add_argument("--output", "-o", help="Optional CSV export path for demo results")

    parsed_args = parser.parse_args(args)
    console = Console()

    if not parsed_args.command:
        parser.print_help()
        return 0

    if parsed_args.command == "demo":
        console.print("[bold cyan]Running VariantInsight Demo with Real Test Variants...[/bold cyan]\n")
        if not os.path.exists(DEFAULT_TEST_VCF):
            console.print(f"[bold red]Error:[/bold red] Demo VCF file not found at {DEFAULT_TEST_VCF}")
            return 1

        results = run_pipeline(
            vcf_path=DEFAULT_TEST_VCF,
            clinvar_db_path=DEFAULT_CLINVAR_DB if os.path.exists(DEFAULT_CLINVAR_DB) else None,
        )
        print_report(results, show_summaries=True)
        if parsed_args.output:
            write_csv_report(results, parsed_args.output)
            console.print(f"\n[green]✓ Demo results exported to CSV:[/green] {parsed_args.output}")
        return 0

    elif parsed_args.command == "setup-clinvar":
        if parsed_args.download:
            console.print("[cyan]Starting ClinVar download from NCBI FTP...[/cyan]")
            db_path = download_and_index_clinvar(parsed_args.output_dir)
            console.print(f"[green]✓ ClinVar successfully downloaded and indexed to:[/green] {db_path}")
            return 0
        elif parsed_args.vcf:
            os.makedirs(parsed_args.output_dir, exist_ok=True)
            db_path = os.path.join(parsed_args.output_dir, "clinvar.db")
            console.print(f"[cyan]Indexing ClinVar VCF ({parsed_args.vcf}) into {db_path}...[/cyan]")
            count = index_clinvar_vcf(parsed_args.vcf, db_path)
            console.print(f"[green]✓ Indexed {count:,} ClinVar records into:[/green] {db_path}")
            return 0
        else:
            console.print("[yellow]Please specify either --download or --vcf <path>[/yellow]")
            return 1

    elif parsed_args.command == "triage":
        vcf_file = parsed_args.vcf
        if not os.path.exists(vcf_file):
            console.print(f"[bold red]Error:[/bold red] VCF file does not exist: {vcf_file}")
            return 1

        console.print(f"[cyan]Executing VariantInsight pipeline on {vcf_file}...[/cyan]")
        results = run_pipeline(
            vcf_path=vcf_file,
            clinvar_db_path=parsed_args.clinvar,
            cache_dir=parsed_args.cache_dir,
            default_dataset=parsed_args.dataset,
        )

        print_report(results, show_summaries=not parsed_args.no_summaries)

        if parsed_args.output:
            write_csv_report(results, parsed_args.output)
            console.print(f"\n[bold green]✓ CSV report written to:[/bold green] {parsed_args.output}")

        if parsed_args.json_output:
            write_json_report(results, parsed_args.json_output)
            console.print(f"\n[bold green]✓ JSON report written to:[/bold green] {parsed_args.json_output}")

        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
