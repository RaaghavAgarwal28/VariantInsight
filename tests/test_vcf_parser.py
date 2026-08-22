"""Unit tests for VCF Parser."""

import os
import tempfile
import gzip
import pytest
from variant_insight.vcf_parser import VCFParser, _parse_info_field


def test_parse_info_field():
    info = "GENE=BRCA1;AF=0.001;PASS;DP=50"
    parsed = _parse_info_field(info)
    assert parsed["GENE"] == "BRCA1"
    assert parsed["AF"] == "0.001"
    assert parsed["PASS"] is True
    assert parsed["DP"] == "50"


def test_vcf_parser_uncompressed():
    content = """##fileformat=VCFv4.2
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO
chr17\t43045705\trs1\tG\tA\t100\tPASS\tGENE=BRCA1
chr13\t32315474\t.\tG\tA,C\t.\tPASS\tGENE=BRCA2
"""
    with tempfile.NamedTemporaryFile("w", suffix=".vcf", delete=False) as f:
        f.write(content)
        f_path = f.name

    try:
        parser = VCFParser(f_path)
        variants = list(parser.parse_variants())
        
        # 1 single alt + 1 multiallelic (2 alts) = 3 total variants
        assert len(variants) == 3
        
        v1 = variants[0]
        assert v1.chrom == "chr17"
        assert v1.normalized_chrom == "17"
        assert v1.pos == 43045705
        assert v1.ref == "G"
        assert v1.alt == "A"
        assert v1.gene == "BRCA1"
        assert v1.id == "rs1"
        assert v1.display_coord == "chr17:43,045,705 G>A"

        v2 = variants[1]
        assert v2.pos == 32315474
        assert v2.alt == "A"
        
        v3 = variants[2]
        assert v3.pos == 32315474
        assert v3.alt == "C"
    finally:
        if os.path.exists(f_path):
            os.remove(f_path)


def test_vcf_parser_ann_csq():
    content = """##fileformat=VCFv4.2
##INFO=<ID=ANN,Number=.,Type=String,Description="Format: Allele|Annotation|Annotation_Impact|Gene_Name|Gene_ID|Feature_Type|Feature_ID|Transcript_BioType|Rank|HGVS.c|HGVS.p|cDNA.pos|CDS.pos|AA.pos|Distance|ERRORS">
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO
17\t43045705\t.\tG\tA\t.\tPASS\tANN=A|missense_variant|MODERATE|BRCA1|ENSG1|transcript|ENST1|protein_coding|5/23|c.181T>G|p.Cys61Gly|||||
"""
    with tempfile.NamedTemporaryFile("w", suffix=".vcf", delete=False) as f:
        f.write(content)
        f_path = f.name

    try:
        parser = VCFParser(f_path)
        variants = list(parser.parse_variants())
        assert len(variants) == 1
        var = variants[0]
        assert var.gene == "BRCA1"
        assert len(var.ann) == 1
        assert var.ann[0]["Annotation"] == "missense_variant"
        assert var.ann[0]["HGVS.p"] == "p.Cys61Gly"
    finally:
        if os.path.exists(f_path):
            os.remove(f_path)


def test_vcf_parser_gzipped():
    content = """##fileformat=VCFv4.2
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO
chr1\t1000\t.\tA\tT\t.\tPASS\tGENE=TEST
"""
    with tempfile.NamedTemporaryFile("wb", suffix=".vcf.gz", delete=False) as f:
        f.write(gzip.compress(content.encode("utf-8")))
        f_path = f.name

    try:
        parser = VCFParser(f_path)
        variants = list(parser.parse_variants())
        assert len(variants) == 1
        assert variants[0].pos == 1000
        assert variants[0].gene == "TEST"
    finally:
        if os.path.exists(f_path):
            os.remove(f_path)
