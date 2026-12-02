"use client";

import React, { useState, useEffect, useRef } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  StageLogo,
  SearchIcon,
  MenuIcon,
  XIcon,
  ArrowRightIcon,
  ChevronDownIcon,
  UsersIcon,
  BuildingIcon,
  TicketIcon,
  HeartIcon,
  SparklesIcon,
} from "@/components/ui/Icons";
import { Badge } from "@/components/ui/Badge";
import { useStageStore } from "@/context/StageStoreContext";
import { GlobalSearchModal } from "@/components/ui/GlobalSearchModal";
import { RoleType } from "@/types";

interface NavbarProps {
  onOpenSettings?: (tab?: string) => void;
}

const ROLE_CONFIG: Record<
  string,
  { label: string; path: string; icon: React.ComponentType<{ size?: number; className?: string }> }
> = {
  performer: { label: "Performer", path: "/dashboard/performer", icon: UsersIcon },
  provider: { label: "Stage Provider", path: "/dashboard/provider", icon: BuildingIcon },
  audience: { label: "Audience", path: "/dashboard/audience", icon: TicketIcon },
  organiser: { label: "Cause Organiser", path: "/dashboard/organiser", icon: HeartIcon },
  admin: { label: "Platform Admin", path: "/dashboard/command", icon: SparklesIcon },
};

