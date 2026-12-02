"use client";

import React from "react";
import { EventModelBadge, EventModelType } from "./EventModelBadge";

interface EventCardHeaderProps {
  model?: EventModelType | string;
  priceLabel?: string;
  ticketingType?: "paid_pass" | "free_rsvp" | "open_walkin" | string;
  ticketPrice?: number;
  className?: string;
}

export function EventCardHeader({
  model,
  priceLabel,
  ticketingType,
  ticketPrice,
  className = "",
}: EventCardHeaderProps) {
  // Determine formatted display price
  let displayPrice = priceLabel || "";
  if (!displayPrice) {
    if (ticketingType === "paid_pass") {
      displayPrice = ticketPrice ? `₹${ticketPrice.toLocaleString()}` : "Paid Pass";
    } else if (ticketingType === "free_rsvp") {
      displayPrice = "Free Entry / RSVP Required";
    } else if (ticketingType === "open_walkin") {
      displayPrice = "Free Entry · Voluntary Contributions";
    } else {
      displayPrice = "Free Entry";
    }
  }

  return (
    <div className={`flex items-center justify-between gap-3 w-full pb-2 ${className}`}>
      {/* Model Badge strictly left-aligned */}
      <div className="flex items-center shrink-0">
        <EventModelBadge model={model} />
      </div>

      {/* Price / Entry Info strictly right-aligned, vertically centered */}
      <div className="flex items-center justify-end text-right ml-auto shrink-0 min-w-0">
        <span
          className="font-mono text-xs font-semibold text-[#191817] whitespace-nowrap truncate max-w-[200px]"
          title={displayPrice}
        >
          {displayPrice}
        </span>
      </div>
    </div>
  );
}
