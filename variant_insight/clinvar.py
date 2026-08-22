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
                    rsid TEXT,
                    PRIMARY KEY (chrom, pos, ref, alt)
                )
            """)
            # Migration check: Ensure rsid column exists if table was created previously
            cur = conn.cursor()
            cur.execute("PRAGMA table_info(clinvar_records)")
            existing_cols = {row["name"] for row in cur.fetchall()}
            if "rsid" not in existing_cols:
                conn.execute("ALTER TABLE clinvar_records ADD COLUMN rsid TEXT")

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_clinvar_pos 
                ON clinvar_records (chrom, pos)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_clinvar_rsid 
                ON clinvar_records (rsid)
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
        raw_info: Optional[str] = None,
        rsid: Optional[str] = None,
    ) -> None:
        """Insert or replace a ClinVar record."""
        norm_chrom = chrom.strip()
        if norm_chrom.lower().startswith("chr"):
            norm_chrom = norm_chrom[3:]

        norm_rsid = rsid.strip() if rsid else None
        if norm_rsid and not norm_rsid.lower().startswith("rs") and norm_rsid.isdigit():
            norm_rsid = f"rs{norm_rsid}"

        conn = self._get_connection()
        conn.execute("""
            INSERT OR REPLACE INTO clinvar_records 
            (chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, raw_info, rsid)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (norm_chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, raw_info, norm_rsid))

    def commit(self) -> None:
        if self._conn:
            self._conn.commit()

    def _row_to_record(self, row: sqlite3.Row) -> ClinVarRecord:
        """Convert SQLite row to ClinVarRecord."""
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

    def _query_ncbi_live(self, rsid: str, chrom: str = "", pos: int = 0, ref: str = "", alt: str = "") -> Optional[ClinVarRecord]:
        """Live API fallback to NCBI ClinVar E-utilities for rsIDs missing from local database."""
        clean_rs = rsid.strip()
        clean_num = clean_rs[2:] if clean_rs.lower().startswith("rs") else clean_rs
        try:
            search_url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=clinvar&term={clean_num}[rs]&retmode=json"
            res = requests.get(search_url, timeout=3.5)
            if res.status_code != 200:
                return None
            id_list = res.json().get("esearchresult", {}).get("idlist", [])
            if not id_list:
                return None
            
            uid = id_list[0]
            summary_url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=clinvar&id={uid}&retmode=json"
            sres = requests.get(summary_url, timeout=3.5)
            if sres.status_code != 200:
                return None
            
            data = sres.json().get("result", {}).get(uid, {})
            germline = data.get("germline_classification", {})
            sig_raw = germline.get("description")
            if not sig_raw or sig_raw.lower() == "not provided":
                return None
            
            sig = sig_raw.replace("_", " ")
            review = germline.get("review_status", "").replace("_", " ") or None
            traits = germline.get("trait_set", [])
            disease = traits[0].get("trait_name") if traits else None
            
            # Cache the live retrieved record into local SQLite database
            norm_chrom = str(chrom).strip()
            if norm_chrom.lower().startswith("chr"):
                norm_chrom = norm_chrom[3:]
            
            conn = self._get_connection()
            cur = conn.cursor()
            cur.execute("""
                INSERT OR REPLACE INTO clinvar_records 
                (chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, raw_info, rsid)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (norm_chrom or "0", pos or 0, ref or ".", alt or ".", sig_raw, review, disease, uid, f"dbSNP:rs{clean_num}", None, f"LIVE_API;RS={clean_num}", f"rs{clean_num}"))
            conn.commit()
            
            logger.info(f"[ClinVar LIVE API] Successfully fetched and cached {rsid} -> Sig='{sig}', Review='{review}', Disease='{disease}'")
            print(f"[ClinVar LIVE API] Successfully fetched and cached {rsid} -> Sig='{sig}', Review='{review}', Disease='{disease}'")
            
            return ClinVarRecord(
                chrom=norm_chrom,
                pos=pos,
                ref=ref,
                alt=alt,
                clinical_significance=sig,
                review_status=review,
                disease_name=disease,
                clinvar_id=uid,
                conflicting_details=None,
                raw_info=f"LIVE_API;RS={clean_num}"
            )
        except Exception as e:
            logger.warning(f"[ClinVar LIVE API] Fallback query failed for {rsid}: {e}")
            return None

    def lookup(
        self,
        chrom: str,
        pos: int,
        ref: str,
        alt: str,
        rsid: Optional[str] = None
    ) -> Optional[ClinVarRecord]:
        """Query ClinVar record, matching by rsID first, then coordinates, and falling back to live NCBI API."""
        norm_chrom = str(chrom).strip()
        if norm_chrom.lower().startswith("chr"):
            norm_chrom = norm_chrom[3:]

        conn = self._get_connection()
        cur = conn.cursor()
        row = None

        logger.info(f"[ClinVar Lookup] Querying variant chr{norm_chrom}:{pos} {ref}>{alt} (rsID: {rsid or 'None'})")
        print(f"[ClinVar Lookup] Querying variant chr{norm_chrom}:{pos} {ref}>{alt} (rsID: {rsid or 'None'})")

        # 1. Match by rsID first (if provided)
        if rsid and rsid != ".":
            clean_rs = rsid.strip()
            clean_num = clean_rs[2:] if clean_rs.lower().startswith("rs") else clean_rs
            rs_with_prefix = f"rs{clean_num}" if not clean_rs.lower().startswith("rs") else clean_rs

            # Check if rsID exists in local database
            cur.execute("""
                SELECT * FROM clinvar_records 
                WHERE rsid = ? OR rsid = ? OR rsid = ? OR clnvi LIKE ? OR raw_info LIKE ?
                LIMIT 1
            """, (clean_rs, rs_with_prefix, clean_num, f"%rs{clean_num}%", f"%RS={clean_num}%"))
            row = cur.fetchone()
            if row:
                logger.info(f"[ClinVar SUCCESS] Matched variant chr{norm_chrom}:{pos} {ref}>{alt} by rsID '{rsid}' -> Significance: {row['clnsig']}")
                print(f"[ClinVar SUCCESS] Matched variant chr{norm_chrom}:{pos} {ref}>{alt} by rsID '{rsid}' -> Significance: {row['clnsig']}")
                return self._row_to_record(row)

        # 2. Match by exact genomic position and alleles (chrom, pos, ref, alt)
        cur.execute("""
            SELECT * FROM clinvar_records 
            WHERE (chrom = ? OR chrom = ?) AND pos = ? AND ref = ? AND alt = ?
            LIMIT 1
        """, (norm_chrom, f"chr{norm_chrom}", pos, ref, alt))
        row = cur.fetchone()

        if row:
            logger.info(f"[ClinVar SUCCESS] Matched variant chr{norm_chrom}:{pos} {ref}>{alt} by coordinates -> Significance: {row['clnsig']}")
            print(f"[ClinVar SUCCESS] Matched variant chr{norm_chrom}:{pos} {ref}>{alt} by coordinates -> Significance: {row['clnsig']}")
            return self._row_to_record(row)

        # 3. Indel window & left-alignment tolerance (for multi-base indels within +/- 3 bp)
        if len(ref) != len(alt) or len(ref) > 1 or len(alt) > 1:
            cur.execute("""
                SELECT * FROM clinvar_records 
                WHERE (chrom = ? OR chrom = ?) AND pos BETWEEN ? AND ?
            """, (norm_chrom, f"chr{norm_chrom}", pos - 3, pos + 3))
            nearby_rows = cur.fetchall()
            for nrow in nearby_rows:
                # If indel length or sequence matches
                if len(nrow["ref"]) - len(nrow["alt"]) == len(ref) - len(alt):
                    logger.info(f"[ClinVar INDEL MATCH] Matched indel chr{norm_chrom}:{pos} {ref}>{alt} to nearby record at pos {nrow['pos']} ({nrow['ref']}>{nrow['alt']})")
                    print(f"[ClinVar INDEL MATCH] Matched indel chr{norm_chrom}:{pos} {ref}>{alt} to nearby record at pos {nrow['pos']} ({nrow['ref']}>{nrow['alt']})")
                    return self._row_to_record(nrow)

        # 4. Live API fallback if rsID was provided but missing from local SQLite subset
        if rsid and rsid != ".":
            logger.info(f"[ClinVar rsID Check] rsID '{rsid}' not in local DB — querying live NCBI ClinVar API fallback...")
            print(f"[ClinVar rsID Check] rsID '{rsid}' not in local DB — querying live NCBI ClinVar API fallback...")
            live_rec = self._query_ncbi_live(rsid, chrom=norm_chrom, pos=pos, ref=ref, alt=alt)
            if live_rec:
                return live_rec

        # 5. Lookup failed: Diagnose mismatch reason and log
        mismatch_reason = "not found"
        cur.execute("""
            SELECT ref, alt, rsid, clnsig FROM clinvar_records 
            WHERE (chrom = ? OR chrom = ?) AND pos = ?
        """, (norm_chrom, f"chr{norm_chrom}", pos))
        pos_matches = cur.fetchall()

        if pos_matches:
            alt_alleles = [f"{r['ref']}>{r['alt']}" for r in pos_matches]
            mismatch_reason = f"allele mismatch (database contains position chr{norm_chrom}:{pos} with alleles [{', '.join(alt_alleles)}], input variant was {ref}>{alt})"
        elif rsid and rsid != ".":
            clean_rs = rsid.strip()
            clean_num = clean_rs[2:] if clean_rs.lower().startswith("rs") else clean_rs
            cur.execute("""
                SELECT chrom, pos, ref, alt FROM clinvar_records 
                WHERE rsid = ? OR rsid = ? OR clnvi LIKE ?
                LIMIT 1
            """, (clean_rs, f"rs{clean_num}", f"%rs{clean_num}%"))
            rs_match = cur.fetchone()
            if rs_match:
                mismatch_reason = f"position mismatch (rsID {rsid} is registered at chr{rs_match['chrom']}:{rs_match['pos']} {rs_match['ref']}>{rs_match['alt']}, but input variant was chr{norm_chrom}:{pos} {ref}>{alt})"
            else:
                mismatch_reason = f"not found (Data Coverage Gap: rsID {rsid} and locus chr{norm_chrom}:{pos} {ref}>{alt} not in local ClinVar subset)"
        else:
            mismatch_reason = f"not found (Data Coverage Gap: locus chr{norm_chrom}:{pos} {ref}>{alt} not in local ClinVar subset)"

        logger.warning(f"[ClinVar MISMATCH/FAIL] chr{norm_chrom}:{pos} {ref}>{alt} (rsID: {rsid or 'None'}) -> Reason: {mismatch_reason}")
        print(f"[ClinVar MISMATCH/FAIL] chr{norm_chrom}:{pos} {ref}>{alt} (rsID: {rsid or 'None'}) -> Reason: {mismatch_reason}")
        return None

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

            # Extract rsID from RS tag, CLNVI, or ID column
            rsid = None
            if "RS" in info_dict:
                rs_val = str(info_dict["RS"]).strip()
                rsid = f"rs{rs_val}" if not rs_val.lower().startswith("rs") else rs_val
            elif clnvi and "rs" in clnvi.lower():
                m_rs = re.search(r"rs(\d+)", clnvi, re.IGNORECASE)
                if m_rs:
                    rsid = f"rs{m_rs.group(1)}"
            elif clnid and clnid.lower().startswith("rs"):
                rsid = clnid

            # Handle multi-allelic
            alts = alt_str.split(",")
            for alt in alts:
                alt = alt.strip()
                norm_chrom = chrom[3:] if chrom.lower().startswith("chr") else chrom
                batch.append((
                    norm_chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, info_str, rsid
                ))
                count += 1

                if len(batch) >= batch_size:
                    conn.executemany("""
                        INSERT OR REPLACE INTO clinvar_records 
                        (chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, raw_info, rsid)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, batch)
                    conn.commit()
                    batch = []

        if batch:
            conn.executemany("""
                INSERT OR REPLACE INTO clinvar_records 
                (chrom, pos, ref, alt, clnsig, clnrevstat, clndn, clnid, clnvi, clnsigconf, raw_info, rsid)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