export function Navbar({ onOpenSettings }: NavbarProps) {
  const router = useRouter();
  const { currentUser, logout } = useStageStore();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);

  // Close account dropdown on click outside or Escape key
  useEffect(() => {
    if (!userMenuOpen) return;

    const handleClickOutside = (e: MouseEvent) => {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setUserMenuOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [userMenuOpen]);

  // Global search shortcut ⌘K
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setIsSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  // Header scroll appearance
  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 20);
    };
    window.addEventListener("scroll", handleScroll);
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  const navItems = [
    { label: "Discover", href: "#discover", active: true },
    { label: "Find a Stage", href: "#stages", active: false },
    { label: "Perform", href: "#performances", active: false },
    { label: "Causes", href: "#causes", active: false },
    { label: "Community", href: "#ecosystem", active: false },
  ];

  const handleLinkClick = (e: React.MouseEvent<HTMLAnchorElement>, href: string) => {
    if (href.startsWith("#")) {
      e.preventDefault();
      const el = document.querySelector(href);
      if (el) {
        el.scrollIntoView({ behavior: "smooth" });
      }
      setMobileMenuOpen(false);
    }
  };

  const roleInfo = (currentUser?.role && ROLE_CONFIG[currentUser.role]) || {
    label: "Patron",
    path: "/dashboard/audience",
    icon: TicketIcon,
  };
  const RoleIcon = roleInfo.icon;

  const handleEnterPlatform = () => {
    if (currentUser) {
      if (currentUser.role === "admin") {
        router.push("/dashboard/command");
      } else {
        router.push(`/dashboard/${currentUser.role}`);
      }
    } else {
      router.push("/login");
    }
  };

  const handleLogout = () => {
    setUserMenuOpen(false);
    setMobileMenuOpen(false);
    logout();
    router.push("/");
  };

  return (
    <header
      className={`sticky top-0 z-40 transition-all duration-200 ${
        scrolled
          ? "bg-[#FAFAF7]/90 backdrop-blur-md border-b border-[#E8E5DC] py-3.5 shadow-xs"
          : "bg-[#FAFAF7] border-b border-transparent py-5"
      }`}
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div
          className="flex flex-row flex-nowrap items-center justify-between gap-4 w-full"
          style={{ display: "flex", flexDirection: "row", flexWrap: "nowrap", alignItems: "center", justifyContent: "space-between" }}
        >
          {/* Brand Logo */}
          <Link
            href="/"
            className="flex items-center gap-2.5 group focus:outline-none shrink-0"
            aria-label="STAGE Home"
          >
            <div className="p-1.5 rounded-lg bg-[#F4F2EC] border border-[#E8E5DC] group-hover:border-[#C85A32] transition-colors">
              <StageLogo className="w-6 h-6 text-[#C85A32]" />
            </div>
            <div className="flex flex-col">
              <span className="font-editorial text-2xl font-bold tracking-tight text-[#191817] leading-none">
                STAGE
              </span>
              <span className="text-[10px] tracking-widest uppercase text-[#8E897F] font-medium hidden sm:inline-block mt-0.5">
                Where Talent Meets Purpose
              </span>
            </div>
          </Link>

          {/* Desktop Navigation */}
          <nav
            className="hidden lg:flex flex-row flex-nowrap items-center gap-6 shrink-0"
            style={{ display: "flex", flexDirection: "row", flexWrap: "nowrap", alignItems: "center" }}
            aria-label="Main Navigation"
          >
            {navItems.map((item) => (
              <a
                key={item.label}
                href={item.href}
                onClick={(e) => handleLinkClick(e, item.href)}
                className={`inline-flex items-center whitespace-nowrap shrink-0 px-3.5 py-1.5 text-sm font-medium transition-colors rounded-full ${
                  item.active
                    ? "text-[#191817] bg-[#F4F2EC]"
                    : "text-[#6B665E] hover:text-[#191817] hover:bg-[#F4F2EC]/60"
                }`}
                style={{ whiteSpace: "nowrap", display: "inline-flex", flexDirection: "row" }}
              >
                {item.label}
              </a>
            ))}
          </nav>

          {/* Desktop Actions */}
          <div
            className="hidden lg:flex flex-row flex-nowrap items-center gap-3 shrink-0"
            style={{ display: "flex", flexDirection: "row", flexWrap: "nowrap", alignItems: "center" }}
          >
            <button
              onClick={() => setIsSearchOpen(true)}
              type="button"
              aria-label="Search platform"
              title="Search platform (⌘K)"
              className="p-2 text-[#6B665E] hover:text-[#191817] bg-[#F4F2EC] hover:bg-[#ECEAE1] rounded-full border border-[#E8E5DC] flex items-center justify-center transition-colors shrink-0"
            >
              <SearchIcon size={16} />
            </button>

            {currentUser ? (
              <>
                <button
                  onClick={handleEnterPlatform}
                  type="button"
                  className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-white bg-[#191817] hover:bg-[#C85A32] rounded-full transition-all shadow-xs whitespace-nowrap shrink-0"
                  style={{ whiteSpace: "nowrap", display: "inline-flex", flexDirection: "row" }}
                >
                  <span className="whitespace-nowrap">Enter Platform</span>
                  <ArrowRightIcon size={14} className="shrink-0" />
                </button>

                {/* Authenticated User Account Menu Dropdown */}
                <div className="relative shrink-0" ref={userMenuRef}>
                  <button
                    type="button"
                    onClick={() => setUserMenuOpen((prev) => !prev)}
                    aria-label="User Account Menu"
                    aria-expanded={userMenuOpen}
                    aria-haspopup="true"
                    className="flex items-center gap-1 p-0.5 rounded-full bg-white border border-[#E8E5DC] hover:border-[#C85A32] transition-colors shadow-2xs shrink-0"
                  >
                    <div className="w-10 h-10 min-w-[40px] min-h-[40px] max-w-[40px] max-h-[40px] rounded-full overflow-hidden bg-[#F4F2EC] border border-[#E8E5DC] shrink-0 aspect-square flex items-center justify-center">
                      {currentUser?.avatarUrl ? (
                        <img
                          src={currentUser.avatarUrl}
                          alt={currentUser.name}
                          className="w-full h-full object-cover object-center rounded-full"
                          style={{
                            width: "40px",
                            height: "40px",
                            borderRadius: "50%",
                            objectFit: "cover",
                            objectPosition: "center",
                          }}
                        />
                      ) : (
                        <div className="w-full h-full flex items-center justify-center text-sm font-bold text-[#C85A32] rounded-full select-none">
                          {currentUser?.name?.charAt(0) || "U"}
                        </div>
                      )}
                    </div>
                    <ChevronDownIcon
                      size={12}
                      className={`text-[#8E897F] mr-1.5 transition-transform duration-150 ${
                        userMenuOpen ? "rotate-180" : ""
                      }`}
                    />
                  </button>

                  {/* Dropdown Menu */}
                  {userMenuOpen && (
                    <div className="absolute top-full mt-2 right-0 w-64 bg-white rounded-2xl border border-[#E8E5DC] shadow-xl p-3 z-50 animate-in fade-in slide-in-from-top-2">
                      <div className="pb-2.5 mb-2 border-b border-[#F4F2EC]">
                        <div className="text-xs font-bold text-[#191817] truncate">
                          {currentUser.name || "Anonymous Patron"}
                        </div>
                        <div className="text-[11px] text-[#6B665E] truncate">
                          {currentUser.email || "guest@stage.live"}
                        </div>
                        <div className="mt-1 flex items-center gap-1.5">
                          <Badge variant="terracotta" size="sm">
                            {roleInfo.label.toUpperCase()}
                          </Badge>
                          {currentUser.role === "admin" && (
                            <span className="text-[10px] font-mono text-[#854D0E] bg-[#FEF9C3] px-1.5 py-0.5 rounded">
                              ALL ROLES
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="space-y-1">
                        {/* 1. Settings */}
                        <button
                          type="button"
                          onClick={() => {
                            setUserMenuOpen(false);
                            onOpenSettings?.();
                          }}
                          className="w-full flex items-center gap-2 p-2 rounded-xl text-left text-xs text-[#191817] hover:bg-[#F4F2EC] transition-colors"
                        >
                          <svg className="w-3.5 h-3.5 text-[#6B665E]" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                          </svg>
                          <span>Settings</span>
                          <span className="text-[#8E897F] ml-auto">⚙</span>
                        </button>

                        {/* 2. Help & FAQ Centre */}
                        <Link
                          href="/help"
                          onClick={() => setUserMenuOpen(false)}
                          className="w-full flex items-center gap-2 p-2 rounded-xl text-left text-xs text-[#191817] hover:bg-[#F4F2EC] transition-colors"
                        >
                          <svg className="w-3.5 h-3.5 text-[#6B665E]" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M8.228 9c.549-1.165 2.03-2 3.772-2 2.21 0 4 1.343 4 3 0 1.4-1.278 2.575-3.006 2.907-.542.104-.994.54-.994 1.093m0 3h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                          </svg>
                          <span>Help & FAQ</span>
                          <span className="text-[#8E897F] ml-auto">?</span>
                        </Link>

                        {/* 3. Logout */}
                        <button
                          type="button"
                          onClick={handleLogout}
                          className="w-full flex items-center gap-2 p-2 rounded-xl text-left text-xs text-red-600 hover:bg-red-50 transition-colors pt-2 border-t border-[#F4F2EC]"
                        >
                          <span>Logout</span>
                          <span className="ml-auto text-xs">→</span>
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </>
            ) : (
              <>
                <button
                  onClick={handleEnterPlatform}
                  type="button"
                  className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-white bg-[#191817] hover:bg-[#C85A32] rounded-full transition-all shadow-xs whitespace-nowrap shrink-0"
                  style={{ whiteSpace: "nowrap", display: "inline-flex", flexDirection: "row" }}
                >
                  <span className="whitespace-nowrap">Enter Platform</span>
                  <ArrowRightIcon size={14} className="shrink-0" />
                </button>
                <Link
                  href="/login"
                  className="px-3.5 py-2 text-xs font-medium text-[#191817] hover:bg-[#F4F2EC] rounded-full border border-[#E8E5DC] transition-colors whitespace-nowrap shrink-0"
                >
                  Log In
                </Link>
              </>
            )}
          </div>

          {/* Mobile Hamburger Button */}
          <div className="flex items-center gap-2 lg:hidden">
            {currentUser ? (
              <button
                onClick={handleEnterPlatform}
                className="px-3 py-1.5 text-xs font-medium text-white bg-[#191817] rounded-full flex items-center gap-1.5"
              >
                <span>Workspace</span>
                <ArrowRightIcon size={12} />
              </button>
            ) : (
              <Link
                href="/login"
                className="px-3 py-1.5 text-xs font-medium text-white bg-[#191817] rounded-full"
              >
                Log In
              </Link>
            )}
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              type="button"
              className="p-2 rounded-lg text-[#191817] bg-[#F4F2EC] border border-[#E8E5DC] hover:bg-[#ECEAE1] transition-colors"
              aria-label="Toggle navigation menu"
              aria-expanded={mobileMenuOpen}
            >
              {mobileMenuOpen ? <XIcon size={20} /> : <MenuIcon size={20} />}
            </button>
          </div>
        </div>
      </div>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="lg:hidden fixed inset-x-0 top-[65px] bg-[#FAFAF7] border-b border-[#E8E5DC] shadow-xl px-6 py-6 transition-all animate-in fade-in slide-in-from-top-2">
          <nav className="flex flex-col space-y-2.5">
            {navItems.map((item) => (
              <a
                key={item.label}
                href={item.href}
                onClick={(e) => handleLinkClick(e, item.href)}
                className={`flex items-center justify-between px-4 py-2.5 rounded-xl text-base font-medium transition-colors ${
                  item.active
                    ? "bg-[#F4F2EC] text-[#191817]"
                    : "text-[#6B665E] hover:bg-[#F4F2EC] hover:text-[#191817]"
                }`}
              >
                <span>{item.label}</span>
              </a>
            ))}

            {currentUser ? (
              <div className="pt-4 border-t border-[#E8E5DC] flex flex-col gap-2.5">
                <div className="p-3 rounded-xl bg-[#F4F2EC] border border-[#E8E5DC] flex items-center gap-3">
                  <div className="w-10 h-10 min-w-[40px] min-h-[40px] max-w-[40px] max-h-[40px] rounded-full overflow-hidden bg-white border border-[#E8E5DC] shrink-0 aspect-square flex items-center justify-center">
                    {currentUser.avatarUrl ? (
                      <img
                        src={currentUser.avatarUrl}
                        alt={currentUser.name}
                        className="w-full h-full object-cover object-center rounded-full"
                        style={{
                          width: "40px",
                          height: "40px",
                          borderRadius: "50%",
                          objectFit: "cover",
                          objectPosition: "center",
                        }}
                      />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center text-sm font-bold text-[#C85A32] rounded-full select-none">
                        {currentUser.name?.charAt(0) || "U"}
                      </div>
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-semibold text-[#191817] truncate">
                      {currentUser.name}
                    </div>
                    <div className="text-xs text-[#6B665E] truncate">
                      {currentUser.email}
                    </div>
                  </div>
                  <Badge variant="terracotta" size="sm">
                    {roleInfo.label}
                  </Badge>
                </div>

                <button
                  onClick={() => {
                    setMobileMenuOpen(false);
                    handleEnterPlatform();
                  }}
                  className="w-full py-3 rounded-full text-center text-sm font-semibold bg-[#191817] text-[#FAFAF7] hover:bg-[#C85A32] transition-colors"
                >
                  Enter {roleInfo.label} Workspace →
                </button>

                <div className="grid grid-cols-2 gap-2">
                  <button
                    onClick={() => {
                      setMobileMenuOpen(false);
                      onOpenSettings?.("account");
                    }}
                    className="py-2.5 rounded-xl text-center text-xs font-medium bg-white text-[#191817] border border-[#E8E5DC]"
                  >
                    Profile
                  </button>
                  <button
                    onClick={() => {
                      setMobileMenuOpen(false);
                      onOpenSettings?.();
                    }}
                    className="py-2.5 rounded-xl text-center text-xs font-medium bg-white text-[#191817] border border-[#E8E5DC]"
                  >
                    Settings
                  </button>
                </div>

                <Link
                  href="/help"
                  onClick={() => setMobileMenuOpen(false)}
                  className="block py-2.5 rounded-xl text-center text-xs font-medium bg-[#F4F2EC] text-[#191817] border border-[#E8E5DC]"
                >
                  Help & FAQ Centre
                </Link>

                <button
                  onClick={handleLogout}
                  className="w-full py-2.5 rounded-xl text-center text-xs font-medium text-red-600 bg-red-50 border border-red-200 mt-1"
                >
                  Logout
                </button>
              </div>
            ) : (
              <div className="pt-4 border-t border-[#E8E5DC] flex flex-col gap-2.5">
                <button
                  onClick={() => {
                    setMobileMenuOpen(false);
                    onOpenSettings?.();
                  }}
                  className="w-full py-2.5 rounded-full text-center text-sm font-medium bg-[#F4F2EC] text-[#191817] border border-[#E8E5DC]"
                >
                  Settings
                </button>
                <Link
                  href="/login"
                  onClick={() => setMobileMenuOpen(false)}
                  className="w-full py-2.5 rounded-full text-center text-sm font-medium bg-white text-[#191817] border border-[#E8E5DC]"
                >
                  Log In
                </Link>
                <button
                  onClick={() => {
                    setMobileMenuOpen(false);
                    handleEnterPlatform();
                  }}
                  className="w-full py-3 rounded-full text-center text-sm font-medium bg-[#191817] text-[#FAFAF7]"
                >
                  Enter Platform →
                </button>
              </div>
            )}
          </nav>
        </div>
      )}

      {/* Global Search Modal */}
      <GlobalSearchModal
        isOpen={isSearchOpen}
        onClose={() => setIsSearchOpen(false)}
      />
    </header>
  );
}
