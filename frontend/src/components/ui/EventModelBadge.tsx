"use client";

import React, { useRef, useState, useEffect } from "react";

export type EventModelType = "model_1_commercial" | "model_2_open_talent" | "model_3_cause_driven";

interface EventModelBadgeProps {
  model?: EventModelType | string;
  className?: string;
}

export function EventModelBadge({ model, className = "" }: EventModelBadgeProps) {
  // Normalize model string
  const normalizedModel: EventModelType =
    model === "model_2_open_talent"
      ? "model_2_open_talent"
      : model === "model_3_cause_driven"
      ? "model_3_cause_driven"
      : "model_1_commercial";

  const config: Record<
    EventModelType,
    { label: string; bg: string; text: string; border: string }
  > = {
    model_1_commercial: {
      label: "MODEL 1: ESTABLISHED / FUNDRAISING",
      bg: "bg-[#FBF0EB]",
      text: "text-[#C85A32]",
      border: "border-[#F5DACD]",
    },
    model_2_open_talent: {
      label: "MODEL 2: OPEN TALENT",
      bg: "bg-[#191817]",
      text: "text-[#FAFAF7]",
      border: "border-[#191817]",
    },
    model_3_cause_driven: {
      label: "MODEL 3: CIVIC / CAUSE",
      bg: "bg-[#EDF5ED]",
      text: "text-[#2D6638]",
      border: "border-[#CFE4CF]",
    },
  };

  const current = config[normalizedModel];

  // MP3-Player Ticker state & refs
  const containerRef = useRef<HTMLDivElement>(null);
  const textRef = useRef<HTMLSpanElement>(null);
  const [overflowDistance, setOverflowDistance] = useState<number>(0);
  const [isHovered, setIsHovered] = useState<boolean>(false);
  const [prefersReducedMotion, setPrefersReducedMotion] = useState<boolean>(false);

  useEffect(() => {
    // Check reduced motion preference
    if (typeof window !== "undefined") {
      const mediaQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
      setPrefersReducedMotion(mediaQuery.matches);
      const listener = (e: MediaQueryListEvent) => setPrefersReducedMotion(e.matches);
      mediaQuery.addEventListener("change", listener);
      return () => mediaQuery.removeEventListener("change", listener);
    }
  }, []);

  useEffect(() => {
    // Measure overflow
    const measure = () => {
      if (containerRef.current && textRef.current) {
        const cWidth = containerRef.current.clientWidth;
        const sWidth = textRef.current.scrollWidth;
        const diff = sWidth - cWidth;
        setOverflowDistance(diff > 3 ? diff + 6 : 0);
      }
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [current.label]);

  const hasOverflow = overflowDistance > 0 && !prefersReducedMotion;
  // Compute animation duration dynamically proportional to overflow distance (smooth LED ticker pace)
  const duration = Math.max(2.5, Math.min(6, overflowDistance / 28));

  return (
    <div
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
      onTouchStart={() => setIsHovered((prev) => !prev)}
      className={`inline-flex items-center justify-center h-6 min-w-[140px] max-w-[155px] px-3 rounded-full border text-[10px] font-mono font-semibold tracking-wider uppercase transition-colors shrink-0 whitespace-nowrap select-none overflow-hidden ${current.bg} ${current.text} ${current.border} ${className}`}
      title={current.label}
    >
      <div
        ref={containerRef}
        className="w-full h-full overflow-hidden flex items-center relative"
      >
        <span
          ref={textRef}
          className="whitespace-nowrap inline-block transition-transform will-change-transform"
          style={{
            transform: hasOverflow && isHovered ? `translateX(-${overflowDistance}px)` : "translateX(0px)",
            transitionDuration: hasOverflow && isHovered ? `${duration}s` : "0.35s",
            transitionTimingFunction: "ease-in-out",
          }}
        >
          {current.label}
        </span>
      </div>
    </div>
  );
}
