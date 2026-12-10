"""Ensembl VEP REST API client and VCF ANN/CSQ consequence annotator."""

from __future__ import annotations
import json
import logging
import os
import sqlite3
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import requests
from variant_insight.models import Variant

logger = logging.getLogger(__name__)

ENSEMBL_VEP_URL = "https://rest.ensembl.org/vep/human/region"
DEFAULT_CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "variant_insight")

# Consequence severity and impact taxonomy
HIGH_IMPACT_TERMS = {
    "stop_gained", "nonsense", "frameshift_variant", "splice_acceptor_variant",
    "splice_donor_variant", "start_lost", "stop_lost", "transcript_ablation",
    "feature_ablation"
}

MODERATE_IMPACT_TERMS = {
    "missense_variant", "inframe_insertion", "inframe_deletion",
    "protein_altering_variant", "missense"
}

LOW_IMPACT_TERMS = {
    "synonymous_variant", "stop_retained_variant", "splice_region_variant",
    "start_retained_variant"
}


def classify_impact(consequence_term: str) -> str:
    """Classify Sequence Ontology consequence term into impact tier."""
    term = consequence_term.lower().replace(" ", "_")
    for high in HIGH_IMPACT_TERMS:
        if high in term:
            return "HIGH"
    for mod in MODERATE_IMPACT_TERMS:
        if mod in term:
            return "MODERATE"
    for low in LOW_IMPACT_TERMS:
        if low in term:
            return "LOW"
    return "MODIFIER"


@dataclass
class ConsequenceResult:
    """Functional consequence details."""

    consequence: str
    impact: str
    gene: Optional[str] = None
    amino_acid_change: Optional[str] = None
    cdna_change: Optional[str] = None
    transcript_id: Optional[str] = None
    source: str = "unknown"  # "VCF_ANN", "VCF_CSQ", "ENSEMBL_VEP", "INFERRED"


