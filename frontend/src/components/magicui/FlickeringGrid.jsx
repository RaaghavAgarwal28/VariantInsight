import React, { useEffect, useRef } from "react";

export function FlickeringGrid({
  squareSize = 4,
  gridGap = 6,
  color = "#38bdf8",
  maxOpacity = 0.3,
  flickerChance = 0.05,
  className = "",
}) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animationFrameId;
    let width = 0;
    let height = 0;
    let cols = 0;
    let rows = 0;
    let squares = [];

    // Parse hex or rgb color to rgb channels
    const getRGBChannels = (colorStr) => {
      // Default fallback
      let r = 56, g = 189, b = 248; 
      if (colorStr.startsWith("#")) {
        const hex = colorStr.replace("#", "");
        if (hex.length === 3) {
          r = parseInt(hex[0] + hex[0], 16);
          g = parseInt(hex[1] + hex[1], 16);
          b = parseInt(hex[2] + hex[2], 16);
        } else if (hex.length === 6) {
          r = parseInt(hex.slice(0, 2), 16);
          g = parseInt(hex.slice(2, 4), 16);
          b = parseInt(hex.slice(4, 6), 16);
        }
      } else if (colorStr.startsWith("rgb")) {
        const matches = colorStr.match(/\d+/g);
        if (matches && matches.length >= 3) {
          r = parseInt(matches[0]);
          g = parseInt(matches[1]);
          b = parseInt(matches[2]);
        }
      }
      return { r, g, b };
    };

    const rgb = getRGBChannels(color);

    const resizeCanvas = () => {
      const parent = canvas.parentElement;
      if (!parent) return;

      width = parent.clientWidth;
      height = parent.clientHeight;

      // Account for device pixel ratio for sharp rendering
      const dpr = window.devicePixelRatio || 1;
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.scale(dpr, dpr);

      cols = Math.floor(width / (squareSize + gridGap));
      rows = Math.floor(height / (squareSize + gridGap));

      // Initialize square states
      squares = [];
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          squares.push({
            x: c * (squareSize + gridGap),
            y: r * (squareSize + gridGap),
            opacity: Math.random() * maxOpacity,
            targetOpacity: Math.random() * maxOpacity,
            speed: 0.005 + Math.random() * 0.015,
          });
        }
      }
    };

    resizeCanvas();
    window.addEventListener("resize", resizeCanvas);

    const animate = () => {
      ctx.clearRect(0, 0, width, height);

      squares.forEach((sq) => {
        // Linear interpolation towards target opacity
        if (Math.abs(sq.opacity - sq.targetOpacity) < 0.01) {
          if (Math.random() < flickerChance) {
            sq.targetOpacity = Math.random() * maxOpacity;
            sq.speed = 0.005 + Math.random() * 0.02;
          }
        } else {
          sq.opacity += (sq.targetOpacity - sq.opacity) * sq.speed;
        }

        ctx.fillStyle = `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${sq.opacity})`;
        ctx.fillRect(sq.x, sq.y, squareSize, squareSize);
      });

      animationFrameId = requestAnimationFrame(animate);
    };

    animate();

    return () => {
      cancelAnimationFrame(animationFrameId);
      window.removeEventListener("resize", resizeCanvas);
    };
  }, [squareSize, gridGap, color, maxOpacity, flickerChance]);

  return (
    <canvas
      ref={canvasRef}
      className={className}
      style={{ display: "block", pointerEvents: "none" }}
    />
  );
}
