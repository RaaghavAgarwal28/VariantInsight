"""VCF Parser with ANN/CSQ extraction and multi-allelic support."""

from __future__ import annotations
import gzip
import io
import os
import re
from typing import Any, Dict, Iterator, List, Optional, Tuple
from variant_insight.models import Variant


def _open_vcf_file(vcf_path: str) -> io.TextIOBase:
    """Open plain or gzip compressed VCF file in text mode."""
    if not os.path.exists(vcf_path):
        raise FileNotFoundError(f"VCF file not found: {vcf_path}")
    
    # Check if file has gzip magic bytes
    with open(vcf_path, "rb") as f:
        magic = f.read(2)
    if magic == b"\x1f\x8b":
        return gzip.open(vcf_path, "rt", encoding="utf-8", errors="replace")
    return open(vcf_path, "rt", encoding="utf-8", errors="replace")


def _parse_info_field(info_str: str) -> Dict[str, Any]:
    """Parse VCF INFO string into key-value dictionary."""
    if not info_str or info_str == ".":
        return {}
    
    info_dict = {}
    for item in info_str.split(";"):
        if not item:
            continue
        if "=" in item:
            k, v = item.split("=", 1)
            info_dict[k] = v
        else:
            info_dict[item] = True
    return info_dict


def _parse_ann_csq_format(header_lines: List[str]) -> Tuple[List[str], List[str]]:
    """Extract format fields for ANN (SnpEff) and CSQ (VEP) from VCF header."""
    ann_format = [
        "Allele", "Annotation", "Annotation_Impact", "Gene_Name", "Gene_ID",
        "Feature_Type", "Feature_ID", "Transcript_BioType", "Rank", "HGVS.c",
        "HGVS.p", "cDNA.pos / cDNA.length", "CDS.pos / CDS.length",
        "AA.pos / AA.length", "Distance", "ERRORS / WARNINGS / INFO"
    ]
    csq_format = [
        "Allele", "Consequence", "IMPACT", "SYMBOL", "Gene", "Feature_type",
        "Feature", "BIOTYPE", "EXON", "INTRON", "HGVSc", "HGVSp", "cDNA_position",
        "CDS_position", "Protein_position", "Amino_acids", "Codons"
    ]

    for line in header_lines:
        if "ID=ANN" in line:
            m = re.search(r"Format:\s*['\"]?([^>\"]+?)['\"]?$", line, re.IGNORECASE)
            if not m:
                m = re.search(r"['\"]([^'\"]*Allele\s*\|[^'\"]*)['\"]", line, re.IGNORECASE)
            if not m:
                m = re.search(r"Description=[\"']?(?:Functional annotations:\s*)?['\"]?([^>\"']+\|[^>\"']+)[\"']?", line)
            if m:
                ann_format = [f.strip(" '\"") for f in m.group(1).split("|")]
        elif "ID=CSQ" in line:
            m = re.search(r"Format:\s*['\"]?([^>\"]+?)['\"]?$", line, re.IGNORECASE)
            if not m:
                m = re.search(r"['\"]([^'\"]*Allele\s*\|[^'\"]*)['\"]", line, re.IGNORECASE)
            if not m:
                m = re.search(r"Description=[\"']?(?:Consequence annotations:\s*)?['\"]?([^>\"']+\|[^>\"']+)[\"']?", line)
            if m:
                csq_format = [f.strip(" '\"") for f in m.group(1).split("|")]

    return ann_format, csq_format


def _extract_ann_records(ann_raw: str, format_fields: List[str]) -> List[Dict[str, Any]]:
    """Parse SnpEff ANN field into structured records, supporting piped and single-token formats."""
    if not ann_raw or ann_raw == ".":
        return []
    records = []
    for entry in ann_raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        if "|" in entry:
            parts = entry.split("|")
            record = {}
            for i, val in enumerate(parts):
                field_name = format_fields[i] if i < len(format_fields) else f"field_{i}"
                record[field_name] = val.strip() if val else None
            records.append(record)
        else:
            # Single consequence token (e.g. ANN=nonsense or ANN=missense)
            records.append({
                "Annotation": entry,
                "Allele": None,
            })
    return records