class ConsequenceAnnotator:
    """Annotator for variant functional consequences using VCF tags or Ensembl VEP REST fallback."""

    def __init__(
        self,
        cache_dir: Optional[str] = None,
        timeout: float = 6.0,
        species: str = "human",
        assembly: str = "GRCh38"
    ):
        self.cache_dir = cache_dir or DEFAULT_CACHE_DIR
        self.timeout = timeout
        self.species = species
        self.assembly = assembly
        self.db_path = os.path.join(self.cache_dir, "vep_cache.db")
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
                CREATE TABLE IF NOT EXISTS vep_cache (
                    variant_id TEXT PRIMARY KEY,
                    consequence TEXT,
                    impact TEXT,
                    gene TEXT,
                    amino_acid_change TEXT,
                    cdna_change TEXT,
                    transcript_id TEXT,
                    raw_response TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def _get_from_cache(self, variant_id: str) -> Optional[ConsequenceResult]:
        conn = self._get_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM vep_cache WHERE variant_id = ?", (variant_id,))
        row = cur.fetchone()
        if row:
            return ConsequenceResult(
                consequence=row["consequence"],
                impact=row["impact"],
                gene=row["gene"],
                amino_acid_change=row["amino_acid_change"],
                cdna_change=row["cdna_change"],
                transcript_id=row["transcript_id"],
                source="ENSEMBL_VEP (cached)",
            )
        return None

    def _save_to_cache(self, variant_id: str, res: ConsequenceResult, raw_data: Optional[Any] = None) -> None:
        conn = self._get_connection()
        with conn:
            conn.execute("""
                INSERT OR REPLACE INTO vep_cache
                (variant_id, consequence, impact, gene, amino_acid_change, cdna_change, transcript_id, raw_response)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                variant_id,
                res.consequence,
                res.impact,
                res.gene,
                res.amino_acid_change,
                res.cdna_change,
                res.transcript_id,
                json.dumps(raw_data) if raw_data else None,
            ))

    def annotate(self, variant: Variant) -> ConsequenceResult:
        """Annotate functional consequence prioritizing VCF ANN/CSQ, falling back to VEP REST."""
        raw_ann = variant.info.get("ANN")
        raw_csq = variant.info.get("CSQ")
        
        logger.info(f"[ConsequenceAnnotator.annotate INPUT] Variant={variant.display_coord} (id={variant.id}, gene={variant.gene}) | Raw ANN={raw_ann!r} | Raw CSQ={raw_csq!r}")
        print(f"[ConsequenceAnnotator.annotate INPUT] Variant={variant.display_coord} (id={variant.id}, gene={variant.gene}) | Raw ANN={raw_ann!r} | Raw CSQ={raw_csq!r}")

        result: Optional[ConsequenceResult] = None

        # 1. Try VCF ANN annotations (SnpEff)
        if variant.ann:
            best_ann = self._pick_best_ann(variant.ann)
            if best_ann:
                # Robust extraction across known key names and index positions
                values = list(best_ann.values())
                csq_term = (
                    best_ann.get("Annotation") or
                    best_ann.get("Consequence") or
                    best_ann.get("effect") or
                    best_ann.get("field_1") or
                    (values[1] if len(values) > 1 and values[1] else None) or
                    "unknown"
                )
                # Check known consequence dictionary if term is still unknown
                KNOWN_TERMS = {
                    "missense", "missense_variant", "nonsense", "stop_gained", "frameshift",
                    "frameshift_variant", "synonymous", "synonymous_variant", "splice_donor",
                    "splice_acceptor", "splice_region", "splice_donor_variant", "splice_acceptor_variant",
                    "start_lost", "stop_lost", "inframe_insertion", "inframe_deletion", "protein_altering_variant"
                }
                if csq_term == "unknown":
                    for v in values:
                        if isinstance(v, str) and v.lower().strip() in KNOWN_TERMS:
                            csq_term = v.strip()
                            break
                if csq_term == "unknown" and raw_ann and isinstance(raw_ann, str) and raw_ann.lower().strip() in KNOWN_TERMS:
                    csq_term = raw_ann.strip()

                impact = (
                    best_ann.get("Annotation_Impact") or
                    best_ann.get("IMPACT") or
                    best_ann.get("impact") or
                    best_ann.get("field_2") or
                    (values[2] if len(values) > 2 and values[2] else None) or
                    classify_impact(csq_term)
                )
                gene = (
                    best_ann.get("Gene_Name") or
                    best_ann.get("SYMBOL") or
                    best_ann.get("Gene") or
                    best_ann.get("Gene_ID") or
                    best_ann.get("field_3") or
                    (values[3] if len(values) > 3 and values[3] else None) or
                    variant.gene
                )
                hgvs_p = best_ann.get("HGVS.p") or best_ann.get("HGVSp") or (values[10] if len(values) > 10 else None)
                hgvs_c = best_ann.get("HGVS.c") or best_ann.get("HGVSc") or (values[9] if len(values) > 9 else None)
                tx = best_ann.get("Feature_ID") or best_ann.get("Feature") or (values[6] if len(values) > 6 else None)
                
                result = ConsequenceResult(
                    consequence=csq_term,
                    impact=impact.upper(),
                    gene=gene,
                    amino_acid_change=hgvs_p,
                    cdna_change=hgvs_c,
                    transcript_id=tx,
                    source="VCF_ANN",
                )

        # 2. Try VCF CSQ annotations (VEP)
        if not result and variant.csq:
            best_csq = self._pick_best_csq(variant.csq)
            if best_csq:
                values = list(best_csq.values())
                csq_term = (
                    best_csq.get("Consequence") or
                    best_csq.get("Annotation") or
                    best_csq.get("field_1") or
                    (values[1] if len(values) > 1 and values[1] else None) or
                    "unknown"
                )
                impact = (
                    best_csq.get("IMPACT") or
                    best_csq.get("Annotation_Impact") or
                    best_csq.get("field_2") or
                    (values[2] if len(values) > 2 and values[2] else None) or
                    classify_impact(csq_term)
                )
                gene = (
                    best_csq.get("SYMBOL") or
                    best_csq.get("Gene_Name") or
                    best_csq.get("Gene") or
                    best_csq.get("field_3") or
                    (values[3] if len(values) > 3 and values[3] else None) or
                    variant.gene
                )
                hgvs_p = best_csq.get("HGVSp") or best_csq.get("HGVS.p")
                hgvs_c = best_csq.get("HGVSc") or best_csq.get("HGVS.c")
                tx = best_csq.get("Feature") or best_csq.get("Feature_ID")
                
                result = ConsequenceResult(
                    consequence=csq_term,
                    impact=impact.upper(),
                    gene=gene,
                    amino_acid_change=hgvs_p,
                    cdna_change=hgvs_c,
                    transcript_id=tx,
                    source="VCF_CSQ",
                )

        # 3. Fallback: Query Ensembl VEP REST API with caching
        if not result:
            result = self._query_ensembl_vep(variant)

        logger.info(f"[ConsequenceAnnotator.annotate OUTPUT] Variant={variant.display_coord} -> Consequence={result.consequence!r}, Impact={result.impact!r}, Gene={result.gene!r}, Source={result.source}")
        print(f"[ConsequenceAnnotator.annotate OUTPUT] Variant={variant.display_coord} -> Consequence={result.consequence!r}, Impact={result.impact!r}, Gene={result.gene!r}, Source={result.source}")
        return result

    def _pick_best_ann(self, ann_list: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Pick the most severe / informative ANN record."""
        if not ann_list:
            return None
        # Priority: HIGH > MODERATE > LOW > MODIFIER
        order = {"HIGH": 4, "MODERATE": 3, "LOW": 2, "MODIFIER": 1}
        def get_impact(a: Dict[str, Any]) -> str:
            imp = a.get("Annotation_Impact") or a.get("IMPACT") or a.get("impact") or ""
            if not imp and len(a) > 2:
                imp = list(a.values())[2] or ""
            return str(imp).upper()
        return max(ann_list, key=lambda a: order.get(get_impact(a), 0))

    def _pick_best_csq(self, csq_list: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Pick the most severe / informative CSQ record."""
        if not csq_list:
            return None
        order = {"HIGH": 4, "MODERATE": 3, "LOW": 2, "MODIFIER": 1}
        def get_impact(c: Dict[str, Any]) -> str:
            imp = c.get("IMPACT") or c.get("Annotation_Impact") or c.get("impact") or ""
            if not imp and len(c) > 2:
                imp = list(c.values())[2] or ""
            return str(imp).upper()
        return max(csq_list, key=lambda c: order.get(get_impact(c), 0))

    def _query_ensembl_vep(self, variant: Variant) -> ConsequenceResult:
        """Fetch variant consequences from Ensembl VEP REST."""
        variant_id = variant.variant_id

        # Check local cache
        cached = self._get_from_cache(variant_id)
        if cached is not None:
            logger.info(f"[VEP REST] Cached result found for {variant_id}: {cached.consequence} ({cached.impact})")
            return cached

        # Construct region query
        # For SNVs: {chrom}:{pos}-{pos}:1/{alt}
        chrom = variant.normalized_chrom
        start = variant.pos
        end = variant.pos + len(variant.ref) - 1
        url = f"{ENSEMBL_VEP_URL}/{chrom}:{start}-{end}:1/{variant.alt}"
        params = {"content-type": "application/json", "hgvs": 1}

        try:
            logger.info(f"[VEP REST] Requesting {url}")
            print(f"[VEP REST] Requesting {url}")
            resp = requests.get(
                url,
                params=params,
                headers={"User-Agent": "VariantInsight/1.0 (Ensembl VEP Client)"},
                timeout=self.timeout
            )
            logger.info(f"[VEP REST] Raw Response for {variant_id} [Status {resp.status_code}]: {resp.text[:300]}")
            print(f"[VEP REST] Raw Response for {variant_id} [Status {resp.status_code}]: {resp.text[:300]}")
            
            if resp.status_code != 200:
                logger.warning(f"Ensembl VEP REST HTTP {resp.status_code} for {variant_id}")
                res = ConsequenceResult(
                    consequence="unannotated_variant",
                    impact="MODIFIER",
                    gene=variant.gene,
                    source="UNKNOWN",
                )
                return res

            data = resp.json()
            if not data or not isinstance(data, list):
                res = ConsequenceResult(
                    consequence="unannotated_variant",
                    impact="MODIFIER",
                    gene=variant.gene,
                    source="UNKNOWN",
                )
                self._save_to_cache(variant_id, res, data)
                return res

            first_record = data[0]
            most_severe = first_record.get("most_severe_consequence", "unknown")
            transcripts = first_record.get("transcript_consequences", [])
            
            gene = variant.gene
            hgvs_p = None
            hgvs_c = None
            tx_id = None
            
            if transcripts:
                # Prefer canonical or first transcript
                canonical_tx = next((t for t in transcripts if t.get("canonical") == 1), transcripts[0])
                gene = canonical_tx.get("gene_symbol") or canonical_tx.get("gene_id") or gene
                hgvs_p = canonical_tx.get("hgvsp")
                hgvs_c = canonical_tx.get("hgvsc")
                tx_id = canonical_tx.get("transcript_id")

            impact = classify_impact(most_severe)
            res = ConsequenceResult(
                consequence=most_severe,
                impact=impact,
                gene=gene,
                amino_acid_change=hgvs_p,
                cdna_change=hgvs_c,
                transcript_id=tx_id,
                source="ENSEMBL_VEP",
            )
            self._save_to_cache(variant_id, res, data)
            return res

        except Exception as e:
            logger.warning(f"Ensembl VEP lookup error for {variant_id}: {e}")
            print(f"[VEP REST] Error for {variant_id}: {e}")
            return ConsequenceResult(
                consequence="unknown_consequence",
                impact="MODIFIER",
                gene=variant.gene,
                source="ERROR_FALLBACK",
            )

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
