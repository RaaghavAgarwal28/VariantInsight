"""Unit tests for ClinVar indexing and querying."""

import os
import tempfile
import pytest
from variant_insight.clinvar import ClinVarDB, index_clinvar_vcf


def test_clinvar_db_crud():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        db = ClinVarDB(db_path)
        db.insert_record(
            chrom="17",
            pos=43045705,
            ref="G",
            alt="A",
            clnsig="Pathogenic",
            clnrevstat="criteria_provided,_multiple_submitters,_no_conflicts",
            clndn="Hereditary_breast_cancer",
            clnid="12345",
        )
        db.commit()

        # Lookup by standard chrom
        rec = db.lookup("17", 43045705, "G", "A")
        assert rec is not None
        assert rec.is_pathogenic is True
        assert rec.is_benign is False
        assert rec.disease_name == "Hereditary breast cancer"
        assert rec.clinvar_id == "12345"

        # Lookup with chr prefix
        rec_chr = db.lookup("chr17", 43045705, "G", "A")
        assert rec_chr is not None
        assert rec_chr.clinical_significance == "Pathogenic"

        # Lookup non-existent
        rec_none = db.lookup("17", 9999999, "A", "T")
        assert rec_none is None

        db.close()
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


def test_clinvar_conflicting_interpretation():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        db = ClinVarDB(db_path)
        db.insert_record(
            chrom="7",
            pos=117559590,
            ref="C",
            alt="T",
            clnsig="Conflicting_interpretations_of_pathogenicity",
            clnrevstat="criteria_provided,_conflicting_interpretations",
            clndn="Cystic_fibrosis",
            clnid="56789",
            clnsigconf="Pathogenic(2),Uncertain_significance(2),Likely_benign(1)",
        )
        db.commit()

        rec = db.lookup("7", 117559590, "C", "T")
        assert rec is not None
        assert rec.is_conflicting is True
        assert rec.conflicting_details is not None
        assert "Pathogenic(2)" in rec.conflicting_details

        db.close()
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


def test_index_clinvar_vcf():
    vcf_content = """##fileformat=VCFv4.2
#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO
1\t1000\t111\tA\tG\t.\tPASS\tCLNSIG=Benign;CLNREVSTAT=criteria_provided;CLNDN=Healthy
2\t2000\t222\tC\tT,G\t.\tPASS\tCLNSIG=Pathogenic;CLNREVSTAT=multiple_submitters;CLNDN=Syndrome
"""
    with tempfile.NamedTemporaryFile("w", suffix=".vcf", delete=False) as f_vcf:
        f_vcf.write(vcf_content)
        vcf_path = f_vcf.name

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f_db:
        db_path = f_db.name

    try:
        count = index_clinvar_vcf(vcf_path, db_path)
        assert count == 3  # 1 single + 1 multiallelic (2 alts) = 3

        db = ClinVarDB(db_path)
        rec1 = db.lookup("1", 1000, "A", "G")
        assert rec1 is not None
        assert rec1.is_benign is True

        rec2 = db.lookup("2", 2000, "C", "T")
        assert rec2 is not None
        assert rec2.is_pathogenic is True

        rec3 = db.lookup("2", 2000, "C", "G")
        assert rec3 is not None
        assert rec3.is_pathogenic is True

        db.close()
    finally:
        if os.path.exists(vcf_path):
            os.remove(vcf_path)
        if os.path.exists(db_path):
            os.remove(db_path)


def test_clinvar_rsid_matching_and_mismatches(caplog):
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        db = ClinVarDB(db_path)
        db.insert_record(
            chrom="17",
            pos=43045705,
            ref="G",
            alt="A",
            clnsig="Pathogenic",
            rsid="rs28897743",
            clndn="Breast Cancer",
        )
        db.commit()

        # 1. Match by rsID directly
        rec_by_rs = db.lookup("chr17", 43045705, "G", "A", rsid="rs28897743")
        assert rec_by_rs is not None
        assert rec_by_rs.is_pathogenic is True

        # 2. Match by rsID even if pos is slightly off
        rec_rs_diff_pos = db.lookup("chr17", 99999999, "G", "A", rsid="rs28897743")
        assert rec_rs_diff_pos is not None
        assert rec_rs_diff_pos.is_pathogenic is True

        # 3. Allele mismatch logging
        rec_allele_mismatch = db.lookup("chr17", 43045705, "G", "C", rsid=".")
        assert rec_allele_mismatch is None

        # 4. Position mismatch / not found logging — use a clearly fake/invalid rsID
        #    (rs000000000000 is not a real ClinVar entry and won't be found by NCBI)
        rec_not_found = db.lookup("chr1", 12345, "A", "T", rsid="rs000000000000")
        assert rec_not_found is None

        db.close()
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)

