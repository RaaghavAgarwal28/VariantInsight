import React, { useState } from "react";

export function BentoGrid({ className = "", children, ...props }) {
  return (
    <div className={`bento-grid-container ${className}`} {...props}>
      {children}
    </div>
  );
}

export function BentoCard({
  name,
  className = "",
  background,
  Icon,
  description,
  href = "#",
  cta = "Explore",
  ...props
}) {
  const [coords, setCoords] = useState({ x: 0, y: 0 });

  const handleMouseMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    setCoords({ x, y });
  };

  return (
    <div
      className={`bento-card glass-card ${className}`}
      onMouseMove={handleMouseMove}
      style={{
        "--mouse-x": `${coords.x}px`,
        "--mouse-y": `${coords.y}px`,
      }}
      {...props}
    >
      {/* Background visual slot */}
      {background && <div className="bento-bg-layer">{background}</div>}

      {/* Grid overlay glow */}
      <div className="bento-glow-overlay"></div>

      {/* Info card layout */}
      <div className="bento-content-layer">
        {Icon && (
          <div className="bento-icon-wrapper">
            <Icon size={22} className="bento-icon" />
          </div>
        )}
        <div className="bento-info">
          <h3 className="bento-title">{name}</h3>
          <p className="bento-desc">{description}</p>
        </div>
        
        {href && (
          <a href={href} className="bento-cta">
            {cta} 
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ transition: 'transform 0.2s' }}>
              <line x1="5" y1="12" x2="19" y2="12" />
              <polyline points="12 5 19 12 12 19" />
            </svg>
          </a>
        )}
      </div>
    </div>
  );
}