def _extract_csq_records(csq_raw: str, format_fields: List[str]) -> List[Dict[str, Any]]:
    """Parse VEP CSQ field into structured records, supporting piped and single-token formats."""
    if not csq_raw or csq_raw == ".":
        return []
    records = []
    for entry in csq_raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        if "|" in entry:
            parts = entry.split("|")
            record = {}
            for i, val in enumerate(parts):
                field_name = format_fields[i] if i < len(format_fields) else f"field_{i}"
                record[field_name] = val.strip() if val else None
            records.append(record)
        else:
            # Single consequence token (e.g. CSQ=missense_variant)
            records.append({
                "Consequence": entry,
                "Allele": None,
            })
    return records


def _infer_gene_symbol(
    info_dict: Dict[str, Any],
    ann_list: List[Dict[str, Any]],
    csq_list: List[Dict[str, Any]]
) -> Optional[str]:
    """Attempt to find the associated gene name from info/ann/csq."""
    for key in ("GENE", "GENENAME", "SYMBOL", "Gene", "Gene_Name"):
        if key in info_dict and isinstance(info_dict[key], str) and info_dict[key] != ".":
            return info_dict[key]
    
    for ann in ann_list:
        for k in ("Gene_Name", "SYMBOL", "Gene"):
            if ann.get(k):
                return ann[k]
                
    for csq in csq_list:
        for k in ("SYMBOL", "Gene_Name", "Gene"):
            if csq.get(k):
                return csq[k]
                
    return None


class VCFParser:
    """Parser for genomic VCF files supporting uncompressed and bgzipped/gzipped formats."""

    def __init__(self, vcf_path: str):
        self.vcf_path = vcf_path
        self.header_lines: List[str] = []
        self.ann_format: List[str] = []
        self.csq_format: List[str] = []
        self._read_header()

    def _read_header(self) -> None:
        """Scan header lines to extract metadata and field formats."""
        with _open_vcf_file(self.vcf_path) as f:
            for line in f:
                if line.startswith("#"):
                    self.header_lines.append(line.rstrip("\r\n"))
                else:
                    break
        self.ann_format, self.csq_format = _parse_ann_csq_format(self.header_lines)

    def parse_variants(self) -> Iterator[Variant]:
        """Yield Variant objects, unpacking multi-allelic variants."""
        with _open_vcf_file(self.vcf_path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                
                parts = line.split("\t")
                if len(parts) < 5:
                    continue
                
                chrom = parts[0]
                try:
                    pos = int(parts[1])
                except ValueError:
                    continue
                
                var_id = parts[2] if parts[2] != "." else None
                ref = parts[3]
                alt_raw = parts[4]
                
                qual = None
                if len(parts) > 5 and parts[5] != ".":
                    try:
                        qual = float(parts[5])
                    except ValueError:
                        qual = None
                        
                filter_val = parts[6] if len(parts) > 6 and parts[6] != "." else None
                info_raw = parts[7] if len(parts) > 7 else ""
                
                info_dict = _parse_info_field(info_raw)
                ann_list = _extract_ann_records(info_dict.get("ANN", ""), self.ann_format)
                csq_list = _extract_csq_records(info_dict.get("CSQ", ""), self.csq_format)
                gene = _infer_gene_symbol(info_dict, ann_list, csq_list)
                
                # Split multi-allelic sites
                alts = [a.strip() for a in alt_raw.split(",") if a.strip()]
                for alt in alts:
                    # Filter ANN / CSQ corresponding to this alt allele if possible
                    var_ann = [a for a in ann_list if a.get("Allele") in (alt, None, "")]
                    if not var_ann and ann_list:
                        var_ann = ann_list
                    
                    var_csq = [c for c in csq_list if c.get("Allele") in (alt, None, "")]
                    if not var_csq and csq_list:
                        var_csq = csq_list

                    yield Variant(
                        chrom=chrom,
                        pos=pos,
                        ref=ref,
                        alt=alt,
                        id=var_id,
                        qual=qual,
                        filter=filter_val,
                        gene=gene,
                        info=info_dict,
                        ann=var_ann,
                        csq=var_csq,
                    )
