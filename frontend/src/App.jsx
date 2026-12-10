import React, { useState, useEffect, useRef } from "react";
import {
  Dna,
  User,
  LogOut,
  Activity,
  FileText,
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
  ArrowRight,
  ArrowLeft,
  UploadCloud,
  FileSpreadsheet,
  Printer,
  ShieldCheck,
  Search,
  Sparkles,
  RefreshCw,
  GitCompare,
  Layers
} from "lucide-react";

import "./App.css";
import {
  loginPatient,
  fetchPatientData,
  uploadAndTriage,
  compareAnalysesAPI,
  compareReportsLocally,
  getGeneInfo
} from "./services/patientService";

export default function App() {
  // Authentication State
  const [auth, setAuth] = useState(() => {
    const saved = localStorage.getItem("variantinsight_patient_auth");
    if (saved) {
      try {
        return JSON.parse(saved);
      } catch (e) {
        return null;
      }
    }
    return null;
  });

  const [loginPatientId, setLoginPatientId] = useState("PT1024");
  const [loginPassword, setLoginPassword] = useState("demo123");
  const [loginError, setLoginError] = useState(null);
  const [loginLoading, setLoginLoading] = useState(false);

  // App Navigation & Data States
  const [currentView, setCurrentView] = useState("overview"); // overview, findings, detail, report, upload, compare
  const [patientData, setPatientData] = useState(null);
  const [loadingPatient, setLoadingPatient] = useState(false);
  const [selectedFinding, setSelectedFinding] = useState(null);
  const [findingPriorityFilter, setFindingPriorityFilter] = useState("ALL");

  // Additional Uploaded Analysis & Comparison
  const [additionalData, setAdditionalData] = useState(null);
  const [comparisonData, setComparisonData] = useState(null);
  const [uploadFileObj, setUploadFileObj] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState(null);
  const [uploadDragging, setUploadDragging] = useState(false);
  const fileInputRef = useRef(null);

  // Load patient data upon login
  useEffect(() => {
    if (auth && auth.patient_id) {
      loadPatient(auth.patient_id);
    }
  }, [auth]);

  const loadPatient = async (pid) => {
    setLoadingPatient(true);
    try {
      const data = await fetchPatientData(pid);
      setPatientData(data);
    } catch (err) {
      console.error("Error loading patient data:", err);
    } finally {
      setLoadingPatient(false);
    }
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoginLoading(true);
    setLoginError(null);
    try {
      const res = await loginPatient(loginPatientId, loginPassword);
      const authObj = {
        patient_id: res.patient_id,
        patient_name: res.patient_name || "Eleanor Vance",
        token: res.token
      };
      setAuth(authObj);
      localStorage.setItem("variantinsight_patient_auth", JSON.stringify(authObj));
      setCurrentView("overview");
    } catch (err) {
      setLoginError(err.message || "Invalid login credentials");
    } finally {
      setLoginLoading(false);
    }
  };

  const handleLogout = () => {
    setAuth(null);
    setPatientData(null);
    setAdditionalData(null);
    setComparisonData(null);
    localStorage.removeItem("variantinsight_patient_auth");
    setCurrentView("overview");
  };

  const openFindingDetail = (finding) => {
    setSelectedFinding(finding);
    setCurrentView("detail");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setUploadDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      processSelectedFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      processSelectedFile(e.target.files[0]);
    }
  };

  const processSelectedFile = (file) => {
    setUploadError(null);
    if (!file.name.endsWith(".vcf") && !file.name.endsWith(".vcf.gz")) {
      setUploadError("Invalid format. Please select a .vcf or .vcf.gz file.");
      return;
    }
    setUploadFileObj(file);
  };

  const handleStartAnalysis = async () => {
    if (!uploadFileObj) return;
    setUploading(true);
    setUploadError(null);
    try {
      const res = await uploadAndTriage(uploadFileObj);
      const additionalReport = res.patient_report;
      setAdditionalData(additionalReport);
    } catch (err) {
      setUploadError(err.message || "Pipeline execution failed. Please verify the VCF file.");
    } finally {
      setUploading(false);
    }
  };

  const handleCompareWithOriginal = async () => {
    if (!patientData || !additionalData) return;
    try {
      const diff = await compareAnalysesAPI(patientData, additionalData);
      setComparisonData(diff);
      setCurrentView("compare");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      const localDiff = compareReportsLocally(patientData, additionalData);
      setComparisonData(localDiff);
      setCurrentView("compare");
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  // Helper for priority badges
  const renderPriorityBadge = (priority, score) => {
    const p = (priority || "").toUpperCase();
    if (p === "HIGH") {
      return <span className="badge badge-high">High Priority ({score?.toFixed(1) || "High"})</span>;
    }
    if (p === "MEDIUM") {
      return <span className="badge badge-medium">Medium Priority ({score?.toFixed(1) || "Med"})</span>;
    }
    if (p === "LOW") {
      return <span className="badge badge-low">Low Priority</span>;
    }
    return <span className="badge badge-vus">Resolved (No Triage Needed)</span>;
  };

  const renderStatusBadge = (status) => {
    const s = (status || "").toLowerCase();
    if (s.includes("pathogenic")) {
      return <span className="badge badge-pathogenic">Pathogenic</span>;
    }
    if (s.includes("conflicting")) {
      return <span className="badge badge-medium">VUS (Conflicting)</span>;
    }
    if (s.includes("vus") || s.includes("uncertain")) {
      return <span className="badge badge-vus">VUS</span>;
    }
    return <span className="badge badge-low">Benign</span>;
  };

  // -------------------------------------------------------------
  // VIEW: LOGIN SCREEN
  // -------------------------------------------------------------
  if (!auth) {
    return (
      <div className="login-wrapper">
        <div className="login-card">
          <div className="login-header">
            <div className="login-logo">
              <Dna size={32} />
            </div>
            <h2>VariantInsight</h2>
            <p>Your Genomic Insights, Simplified</p>
          </div>

          {loginError && (
            <div className="error-banner" style={{ marginBottom: "16px" }}>
              <AlertTriangle size={18} />
              <span>{loginError}</span>
            </div>
          )}

          <form className="login-form" onSubmit={handleLogin}>
            <div className="form-group">
              <label htmlFor="patient_id">Patient ID</label>
              <input
                id="patient_id"
                type="text"
                value={loginPatientId}
                onChange={(e) => setLoginPatientId(e.target.value)}
                placeholder="e.g. PT1024"
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                placeholder="••••••••"
                required
              />
            </div>

            <button type="submit" className="btn-primary" disabled={loginLoading}>
              {loginLoading ? (
                <>
                  <RefreshCw size={18} className="spin" />
                  <span>Verifying Credentials...</span>
                </>
              ) : (
                <>
                  <ShieldCheck size={18} />
                  <span>LOGIN TO PATIENT PORTAL</span>
                </>
              )}
            </button>
          </form>

          <div className="demo-credentials-box">
            <div className="demo-credentials-header">
              <span>Prototype Demo Access</span>
              <button
                type="button"
                className="btn-demo-fill"
                onClick={() => {
                  setLoginPatientId("PT1024");
                  setLoginPassword("demo123");
                }}
              >
                Auto-fill
              </button>
            </div>
            <div className="demo-creds-text">
              Patient ID: <strong>PT1024</strong><br />
              Password: <strong>demo123</strong>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Summary counts calculated strictly from patient data
  const summary = patientData?.summary || {
    total_variants: 0,
    pathogenic: 0,
    benign: 0,
    vus: 0,
    high_priority: 0,
    medium_priority: 0,
    low_priority: 0,
    flagged_count: 0
  };

  const findingsList = patientData?.findings || [];
  const filteredFindings = findingsList.filter((f) => {
    if (findingPriorityFilter === "ALL") return true;
    return f.priority === findingPriorityFilter;
  });

  return (
    <div className="app-container">
      {/* Navigation Bar */}
      <header className="navbar">
        <div className="navbar-inner">
          <div className="brand-area" onClick={() => setCurrentView("overview")}>
            <div className="brand-logo">
              <Dna size={24} />
            </div>
            <div className="brand-text">
              <h1>VariantInsight</h1>
              <span>Patient Portal</span>
            </div>
          </div>

          <nav className="nav-links">
            <button
              className={`nav-item ${currentView === "overview" ? "active" : ""}`}
              onClick={() => setCurrentView("overview")}
            >
              <Activity size={17} />
              <span>Overview</span>
            </button>

            <button
              className={`nav-item ${currentView === "findings" || currentView === "detail" ? "active" : ""}`}
              onClick={() => setCurrentView("findings")}
            >
              <Layers size={17} />
              <span>My Findings</span>
              {summary.flagged_count > 0 && (
                <span className="nav-badge">{summary.flagged_count}</span>
              )}
            </button>

            <button
              className={`nav-item ${currentView === "report" ? "active" : ""}`}
              onClick={() => setCurrentView("report")}
            >
              <FileText size={17} />
              <span>My Report</span>
            </button>

            <button
              className={`nav-item ${currentView === "upload" ? "active" : ""}`}
              onClick={() => setCurrentView("upload")}
            >
              <UploadCloud size={17} />
              <span>Upload VCF</span>
            </button>

            {additionalData && (
              <button
                className={`nav-item ${currentView === "compare" ? "active" : ""}`}
                onClick={handleCompareWithOriginal}
              >
                <GitCompare size={17} />
                <span>Compare Results</span>
              </button>
            )}
          </nav>

          <div className="user-area">
            <div className="patient-chip">
              <div className="avatar">
                <User size={16} />
              </div>
              <div className="info">
                <span className="name">{auth.patient_name}</span>
                <span className="id">{auth.patient_id}</span>
              </div>
            </div>

            <button className="btn-logout" onClick={handleLogout} title="Log Out">
              <LogOut size={16} />
              <span>Sign Out</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="main-content">
        {loadingPatient && (
          <div style={{ textAlign: "center", padding: "60px 20px" }}>
            <RefreshCw size={32} className="spin" style={{ color: "#0284c7", margin: "0 auto 16px" }} />
            <p style={{ color: "#64748b" }}>Loading genomic analysis for {auth.patient_id}...</p>
          </div>
        )}

        {!loadingPatient && patientData && (
          <>
            {/* -------------------------------------------------------------
               VIEW 1: OVERVIEW
               ------------------------------------------------------------- */}
            {currentView === "overview" && (
              <div>
                <div className="welcome-banner">
                  <div className="welcome-content">
                    <h2>Welcome Back, {auth.patient_name.split(" ")[0]}</h2>
                    <p>
                      <span>Patient ID: <strong>{auth.patient_id}</strong></span>
                      <span>•</span>
                      <span className="status-pill">Analysis Status: Complete</span>
                      <span>•</span>
                      <span>Tested Date: {patientData.analysis_date}</span>
                    </p>
                  </div>
                  <button className="btn-print" onClick={() => setCurrentView("report")}>
                    <FileText size={16} />
                    <span>View Consolidated Report</span>
                  </button>
                </div>

                {/* Summary Metric Cards (Calculated dynamically from patient data) */}
                <div className="metrics-grid">
                  <div className="metric-card">
                    <div className="metric-info">
                      <h3>Total Variants Analysed</h3>
                      <div className="metric-value">{summary.total_variants.toLocaleString()}</div>
                      <div className="metric-subtitle">Across genomic sequencing panel</div>
                    </div>
                    <div className="metric-icon-box blue">
                      <Dna size={24} />
                    </div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-info">
                      <h3>Important Findings</h3>
                      <div className="metric-value">{summary.flagged_count}</div>
                      <div className="metric-subtitle">Prioritized for clinical context</div>
                    </div>
                    <div className="metric-icon-box amber">
                      <AlertTriangle size={24} />
                    </div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-info">
                      <h3>Findings Requiring Review</h3>
                      <div className="metric-value">{summary.high_priority + summary.medium_priority}</div>
                      <div className="metric-subtitle">Recommended for doctor discussion</div>
                    </div>
                    <div className="metric-icon-box rose">
                      <Activity size={24} />
                    </div>
                  </div>
                </div>

                {/* Priority Breakdown Card (Dynamically computed counts) */}
                <div className="priority-breakdown-card">
                  <div className="card-header-clean">
                    <h3>Priority Breakdown</h3>
                    <span style={{ fontSize: "0.85rem", color: "#64748b" }}>
                      Transparent rule-based ACMG clinical triage
                    </span>
                  </div>

                  <div className="priority-badge-row">
                    <div className="priority-tier-box high">
                      <span className="priority-tier-label">High Priority</span>
                      <span className="priority-tier-count">{summary.high_priority}</span>
                      <span className="priority-tier-desc">Rare loss-of-function or severe candidate</span>
                    </div>

                    <div className="priority-tier-box medium">
                      <span className="priority-tier-label">Medium Priority</span>
                      <span className="priority-tier-count">{summary.medium_priority}</span>
                      <span className="priority-tier-desc">Rare missense or conflicting interpretations</span>
                    </div>

                    <div className="priority-tier-box low">
                      <span className="priority-tier-label">Low Priority</span>
                      <span className="priority-tier-count">{summary.low_priority}</span>
                      <span className="priority-tier-desc">Common or low-impact variations</span>
                    </div>
                  </div>
                </div>

                {/* Action Cards */}
                <div className="actions-grid">
                  <div className="action-card">
                    <div className="action-card-header">
                      <div className="action-card-icon">
                        <Layers size={22} />
                      </div>
                      <div className="action-card-text">
                        <h4>Explore My Findings</h4>
                        <p>Browse the {summary.flagged_count} individual findings identified in your DNA, complete with plain-language explanations.</p>
                      </div>
                    </div>
                    <button className="btn-secondary" onClick={() => setCurrentView("findings")}>
                      <span>Review Findings</span>
                      <ArrowRight size={16} />
                    </button>
                  </div>

                  <div className="action-card">
                    <div className="action-card-header">
                      <div className="action-card-icon">
                        <FileText size={22} />
                      </div>
                      <div className="action-card-text">
                        <h4>Consolidated Patient Report</h4>
                        <p>One consolidated report bringing together all your genomic findings in a single easy-to-read document.</p>
                      </div>
                    </div>
                    <button className="btn-secondary" onClick={() => setCurrentView("report")}>
                      <span>Open Full Report</span>
                      <ArrowRight size={16} />
                    </button>
                  </div>

                  <div className="action-card">
                    <div className="action-card-header">
                      <div className="action-card-icon">
                        <UploadCloud size={22} />
                      </div>
                      <div className="action-card-text">
                        <h4>Upload Additional VCF</h4>
                        <p>Upload a new sequencing file to run our analysis engine and compare findings against your baseline report.</p>
                      </div>
                    </div>
                    <button className="btn-secondary" onClick={() => setCurrentView("upload")}>
                      <span>Upload & Compare</span>
                      <ArrowRight size={16} />
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* -------------------------------------------------------------
               VIEW 2: MY FINDINGS
               ------------------------------------------------------------- */}
            {currentView === "findings" && (
              <div>
                <div className="section-header">
                  <h2>My Findings</h2>
                  <p>
                    {findingsList.length} Findings Requiring Review belonging to Patient {auth.patient_id}.
                    These findings are part of your single consolidated genomic report.
                  </p>
                </div>

                {/* Filter buttons */}
                <div style={{ display: "flex", gap: "8px", marginBottom: "20px", flexWrap: "wrap" }}>
                  {["ALL", "HIGH", "MEDIUM", "LOW"].map((tier) => (
                    <button
                      key={tier}
                      onClick={() => setFindingPriorityFilter(tier)}
                      style={{
                        padding: "6px 14px",
                        borderRadius: "9999px",
                        border: "1px solid",
                        borderColor: findingPriorityFilter === tier ? "#0284c7" : "#cbd5e1",
                        backgroundColor: findingPriorityFilter === tier ? "#e0f2fe" : "#ffffff",
                        color: findingPriorityFilter === tier ? "#0284c7" : "#475569",
                        fontWeight: "600",
                        fontSize: "0.85rem",
                        cursor: "pointer"
                      }}
                    >
                      {tier === "ALL" ? "All Findings" : `${tier.charAt(0) + tier.slice(1).toLowerCase()} Priority`}
                    </button>
                  ))}
                </div>

                <div className="findings-list">
                  {filteredFindings.map((finding, idx) => (
                    <div key={finding.finding_id || idx} className="finding-card">
                      <div className="finding-card-top">
                        <span className="finding-id-badge">
                          Finding #{idx + 1} ({finding.finding_id})
                        </span>
                        <div className="finding-badges">
                          {renderPriorityBadge(finding.priority, finding.priority_score)}
                          {renderStatusBadge(finding.classification)}
                        </div>
                      </div>

                      <div className="finding-card-body">
                        <div className="gene-avatar">
                          {finding.gene.slice(0, 4)}
                        </div>
                        <div className="finding-details-snippet">
                          <h3>Gene: {finding.gene}</h3>
                          <div className="finding-coord-mono">
                            {finding.variant} {finding.amino_acid_change && `• ${finding.amino_acid_change}`}
                          </div>
                          <p style={{ fontSize: "0.9rem", color: "#475569" }}>
                            {finding.what_was_found}
                          </p>
                        </div>
                      </div>

                      <div className="finding-card-footer">
                        <div className="finding-note-preview">
                          A genetic change was identified that may require additional professional review.
                        </div>
                        <button
                          className="btn-understand"
                          onClick={() => openFindingDetail(finding)}
                        >
                          <span>Understand This Finding</span>
                          <ArrowRight size={15} />
                        </button>
                      </div>
                    </div>
                  ))}

                  {filteredFindings.length === 0 && (
                    <div style={{ textAlign: "center", padding: "40px 20px", background: "#fff", borderRadius: "16px", border: "1px solid #e2e8f0" }}>
                      <CheckCircle2 size={36} style={{ color: "#16a34a", margin: "0 auto 12px" }} />
                      <h4 style={{ fontSize: "1.1rem", color: "#0f172a", marginBottom: "4px" }}>No findings in this priority category</h4>
                      <p style={{ fontSize: "0.85rem", color: "#64748b" }}>Try switching the filter above to view other findings.</p>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* -------------------------------------------------------------
               VIEW 3: INDIVIDUAL FINDING DETAILS
               ------------------------------------------------------------- */}
            {currentView === "detail" && selectedFinding && (
              <div className="detail-view-container">
                <div className="back-bar">
                  <button className="btn-back" onClick={() => setCurrentView("findings")}>
                    <ArrowLeft size={16} />
                    <span>Back to My Findings</span>
                  </button>
                  <span style={{ fontSize: "0.85rem", color: "#64748b" }}>
                    Patient ID: <strong>{auth.patient_id}</strong> • Finding ID: <strong>{selectedFinding.finding_id}</strong>
                  </span>
                </div>

                <div className="detail-header-card">
                  <div className="detail-header-left">
                    <h2>Gene: {selectedFinding.gene}</h2>
                    <div className="finding-coord-mono" style={{ marginTop: "4px" }}>
                      {selectedFinding.variant} {selectedFinding.amino_acid_change && `(${selectedFinding.amino_acid_change})`}
                    </div>
                  </div>
                  <div className="finding-badges">
                    {renderPriorityBadge(selectedFinding.priority, selectedFinding.priority_score)}
                    {renderStatusBadge(selectedFinding.classification)}
                  </div>
                </div>

                <div className="detail-sections-grid">
                  {/* 1. What Was Found? */}
                  <div className="detail-section-card highlight">
                    <div className="section-title-box">
                      <Dna className="section-icon" size={20} />
                      <h3>What Was Found?</h3>
                    </div>
                    <div className="detail-text-body">
                      <p>{selectedFinding.what_was_found}</p>
                      <p style={{ marginTop: "8px" }}>
                        Classification: <strong>{selectedFinding.classification}</strong> (Priority Score: {selectedFinding.priority_score.toFixed(2)} / 10.00).
                      </p>
                    </div>
                  </div>

                  {/* 2. What Does This Gene Normally Do? */}
                  <div className="detail-section-card">
                    <div className="section-title-box">
                      <ShieldCheck className="section-icon" size={20} />
                      <h3>What Does This Gene Normally Do?</h3>
                    </div>
                    <div className="detail-text-body">
                      <p>{selectedFinding.gene_function}</p>
                    </div>
                  </div>

                  {/* 3. What Does This Result Mean? */}
                  <div className="detail-section-card">
                    <div className="section-title-box">
                      <HelpCircle className="section-icon" size={20} />
                      <h3>What Does This Result Mean?</h3>
                    </div>
                    <div className="detail-text-body">
                      <p>{selectedFinding.what_this_means}</p>
                      <p style={{ marginTop: "10px", fontStyle: "italic", color: "#475569" }}>
                        Finding an uncertain variant is very common on genetic tests. It does NOT mean you have a disease or will definitely get sick.
                      </p>
                    </div>
                  </div>

                  {/* 4. Possible Health Concern */}
                  <div className="detail-section-card amber-border">
                    <div className="section-title-box">
                      <AlertTriangle style={{ color: "#d97706" }} size={20} />
                      <h3 style={{ color: "#92400e" }}>Possible Health Concern</h3>
                    </div>
                    <div className="detail-text-body">
                      <p>{selectedFinding.possible_health_concern}</p>
                      <div style={{ marginTop: "12px", padding: "12px", backgroundColor: "#fffbeb", borderRadius: "8px", border: "1px solid #fde68a", fontSize: "0.85rem", color: "#92400e" }}>
                        <strong>Important safety notice:</strong> This genetic finding does not automatically mean that you have a particular condition. Genetic results should be interpreted together with personal medical history and professional evaluation.
                      </div>
                    </div>
                  </div>

                  {/* 5. Why Was This Prioritized? */}
                  <div className="detail-section-card">
                    <div className="section-title-box">
                      <Activity className="section-icon" size={20} />
                      <h3>Why Was This Prioritized?</h3>
                    </div>
                    <div className="detail-text-body">
                      <p>Our rule-based clinical triage engine highlighted this finding based on the following evidence factors:</p>
                      <div className="reasons-checklist">
                        {selectedFinding.why_prioritized.map((reason, rIdx) => (
                          <div key={rIdx} className="reason-item">
                            <CheckCircle2 className="check-icon" size={17} />
                            <span>{reason}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>

                  {/* 6. Recommended Next Steps */}
                  <div className="detail-section-card emerald-border">
                    <div className="section-title-box">
                      <CheckCircle2 style={{ color: "#16a34a" }} size={20} />
                      <h3 style={{ color: "#166534" }}>Recommended Next Steps</h3>
                    </div>
                    <div className="detail-text-body">
                      <p>Suggested non-prescriptive steps to discuss with your healthcare provider:</p>
                      <div className="next-steps-list">
                        {selectedFinding.recommended_next_steps.map((step, sIdx) => (
                          <div key={sIdx} className="next-step-item">
                            <ArrowRight className="arrow-icon" size={17} />
                            <span>{step}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* -------------------------------------------------------------
               VIEW 4: ONE CONSOLIDATED PATIENT REPORT ("MY REPORT")
               ------------------------------------------------------------- */}
            {currentView === "report" && (
              <div className="report-paper">
                <div className="report-header-top">
                  <div className="report-logo-text">
                    <h2>VARIANTINSIGHT</h2>
                    <p>CONSOLIDATED PATIENT GENOMIC REPORT</p>
                  </div>
                  <div className="report-meta-box">
                    <div>Patient ID: <strong>{patientData.patient_id}</strong></div>
                    <div>Patient Name: <strong>{patientData.patient_name}</strong></div>
                    <div>Analysis Status: <strong>{patientData.analysis_status}</strong></div>
                    <div>Report Date: <strong>{patientData.analysis_date}</strong></div>
                    <button className="btn-print" style={{ marginTop: "10px" }} onClick={() => window.print()}>
                      <Printer size={15} />
                      <span>Print / Export PDF</span>
                    </button>
                  </div>
                </div>

                {/* ANALYSIS SUMMARY TABLE */}
                <div className="report-section">
                  <h3 className="report-section-title">Analysis Summary</h3>
                  <table className="report-summary-table">
                    <tbody>
                      <tr>
                        <th>Total Variants Analysed</th>
                        <td><strong>{summary.total_variants.toLocaleString()}</strong></td>
                        <th>High Priority Findings</th>
                        <td style={{ color: "#e11d48" }}><strong>{summary.high_priority}</strong></td>
                      </tr>
                      <tr>
                        <th>Pathogenic Alterations</th>
                        <td>{summary.pathogenic}</td>
                        <th>Medium Priority Findings</th>
                        <td style={{ color: "#d97706" }}><strong>{summary.medium_priority}</strong></td>
                      </tr>
                      <tr>
                        <th>Benign Polymorphisms</th>
                        <td>{summary.benign}</td>
                        <th>Low Priority Findings</th>
                        <td style={{ color: "#16a34a" }}><strong>{summary.low_priority}</strong></td>
                      </tr>
                      <tr>
                        <th>Variants of Uncertain Significance (VUS)</th>
                        <td><strong>{summary.vus}</strong></td>
                        <th>Total Important Findings</th>
                        <td><strong>{summary.flagged_count}</strong></td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                {/* IMPORTANT FINDINGS LIST (ONE CONSOLIDATED REPORT) */}
                <div className="report-section">
                  <h3 className="report-section-title">Important Findings ({findingsList.length})</h3>
                  <div className="findings-list">
                    {findingsList.map((f, idx) => (
                      <div key={f.finding_id || idx} style={{ border: "1px solid #e2e8f0", borderRadius: "10px", padding: "16px", backgroundColor: "#fafafa" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px", flexWrap: "wrap", gap: "6px" }}>
                          <div>
                            <span style={{ fontWeight: "800", color: "#0f172a", fontSize: "1.05rem" }}>Finding #{idx + 1}: {f.gene}</span>
                            <span style={{ marginLeft: "10px", fontFamily: "monospace", color: "#64748b", fontSize: "0.85rem" }}>({f.variant})</span>
                          </div>
                          <div style={{ display: "flex", gap: "6px" }}>
                            {renderPriorityBadge(f.priority, f.priority_score)}
                            {renderStatusBadge(f.classification)}
                          </div>
                        </div>
                        <p style={{ fontSize: "0.88rem", color: "#334155", marginBottom: "6px" }}>
                          <strong>Normal Gene Role:</strong> {f.gene_function}
                        </p>
                        <p style={{ fontSize: "0.88rem", color: "#334155", marginBottom: "6px" }}>
                          <strong>Finding Significance:</strong> {f.what_this_means}
                        </p>
                        <p style={{ fontSize: "0.88rem", color: "#64748b" }}>
                          <strong>Predicted Consequence:</strong> {f.consequence} ({f.impact} impact) {f.amino_acid_change && `• ${f.amino_acid_change}`}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* OVERALL SUMMARY */}
                <div className="report-section">
                  <h3 className="report-section-title">Overall Summary</h3>
                  <div style={{ fontSize: "0.92rem", color: "#334155", lineHeight: "1.6" }}>
                    <p>{patientData.overall_summary}</p>
                  </div>
                </div>

                {/* RECOMMENDED NEXT STEPS */}
                <div className="report-section">
                  <h3 className="report-section-title">Recommended Next Steps</h3>
                  <div className="next-steps-list">
                    {patientData.recommended_actions.map((act, aIdx) => (
                      <div key={aIdx} className="next-step-item">
                        <ArrowRight className="arrow-icon" size={16} />
                        <span>{act}</span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* DISCLAIMER */}
                <div className="report-disclaimer-box">
                  <strong>MEDICAL DISCLAIMER:</strong> {patientData.disclaimer}
                </div>
              </div>
            )}

            {/* -------------------------------------------------------------
               VIEW 5: VCF UPLOAD & ADDITIONAL ANALYSIS
               ------------------------------------------------------------- */}
            {currentView === "upload" && (
              <div className="upload-container">
                <div className="section-header">
                  <h2>Upload VCF File</h2>
                  <p>
                    Perform an additional analysis using VariantInsight's real genomic triage pipeline without overwriting baseline records for {auth.patient_id}.
                  </p>
                </div>

                {uploadError && (
                  <div className="error-banner">
                    <AlertTriangle size={18} />
                    <span>{uploadError}</span>
                  </div>
                )}

                <div
                  className={`dropzone-box ${uploadDragging ? "dragging" : ""}`}
                  onDragOver={(e) => { e.preventDefault(); setUploadDragging(true); }}
                  onDragLeave={() => setUploadDragging(false)}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                >
                  <input
                    type="file"
                    ref={fileInputRef}
                    style={{ display: "none" }}
                    accept=".vcf,.vcf.gz"
                    onChange={handleFileChange}
                  />
                  <div className="dropzone-icon">
                    <UploadCloud size={32} />
                  </div>
                  <h3>Drag & Drop your VCF file here</h3>
                  <p>Supports standard uncompressed (.vcf) and compressed (.vcf.gz) files</p>
                  <button type="button" className="btn-secondary" style={{ marginTop: "6px" }}>
                    Choose VCF File
                  </button>
                </div>

                {uploadFileObj && (
                  <div className="file-chosen-card">
                    <div className="file-chosen-info">
                      <FileSpreadsheet size={24} style={{ color: "#0284c7" }} />
                      <div>
                        <h4>{uploadFileObj.name}</h4>
                        <span>{(uploadFileObj.size / 1024).toFixed(1)} KB • Valid VCF format ready</span>
                      </div>
                    </div>
                    <button
                      className="btn-primary"
                      onClick={handleStartAnalysis}
                      disabled={uploading}
                    >
                      {uploading ? (
                        <>
                          <RefreshCw size={17} className="spin" />
                          <span>Running Variant Pipeline...</span>
                        </>
                      ) : (
                        <>
                          <Sparkles size={17} />
                          <span>START ANALYSIS</span>
                        </>
                      )}
                    </button>
                  </div>
                )}

                {/* Display Completed Additional Analysis */}
                {additionalData && (
                  <div className="additional-complete-card">
                    <div className="additional-complete-header">
                      <CheckCircle2 size={24} />
                      <span>ADDITIONAL ANALYSIS COMPLETE ✓</span>
                    </div>

                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: "12px" }}>
                      <div style={{ padding: "12px", background: "#ffffff", borderRadius: "8px", border: "1px solid #bbf7d0" }}>
                        <div style={{ fontSize: "0.75rem", color: "#64748b" }}>TOTAL ANALYSED</div>
                        <div style={{ fontSize: "1.4rem", fontWeight: "800", color: "#0f172a" }}>{additionalData.summary.total_variants}</div>
                      </div>
                      <div style={{ padding: "12px", background: "#ffffff", borderRadius: "8px", border: "1px solid #fecdd3" }}>
                        <div style={{ fontSize: "0.75rem", color: "#e11d48" }}>HIGH PRIORITY</div>
                        <div style={{ fontSize: "1.4rem", fontWeight: "800", color: "#e11d48" }}>{additionalData.summary.high_priority}</div>
                      </div>
                      <div style={{ padding: "12px", background: "#ffffff", borderRadius: "8px", border: "1px solid #fde68a" }}>
                        <div style={{ fontSize: "0.75rem", color: "#d97706" }}>MEDIUM PRIORITY</div>
                        <div style={{ fontSize: "1.4rem", fontWeight: "800", color: "#d97706" }}>{additionalData.summary.medium_priority}</div>
                      </div>
                      <div style={{ padding: "12px", background: "#ffffff", borderRadius: "8px", border: "1px solid #bbf7d0" }}>
                        <div style={{ fontSize: "0.75rem", color: "#16a34a" }}>LOW PRIORITY</div>
                        <div style={{ fontSize: "1.4rem", fontWeight: "800", color: "#16a34a" }}>{additionalData.summary.low_priority}</div>
                      </div>
                    </div>

                    <div className="additional-actions-row">
                      <button className="btn-primary" onClick={handleCompareWithOriginal}>
                        <GitCompare size={17} />
                        <span>COMPARE WITH BASELINE RESULTS</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* -------------------------------------------------------------
               VIEW 6: COMPARE RESULTS
               ------------------------------------------------------------- */}
            {currentView === "compare" && comparisonData && (
              <div className="compare-container">
                <div className="section-header">
                  <h2>Compare Analysis Results</h2>
                  <p>
                    Differential analysis comparing Baseline Patient Report ({patientData.patient_id}) vs. Additional Uploaded Analysis.
                  </p>
                </div>

                <div className="compare-insight-banner">
                  <strong>Analysis Takeaway:</strong> {comparisonData.summary_insight}
                </div>

                <div className="compare-table-wrapper">
                  <table className="compare-table">
                    <thead>
                      <tr>
                        <th>Variant / Gene</th>
                        <th>Comparison Outcome</th>
                        <th>Baseline Report</th>
                        <th>Uploaded Analysis</th>
                        <th>Notes & Explanation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {comparisonData.comparisons.map((c, idx) => {
                        let badgeClass = "comp-diff";
                        if (c.comparison_type === "MATCH") badgeClass = "comp-match";
                        else if (c.comparison_type === "NEW FINDING") badgeClass = "comp-new";
                        else if (c.comparison_type === "NOT PRESENT") badgeClass = "comp-not-present";

                        return (
                          <tr key={idx}>
                            <td>
                              <strong>{c.gene}</strong>
                              <div style={{ fontSize: "0.75rem", fontFamily: "monospace", color: "#64748b" }}>{c.variant}</div>
                            </td>
                            <td>
                              <span className={`comp-badge ${badgeClass}`}>{c.comparison_type}</span>
                            </td>
                            <td>
                              <div>{c.original_status}</div>
                              <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
                                {c.original_priority !== "N/A" ? `${c.original_priority} Priority (${c.original_score})` : "—"}
                              </div>
                            </td>
                            <td>
                              <div>{c.new_status}</div>
                              <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
                                {c.new_priority !== "N/A" ? `${c.new_priority} Priority (${c.new_score})` : "—"}
                              </div>
                            </td>
                            <td style={{ fontSize: "0.85rem", color: "#475569" }}>
                              {c.notes}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div style={{ display: "flex", gap: "12px" }}>
                  <button className="btn-secondary" onClick={() => setCurrentView("overview")}>
                    <span>Back to Overview</span>
                  </button>
                  <button className="btn-secondary" onClick={() => setCurrentView("report")}>
                    <span>View Consolidated Report</span>
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
