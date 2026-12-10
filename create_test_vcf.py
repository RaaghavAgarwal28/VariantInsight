#!/usr/bin/env python3
"""
create_test_vcf.py — Generate a synthetic VCF with representative variants
for testing the VariantInsight pipeline without requiring real patient data.

The variants are chosen to exercise all triage paths:
  - A known ClinVar Pathogenic variant (BRCA1 missense, GRCh38)
  - A known ClinVar Benign variant
  - A VUS candidate (rare missense in TP53, GRCh38)
  - A common/frequent variant (should classify as likely benign)
  - A nonsense variant (stop_gained, highest VUS score if rare)
  - A splice-site variant

Run:
  python create_test_vcf.py           # writes data/test.vcf
  python create_test_vcf.py --out /path/to/custom.vcf
"""

from __future__ import annotations

import argparse
import os

VCF_HEADER = """\
##fileformat=VCFv4.2
##fileDate=20240101
##source=VariantInsightTestGenerator
##reference=GRCh38
##FILTER=<ID=PASS,Description="All filters passed">
##contig=<ID=1,length=248956422,assembly=GRCh38>
##contig=<ID=3,length=198295559,assembly=GRCh38>
##contig=<ID=7,length=159345973,assembly=GRCh38>
##contig=<ID=11,length=135086622,assembly=GRCh38>
##contig=<ID=17,length=83257441,assembly=GRCh38>
##contig=<ID=19,length=58617616,assembly=GRCh38>
##INFO=<ID=ANN,Number=.,Type=String,Description="Functional annotations: Allele|Annotation|Annotation_Impact|Gene_Name|Gene_ID|Feature_Type|Feature_ID|Transcript_BioType|Rank|HGVS.c|HGVS.p|cDNA.pos/cDNA.length|CDS.pos/CDS.length|AA.pos/AA.length|Distance|ERRORS/WARNINGS/INFO">
##INFO=<ID=TEST_NOTE,Number=1,Type=String,Description="Notes for pipeline testing">
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO
"""

# Each tuple: (chrom, pos, id, ref, alt, qual, filter, info)
# ANN format: allele|effect|impact|gene|gene_id|feature_type|feature_id|...
TEST_VARIANTS = [
    # 1. BRCA1 pathogenic missense (chr17, GRCh38)
    #    rs80357473 — known Pathogenic in ClinVar
    (
        "17",
        "43092919",
        "rs80357473",
        "G",
        "A",
        "100",
        "PASS",
        "ANN=A|missense_variant|MODERATE|BRCA1|ENSG00000012048|transcript|ENST00000357654|protein_coding|11/23|c.1016G>A|p.Trp339*|1148/7270|1016/5592|339/1863||;"
        "TEST_NOTE=Expected_PATHOGENIC_from_ClinVar",
    ),
    # 2. Common benign SNP in LDLR (chr19, GRCh38)
    #    Very high gnomAD frequency → likely benign
    (
        "19",
        "11216171",
        "rs688",
        "C",
        "T",
        "200",
        "PASS",
        "ANN=T|synonymous_variant|LOW|LDLR|ENSG00000130164|transcript|ENST00000558010|protein_coding|12/18|c.1773C>T|p.Asp591Asp|1941/5121|1773/2661|591/886||;"
        "TEST_NOTE=Expected_LIKELY_BENIGN_high_gnomAD_AF",
    ),
    # 3. Rare TP53 missense — VUS candidate (chr17, GRCh38)
    (
        "17",
        "7674220",
        ".",
        "C",
        "T",
        "150",
        "PASS",
        "ANN=T|missense_variant|MODERATE|TP53|ENSG00000141510|transcript|ENST00000269305|protein_coding|7/11|c.817C>T|p.Arg273Cys|917/2910|817/1182|273/393||;"
        "TEST_NOTE=Expected_VUS_rare_missense",
    ),
    # 4. CFTR stop-gained (nonsense) — highest impact VUS (chr7, GRCh38)
    (
        "7",
        "117559590",
        ".",
        "G",
        "T",
        "180",
        "PASS",
        "ANN=T|stop_gained|HIGH|CFTR|ENSG00000001626|transcript|ENST00000003084|protein_coding|11/27|c.1521_1523delCTT|p.Phe508del|1654/6129|1521/4443|507/1480||;"
        "TEST_NOTE=Expected_VUS_nonsense_high_priority",
    ),
    # 5. ATM splice-site variant (chr11, GRCh38) — VUS with splice weight
    (
        "11",
        "108271164",
        ".",
        "A",
        "G",
        "160",
        "PASS",
        "ANN=G|splice_donor_variant|HIGH|ATM|ENSG00000149311|transcript|ENST00000278616|protein_coding|26/63|c.3696+1A>G|||;"
        "TEST_NOTE=Expected_VUS_splice_site",
    ),
    # 6. MLH1 variant with CONFLICTING ClinVar submissions — surfaces conflict
    #    rs63750447 has conflicting interpretations in ClinVar
    (
        "3",
        "37067397",
        "rs63750447",
        "C",
        "T",
        "190",
        "PASS",
        "ANN=T|missense_variant|MODERATE|MLH1|ENSG00000076242|transcript|ENST00000231790|protein_coding|5/19|c.454C>T|p.Pro152Ser|556/2573|454/2268|152/756||;"
        "TEST_NOTE=May_show_CONFLICTING_if_ClinVar_data_present",
    ),
    # 7. Synonymous low-impact common variant — definitely likely benign
    (
        "1",
        "69511",
        "rs75062661",
        "A",
        "G",
        "250",
        "PASS",
        "ANN=G|synonymous_variant|LOW|OR4F5|ENSG00000186092|transcript|ENST00000335137|protein_coding|1/1|c.807A>G|p.Arg269Arg|826/918|807/918|269/305||;"
        "TEST_NOTE=Expected_LIKELY_BENIGN_synonymous",
    ),
]


def write_test_vcf(output_path: str) -> None:
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w") as fh:
        fh.write(VCF_HEADER)
        for chrom, pos, vid, ref, alt, qual, filt, info in TEST_VARIANTS:
            fh.write(f"{chrom}\t{pos}\t{vid}\t{ref}\t{alt}\t{qual}\t{filt}\t{info}\n")
    print(f"Test VCF written to: {output_path}  ({len(TEST_VARIANTS)} variants)")


def main() -> None:
    p = argparse.ArgumentParser(description="Generate VariantInsight test VCF")
    p.add_argument("--out", default="data/test.vcf", metavar="PATH")
    args = p.parse_args()
    write_test_vcf(args.out)


if __name__ == "__main__":
    main()
