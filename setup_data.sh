#!/usr/bin/env bash
# =============================================================================
# setup_data.sh — One-time download of ClinVar reference data
# =============================================================================
#
# Run this ONCE before your first pipeline execution:
#   bash setup_data.sh
#
# What it does:
#   1. Checks for required system tools (tabix, bgzip, wget/curl)
#   2. Downloads the ClinVar VCF (GRCh38) from NCBI FTP
#   3. Creates a tabix index so the pipeline can do fast positional lookups
#   4. Generates the synthetic test VCF (data/test.vcf)
#
# Prerequisites (install separately — NOT pip packages):
#   macOS:  brew install htslib
#   Ubuntu: sudo apt-get install tabix
# =============================================================================

set -euo pipefail

DATA_DIR="data"
CLINVAR_URL="https://ftp.ncbi.nlm.nih.gov/pub/clinvar/vcf_GRCh38/clinvar.vcf.gz"
CLINVAR_OUT="${DATA_DIR}/clinvar.vcf.gz"

# ── Colour helpers ────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; RESET='\033[0m'

info()    { echo -e "${CYAN}[INFO]${RESET} $*"; }
success() { echo -e "${GREEN}[OK]${RESET}   $*"; }
warn()    { echo -e "${YELLOW}[WARN]${RESET} $*"; }
error()   { echo -e "${RED}[ERROR]${RESET} $*" >&2; exit 1; }

echo -e "\n${BOLD}VariantInsight — Data Setup${RESET}"
echo "============================================="

# ── 1. Check system tools ─────────────────────────────────────────────────────
info "Checking system dependencies..."

check_tool() {
    if ! command -v "$1" &>/dev/null; then
        error "$1 not found. Install with: $2"
    fi
    success "$1 found at $(command -v "$1")"
}

check_tool tabix  "brew install htslib  (macOS)  |  sudo apt install tabix  (Ubuntu)"
check_tool bgzip  "brew install htslib  (macOS)  |  sudo apt install tabix  (Ubuntu)"

# Prefer wget, fall back to curl
if command -v wget &>/dev/null; then
    DOWNLOAD_CMD="wget -q --show-progress -O"
elif command -v curl &>/dev/null; then
    DOWNLOAD_CMD="curl -L --progress-bar -o"
else
    error "Neither wget nor curl found. Install one to continue."
fi

# ── 2. Create directories ─────────────────────────────────────────────────────
mkdir -p "${DATA_DIR}" cache
success "Directories ready: ${DATA_DIR}/, cache/"

# ── 3. Download ClinVar VCF ───────────────────────────────────────────────────
if [[ -f "${CLINVAR_OUT}" ]]; then
    warn "ClinVar VCF already exists at ${CLINVAR_OUT}. Skipping download."
    warn "Delete it and re-run this script to refresh."
else
    info "Downloading ClinVar VCF (GRCh38) from NCBI FTP..."
    info "URL: ${CLINVAR_URL}"
    info "This file is ~500 MB — please be patient."
    echo ""
    ${DOWNLOAD_CMD} "${CLINVAR_OUT}" "${CLINVAR_URL}"
    success "Download complete: ${CLINVAR_OUT}"
fi

# ── 4. Tabix index ────────────────────────────────────────────────────────────
TBI_OUT="${CLINVAR_OUT}.tbi"
if [[ -f "${TBI_OUT}" ]]; then
    warn "Tabix index already exists at ${TBI_OUT}. Skipping."
else
    info "Creating tabix index..."
    tabix -p vcf "${CLINVAR_OUT}"
    success "Tabix index created: ${TBI_OUT}"
fi

# ── 5. Generate test VCF ──────────────────────────────────────────────────────
info "Generating synthetic test VCF..."
python create_test_vcf.py --out "${DATA_DIR}/test.vcf"
success "Test VCF ready: ${DATA_DIR}/test.vcf"

# ── 6. Summary ────────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}Setup complete!${RESET}"
echo "---------------------------------------------"
echo "  ClinVar VCF   : ${CLINVAR_OUT}"
echo "  ClinVar index : ${TBI_OUT}"
echo "  Test VCF      : ${DATA_DIR}/test.vcf"
echo ""
echo "Run the pipeline:"
echo -e "  ${CYAN}python main.py --vcf data/test.vcf --clinvar data/clinvar.vcf.gz${RESET}"
echo ""
echo "Run without ClinVar (faster, uses gnomAD + VEP only):"
echo -e "  ${CYAN}python main.py --vcf data/test.vcf${RESET}"
echo ""
