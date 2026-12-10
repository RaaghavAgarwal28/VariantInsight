# VariantInsight 🧬

**Genomic Variant Triage, Patient Dashboard, and Dual-Tier Explanation Pipeline**

[![Tests](https://img.shields.io/badge/pytest-37%20passed-brightgreen.svg)](tests/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

VariantInsight chains rule-based clinical triage with a patient-friendly dashboard and dual-tier explanation generator:
1. **Performs rule-based triage** to identify variants that truly require human attention (rare, damaging, and clinically unresolved).
2. **Aggregates findings at the patient level** into a consolidated patient genomic report.
3. **Provides an empathetic Patient Portal** with plain-language explanations, biological gene roles, possible health concerns, prioritized reasoning, and calibrated next steps.
4. **Supports differential analysis comparison** between baseline patient reports and newly uploaded VCF files.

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
[Stage 6: Patient-Level Aggregator]
   ├── Calculates dynamic patient metrics (total variants, VUS, pathogenic, priority breakdown)
   ├── Translates ACMG criteria into friendly checklists ("Why Prioritized")
   ├── Injects curated offline gene knowledge ("What Does This Gene Normally Do")
   └── Builds One Consolidated Patient Report for multiple VUS findings
   │
   ▼
[Stage 7: Patient Portal & Reporting]
   ├── Patient Login (Demo: PT1024 / demo123)
   ├── Dynamic Dashboard Overview & Metrics
   ├── My Findings with Detailed Patient Explorations
   ├── One Consolidated Patient Report (Print / PDF Export)
   └── VCF Upload & Differential Comparison Engine
```

---

## Installation

VariantInsight requires Python 3.10+ and standard dependencies:

```bash
git clone https://github.com/meetsrishti14/VarientInsight.git
cd variant-insight

# Install Python backend dependencies
pip install -r requirements.txt

# Or install editable package with CLI entrypoint
pip install -e .
```

---

## Running the Web API & Patient Dashboard

### 1. Start the FastAPI Backend Server
```bash
uvicorn server:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Start the Frontend Patient Portal
```bash
cd frontend
npm install
npm run dev
```
Open your browser at `http://localhost:5173`.

### Demo Login Credentials:
- **Patient ID:** `PT1024`
- **Password:** `demo123`

---

## Quickstart & CLI Usage

### 1. Run the Built-In Demo
Run end-to-end triage on the bundled real-world test VCF:

```bash
variantinsight demo
```

Or export demo results directly to CSV:

```bash
variantinsight demo --output results.csv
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

---

## Triage & Priority Scoring Methodology

| Variant Category | ClinVar Status | gnomAD AF | Consequence | Triage Status | Priority Score (0–10) |
|---|---|---|---|---|---|
| **Resolved Pathogenic** | Pathogenic / Likely Pathogenic | Any | Any | `Pathogenic` | **0.0** (No review needed) |
| **Resolved Benign** | Benign / Likely Benign | Any | Any | `Benign` | **0.0** (No review needed) |
| **Conflicting Submissions** | Conflicting interpretations | Any | Any | `VUS (Conflicting)` | **4.0 – 10.0** (Surfaces conflict) |
| **Common Polymorphism** | Unresolved / None | $\ge 0.1\%$ | Any | `Likely Benign (unreviewed)` | **0.0** (ACMG BA1/BS1) |
| **Rare Loss-of-Function** | Unresolved / None | $< 0.1\%$ (or novel) | Nonsense / Frameshift / Splice | `VUS` | **5.0 – 10.0** (PVS1 + PM2) |
| **Rare Missense** | Unresolved / None | $< 0.1\%$ (or novel) | Missense / Inframe Indel | `VUS` | **3.0 – 7.0** (PM2) |
| **Rare Non-Coding / Synonymous**| Unresolved / None | $< 0.1\%$ | Synonymous / Intronic | `Likely Benign (unreviewed)` | **0.0** |

---

## Running Tests

```bash
pytest tests/ -v
```
