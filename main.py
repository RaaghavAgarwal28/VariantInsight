#!/usr/bin/env python3
"""
VariantInsight — CLI entry point.

Usage examples
──────────────
# Run the bundled synthetic test VCF (no download required):
  python main.py --vcf data/test.vcf

# Run with real ClinVar data (after running setup_data.sh):
  python main.py --vcf data/test.vcf --clinvar data/clinvar.vcf.gz

# Export results to CSV:
  python main.py --vcf data/test.vcf --output results.csv

# Show only the top 5 variants in the console:
  python main.py --vcf data/test.vcf --top 5

# Enable LLM-improved patient summaries (requires OPENAI_API_KEY env var):
  python main.py --vcf data/test.vcf --llm

# Suppress explanation blocks (summary table only):
  python main.py --vcf data/test.vcf --no-explanations

# Quiet mode (no progress logging):
  python main.py --vcf data/test.vcf --quiet
"""

from __future__ import annotations

import argparse
import os
import sys


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="variant_insight",
        description=(
            "VariantInsight: Genomic variant triage and dual-tier explanation pipeline."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    p.add_argument(
        "--vcf",
        required=True,
        metavar="PATH",
        help="Input VCF or VCF.gz file to process.",
    )
    p.add_argument(
        "--clinvar",
        default="",
        metavar="PATH",
        help=(
            "Path to the local ClinVar VCF.gz file (tabix-indexed). "
            "Download with setup_data.sh. If omitted, ClinVar lookup is skipped."
        ),
    )
    p.add_argument(
        "--cache-dir",
        default="cache",
        metavar="DIR",
        help="Directory for gnomAD and VEP disk caches (default: cache/).",
    )
    p.add_argument(
        "--output",
        default="",
        metavar="PATH",
        help="Write ranked results to this CSV file.",
    )
    p.add_argument(
        "--top",
        type=int,
        default=None,
        metavar="N",
        help="Show only the top N variants in the console report.",
    )
    p.add_argument(
        "--llm",
        action="store_true",
        default=False,
        help=(
            "Improve patient summaries using OpenAI (gpt-4o-mini). "
            "Requires OPENAI_API_KEY environment variable."
        ),
    )
    p.add_argument(
        "--no-explanations",
        action="store_true",
        default=False,
        help="Print the summary table only; suppress per-variant explanation blocks.",
    )
    p.add_argument(
        "--quiet",
        action="store_true",
        default=False,
        help="Suppress progress logging.",
    )

    return p


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    # ── Validate input ───────────────────────────────────────────────────
    if not os.path.exists(args.vcf):
        print(f"ERROR: VCF file not found: {args.vcf}", file=sys.stderr)
        return 1

    if args.clinvar and not os.path.exists(args.clinvar):
        print(
            f"WARNING: ClinVar VCF not found at {args.clinvar!r}. "
            "ClinVar lookup will be skipped.",
            file=sys.stderr,
        )
        args.clinvar = ""

    # ── Optional LLM client ──────────────────────────────────────────────
    llm_client = None
    if args.llm:
        api_key = os.environ.get("OPENAI_API_KEY", "")
        if not api_key:
            print(
                "WARNING: --llm specified but OPENAI_API_KEY is not set. "
                "Falling back to template-only patient summaries.",
                file=sys.stderr,
            )
        else:
            try:
                import openai  # type: ignore

                llm_client = openai.OpenAI(api_key=api_key)
            except ImportError:
                print(
                    "WARNING: openai package not installed. "
                    "Run: pip install openai. "
                    "Falling back to template-only patient summaries.",
                    file=sys.stderr,
                )

    # ── Cache paths ──────────────────────────────────────────────────────
    os.makedirs(args.cache_dir, exist_ok=True)
    gnomad_cache = os.path.join(args.cache_dir, "gnomad_cache.json")
    vep_cache = os.path.join(args.cache_dir, "vep_cache.json")
    clinvar_cache = os.path.join(args.cache_dir, "clinvar_cache.json")

    # ── Run pipeline ─────────────────────────────────────────────────────
    from variant_insight.pipeline import print_report, run_pipeline, write_csv_report

    results = run_pipeline(
        vcf_path=args.vcf,
        clinvar_vcf=args.clinvar,
        gnomad_cache=gnomad_cache,
        vep_cache=vep_cache,
        clinvar_cache=clinvar_cache,
        use_llm=args.llm,
        llm_client=llm_client,
        verbose=not args.quiet,
    )

    if not results:
        print("No variants found in the input VCF.", file=sys.stderr)
        return 0

    # ── Console report ───────────────────────────────────────────────────
    print_report(
        results,
        top_n=args.top,
        show_explanations=not args.no_explanations,
    )

    # ── CSV export ───────────────────────────────────────────────────────
    if args.output:
        write_csv_report(results, args.output)

    return 0


if __name__ == "__main__":
    sys.exit(main())
