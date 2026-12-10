"""VariantInsight Backend API and Patient Result Service."""

import os
import json
import shutil
import tempfile
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, File, UploadFile, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import requests

# Load .env if present (local development)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv not required in production

from variant_insight.pipeline import run_pipeline
from variant_insight.patient_aggregator import aggregate_patient_results, compare_analyses

app = FastAPI(
    title="VariantInsight API & Web Dashboard",
    description="Backend API wrapper & web dashboard for VariantInsight genomic triage and patient dashboard pipeline",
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


GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")

def call_grok_llm(patient_name: str, indication: str, top_variant: dict) -> Optional[str]:
    """
    Call Groq LLM API to generate a detailed, compassionate, structured genetic test summary for the patient.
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
        af_str = f"{float(af)*100:.3f}%" if af is not None else "Extremely rare / unobserved in general populations"

        prompt = f"""You are an expert, compassionate clinical genetic counselor communicating sequencing findings to patient {patient_name}.
Clinical Indication / Reason for Testing: {indication}
Primary Genetic Finding:
- Gene: {gene} ({locus})
- Molecular Consequence: {consequence}
- Clinical Triage Classification: {status}
- ClinVar Medical Registry Status: {clinvar}
- Global Population Frequency (gnomAD): {af_str}

Please generate a detailed, comforting, and clear patient-understandable genetic summary structured into 3 distinct sections:

1. 🔍 WHAT WAS FOUND & WHAT IT MEANS:
Explain the finding in clear, reassuring terms. Clarify whether this is a common benign variation, an uncertain variant under scientific study (VUS), or an actionable finding. Reassure the patient that finding variations is normal and does not mean they have a disease unless confirmed by their doctor.

2. 🧬 ROLE OF THE {gene} GENE:
Explain in plain English what the {gene} gene does in the human body (its normal physiological role) and how changes in this gene are evaluated by geneticists.

3. 📋 RECOMMENDED NEXT STEPS & QUESTIONS FOR YOUR CARE TEAM:
Provide 2-3 specific, actionable recommendations and suggested questions the patient can bring to their next appointment with their physician.

Guidelines:
- Maintain an empathetic, professional 8th-to-10th grade reading level.
- Avoid scary clinical jargon without defining it simply.
- Do NOT use markdown code blocks or <think> tags."""

        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "openai/gpt-oss-120b",
                "messages": [
                    {"role": "system", "content": "You are a world-class, empathetic medical genetic counselor providing clear, comprehensive, and reassuring genetic test interpretations for patients."},
                    {"role": "user", "content": prompt}
                ],
                "max_tokens": 750,
                "temperature": 0.3
            },
            timeout=15
        )
        if resp.ok:
            data = resp.json()
            content = data["choices"][0]["message"]["content"].strip()
            if "<think>" in content and "</think>" in content:
                content = content.split("</think>")[-1].strip()
            return content
        else:
            print(f"[Groq Error {resp.status_code}] {resp.text}")
    except Exception as e:
        print(f"[Groq LLM Warning] {e}")
    return None

def answer_patient_question_with_groq(question: str, patient_name: str, indication: str, top_variant: dict) -> str:
    """
    Answer patient questions in the FAQ & Glossary using Groq LLM.
    """
    if GROQ_API_KEY:
        try:
            gene = top_variant.get("gene", "analyzed genes")
            status = top_variant.get("triage_status", "VUS")
            prompt = f"""You are a licensed medical genetic counselor answering a direct question from a patient ({patient_name}).
Patient Clinical Indication: {indication}
Patient Primary Gene Finding: {gene} ({status})
Patient Question: "{question}"

Instructions:
- Provide a clear, compassionate, and informative answer explaining the concepts in simple, accessible language.
- If the question asks about a specific gene like TP53, BRCA1, etc., explain what that gene does, its medical significance, and how doctors evaluate it.
- Keep the tone reassuring and supportive.
- Do not output markdown codeblocks or <think> tags."""

            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {GROQ_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "openai/gpt-oss-120b",
                    "messages": [
                        {"role": "system", "content": "You are an empathetic, certified medical genetic counselor answering patient questions in plain, accessible language."},
                        {"role": "user", "content": prompt}
                    ],
                    "max_tokens": 600,
                    "temperature": 0.3
                },
                timeout=15
            )
            if resp.ok:
                data = resp.json()
                content = data["choices"][0]["message"]["content"].strip()
                if "<think>" in content and "</think>" in content:
                    content = content.split("</think>")[-1].strip()
                return content
            else:
                print(f"[Groq Q&A Error {resp.status_code}] {resp.text}")
        except Exception as e:
            print(f"[Groq Q&A Warning] {e}")

    # Fallback smart answers if offline/no key
    q_lower = question.lower()
    if "vus" in q_lower or "uncertain" in q_lower:
        return f"A Variant of Uncertain Significance (VUS) in {top_variant.get('gene', 'your gene')} means that while a spelling difference was spotted, medical science doesn't have sufficient statistical evidence yet to declare it harmful or completely harmless. The vast majority of VUS findings are eventually reclassified as harmless normal human variations. You should continue routine health checkups and not make drastic lifestyle or medical changes without consulting your physician."
    elif "cancer" in q_lower or "risk" in q_lower:
        return f"Genetic risk is only one component of your overall health profile. Finding a variant does not guarantee that you will develop a condition, just as having no variants does not guarantee immunity. Your family history, lifestyle, and regular medical screenings play vital roles. Be sure to share your report with your doctor so they can tailor a personalized wellness and screening schedule."
    elif "children" in q_lower or "family" in q_lower or "inherit" in q_lower:
        return "Most common DNA variations are naturally shared across family lines. If a variant is classified as benign or uncertain, cascade testing of family members is usually not required. If you have concerns about specific hereditary conditions in your family, a formal consultation with a certified genetic counselor can provide tailored guidance for your relatives."
    else:
        return f"Thank you for your question regarding '{question}'. Genetic test results provide valuable baseline information about your DNA spelling in key genes like {top_variant.get('gene', 'your genes')}. Because every individual's health journey is unique, we strongly recommend bringing this question to your next appointment with your doctor, who can interpret it in light of your full medical and family history."

@app.post("/api/patient-ask-ai")
def patient_ask_ai(payload: Dict[str, Any] = Body(...)):
    question = payload.get("question", "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    patient_name = payload.get("patient_name", "Patient")
    indication = payload.get("indication", "Genetic Evaluation")
    top_variant = payload.get("top_variant", {})
    answer = answer_patient_question_with_groq(question, patient_name, indication, top_variant)
    return {"answer": answer}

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


@app.post("/api/generate-patient-report")
def generate_patient_report(payload: Dict[str, Any] = Body(...)):
    patient_name = payload.get("patient_name", "Patient")
    indication = payload.get("indication", "Genetic Evaluation")
    top_variant = payload.get("top_variant", {})
    summary = call_grok_llm(patient_name, indication, top_variant)
    if not summary:
        gene = top_variant.get("gene", "an analyzed gene")
        locus = top_variant.get("variant_coord", "")
        consequence = top_variant.get("consequence", "variation")
        status = top_variant.get("triage_status", "VUS")
        clinvar = top_variant.get("clinvar_status", "Under Study")
        af = top_variant.get("gnomad_af")
        af_str = f"{float(af)*100:.3f}%" if af is not None else "Extremely rare / unobserved"

        summary = f"""🔍 1. WHAT WAS FOUND & WHAT IT MEANS:
Your comprehensive sequencing panel for {indication} identified a spelling difference in the {gene} gene ({locus} — {consequence}). This variant has been triaged with a clinical classification of {status} and is currently registered in ClinVar as "{clinvar}". It is observed at a global population frequency of {af_str}. Finding variations in DNA is a natural part of human biology and does not automatically indicate an active health condition.

🧬 2. ROLE OF THE {gene} GENE:
The {gene} gene plays an essential role in normal cellular maintenance and genetic stability. Clinical geneticists continuously analyze variations in this gene against worldwide patient registries to understand their precise clinical significance.

📋 3. RECOMMENDED NEXT STEPS:
• Review these findings with your ordering physician during your next scheduled clinical checkup.
• Maintain your regular routine wellness screenings and preventive care schedule.
• If you have a detailed family history of related conditions, consider discussing whether further genetic counseling is helpful."""

    return {"patient_summary": summary}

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