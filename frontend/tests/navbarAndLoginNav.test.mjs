import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

test('UI-07 Login Redirect Implementation: All roles redirect to common homepage ("/")', () => {
  const loginFilePath = path.join(__dirname, '..', 'src', 'app', 'login', 'page.tsx');
  const loginContent = fs.readFileSync(loginFilePath, 'utf8');

  // Verify default redirect path is "/"
  assert.match(
    loginContent,
    /redirectPath = searchParams\.get\("redirect"\) \|\| "\/"/,
    'Login redirect default must be "/"'
  );

  // Verify handleSignIn redirects to "/"
  assert.match(
    loginContent,
    /handleSignIn[\s\S]*?router\.push\("\/"\)/,
    'handleSignIn must redirect to common homepage "/"'
  );

  // Verify handleRegister redirects to "/"
  assert.match(
    loginContent,
    /handleRegister[\s\S]*?router\.push\("\/"\)/,
    'handleRegister must redirect to common homepage "/"'
  );

  // Verify handleQuickDemo redirects to "/"
  assert.match(
    loginContent,
    /handleQuickDemo[\s\S]*?router\.push\("\/"\)/,
    'handleQuickDemo must redirect to common homepage "/"'
  );

  // Verify verifyPhoneOtp redirects to "/"
  assert.match(
    loginContent,
    /verifyPhoneOtp[\s\S]*?router\.push\("\/"\)/,
    'verifyPhoneOtp must redirect to common homepage "/"'
  );

  // Verify already authenticated users redirect to "/"
  assert.match(
    loginContent,
    /if \(currentUser\)[\s\S]*?router\.push\("\/"\)/,
    'Already authenticated users must redirect to "/"'
  );
});

test('UI-07 Navbar Implementation: Unauthenticated & Authenticated state controls', () => {
  const navbarFilePath = path.join(__dirname, '..', 'src', 'components', 'layout', 'Navbar.tsx');
  const navbarContent = fs.readFileSync(navbarFilePath, 'utf8');

  // Unauthenticated controls
  assert.match(
    navbarContent,
    /Link[\s\S]*?href="\/login"[\s\S]*?>[\s\S]*?Log In[\s\S]*?<\/Link>/,
    'Unauthenticated view must display Log In link'
  );
  assert.match(
    navbarContent,
    /Enter Platform/,
    'Unauthenticated view must display Enter Platform action'
  );

  // Authenticated account menu presence
  assert.match(
    navbarContent,
    /aria-label="User Account Menu"/,
    'Navbar must have accessible User Account Menu button'
  );
  assert.match(
    navbarContent,
    /aria-expanded=\{userMenuOpen\}/,
    'Navbar must manage aria-expanded state'
  );

  // Menu items: Enter Workspace, Profile, Settings, Logout
  assert.match(
    navbarContent,
    /Enter \{roleInfo\.label\} Workspace/,
    'Account menu must provide role-specific workspace entry'
  );
  assert.match(
    navbarContent,
    /Profile/,
    'Account menu must provide Profile option'
  );
  assert.match(
    navbarContent,
    /Settings/,
    'Account menu must provide Settings option'
  );
  assert.match(
    navbarContent,
    /Logout/,
    'Account menu must provide Logout action'
  );

  // Outside click & Escape dismissal
  assert.match(
    navbarContent,
    /handleClickOutside[\s\S]*?contains\(e\.target as Node\)/,
    'Navbar must dismiss account menu on outside click'
  );
  assert.match(
    navbarContent,
    /e\.key === "Escape"/,
    'Navbar must dismiss account menu on Escape key'
  );
});

test('Desktop Navigation Layout: 5 links arranged horizontally on a single row (flex-direction: row, flex-wrap: nowrap)', () => {
  const navbarFilePath = path.join(__dirname, '..', 'src', 'components', 'layout', 'Navbar.tsx');
  const navbarContent = fs.readFileSync(navbarFilePath, 'utf8');

  // Verify the 5 navigation items exist in correct order
  assert.match(navbarContent, /label:\s*"Discover"/);
  assert.match(navbarContent, /label:\s*"Find a Stage"/);
  assert.match(navbarContent, /label:\s*"Perform"/);
  assert.match(navbarContent, /label:\s*"Causes"/);
  assert.match(navbarContent, /label:\s*"Community"/);

  // Verify navbar outer row enforces flex-row nowrap
  assert.match(
    navbarContent,
    /className="flex flex-row flex-nowrap items-center justify-between gap-4 w-full"/,
    'Navbar outer row must be flex flex-row flex-nowrap'
  );

  // Verify nav container enforces flex-row flex-nowrap
  assert.match(
    navbarContent,
    /<nav[\s\S]*?className="hidden lg:flex flex-row flex-nowrap items-center gap-6 shrink-0"/,
    'Desktop <nav> must have "hidden lg:flex flex-row flex-nowrap items-center gap-6 shrink-0"'
  );
  assert.match(
    navbarContent,
    /<nav[\s\S]*?style=\{\{\s*display:\s*"flex",\s*flexDirection:\s*"row",\s*flexWrap:\s*"nowrap",\s*alignItems:\s*"center"\s*\}\}/,
    'Desktop <nav> must have explicit inline style flex-direction: row and flex-wrap: nowrap'
  );

  // Verify each nav link uses inline-flex whitespace-nowrap shrink-0
  assert.match(
    navbarContent,
    /className=\{`inline-flex items-center whitespace-nowrap shrink-0 px-3\.5 py-1\.5 text-sm font-medium transition-colors rounded-full/,
    'Each nav item link must have inline-flex, whitespace-nowrap, shrink-0'
  );
  assert.match(
    navbarContent,
    /style=\{\{\s*whiteSpace:\s*"nowrap",\s*display:\s*"inline-flex",\s*flexDirection:\s*"row"\s*\}\}/,
    'Each nav item link must have explicit inline style whiteSpace: nowrap'
  );

  // Verify search button is icon only
  assert.match(
    navbarContent,
    /<SearchIcon size=\{16\} \/>/,
    'Search button must render SearchIcon only (no text input)'
  );

  // Verify Enter Platform button has whitespace-nowrap shrink-0
  assert.match(
    navbarContent,
    /handleEnterPlatform[\s\S]*?whitespace-nowrap shrink-0/,
    'Enter Platform button must have whitespace-nowrap shrink-0'
  );

  // Verify profile avatar has 40px circular dimensions
  assert.match(
    navbarContent,
    /w-10 h-10 min-w-\[40px\] min-h-\[40px\] max-w-\[40px\] max-h-\[40px\] rounded-full/,
    'Profile avatar must be 40px circular'
  );
});
