import os
import pytest
from fastapi.testclient import TestClient
from server import app

client = TestClient(app)

def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    json_data = response.json()
    assert json_data["status"] == "healthy"
    assert "clinvar_db" in json_data


def test_auth_login_success():
    response = client.post("/api/auth/login", json={"patient_id": "PT1024", "password": "demo123"})
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["patient_id"] == "PT1024"
    assert "token" in data


def test_auth_login_invalid():
    response = client.post("/api/auth/login", json={"patient_id": "PT1024", "password": "wrongpassword"})
    assert response.status_code == 401
    assert "Invalid Patient ID" in response.json()["detail"]


def test_patient_endpoint():
    response = client.get("/api/patient/PT1024")
    assert response.status_code == 200
    data = response.json()
    assert data["patient_id"] == "PT1024"
    assert data["analysis_status"] == "Complete"
    assert "summary" in data
    assert "findings" in data
    assert data["summary"]["total_variants"] > 0
    assert len(data["findings"]) > 0
    assert "why_prioritized" in data["findings"][0]
    assert "gene_function" in data["findings"][0]


def test_demo_endpoint():
    response = client.get("/api/demo")
    assert response.status_code == 200
    json_data = response.json()
    assert "test_variants.vcf" in json_data["filename"]
    assert json_data["total_variants"] > 0
    assert len(json_data["results"]) > 0
    assert "patient_report" in json_data


def test_triage_vcf():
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
    assert "patient_report" in json_data
    assert len(json_data["results"]) > 0


def test_triage_invalid_file():
    response = client.post(
        "/api/triage",
        files={"file": ("test.txt", b"invalid file content", "text/plain")}
    )
    assert response.status_code == 400
    assert "Only .vcf and .vcf.gz files are supported" in response.json()["detail"]


def test_compare_endpoint():
    orig_resp = client.get("/api/patient/PT1024")
    assert orig_resp.status_code == 200
    orig_data = orig_resp.json()

    compare_resp = client.post(
        "/api/compare",
        json={"original_report": orig_data, "additional_report": orig_data}
    )
    assert compare_resp.status_code == 200
    diff_data = compare_resp.json()
    assert diff_data["matches"] > 0
    assert diff_data["differences"] == 0
