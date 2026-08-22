import os
import shutil
import tempfile
from typing import List, Optional
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from variant_insight.pipeline import run_pipeline

app = FastAPI(
    title="VariantInsight API & Web Dashboard",
    description="Backend API wrapper & web dashboard for VariantInsight genomic triage pipeline",
    version="0.1.0"
)

# Enable CORS for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
def serve_index():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "VariantInsight API is running. Visit /docs for API documentation."}


# Detect ClinVar database paths
DEFAULT_CLINVAR_DB = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "variant_insight", "data", "clinvar.db")
)
CACHE_CLINVAR_DB = os.path.abspath(
    os.path.join(os.path.expanduser("~"), ".cache", "variant_insight", "clinvar", "clinvar.db")
)

def get_clinvar_db_path() -> Optional[str]:
    if os.path.exists(CACHE_CLINVAR_DB):
        return CACHE_CLINVAR_DB
    if os.path.exists(DEFAULT_CLINVAR_DB):
        return DEFAULT_CLINVAR_DB
    return None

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

@app.get("/api/demo")
def get_demo_results():
    demo_vcf_path = os.path.join(
        os.path.dirname(__file__), "variant_insight", "data", "test_variants.vcf"
    )
    if not os.path.exists(demo_vcf_path):
        raise HTTPException(
            status_code=404,
            detail="Demo VCF file not found"
        )
    try:
        db_path = get_clinvar_db_path()
        results = run_pipeline(
            vcf_path=demo_vcf_path,
            clinvar_db_path=db_path,
        )
        serialized_results = [r.to_dict() for r in results]
        return {
            "filename": "test_variants.vcf (Demo)",
            "total_variants": len(serialized_results),
            "results": serialized_results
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

    # Save uploaded file to a secure temporary directory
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

        # Serialize results to a client-friendly flat JSON structure
        serialized_results = [r.to_dict() for r in results]
        return {
            "filename": filename,
            "total_variants": len(serialized_results),
            "results": serialized_results
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"An error occurred during pipeline execution: {str(e)}"
        )

    finally:
        # Clean up temporary VCF file and directory
        shutil.rmtree(temp_dir, ignore_errors=True)
