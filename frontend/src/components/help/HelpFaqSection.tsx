"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import {
  SearchIcon,
  SparklesIcon,
  ShieldCheckIcon,
  ChevronRightIcon,
  HelpCircleIcon,
  CheckCircleIcon,
} from "@/components/ui/Icons";
import { FaqItem, HelpAgentResponse } from "@/types";
import { api } from "@/services/api";

const FAQ_CATEGORIES = [
  "All",
  "Getting Started",
  "Account and Authentication",
  "Commercial Events (Model 1)",
  "Open Talent Events (Model 2)",
  "Civic & Cause Events (Model 3)",
  "Event Discovery & Passes",
  "Digital Pass & QR Verification",
  "Financial Settlements & Ledger",
  "Performers & Pitches",
  "Venue Providers & MCP",
  "Organisers & Campaigns",
  "Social Causes & Impact",
  "Audit & Change History",
  "AI Services & Agents",
  "Unified Context Gateway (UCG)",
  "Platform Security & Access",
  "Troubleshooting & Support",
];

interface HelpFaqSectionProps {
  currentRole?: string;
  initialCategory?: string;
}

export function HelpFaqSection({
  currentRole,
  initialCategory = "All",
}: HelpFaqSectionProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState(initialCategory);
  const [faqs, setFaqs] = useState<FaqItem[]>([]);
  const [loadingFaqs, setLoadingFaqs] = useState(true);
  const [expandedFaqId, setExpandedFaqId] = useState<string | null>(null);

  // Help Agent
  const [agentQuestion, setAgentQuestion] = useState("");
  const [agentLoading, setAgentLoading] = useState(false);
  const [agentResponse, setAgentResponse] = useState<HelpAgentResponse | null>(null);
  const [agentError, setAgentError] = useState<string | null>(null);

  // Fetch FAQs
  useEffect(() => {
    let isCancelled = false;
    setLoadingFaqs(true);

    const categoryParam = selectedCategory === "All" ? undefined : selectedCategory;
    api
      .getFaqs(searchQuery || undefined, categoryParam, currentRole)
      .then((items) => {
        if (!isCancelled) {
          setFaqs(items);
        }
      })
      .catch((err) => {
        console.error("Failed to load FAQs:", err);
      })
      .finally(() => {
        if (!isCancelled) {
          setLoadingFaqs(false);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [searchQuery, selectedCategory, currentRole]);

  const handleAskAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!agentQuestion.trim() || agentLoading) return;

    setAgentLoading(true);
    setAgentError(null);
    try {
      const res = await api.askHelpAgent(agentQuestion.trim(), currentRole);
      setAgentResponse(res);
    } catch (err: any) {
      setAgentError(err.message || "Failed to query the STAGE Help Agent.");
    } finally {
      setAgentLoading(false);
    }
  };

  return (
    <div className="space-y-8">
      {/* Ask STAGE Grounded Help Agent */}
      <div className="p-6 bg-gradient-to-br from-amber-500/10 via-amber-500/5 to-transparent border border-amber-500/20 rounded-2xl relative overflow-hidden">
        <div className="flex items-center gap-2 mb-2">
          <SparklesIcon className="w-5 h-5 text-amber-400" />
          <h3 className="text-base font-bold text-white">Ask STAGE Help Agent</h3>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-400/20 text-amber-300 border border-amber-400/30 font-semibold uppercase">
            FAQ-Grounded
          </span>
        </div>
        <p className="text-xs text-white/60 mb-4 max-w-xl">
          Get direct, strictly grounded answers based on STAGE platform architecture and verified operational procedures.
        </p>

        <form onSubmit={handleAskAgent} className="flex gap-2">
          <input
            type="text"
            value={agentQuestion}
            onChange={(e) => setAgentQuestion(e.target.value)}
            placeholder="e.g., How does Model 1 financial allocation work? or How do I scan digital passes?"
            className="flex-1 px-4 py-2.5 bg-black/40 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
          />
          <button
            type="submit"
            disabled={agentLoading || !agentQuestion.trim()}
            className="px-5 py-2.5 bg-amber-500 hover:bg-amber-400 text-black font-semibold text-sm rounded-xl transition-all shadow-lg shadow-amber-500/20 disabled:opacity-50 flex items-center gap-1.5"
          >
            {agentLoading ? (
              <span>Consulting...</span>
            ) : (
              <>
                <span>Ask Agent</span>
                <ChevronRightIcon className="w-4 h-4" />
              </>
            )}
          </button>
        </form>

        {agentError && (
          <div className="mt-3 p-3 bg-red-500/10 border border-red-500/20 rounded-xl text-red-400 text-xs">
            {agentError}
          </div>
        )}

        {agentResponse && (
          <div className="mt-4 p-4 bg-[#14151D] border border-amber-500/30 rounded-xl space-y-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-amber-400 flex items-center gap-1.5">
                <CheckCircleIcon className="w-4 h-4 text-emerald-400" />
                {agentResponse.source === "verified_faq"
                  ? "Verified Grounded Answer"
                  : "Architectural Guidance"}
              </span>
              {agentResponse.category && (
                <span className="text-[10px] text-white/50 font-mono">
                  {agentResponse.category}
                </span>
              )}
            </div>

            <p className="text-sm text-white/90 leading-relaxed">
              {agentResponse.answer}
            </p>

            {agentResponse.steps && agentResponse.steps.length > 0 && (
              <div className="space-y-1.5 pt-2 border-t border-white/10">
                <div className="text-[11px] font-semibold text-white/60 uppercase tracking-wider">
                  Recommended Workflow Steps:
                </div>
                <ol className="list-decimal list-inside text-xs text-white/80 space-y-1">
                  {agentResponse.steps.map((st, i) => (
                    <li key={i}>{st}</li>
                  ))}
                </ol>
              </div>
            )}

            {agentResponse.links && agentResponse.links.length > 0 && (
              <div className="flex flex-wrap gap-2 pt-2 border-t border-white/10">
                {agentResponse.links.map((ln, idx) => (
                  <Link
                    key={idx}
                    href={ln.url}
                    className="inline-flex items-center gap-1 text-xs text-amber-400 hover:text-amber-300 font-mono underline decoration-amber-400/40"
                  >
                    <span>&rarr; {ln.label}</span>
                  </Link>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Search & Categories */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between">
          <div className="relative flex-1">
            <SearchIcon className="w-4 h-4 text-white/40 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search verified FAQs, topics, or features..."
              className="w-full pl-10 pr-4 py-2.5 bg-white/5 border border-white/10 rounded-xl text-white text-sm focus:outline-none focus:border-amber-400/50"
            />
          </div>
          {currentRole && (
            <span className="text-xs text-white/40 font-mono self-center">
              Scoped Persona: <strong className="text-white capitalize">{currentRole}</strong>
            </span>
          )}
        </div>

        {/* Category Filter Pills */}
        <div className="flex gap-1.5 overflow-x-auto pb-2 scrollbar-none text-xs">
          {FAQ_CATEGORIES.map((cat) => (
            <button
              key={cat}
              onClick={() => setSelectedCategory(cat)}
              className={`px-3 py-1.5 rounded-lg whitespace-nowrap transition-all font-medium ${
                selectedCategory === cat
                  ? "bg-amber-400/20 text-amber-300 border border-amber-400/40"
                  : "bg-white/5 text-white/60 hover:text-white hover:bg-white/10 border border-white/5"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {/* FAQ Accordion List */}
      <div className="space-y-3">
        {loadingFaqs ? (
          <div className="text-center py-12 text-white/40 text-sm">
            Loading knowledge base entries...
          </div>
        ) : faqs.length === 0 ? (
          <div className="text-center py-12 bg-white/[0.01] border border-white/5 rounded-2xl">
            <HelpCircleIcon className="w-8 h-8 text-white/20 mx-auto mb-2" />
            <p className="text-sm text-white/50">No verified FAQs match your search criteria.</p>
            <p className="text-xs text-white/30 mt-1">
              Try a different keyword or use the STAGE Help Agent above.
            </p>
          </div>
        ) : (
          faqs.map((faq) => {
            const isExpanded = expandedFaqId === faq.id;
            return (
              <div
                key={faq.id}
                className="bg-[#12131A] border border-white/10 hover:border-white/20 rounded-xl transition-all overflow-hidden"
              >
                <button
                  type="button"
                  onClick={() => setExpandedFaqId(isExpanded ? null : faq.id)}
                  className="w-full p-4 text-left flex items-start justify-between gap-4 transition-colors hover:bg-white/[0.02]"
                >
                  <div className="space-y-1 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white/5 text-white/50 border border-white/10 uppercase">
                        {faq.category}
                      </span>
                      {faq.roles && faq.roles.length > 0 && !faq.roles.includes("all") && (
                        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-amber-400/10 text-amber-300 border border-amber-400/20 uppercase">
                          {faq.roles.join(", ")}
                        </span>
                      )}
                    </div>
                    <h4 className="text-sm font-semibold text-white/90">
                      {faq.question}
                    </h4>
                  </div>
                  <ChevronRightIcon
                    className={`w-4 h-4 text-white/40 transition-transform mt-1 shrink-0 ${
                      isExpanded ? "rotate-90 text-amber-400" : ""
                    }`}
                  />
                </button>

                {isExpanded && (
                  <div className="px-4 pb-4 pt-1 border-t border-white/5 space-y-3 bg-white/[0.01]">
                    <p className="text-sm text-white/80 leading-relaxed">
                      {faq.answer}
                    </p>

                    {faq.steps && faq.steps.length > 0 && (
                      <div className="space-y-1.5 pt-2">
                        <div className="text-[11px] font-semibold text-white/50 uppercase tracking-wider">
                          Step-by-Step Procedure:
                        </div>
                        <ol className="list-decimal list-inside text-xs text-white/70 space-y-1 pl-1">
                          {faq.steps.map((step, idx) => (
                            <li key={idx}>{step}</li>
                          ))}
                        </ol>
                      </div>
                    )}

                    {faq.links && faq.links.length > 0 && (
                      <div className="flex flex-wrap gap-2 pt-2 border-t border-white/5">
                        {faq.links.map((link, idx) => (
                          <Link
                            key={idx}
                            href={link.url}
                            className="inline-flex items-center gap-1 text-xs text-amber-400 hover:text-amber-300 font-mono underline decoration-amber-400/40"
                          >
                            <span>&rarr; {link.label}</span>
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
