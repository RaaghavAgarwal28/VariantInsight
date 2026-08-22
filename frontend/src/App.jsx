import React, { useState, useRef } from "react";
import { 
  UploadCloud, 
  Activity, 
  Database, 
  Cpu, 
  FileSpreadsheet, 
  BookOpen, 
  User, 
  Dna, 
  FileText,
  Search,
  Filter,
  RefreshCw,
  ArrowLeft
} from "lucide-react";

import "./App.css";
import { FlickeringGrid } from "./components/magicui/FlickeringGrid";
import { Marquee } from "./components/magicui/Marquee";
import { BentoGrid, BentoCard } from "./components/magicui/bento-grid";
import { AnimatedBeam } from "./components/magicui/AnimatedBeam";

const sampleStreams = [
  { gene: "BRCA2", change: "c.2808_2811delACAA", status: "VUS", score: 10.0, badge: "badge-vus" },
  { gene: "TP53", change: "p.Arg248Gln (c.743G>A)", status: "Pathogenic", score: 9.8, badge: "badge-pathogenic" },
  { gene: "CFTR", change: "c.1521_1523delCTT", status: "Benign", score: 0.0, badge: "badge-benign" },
  { gene: "EGFR", change: "c.2235_2249del15", status: "Pathogenic", score: 8.5, badge: "badge-pathogenic" },
  { gene: "MSH6", change: "p.Arg1087Cys", status: "VUS", score: 5.4, badge: "badge-vus" },
  { gene: "LDLR", change: "p.Asp354Gly", status: "VUS", score: 6.2, badge: "badge-vus" },
  { gene: "APC", change: "c.3927_3931delAAAGA", status: "Pathogenic", score: 9.0, badge: "badge-pathogenic" },
  { gene: "MLH1", change: "c.1852_1853delinsGC", status: "Benign", score: 0.0, badge: "badge-benign" }
];

