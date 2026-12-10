"""gnomAD GraphQL API client with persistent SQLite caching and graceful error handling."""

from __future__ import annotations
import json
import logging
import os
import sqlite3
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple
import requests

logger = logging.getLogger(__name__)

GNOMAD_API_URL = "https://gnomad.broadinstitute.org/api"

DEFAULT_CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "variant_insight")

GNOMAD_VARIANT_QUERY = """
query VariantQuery($variantId: String!, $dataset: DatasetId!) {
  variant(variantId: $variantId, dataset: $dataset) {
    variant_id
    chrom
    pos
    ref
    alt
    genome {
      ac
      an
      af
      homozygote_count
    }
    exome {
      ac
      an
      af
      homozygote_count
    }
  }
}
"""


@dataclass
class GnomadFrequencyResult:
    """Frequency metrics from gnomAD."""

    variant_id: str
    af: Optional[float] = None
    ac: Optional[int] = None
    an: Optional[int] = None
    homozygote_count: Optional[int] = None
    dataset: Optional[str] = None
    found: bool = False
    source: str = "network"  # "cache" or "network" or "unknown"


class GnomadClient:
    """Client for querying gnomAD population frequencies with disk caching."""

    def __init__(
        self,
        cache_dir: Optional[str] = None,
        default_dataset: str = "gnomad_r4",
        timeout: float = 6.0,
    ):
        self.cache_dir = cache_dir or DEFAULT_CACHE_DIR
        self.default_dataset = default_dataset
        self.timeout = timeout
        self.db_path = os.path.join(self.cache_dir, "gnomad_cache.db")
        self._conn: Optional[sqlite3.Connection] = None
        self._init_cache()

    def _get_connection(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _init_cache(self) -> None:
        os.makedirs(self.cache_dir, exist_ok=True)
        conn = self._get_connection()
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS gnomad_cache (
                    variant_id TEXT PRIMARY KEY,
                    af REAL,
                    ac INTEGER,
                    an INTEGER,
                    homozygote_count INTEGER,
                    dataset TEXT,
                    found INTEGER NOT NULL,
                    raw_response TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Migration: ensure timestamp column exists on older cache tables
            cur = conn.cursor()
            cur.execute("PRAGMA table_info(gnomad_cache)")
            cols = {r[1] for r in cur.fetchall()}
            if "timestamp" not in cols:
                conn.execute("ALTER TABLE gnomad_cache ADD COLUMN timestamp DATETIME")

    # Stale "not found" entries are retried after this many days.
    # Entries with found=1 (real AF data) are kept indefinitely.
    MISS_TTL_DAYS: int = 7

    def _get_from_cache(self, variant_id: str) -> Optional[GnomadFrequencyResult]:
        conn = self._get_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM gnomad_cache WHERE variant_id = ?", (variant_id,))
        row = cur.fetchone()
        if row is None:
            return None
        # If the cached result is a miss (found=0), honour a TTL so stale
        # "not found" results are eventually retried rather than locked in forever.
        if not row["found"]:
            if row["timestamp"] is not None:
                import datetime
                try:
                    cached_at = datetime.datetime.fromisoformat(str(row["timestamp"]))
                    # Make naive timestamps UTC-aware for comparison
                    if cached_at.tzinfo is None:
                        cached_at = cached_at.replace(tzinfo=datetime.timezone.utc)
                    age = datetime.datetime.now(datetime.timezone.utc) - cached_at
                    if age.days >= self.MISS_TTL_DAYS:
                        logger.info(f"[gnomAD Cache] Stale miss for {variant_id} ({age.days}d old); will re-query")
                        return None  # treat as cache miss → triggers new network query
                except Exception:
                    pass  # malformed timestamp — fall through and use cached value
        return GnomadFrequencyResult(
            variant_id=row["variant_id"],
            af=row["af"],
            ac=row["ac"],
            an=row["an"],
            homozygote_count=row["homozygote_count"],
            dataset=row["dataset"],
            found=bool(row["found"]),
            source="cache",
        )

    def _save_to_cache(self, res: GnomadFrequencyResult, raw_data: Optional[Dict[str, Any]] = None) -> None:
        conn = self._get_connection()
        with conn:
            conn.execute("""
                INSERT OR REPLACE INTO gnomad_cache 
                (variant_id, af, ac, an, homozygote_count, dataset, found, raw_response)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                res.variant_id,
                res.af,
                res.ac,
                res.an,
                res.homozygote_count,
                res.dataset,
                1 if res.found else 0,
                json.dumps(raw_data) if raw_data else None,
            ))

    @staticmethod
    def _normalize_indel(chrom: str, pos: int, ref: str, alt: str) -> Tuple[str, int, str, str]:
        """Strip shared leading anchor base from indels to produce gnomAD-style minimal representation.

        gnomAD stores insertions and deletions without the padding (anchor) base that VCF
        requires.  For example VCF chr7:117559590 CTT>C becomes 7-117559591-TT- in gnomAD
        internal IDs.  We cannot actually query an empty alt via the GraphQL API, so we only
        strip when the result leaves at least one character on each side; otherwise we leave
        the variant unchanged and the API will return 'not found' (correct behaviour — the
        exact minimal form is genuinely absent).
        """
        # Only apply to indels (ref and alt have different lengths or multi-character alleles)
        if ref == alt or (len(ref) == 1 and len(alt) == 1):
            return chrom, pos, ref, alt
        # Strip shared leading characters (the anchor base)
        i = 0
        while i < len(ref) and i < len(alt) and ref[i] == alt[i]:
            i += 1
        if i == 0:
            return chrom, pos, ref, alt
        new_ref = ref[i:] or ref[-1]   # keep at least one base
        new_alt = alt[i:] or alt[-1]
        new_pos = pos + i
        # Only use stripped form when both sides remain non-empty
        if new_ref and new_alt:
            return chrom, new_pos, new_ref, new_alt
        return chrom, pos, ref, alt

    def get_frequency(
        self,
        chrom: str,
        pos: int,
        ref: str,
        alt: str,
        dataset: Optional[str] = None
    ) -> GnomadFrequencyResult:
        """Query gnomAD for allele frequency with caching and failure tolerance.
        
        Uses a single, consistent query path for every variant type (SNP and indel).
        Indels are normalised by stripping the shared anchor base before forming the
        variant_id, which matches gnomAD's internal minimal representation.
        """
        norm_chrom = chrom.strip()
        if norm_chrom.lower().startswith("chr"):
            norm_chrom = norm_chrom[3:]

        # Normalise indels: strip shared leading anchor base (general, not variant-specific)
        norm_chrom, pos, ref, alt = self._normalize_indel(norm_chrom, pos, ref, alt)

        variant_id = f"{norm_chrom}-{pos}-{ref}-{alt}"
        active_dataset = dataset or self.default_dataset

        logger.info(f"[gnomAD] Querying variant_id={variant_id!r} dataset={active_dataset}")

        # 1. Check local cache
        cached = self._get_from_cache(variant_id)
        if cached is not None:
            return cached

        # 2. Query network
        try:
            headers = {"User-Agent": "VariantInsight/1.0 (Genomic Triage Pipeline)"}
            payload = {
                "query": GNOMAD_VARIANT_QUERY,
                "variables": {
                    "variantId": variant_id,
                    "dataset": active_dataset,
                },
            }
            resp = requests.post(
                GNOMAD_API_URL,
                json=payload,
                headers=headers,
                timeout=self.timeout
            )
            logger.info(f"[gnomAD] HTTP {resp.status_code} for variant_id={variant_id!r}")
            print(f"[gnomAD] HTTP {resp.status_code} for variant_id={variant_id!r}")

            if resp.status_code != 200:
                logger.warning(f"[gnomAD] API HTTP {resp.status_code} for {variant_id} — not caching")
                return GnomadFrequencyResult(variant_id=variant_id, found=False, source="error_fallback")

            data = resp.json()
            raw_errors = data.get("errors")
            var_data = data.get("data", {}).get("variant")

            if not var_data:
                logger.info(f"[gnomAD] Variant {variant_id!r} not found in {active_dataset} (gnomAD errors: {raw_errors})")
                print(f"[gnomAD] Variant {variant_id!r} not found in {active_dataset} (errors: {raw_errors})")
                # Variant not found: store as miss. TTL will expire stale misses after MISS_TTL_DAYS.
                res = GnomadFrequencyResult(
                    variant_id=variant_id,
                    af=None,
                    found=False,
                    dataset=active_dataset,
                    source="network",
                )
                self._save_to_cache(res, data)
                return res

            # Parse exome and genome frequency
            genome = var_data.get("genome") or {}
            exome = var_data.get("exome") or {}

            # Prioritize dataset with larger sample number or valid AF
            af_vals = []
            if genome.get("af") is not None:
                af_vals.append((genome.get("af"), genome.get("ac"), genome.get("an"), genome.get("homozygote_count")))
            if exome.get("af") is not None:
                af_vals.append((exome.get("af"), exome.get("ac"), exome.get("an"), exome.get("homozygote_count")))

            if af_vals:
                # Pick the entry with highest allele number (most reliable) or highest AF
                best_af, best_ac, best_an, best_hom = max(af_vals, key=lambda x: (x[2] or 0, x[0] if x[0] is not None else -1))
                logger.info(f"[gnomAD] Found {variant_id!r}: af={best_af} ac={best_ac} an={best_an} (genome_af={genome.get('af')} exome_af={exome.get('af')})")
                print(f"[gnomAD] Found {variant_id!r}: af={best_af} ac={best_ac} an={best_an}")
                res = GnomadFrequencyResult(
                    variant_id=variant_id,
                    af=float(best_af) if best_af is not None else None,
                    ac=best_ac,
                    an=best_an,
                    homozygote_count=best_hom,
                    dataset=active_dataset,
                    found=True,
                    source="network",
                )
            else:
                logger.info(f"[gnomAD] {variant_id!r} returned variant record but no genome/exome AF — treating as not found")
                res = GnomadFrequencyResult(
                    variant_id=variant_id,
                    af=None,
                    found=False,
                    dataset=active_dataset,
                    source="network",
                )

            self._save_to_cache(res, data)
            return res

        except Exception as e:
            logger.warning(f"gnomAD lookup error for {variant_id}: {e}")
            # Resilient fallback: return unknown rather than crashing
            return GnomadFrequencyResult(
                variant_id=variant_id,
                af=None,
                found=False,
                source="error_fallback"
            )

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
