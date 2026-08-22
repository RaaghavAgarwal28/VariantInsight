"""Data models for VariantInsight pipeline."""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Variant:
    """Represents a genomic variant parsed from a VCF file."""

    chrom: str
    pos: int
    ref: str
    alt: str
    id: Optional[str] = None
    qual: Optional[float] = None
    filter: Optional[str] = None
    gene: Optional[str] = None
    info: Dict[str, Any] = field(default_factory=dict)
    ann: List[Dict[str, Any]] = field(default_factory=list)
    csq: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def normalized_chrom(self) -> str:
        """Chromosome name without 'chr' prefix for consistent lookups."""
        c = str(self.chrom).strip()
        if c.lower().startswith("chr"):
            return c[3:]
        return c

    @property
    def chr_display(self) -> str:
        """Formatted chromosome with chr prefix."""
        c = self.normalized_chrom
        return f"chr{c}"

    @property
    def variant_id(self) -> str:
        """gnomAD-compatible ID string, e.g. 1-12345-A-G."""
        return f"{self.normalized_chrom}-{self.pos}-{self.ref}-{self.alt}"

    @property
    def display_coord(self) -> str:
        """Human-readable coordinate string, e.g. chr13:32315474 G>A."""
        return f"{self.chr_display}:{self.pos:,} {self.ref}>{self.alt}"

    def __repr__(self) -> str:
        gene_str = f" gene={self.gene}" if self.gene else ""
        return f"<Variant {self.display_coord}{gene_str}>"


@dataclass
class Annotation:
    """Consolidated clinical, population, and functional annotations."""

    # ClinVar
    clinvar_status: Optional[str] = None
    clinvar_review_status: Optional[str] = None
    clinvar_disease: Optional[str] = None
    clinvar_conflicting_details: Optional[str] = None
    clinvar_id: Optional[str] = None

    # Population frequency (gnomAD)
    gnomad_af: Optional[float] = None
    gnomad_homozygotes: Optional[int] = None
    gnomad_dataset: Optional[str] = None
    gnomad_found: bool = False

    # Functional consequence
    gene: Optional[str] = None
    consequence: Optional[str] = None
    consequence_impact: Optional[str] = None  # HIGH, MODERATE, LOW, MODIFIER
    consequence_source: str = "none"  # "VCF_ANN", "VCF_CSQ", "ENSEMBL_VEP", "UNKNOWN"
    amino_acid_change: Optional[str] = None
    cdna_change: Optional[str] = None
    transcript_id: Optional[str] = None


@dataclass
class TriageResult:
    """Result of triage classification and explanation generation."""

    variant: Variant
    annotation: Annotation
    status: str
    priority_score: float
    evidence: List[str] = field(default_factory=list)
    clinician_summary: str = ""
    patient_summary: str = ""

    @property
    def is_flagged(self) -> bool:
        """Flagged for clinical review if priority score is > 0."""
        return self.priority_score > 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to flat dictionary for tabular export (CSV, JSON)."""
        af_str = f"{self.annotation.gnomad_af:.6f}" if self.annotation.gnomad_af is not None else "Unknown"
        return {
            "chromosome": self.variant.chr_display,
            "position": self.variant.pos,
            "ref": self.variant.ref,
            "alt": self.variant.alt,
            "variant_coord": self.variant.display_coord,
            "gene": self.annotation.gene or self.variant.gene or "Unknown",
            "consequence": self.annotation.consequence or "Unknown",
            "impact": self.annotation.consequence_impact or "Unknown",
            "amino_acid_change": self.annotation.amino_acid_change or "",
            "gnomad_af": af_str,
            "clinvar_status": self.annotation.clinvar_status or "None",
            "clinvar_review": self.annotation.clinvar_review_status or "",
            "clinvar_disease": self.annotation.clinvar_disease or "",
            "triage_status": self.status,
            "priority_score": round(self.priority_score, 2),
            "evidence_count": len(self.evidence),
            "evidence_summary": "; ".join(self.evidence),
            "clinician_summary": self.clinician_summary,
            "patient_summary": self.patient_summary,
        }