function App() {
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [selectedVariant, setSelectedVariant] = useState(null);
  const [activeTab, setActiveTab] = useState("clinician");
  
  // Search and Filter States
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [minPriority, setMinPriority] = useState(0);

  const fileInputRef = useRef(null);
  const [dragging, setDragging] = useState(false);

  // API base URL - matches our FastAPI backend port
  const API_BASE = "http://localhost:8000/api";

  const handleDragOver = (e) => {
    e.preventDefault();
    setDragging(true);
  };

  const handleDragLeave = () => {
    setDragging(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      uploadFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      uploadFile(e.target.files[0]);
    }
  };

  const uploadFile = async (file) => {
    setLoading(true);
    setError(null);
    setSelectedVariant(null);
    setResults(null);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await fetch(`${API_BASE}/triage`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to process VCF file");
      }

      const data = await response.json();
      setResults(data);
      if (data.results && data.results.length > 0) {
        setSelectedVariant(data.results[0]);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const loadDemo = async () => {
    setLoading(true);
    setError(null);
    setSelectedVariant(null);
    setResults(null);

    try {
      const response = await fetch(`${API_BASE}/demo`);
      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to load demo data");
      }

      const data = await response.json();
      setResults(data);
      if (data.results && data.results.length > 0) {
        setSelectedVariant(data.results[0]);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const triggerFileSelect = () => {
    fileInputRef.current.click();
  };

  // Helper stats calculation
  const getStats = () => {
    if (!results || !results.results) return { total: 0, flagged: 0, pathogenic: 0, vus: 0 };
    const items = results.results;
    return {
      total: items.length,
      flagged: items.filter(r => r.priority_score > 0).length,
      pathogenic: items.filter(r => r.triage_status.toLowerCase().includes("pathogenic")).length,
      vus: items.filter(r => r.triage_status.toLowerCase().includes("vus")).length
    };
  };

  const stats = getStats();

  // Filtered variants
  const filteredVariants = results?.results?.filter(v => {
    const matchesSearch = 
      v.gene.toLowerCase().includes(searchQuery.toLowerCase()) ||
      v.variant_coord.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (v.consequence && v.consequence.toLowerCase().includes(searchQuery.toLowerCase()));

    const matchesStatus = 
      statusFilter === "all" || 
      (statusFilter === "pathogenic" && v.triage_status.toLowerCase().includes("pathogenic")) ||
      (statusFilter === "vus" && v.triage_status.toLowerCase().includes("vus")) ||
      (statusFilter === "benign" && v.triage_status.toLowerCase().includes("benign"));

    const matchesPriority = v.priority_score >= minPriority;

    return matchesSearch && matchesStatus && matchesPriority;
  }) || [];

  return (
    <div className="app-container">
      {/* Premium Header */}
      <header className="app-header">
        <div className="logo">
          <Dna size={28} />
          <span className="gradient-text">VariantInsight</span>
        </div>
        <div style={{ display: "flex", gap: "1rem" }}>
          <button className="btn btn-secondary" onClick={loadDemo}>
            🧪 Load Demo VCF
          </button>
        </div>
      </header>

      <main className="app-main container animate-fade-in">
        {/* If no results loaded yet, show the file uploader */}
        {!results && !loading && (
          <div style={{ maxWidth: "650px", margin: "4rem auto 0" }}>
            <div style={{ textAlign: "center", marginBottom: "2.5rem" }}>
              <h2 style={{ fontSize: "2.5rem", marginBottom: "0.5rem" }}>
                Genomic Variant Triage <span className="gradient-text">Portal</span>
              </h2>
              <p>Upload a patient VCF file to automatically parse, annotate with ClinVar & gnomAD, and generate dual-tier clinician and patient explanations.</p>
            </div>

            <div 
              className={`upload-zone glass-card ${dragging ? "dragging" : ""}`}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
              onClick={triggerFileSelect}
              style={{ minHeight: "320px" }}
            >
              {/* Flickering Grid in Background */}
              <FlickeringGrid 
                squareSize={4}
                gridGap={6}
                color="#38bdf8"
                maxOpacity={0.2}
                flickerChance={0.05}
                className="absolute inset-0 z-0 size-full"
              />

              <input 
                type="file" 
                ref={fileInputRef} 
                onChange={handleFileChange} 
                style={{ display: "none" }}
                accept=".vcf,.vcf.gz"
              />
              <div className="upload-icon">
                <UploadCloud size={48} />
              </div>
              <h3 style={{ marginBottom: "0.5rem", fontSize: "1.25rem", zIndex: 10 }}>Drag & Drop VCF File</h3>
              <p style={{ fontSize: "0.9rem", zIndex: 10 }}>Supports uncompressed .vcf or gzipped .vcf.gz formats</p>
              <div style={{ marginTop: "1.5rem", zIndex: 10 }}>
                <span className="btn btn-primary" style={{ fontSize: "0.85rem", padding: "0.5rem 1.25rem" }}>
                  Browse Files
                </span>
              </div>
            </div>

            {error && (
              <div style={{ marginTop: "1.5rem", padding: "1rem", borderRadius: "10px", background: "rgba(244, 63, 94, 0.1)", border: "1px solid rgba(244, 63, 94, 0.2)", color: "#f43f5e", textAlign: "center" }}>
                <strong>Error: </strong> {error}
              </div>
            )}
          </div>
        )}

        {/* Loading Spinner */}
        {loading && (
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", minHeight: "350px", gap: "1.5rem" }}>
            <div className="spinner" style={{ width: "48px", height: "48px", borderWidth: "4px" }}></div>
            <div style={{ textAlign: "center" }}>
              <h3 style={{ marginBottom: "0.25rem" }}>Analyzing Variant Data...</h3>
              <p>Querying ClinVar local index, checking population frequencies, and writing clinician summaries.</p>
            </div>
          </div>
        )}

        {/* Dashboard View */}
        {results && !loading && (
          <div>
            {/* Header info */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "2rem" }}>
              <div>
                <span style={{ fontSize: "0.9rem", color: "var(--primary)", fontWeight: "600", textTransform: "uppercase", letterSpacing: "0.05em" }}>Triage Completed</span>
                <h2 style={{ fontSize: "1.8rem" }}>{results.filename}</h2>
              </div>
              <button className="btn btn-secondary" onClick={() => setResults(null)}>
                ← Upload New File
              </button>
            </div>

            {/* KPI Executive metrics */}
            <div className="stats-grid animate-fade-in">
              <div className="glass-card stat-card" style={{ borderLeft: "4px solid var(--primary)" }}>
                <span className="value">{stats.total}</span>
                <span className="label">Total Variants</span>
              </div>
              <div className="glass-card stat-card" style={{ borderLeft: `4px solid ${stats.flagged > 0 ? "var(--pathogenic)" : "var(--benign)"}` }}>
                <span className="value" style={{ color: stats.flagged > 0 ? "var(--pathogenic)" : "var(--benign)" }}>{stats.flagged}</span>
                <span className="label">Flagged for Review</span>
              </div>
              <div className="glass-card stat-card" style={{ borderLeft: "4px solid var(--pathogenic)" }}>
                <span className="value" style={{ color: "var(--pathogenic)" }}>{stats.pathogenic}</span>
                <span className="label">Pathogenic</span>
              </div>
              <div className="glass-card stat-card" style={{ borderLeft: "4px solid var(--vus)" }}>
                <span className="value" style={{ color: "var(--vus)" }}>{stats.vus}</span>
                <span className="label">VUS</span>
              </div>
            </div>

            {/* Bento Grid Refactored Layout */}
            <BentoGrid>
              {/* Card 1: Interactive Search & Variant Table Directory (col-span-3) */}
              <BentoCard 
                name="Variant Directory Grid"
                description="List of all variants processed from the VCF file with interactive filtering."
                className="col-span-3"
                Icon={FileSpreadsheet}
                href={null}
                background={null}
                style={{ minHeight: "auto", paddingBottom: "2rem" }}
              >
                {/* Search & Filters */}
                <div className="filter-bar" style={{ marginTop: "1rem" }}>
                  <div style={{ position: "relative", flex: 1, display: "flex", alignItems: "center" }}>
                    <Search size={18} style={{ position: "absolute", left: "12px", color: "var(--text-muted)" }} />
                    <input 
                      type="text" 
                      placeholder="Search gene, coordinate, consequence..." 
                      className="search-input"
                      style={{ paddingLeft: "2.5rem" }}
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                    />
                  </div>
                  <select 
                    className="filter-select"
                    value={statusFilter}
                    onChange={(e) => setStatusFilter(e.target.value)}
                  >
                    <option value="all">All Interpretations</option>
                    <option value="pathogenic">Pathogenic</option>
                    <option value="vus">VUS</option>
                    <option value="benign">Benign</option>
                  </select>
                  <select 
                    className="filter-select"
                    value={minPriority}
                    onChange={(e) => setMinPriority(Number(e.target.value))}
                  >
                    <option value={0}>Priority &ge; 0</option>
                    <option value={3}>Priority &ge; 3.0</option>
                    <option value={5}>Priority &ge; 5.0</option>
                    <option value={8}>Priority &ge; 8.0</option>
                  </select>
                </div>

                {/* Table wrapper */}
                <div className="table-wrapper">
                  <table className="variant-table">
                    <thead>
                      <tr>
                        <th>Coordinate</th>
                        <th>Gene</th>
                        <th>Consequence</th>
                        <th>ClinVar</th>
                        <th>Triage Status</th>
                        <th style={{ textAlign: "right" }}>Score</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredVariants.length === 0 ? (
                        <tr>
                          <td colSpan="6" style={{ textAlign: "center", padding: "3rem 1.5rem", color: "var(--text-muted)" }}>
                            No variants found matching the selected search criteria.
                          </td>
                        </tr>
                      ) : (
                        filteredVariants.map((item, idx) => {
                          const isSelected = selectedVariant?.variant_coord === item.variant_coord;
                          
                          // Determine status badge class
                          let badgeClass = "badge-gray";
                          if (item.triage_status.toLowerCase().includes("pathogenic")) {
                            badgeClass = "badge-pathogenic";
                          } else if (item.triage_status.toLowerCase().includes("vus")) {
                            badgeClass = "badge-vus";
                          } else if (item.triage_status.toLowerCase().includes("benign")) {
                            badgeClass = "badge-benign";
                          }

                          return (
                            <tr 
                              key={idx} 
                              className={isSelected ? "selected" : ""} 
                              onClick={() => setSelectedVariant(item)}
                            >
                              <td style={{ fontWeight: "600" }}>{item.variant_coord}</td>
                              <td style={{ color: "var(--primary)", fontWeight: "700" }}>{item.gene}</td>
                              <td>{item.consequence || "Unknown"}</td>
                              <td style={{ fontSize: "0.85rem", opacity: 0.9 }}>{item.clinvar_status || "None"}</td>
                              <td>
                                <span className={`badge ${badgeClass}`}>
                                  {item.triage_status}
                                </span>
                              </td>
                              <td style={{ textAlign: "right", fontWeight: "700", color: item.priority_score > 0 ? "var(--vus)" : "var(--text-muted)" }}>
                                {item.priority_score.toFixed(1)}
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </BentoCard>

              {/* Card 2: Pipeline Connection Flow (col-span-1) */}
              <BentoCard 
                name="Triage Pipeline"
                description="Live execution flow: VCF mapping, SQLite lookup, population checks, and priority outputs."
                className="col-span-1"
                Icon={Activity}
                href={null}
                background={<AnimatedBeam />}
              >
                <div style={{ height: "180px" }}></div>
              </BentoCard>

              {/* Card 3: Dual-Tier Explanations & Tabs (col-span-2) */}
              <BentoCard 
                name="Variant Evidence & Interpretations"
                description="Clinical and patient summaries with tonally-calibrated findings."
                className="col-span-2"
                Icon={BookOpen}
                href={null}
                background={null}
                style={{ paddingBottom: "2rem" }}
              >
                {selectedVariant ? (
                  <div style={{ marginTop: "1rem" }}>
                    <div className="detail-header">
                      <div>
                        <h3 style={{ fontSize: "1.4rem" }}>
                          {selectedVariant.gene} {selectedVariant.amino_acid_change || ""}
                        </h3>
                        <p style={{ fontFamily: "var(--font-mono)", fontSize: "0.8rem", color: "var(--text-muted)", marginTop: "0.25rem" }}>
                          {selectedVariant.variant_coord}
                        </p>
                      </div>
                      <span className={`badge ${
                        selectedVariant.triage_status.toLowerCase().includes("pathogenic") ? "badge-pathogenic" :
                        selectedVariant.triage_status.toLowerCase().includes("vus") ? "badge-vus" : "badge-benign"
                      }`} style={{ fontSize: "0.85rem" }}>
                        Score: {selectedVariant.priority_score.toFixed(1)}
                      </span>
                    </div>

                    {/* Metadata Grid */}
                    <div className="meta-grid">
                      <div className="meta-item">
                        <div className="label">gnomAD AF</div>
                        <div className="val" style={{ color: selectedVariant.gnomad_af !== "Unknown" && parseFloat(selectedVariant.gnomad_af) < 0.001 ? "var(--primary)" : "var(--text-main)" }}>
                          {selectedVariant.gnomad_af}
                        </div>
                      </div>
                      <div className="meta-item">
                        <div className="label">Impact</div>
                        <div className="val" style={{ color: selectedVariant.impact === "HIGH" ? "var(--pathogenic)" : "var(--text-main)" }}>
                          {selectedVariant.impact}
                        </div>
                      </div>
                      <div className="meta-item">
                        <div className="label">ClinVar ID</div>
                        <div className="val">{selectedVariant.clinvar_id || "N/A"}</div>
                      </div>
                    </div>

                    {/* Tab Selection */}
                    <div className="detail-tabs">
                      <button 
                        className={`tab-btn ${activeTab === "clinician" ? "active" : ""}`}
                        onClick={() => setActiveTab("clinician")}
                      >
                        Clinician Report
                      </button>
                      <button 
                        className={`tab-btn ${activeTab === "patient" ? "active" : ""}`}
                        onClick={() => setActiveTab("patient")}
                      >
                        Patient Summary
                      </button>
                    </div>

                    {/* Tab Content */}
                    <div className="tab-content">
                      {activeTab === "clinician" ? (
                        <div className="animate-fade-in">
                          <h4 style={{ fontSize: "0.95rem", marginBottom: "0.5rem" }}>Evidence Summary Checklist:</h4>
                          <p style={{ fontSize: "0.9rem", color: "var(--text-muted)", marginBottom: "1rem" }}>
                            {selectedVariant.evidence_summary || "No active ACMG criteria flags."}
                          </p>
                          <h4 style={{ fontSize: "0.95rem", marginBottom: "0.5rem" }}>Structured Technical Report:</h4>
                          <div className="summary-block">
                            {selectedVariant.clinician_summary}
                          </div>
                        </div>
                      ) : (
                        <div className="animate-fade-in">
                          <h4 style={{ fontSize: "0.95rem", marginBottom: "0.5rem" }}>Patient-Friendly Explanation:</h4>
                          <div className="summary-block" style={{ fontFamily: "var(--font-sans)", fontSize: "0.95rem", lineHeight: "1.6", color: "var(--text-main)" }}>
                            {selectedVariant.patient_summary}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                ) : (
                  <div style={{ textAlign: "center", padding: "4rem 1.5rem", color: "var(--text-muted)" }}>
                    <Dna size={36} style={{ marginBottom: "1rem", color: "var(--primary)" }} />
                    <p>Select a variant from the table directory to inspect genetic detail and dual-tier summaries.</p>
                  </div>
                )}
              </BentoCard>

              {/* Card 4: Live Activity Marquee Stream (col-span-1) */}
              <BentoCard 
                name="Simulated Streams"
                description="Real-time scrolling feed of genomic annotations."
                className="col-span-1"
                Icon={Activity}
                href={null}
                background={
                  <Marquee vertical pauseOnHover className="absolute inset-0 z-0">
                    {sampleStreams.map((f, idx) => (
                      <div key={idx} className="marquee-item" style={{ margin: "0 0.5rem" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.25rem" }}>
                          <span style={{ fontWeight: "700", color: "var(--primary)" }}>{f.gene}</span>
                          <span className={`badge ${f.badge}`} style={{ fontSize: "0.6rem", padding: "0.1rem 0.4rem" }}>
                            {f.status}
                          </span>
                        </div>
                        <div style={{ fontSize: "0.75rem", fontFamily: "var(--font-mono)", color: "var(--text-muted)" }}>
                          {f.change}
                        </div>
                      </div>
                    ))}
                  </Marquee>
                }
              >
                <div style={{ height: "220px" }}></div>
              </BentoCard>

              {/* Card 5: ClinVar database status (col-span-2) */}
              <BentoCard 
                name="ClinVar SQLite Annotator"
                description="Fast lookup engine indexing genomic phenotypes and pathogeneses without network latency."
                className="col-span-2"
                Icon={Database}
                href={null}
                background={
                  <div style={{ position: "absolute", top: 10, right: 10, opacity: 0.05, pointerEvents: 'none' }}>
                    <Database size={200} />
                  </div>
                }
              >
                <div style={{ marginTop: "1rem" }}>
                  <div style={{ padding: "1.25rem", borderRadius: "12px", background: "rgba(56, 189, 248, 0.04)", border: "1px solid var(--card-border)", display: "flex", gap: "1rem", alignItems: "center" }}>
                    <div style={{ background: "rgba(56, 189, 248, 0.1)", padding: "0.75rem", borderRadius: "10px" }}>
                      <Database size={24} style={{ color: "var(--primary)" }} />
                    </div>
                    <div>
                      <h4 style={{ fontSize: "1rem", marginBottom: "0.25rem" }}>Local ClinVar SQLite Database</h4>
                      <p style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>Loaded: <strong>clinvar.db</strong> | Sub-millisecond lookups enabled</p>
                    </div>
                  </div>
                </div>
              </BentoCard>
            </BentoGrid>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
