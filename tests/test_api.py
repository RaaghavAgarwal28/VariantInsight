import os
from fastapi.testclient import TestClient
from server import app

client = TestClient(app)

def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    json_data = response.json()
    assert json_data["status"] == "healthy"
    assert "clinvar_db" in json_data

def test_demo_endpoint():
    response = client.get("/api/demo")
    assert response.status_code == 200
    json_data = response.json()
    assert "test_variants.vcf" in json_data["filename"]
    assert json_data["total_variants"] > 0
    assert len(json_data["results"]) > 0
    assert "variant_coord" in json_data["results"][0]

def test_triage_vcf():
    # Use the bundled test VCF file
    test_vcf_path = os.path.join(
        os.path.dirname(__file__), "..", "variant_insight", "data", "test_variants.vcf"
    )
    assert os.path.exists(test_vcf_path), f"Test VCF file not found at {test_vcf_path}"

    with open(test_vcf_path, "rb") as f:
        response = client.post(
            "/api/triage",
            files={"file": ("test_variants.vcf", f, "text/plain")}
        )

    assert response.status_code == 200
    json_data = response.json()
    assert json_data["filename"] == "test_variants.vcf"
    assert "total_variants" in json_data
    assert "results" in json_data
    assert len(json_data["results"]) > 0

    # Check that keys like variant_coord, gene, triage_status, and priority_score exist
    first_result = json_data["results"][0]
    assert "variant_coord" in first_result
    assert "gene" in first_result
    assert "triage_status" in first_result
    assert "priority_score" in first_result
    assert "clinician_summary" in first_result
    assert "patient_summary" in first_result

def test_triage_invalid_file():
    response = client.post(
        "/api/triage",
        files={"file": ("test.txt", b"invalid file content", "text/plain")}
    )
    assert response.status_code == 400
    assert "Only .vcf and .vcf.gz files are supported" in response.json()["detail"]
