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

    def _get_from_cache(self, variant_id: str) -> Optional[GnomadFrequencyResult]:
        conn = self._get_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM gnomad_cache WHERE variant_id = ?", (variant_id,))
        row = cur.fetchone()
        if row:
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
        return None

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

    def get_frequency(
        self,
        chrom: str,
        pos: int,
        ref: str,
        alt: str,
        dataset: Optional[str] = None
    ) -> GnomadFrequencyResult:
        """Query gnomAD for allele frequency with caching and failure tolerance."""
        norm_chrom = chrom.strip()
        if norm_chrom.lower().startswith("chr"):
            norm_chrom = norm_chrom[3:]

        variant_id = f"{norm_chrom}-{pos}-{ref}-{alt}"
        active_dataset = dataset or self.default_dataset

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
            
            if resp.status_code != 200:
                logger.warning(f"gnomAD API HTTP {resp.status_code} for {variant_id}")
                return GnomadFrequencyResult(variant_id=variant_id, found=False, source="unknown")

            data = resp.json()
            var_data = data.get("data", {}).get("variant")

            if not var_data:
                # Variant not found in gnomAD
                res = GnomadFrequencyResult(
                    variant_id=variant_id,
                    af=0.0,  # Zero observations in population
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
                # Pick max AF or highest AN
                best_af, best_ac, best_an, best_hom = max(af_vals, key=lambda x: (x[0] if x[0] is not None else -1))
                res = GnomadFrequencyResult(
                    variant_id=variant_id,
                    af=float(best_af) if best_af is not None else 0.0,
                    ac=best_ac,
                    an=best_an,
                    homozygote_count=best_hom,
                    dataset=active_dataset,
                    found=True,
                    source="network",
                )
            else:
                res = GnomadFrequencyResult(
                    variant_id=variant_id,
                    af=0.0,
                    found=True,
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
