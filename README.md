# VariantInsight 🧬

**Genomic Variant Triage and Dual-Tier Explanation Pipeline**

[![Tests](https://img.shields.io/badge/pytest-25%20passed-brightgreen.svg)](tests/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

VariantInsight chains rule-based clinical triage with a dual-tier explanation generator. Instead of stopping at basic ACMG categorization, it:
1. **Performs rule-based triage** to identify variants that truly require human attention (rare, damaging, and clinically unresolved).
2. **Generates paired dual-tier explanations** for prioritized variants:
   - **Clinician Evidence Summary**: Structured, technical, and grounded in ACMG criteria.
   - **Patient Summary**: Empathetic, jargon-free, and tone-tailored (Pathogenic, VUS, Benign).

---

## Architecture & Pipeline Stages

```
Input VCF (Uncompressed / GZipped / Multi-allelic)
   │
   ▼
[Stage 1: VCF Parser]
   ├── Extracts Chromosome, Position, Ref/Alt, Genes
   └── Parses ANN (SnpEff) & CSQ (VEP) INFO fields
   │
   ▼
[Stage 2: ClinVar Local Annotation]
   └── High-speed local SQLite index (sub-millisecond lookups, zero live network)
   │
   ▼
[Stage 3: Population Frequency (gnomAD)]
   └── Public GraphQL API queries with persistent local SQLite disk cache
   │
   ▼
[Stage 4: Functional Consequence (VEP)]
   └── Uses VCF ANN/CSQ first; falls back to Ensembl VEP REST API with disk cache
   │
   ▼
[Stage 5: Rule-Based Triage Engine]
   ├── Resolved Pathogenic / Benign ──> Priority 0.0 (No manual review needed)
   ├── Conflicting ClinVar Records ───> Flagged VUS with explicit discordance breakdown
   ├── Common Polymorphisms (AF >= 0.1%) ──> Priority 0.0 (ACMG BA1/BS1)
   └── Rare / Novel Damaging Variants ───> VUS Priority Score (0–10 scale)
   │
   ▼
[Stage 6: Dual-Tier Explanation Generator]
   ├── Clinician Summary (Technical evidence, HGVS, gnomAD AF, ACMG criteria, Action items)
   └── Patient Summary (Plain language with calibrated tone: serious, uncertain, reassuring)
   │
   ▼
[Stage 7: Output & Reporting]
   ├── Formatted Rich Console Table + Flagged Variant Cards
   ├── CSV Tabular Export
   └── JSON Export
```

---

## Installation

VariantInsight requires Python 3.10+ and standard dependencies:

```bash
git clone <repo-url>
cd variant-insight

# Install dependencies via pip
pip install -r requirements.txt

# Or install editable package with CLI entrypoint
pip install -e .
```

### Dependencies
- `requests` (gnomAD GraphQL and Ensembl VEP REST clients)
- `rich` (Terminal tables, panels, and badges)
- `tabulate` (Tabular formatting)
- `vcfpy` (VCF handling)
- `pytest` (Automated testing)

---

## Quickstart & CLI Usage

### 1. Run the Built-In Demo
Run end-to-end triage on the bundled real-world test VCF:

```bash
variantinsight demo
```

Or export demo results directly to CSV:

```bash
variantinsight demo --output demo_results.csv
```

### 2. Triage a Custom VCF File
```bash
variantinsight triage --vcf /path/to/patient.vcf --output results.csv --json-output results.json
```

### 3. Setup / Index ClinVar Locally
Download and index the latest NCBI ClinVar GRCh38 VCF ahead of time:

```bash
variantinsight setup-clinvar --download
```

Or index an existing downloaded ClinVar VCF:

```bash
variantinsight setup-clinvar --vcf /path/to/clinvar.vcf.gz
```

---

## Triage & Priority Scoring Methodology

VariantInsight uses transparent, rule-based ACMG/AMP-inspired logic:

| Variant Category | ClinVar Status | gnomAD AF | Consequence | Triage Status | Priority Score (0–10) |
|---|---|---|---|---|---|
| **Resolved Pathogenic** | Pathogenic / Likely Pathogenic | Any | Any | `Pathogenic` | **0.0** (No review needed) |
| **Resolved Benign** | Benign / Likely Benign | Any | Any | `Benign` | **0.0** (No review needed) |
| **Conflicting Submissions** | Conflicting interpretations | Any | Any | `VUS (Conflicting)` | **4.0 – 10.0** (Surfaces conflict) |
| **Common Polymorphism** | Unresolved / None | $\ge 0.1\%$ | Any | `Likely Benign (unreviewed)` | **0.0** (ACMG BA1/BS1) |
| **Rare Loss-of-Function** | Unresolved / None | $< 0.1\%$ (or novel) | Nonsense / Frameshift / Splice | `VUS` | **5.0 – 10.0** (PVS1 + PM2) |
| **Rare Missense** | Unresolved / None | $< 0.1\%$ (or novel) | Missense / Inframe Indel | `VUS` | **3.0 – 7.0** (PM2) |
| **Rare Non-Coding / Synonymous**| Unresolved / None | $< 0.1\%$ | Synonymous / Intronic | `Likely Benign (unreviewed)` | **0.0** |

### Priority Score Formula
For unclassified variants:
$$\text{Rarity Factor} = W_{\text{rarity}} \times \left(1.0 - \min\left(1.0, \frac{\text{AF}}{0.001}\right)\right)$$
$$\text{Priority Score} = \text{clamp}(\text{Base Impact} + \text{Rarity Factor}, 0.0, 10.0)$$

---

## Dual-Tier Explanation Example

### 1. Clinician Technical Summary
```
================================================================================
CLINICAL EVIDENCE SUMMARY
--------------------------------------------------------------------------------
Variant:         chr13:32,315,474 G>A (Gene: BRCA2)
HGVS:            cDNA: c.2808_2811delACAA | Protein: p.Ala938Ter
Consequence:     stop_gained (Predicted Impact: HIGH)
gnomAD Pop AF:   0.000000 (0.0000%)
ClinVar Record:  None (No submissions)
Triage Status:   VUS
Priority Score:  10.00 / 10.00
--------------------------------------------------------------------------------
EVIDENCE CRITERIA:
  • Rarity: gnomAD frequency 0.0000% (strictly below 0.1% threshold; satisfies ACMG PM2 rare/novel variant criterion).
  • Impact: High-impact predicted Loss-of-Function (stop_gained) in gene BRCA2. Severe functional consequence meets ACMG PVS1 candidate criteria.
  • Protein change: p.Ala938Ter (cDNA: c.2808_2811delACAA).
  • Clinical status: No definitive ClinVar resolution (unclassified novel/rare variant requiring clinician review).
--------------------------------------------------------------------------------
CLINICAL ACTION:
  High-priority actionable VUS. Urgent manual curation, literature review, parental/segregation analysis, and multi-disciplinary molecular tumor/genetics board discussion recommended.
================================================================================
```

### 2. Patient Plain-Language Summary
```
What this test found:
A genetic variation was noted in the BRCA2 gene (Chromosome 13, position 32,315,474).

What this means (Variant of Uncertain Significance):
This is classified as a "Variant of Uncertain Significance" (VUS). Think of DNA like a book with millions of words. Everyone has natural spelling differences in their DNA. Right now, medical science does not yet have enough information to know whether this specific spelling variation is harmless or if it affects how the gene works.
This change is rare in the general population, which means scientists have only seen it in a small number of people.

Important reassurance:
Finding an uncertain variant is very common on genetic tests. It does NOT mean you have a disease or will definitely get sick.

Recommended Next Steps:
Doctors generally do not recommend changing your medical treatments based solely on an uncertain finding. Your healthcare provider will keep this on record and check for future scientific updates as medical knowledge expands.
```

---

## Running Tests

```bash
pytest tests/ -v
```
