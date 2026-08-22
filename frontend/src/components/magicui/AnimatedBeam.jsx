import React from "react";

export function AnimatedBeam({ className = "" }) {
  return (
    <div className={`animated-beam-container ${className}`}>
      {/* Background SVG paths representing lines */}
      <svg className="beam-svg" viewBox="0 0 400 240" fill="none" xmlns="http://www.w3.org/2000/svg">
        {/* Paths from Input to Annotators */}
        <path d="M60 120 C 120 120, 100 40, 160 40" className="beam-path-base" />
        <path d="M60 120 C 120 120, 100 120, 160 120" className="beam-path-base" />
        <path d="M60 120 C 120 120, 100 200, 160 200" className="beam-path-base" />

        {/* Paths from Annotators to Triage Engine */}
        <path d="M220 40 C 280 40, 260 120, 320 120" className="beam-path-base" />
        <path d="M220 120 C 280 120, 260 120, 320 120" className="beam-path-base" />
        <path d="M220 200 C 280 200, 260 120, 320 120" className="beam-path-base" />

        {/* Animated flow pulses */}
        <path d="M60 120 C 120 120, 100 40, 160 40" className="beam-path-active beam-pulse-1" />
        <path d="M60 120 C 120 120, 100 120, 160 120" className="beam-path-active beam-pulse-2" />
        <path d="M60 120 C 120 120, 100 200, 160 200" className="beam-path-active beam-pulse-3" />

        <path d="M220 40 C 280 40, 260 120, 320 120" className="beam-path-active beam-pulse-4" />
        <path d="M220 120 C 280 120, 260 120, 320 120" className="beam-path-active beam-pulse-5" />
        <path d="M220 200 C 280 200, 260 120, 320 120" className="beam-path-active beam-pulse-6" />
      </svg>

      {/* Nodes overlays */}
      <div className="beam-nodes-grid">
        {/* Left Column: Input */}
        <div className="beam-node node-input" style={{ gridColumn: 1, gridRow: 2 }} title="VCF Input">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
            <line x1="16" y1="13" x2="8" y2="13" />
            <line x1="16" y1="17" x2="8" y2="17" />
            <polyline points="10 9 9 9 8 9" />
          </svg>
        </div>

        {/* Middle Column: Annotators */}
        <div className="beam-node node-db" style={{ gridColumn: 2, gridRow: 1 }} title="ClinVar Index">
          <span style={{ fontSize: "9px", fontWeight: "800" }}>CV</span>
        </div>
        <div className="beam-node node-api" style={{ gridColumn: 2, gridRow: 2 }} title="gnomAD GraphQL">
          <span style={{ fontSize: "9px", fontWeight: "800" }}>AD</span>
        </div>
        <div className="beam-node node-vep" style={{ gridColumn: 2, gridRow: 3 }} title="Ensembl VEP">
          <span style={{ fontSize: "9px", fontWeight: "800" }}>VP</span>
        </div>

        {/* Right Column: Triage Engine */}
        <div className="beam-node node-triage" style={{ gridColumn: 3, gridRow: 2 }} title="Triage Engine">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
          </svg>
        </div>
      </div>
    </div>
  );
}
