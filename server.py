"""VariantInsight Backend API and Patient Result Service."""

import os
import json
import shutil
import tempfile
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, File, UploadFile, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from variant_insight.pipeline import run_pipeline
from variant_insight.patient_aggregator import aggregate_patient_results, compare_analyses

app = FastAPI(
    title="VariantInsight API",
    description="Backend API wrapper for VariantInsight genomic triage and patient dashboard pipeline",
    version="0.2.0"
)

# Enable CORS for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Detect ClinVar database paths
DEFAULT_CLINVAR_DB = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "variant_insight", "data", "clinvar.db")
)
CACHE_CLINVAR_DB = os.path.abspath(
    os.path.join(os.path.expanduser("~"), ".cache", "variant_insight", "clinvar", "clinvar.db")
)
DEMO_VCF_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "variant_insight", "data", "test_variants.vcf")
)
RESULTS_JSON_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "results.json")
)


def get_clinvar_db_path() -> Optional[str]:
    if os.path.exists(CACHE_CLINVAR_DB):
        return CACHE_CLINVAR_DB
    if os.path.exists(DEFAULT_CLINVAR_DB):
        return DEFAULT_CLINVAR_DB
    return None


class LoginRequest(BaseModel):
    patient_id: str
    password: str


class CompareRequest(BaseModel):
    original_report: Dict[str, Any]
    additional_report: Dict[str, Any]


@app.get("/api/health")
def health_check():
    db_path = get_clinvar_db_path()
    return {
        "status": "healthy",
        "clinvar_db": {
            "configured": db_path is not None,
            "path": db_path,
            "exists": db_path is not None and os.path.exists(db_path)
        }
    }


@app.post("/api/auth/login")
def patient_login(credentials: LoginRequest):
    """Authenticate patient using demo credentials or patient ID."""
    patient_id = credentials.patient_id.strip().upper()
    password = credentials.password.strip()

    # Demo credentials check (PT1024 / demo123)
    if (patient_id == "PT1024" and password == "demo123") or (password == "demo123" and patient_id):
        return {
            "success": True,
            "patient_id": patient_id,
            "patient_name": "Eleanor Vance" if patient_id == "PT1024" else f"Patient {patient_id}",
            "token": f"demo-session-{patient_id}",
            "message": "Authentication successful"
        }
    
    raise HTTPException(
        status_code=401,
        detail="Invalid Patient ID or Password. Demo credentials: Patient ID 'PT1024', Password 'demo123'."
    )


@app.get("/api/patient/{patient_id}")
def get_patient_report(patient_id: str):
    """Fetch the dynamically aggregated genomic report for a given patient."""
    pid = patient_id.strip().upper()

    # First check if pre-computed results.json exists
    raw_results = []
    if os.path.exists(RESULTS_JSON_PATH):
        try:
            with open(RESULTS_JSON_PATH, "r", encoding="utf-8") as f:
                raw_results = json.load(f)
        except Exception:
            raw_results = []

    # If results.json is not available, execute the pipeline on demo VCF
    if not raw_results and os.path.exists(DEMO_VCF_PATH):
        try:
            db_path = get_clinvar_db_path()
            pipeline_results = run_pipeline(
                vcf_path=DEMO_VCF_PATH,
                clinvar_db_path=db_path
            )
            raw_results = [r.to_dict() for r in pipeline_results]
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to generate patient results: {str(e)}"
            )

    if not raw_results:
        raise HTTPException(
            status_code=404,
            detail=f"No genomic analysis data found for patient {pid}."
        )

    patient_name = "Eleanor Vance" if pid == "PT1024" else f"Patient {pid}"
    patient_report = aggregate_patient_results(
        raw_variants=raw_results,
        patient_id=pid,
        patient_name=patient_name
    )

    return patient_report


@app.get("/api/demo")
def get_demo_results():
    if not os.path.exists(DEMO_VCF_PATH):
        raise HTTPException(
            status_code=404,
            detail="Demo VCF file not found"
        )
    try:
        db_path = get_clinvar_db_path()
        results = run_pipeline(
            vcf_path=DEMO_VCF_PATH,
            clinvar_db_path=db_path,
        )
        serialized_results = [r.to_dict() for r in results]
        patient_report = aggregate_patient_results(
            raw_variants=serialized_results,
            patient_id="PT1024",
            patient_name="Eleanor Vance"
        )
        return {
            "filename": "test_variants.vcf (Demo)",
            "total_variants": len(serialized_results),
            "results": serialized_results,
            "patient_report": patient_report
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"An error occurred during demo pipeline execution: {str(e)}"
        )


@app.post("/api/triage")
async def triage_vcf(file: UploadFile = File(...)):
    filename = file.filename or ""
    if not (filename.endswith(".vcf") or filename.endswith(".vcf.gz")):
        raise HTTPException(
            status_code=400,
            detail="Invalid file format. Only .vcf and .vcf.gz files are supported."
        )

    # Save uploaded file to a temporary directory
    temp_dir = tempfile.mkdtemp()
    temp_file_path = os.path.join(temp_dir, filename)

    try:
        with open(temp_file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        db_path = get_clinvar_db_path()
        
        # Execute the pipeline orchestrator
        results = run_pipeline(
            vcf_path=temp_file_path,
            clinvar_db_path=db_path,
        )

        # Serialize results to client-friendly flat JSON structure
        serialized_results = [r.to_dict() for r in results]
        
        # Also aggregate into patient-level model for additional analysis
        additional_report = aggregate_patient_results(
            raw_variants=serialized_results,
            patient_id="ADDITIONAL-UPLOAD",
            patient_name="Uploaded Sample"
        )

        return {
            "filename": filename,
            "total_variants": len(serialized_results),
            "results": serialized_results,
            "patient_report": additional_report
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"An error occurred during pipeline execution: {str(e)}"
        )

    finally:
        # Clean up temporary VCF file and directory
        shutil.rmtree(temp_dir, ignore_errors=True)


@app.post("/api/compare")
def compare_patient_analyses(payload: CompareRequest):
    """Compare baseline patient report with an additional uploaded analysis report."""
    try:
        diff = compare_analyses(payload.original_report, payload.additional_report)
        return diff
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to compare reports: {str(e)}"
        )
