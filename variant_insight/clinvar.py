"""ClinVar annotation and local SQLite indexer."""

from __future__ import annotations
import gzip
import logging
import os
import sqlite3
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple
import requests

logger = logging.getLogger(__name__)

CLINVAR_FTP_GRCH38 = "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/vcf_GRCh38/clinvar.vcf.gz"


@dataclass
class ClinVarRecord:
    """Parsed ClinVar clinical record for a genomic variant."""

    chrom: str
    pos: int
    ref: str
    alt: str
    clinical_significance: str
    review_status: Optional[str] = None
    disease_name: Optional[str] = None
    clinvar_id: Optional[str] = None
    conflicting_details: Optional[str] = None
    raw_info: Optional[str] = None

    @property
    def is_pathogenic(self) -> bool:
        sig = self.clinical_significance.lower()
        return "pathogenic" in sig and "likely_benign" not in sig and "benign/likely_benign" not in sig and "conflicting" not in sig

    @property
    def is_benign(self) -> bool:
        sig = self.clinical_significance.lower()
        return "benign" in sig and "likely_pathogenic" not in sig and "pathogenic/likely_pathogenic" not in sig and "conflicting" not in sig

    @property
    def is_conflicting(self) -> bool:
        sig = self.clinical_significance.lower()
        return "conflicting" in sig or "conflict" in sig

    @property
    def is_vus(self) -> bool:
        sig = self.clinical_significance.lower()
        return "uncertain" in sig or "vus" in sig


class ClinVarDB:
    """Local SQLite-backed ClinVar annotation index."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _init_db(self) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = self._get_connection()
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS clinvar_records (
                    chrom TEXT NOT NULL,
                    pos INTEGER NOT NULL,
                    ref TEXT NOT NULL,
                    alt TEXT NOT NULL,
                    clnsig TEXT NOT NULL,
                    clnrevstat TEXT,
                    clndn TEXT,
                    clnid TEXT,
                    clnvi TEXT,
                    clnsigconf TEXT,
                    raw_info TEXT,
                    PRIMARY KEY (chrom, pos, ref, alt)
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_clinvar_pos 
                ON clinvar_records (chrom, pos)
            """)

    def insert_record(
        self,
        chrom: str,
        pos: int,
        ref: str,
        alt: str,
        clnsig: str,
        clnrevstat: Optional[str] = None,
        clndn: Optional[str] = None,
        clnid: Optional[str] = None,
        clnvi: Optional[str] = None,
        clnsigconf: Optional[str] = None,
        raw_info: Optional[str] = None
    ) -> None:
        """Insert or replace a ClinVar record."""
        norm_chrom = chrom.strip()
        if norm_chrom.lower().startswith("chr"):
            norm_chrom = norm_chrom[3:]

        conn = self._get_connection()
        conn.execute("""
            INSERT OR REPLACE INTO clinvar_records 
            (chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, raw_info)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (norm_chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, raw_info))

    def commit(self) -> None:
        if self._conn:
            self._conn.commit()

    def lookup(self, chrom: str, pos: int, ref: str, alt: str) -> Optional[ClinVarRecord]:
        """Query ClinVar record by genomic position and alleles."""
        norm_chrom = str(chrom).strip()
        if norm_chrom.lower().startswith("chr"):
            norm_chrom = norm_chrom[3:]

        conn = self._get_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT * FROM clinvar_records 
            WHERE chrom = ? AND pos = ? AND ref = ? AND alt = ?
        """, (norm_chrom, pos, ref, alt))
        row = cur.fetchone()
        
        if not row:
            # Fallback check for chromosomal matching with alternate chr prefix
            cur.execute("""
                SELECT * FROM clinvar_records 
                WHERE (chrom = ? OR chrom = ?) AND pos = ? AND ref = ? AND alt = ?
            """, (norm_chrom, f"chr{norm_chrom}", pos, ref, alt))
            row = cur.fetchone()

        if not row:
            return None

        # Build conflicting details if present
        conflicting = None
        if row["clnsigconf"]:
            conflicting = row["clnsigconf"].replace("_", " ")
        elif "conflicting" in row["clnsig"].lower() and row["raw_info"]:
            conflicting = f"Conflicting submissions recorded in ClinVar (ID: {row['clnid'] or 'N/A'})"

        disease = row["clndn"]
        if disease:
            disease = disease.replace("_", " ").replace("|", ", ")

        return ClinVarRecord(
            chrom=row["chrom"],
            pos=row["pos"],
            ref=row["ref"],
            alt=row["alt"],
            clinical_significance=row["clnsig"].replace("_", " "),
            review_status=row["clnrevstat"].replace("_", " ") if row["clnrevstat"] else None,
            disease_name=disease,
            clinvar_id=row["clnid"],
            conflicting_details=conflicting,
            raw_info=row["raw_info"]
        )

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None


def index_clinvar_vcf(vcf_path: str, db_path: str, batch_size: int = 10000) -> int:
    """Index an NCBI ClinVar VCF (.vcf or .vcf.gz) into a local SQLite database."""
    db = ClinVarDB(db_path)
    count = 0
    
    # Open VCF
    if vcf_path.endswith(".gz"):
        f = gzip.open(vcf_path, "rt", encoding="utf-8", errors="replace")
    else:
        f = open(vcf_path, "rt", encoding="utf-8", errors="replace")

    conn = db._get_connection()
    try:
        batch = []
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            parts = line.split("\t")
            if len(parts) < 8:
                continue

            chrom = parts[0]
            try:
                pos = int(parts[1])
            except ValueError:
                continue
            
            clnid = parts[2] if parts[2] != "." else None
            ref = parts[3]
            alt_str = parts[4]
            info_str = parts[7]

            # Parse INFO items
            info_dict = {}
            for item in info_str.split(";"):
                if "=" in item:
                    k, v = item.split("=", 1)
                    info_dict[k] = v
                else:
                    info_dict[item] = True

            clnsig = info_dict.get("CLNSIG", "not_provided")
            clnrevstat = info_dict.get("CLNREVSTAT")
            clndn = info_dict.get("CLNDN")
            clnvi = info_dict.get("CLNVI")
            clnsigconf = info_dict.get("CLNSIGCONF")

            # Handle multi-allelic
            alts = alt_str.split(",")
            for alt in alts:
                alt = alt.strip()
                norm_chrom = chrom[3:] if chrom.lower().startswith("chr") else chrom
                batch.append((
                    norm_chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, info_str
                ))
                count += 1

                if len(batch) >= batch_size:
                    conn.executemany("""
                        INSERT OR REPLACE INTO clinvar_records 
                        (chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, raw_info)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, batch)
                    conn.commit()
                    batch = []

        if batch:
            conn.executemany("""
                INSERT OR REPLACE INTO clinvar_records 
                (chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, raw_info)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, batch)
            conn.commit()

    finally:
        f.close()
        db.close()

    return count


def download_and_index_clinvar(output_dir: str, url: str = CLINVAR_FTP_GRCH38) -> str:
    """Download ClinVar VCF and build indexed SQLite database."""
    os.makedirs(output_dir, exist_ok=True)
    vcf_path = os.path.join(output_dir, "clinvar.vcf.gz")
    db_path = os.path.join(output_dir, "clinvar.db")

    logger.info(f"Downloading ClinVar VCF from {url}...")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(vcf_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)

    logger.info("Indexing ClinVar VCF into SQLite...")
    index_clinvar_vcf(vcf_path, db_path)
    return db_path
