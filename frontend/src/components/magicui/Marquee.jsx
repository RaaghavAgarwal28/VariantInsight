import React from "react";

export function Marquee({
  className = "",
  reverse = false,
  pauseOnHover = false,
  vertical = false,
  children,
  ...props
}) {
  return (
    <div
      className={`marquee-container ${vertical ? "marquee-vertical" : "marquee-horizontal"} ${
        pauseOnHover ? "pause-on-hover" : ""
      } ${className}`}
      {...props}
    >
      <div className={`marquee-content ${reverse ? "reverse" : ""}`}>
        {React.Children.map(children, (child) => child)}
        {React.Children.map(children, (child) => child)}
      </div>
    </div>
  );
}
