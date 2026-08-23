import os
import shutil
import tempfile
import json
from typing import List, Optional, Dict, Any
from fastapi import FastAPI, File, UploadFile, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import requests

# Load .env if present (local development)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv not required in production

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

@app.get("/model.glb")
def serve_model():
    model_path = os.path.join(STATIC_DIR, "model.glb")
    if os.path.exists(model_path):
        return FileResponse(model_path, media_type="model/gltf-binary")
    raise HTTPException(status_code=404, detail="Model not found")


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

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")

def call_grok_llm(patient_name: str, indication: str, top_variant: dict) -> Optional[str]:
    """
    Call Groq LLM API to generate a compassionate, simple language report for the patient.
    """
    if not GROQ_API_KEY:
        return None
    try:
        gene = top_variant.get("gene", "an analyzed gene")
        locus = top_variant.get("variant_coord", "")
        consequence = top_variant.get("consequence", "variation")
        status = top_variant.get("triage_status", "VUS")
        clinvar = top_variant.get("clinvar_status", "Under Study")
        af = top_variant.get("gnomad_af")
        af_str = f"{float(af)*100:.3f}%" if af is not None else "Extremely rare / unobserved"

        prompt = f"""You are an empathetic, certified medical genetic counselor. Write a simple, compassionate, 2-to-3 paragraph plain-language summary for patient {patient_name}.
Clinical Indication: {indication}
Primary Genetic Finding: Gene {gene} ({locus}), Consequence: {consequence}, Status: {status}, ClinVar: {clinvar}, Global Population Frequency: {af_str}.

Guidelines:
1. Use 8th-grade, reassuring, clear language.
2. Explain what the gene does and what this finding means for daily life.
3. If it's a VUS (uncertain variation), reassure the patient that finding variations is normal and does not mean they have a disease.
4. Give actionable, positive next steps (e.g. standard checkups with their doctor).
5. Do NOT use markdown code blocks or think tags."""

        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "openai/gpt-oss-20b",
                "messages": [
                    {"role": "system", "content": "You are an empathetic medical genetic counselor explaining DNA test results in simple, compassionate plain English."},
                    {"role": "user", "content": prompt}
                ],
                "max_tokens": 450,
                "temperature": 0.4
            },
            timeout=8
        )
        if resp.ok:
            data = resp.json()
            content = data["choices"][0]["message"]["content"].strip()
            # Clean any potential reasoning or think tags
            if "<think>" in content and "</think>" in content:
                content = content.split("</think>")[-1].strip()
            return content
    except Exception as e:
        print(f"[Groq LLM Warning] {e}")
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

@app.post("/api/generate-patient-report")
def generate_patient_report(payload: Dict[str, Any] = Body(...)):
    patient_name = payload.get("patient_name", "Patient")
    indication = payload.get("indication", "Genetic Evaluation")
    top_variant = payload.get("top_variant", {})
    summary = call_grok_llm(patient_name, indication, top_variant)
    if not summary:
        # Fallback explanation
        gene = top_variant.get("gene", "analyzed gene")
        status = top_variant.get("triage_status", "evaluated")
        summary = f"Your genetic test analyzed key genes for {indication}. A spelling change was identified in the {gene} gene ({status}). In most cases, natural variations in DNA are common and harmless. Please discuss these findings during your next clinical visit."
    return {"patient_summary": summary}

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
