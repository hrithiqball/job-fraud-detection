import { ClerkProvider, Show, SignInButton, SignUpButton, UserButton } from "@clerk/react";
import { Briefcase, ChartColumn, History as HistoryIcon, ScanSearch, ShieldCheck } from "lucide-react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Navigate, NavLink, Route, Routes } from "react-router";
import Admin from "./pages/Admin";
import Analyse from "./pages/Analyse";
import History from "./pages/History";
import Jobs from "./pages/Jobs";
import Performance from "./pages/Performance";
import "./styles.css";

const PUBLISHABLE_KEY = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY as string | undefined;

function Header() {
  return (
    <header>
      <div className="bar">
        <Link to="/" className="brand">
          <ShieldCheck size={22} aria-hidden="true" />
          Fraudulent Job Postings Detection System
        </Link>
        <nav aria-label="Pages">
          <NavLink to="/jobs"><Briefcase size={16} aria-hidden="true" />Job Applications</NavLink>
          <NavLink to="/analyse"><ScanSearch size={16} aria-hidden="true" />Analyse</NavLink>
          <NavLink to="/history"><HistoryIcon size={16} aria-hidden="true" />History</NavLink>
          <NavLink to="/performance"><ChartColumn size={16} aria-hidden="true" />Model</NavLink>
        </nav>
        <div className="account">
          <Show when="signed-out">
            <SignInButton mode="modal">
              <button className="plain">Sign in</button>
            </SignInButton>
            <SignUpButton mode="modal">
              <button className="primary">Sign up</button>
            </SignUpButton>
          </Show>
          <Show when="signed-in">
            <UserButton />
          </Show>
        </div>
      </div>
    </header>
  );
}

function Footer() {
  return (
    <footer>
      A student research prototype trained on job ads from 2012 to 2014 (EMSCAD). It can be wrong, so always check an
      employer yourself. <Link to="/admin">Admin</Link>
    </footer>
  );
}

/** Pages that read or write the user's own data. */
function SignedIn({ children }: { children: React.ReactNode }) {
  return (
    <>
      <Show when="signed-in">{children}</Show>
      <Show when="signed-out">
        <main>
          <div className="card hero">
            <h1>Find jobs, and spot the scams</h1>
            <p className="sub">
              Browse job postings, check any posting for signs of fraud, and report the suspicious ones. Sign in so your
              analyses and applications are kept to your account.
            </p>
            <div className="actions start">
              <SignUpButton mode="modal">
                <button className="primary">Create an account</button>
              </SignUpButton>
              <SignInButton mode="modal">
                <button className="plain">Sign in</button>
              </SignInButton>
            </div>
          </div>
        </main>
      </Show>
    </>
  );
}

function UserApp() {
  if (!PUBLISHABLE_KEY)
    return (
      <main>
        <div className="card">
          <h1>Sign-in isn't set up yet</h1>
          <p className="sub">
            Add <code>VITE_CLERK_PUBLISHABLE_KEY</code> to <code>web/.env.local</code> and rebuild. See the README.
          </p>
        </div>
      </main>
    );
  return (
    <ClerkProvider publishableKey={PUBLISHABLE_KEY} afterSignOutUrl="/">
      <Header />
      <Routes>
        <Route path="/" element={<Navigate to="/jobs" replace />} />
        <Route path="/jobs/:id?" element={<SignedIn><Jobs /></SignedIn>} />
        <Route path="/analyse" element={<SignedIn><Analyse /></SignedIn>} />
        <Route path="/history" element={<SignedIn><History /></SignedIn>} />
        <Route path="/performance" element={<Performance />} />
        <Route path="*" element={<main><h1>Page not found</h1><Link to="/jobs">Go to jobs</Link></main>} />
      </Routes>
      <Footer />
    </ClerkProvider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/admin" element={<Admin />} />
        <Route path="*" element={<UserApp />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
