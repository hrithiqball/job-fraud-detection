import { Check, CircleAlert, CircleX, Eye, EyeOff, Flag, Inbox, LogOut, RotateCcw, ShieldCheck, User } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { adminApi, adminToken, ApiError, formatDate, pct, type Risk } from "../api";
import { RiskBadge } from "../components/Result";

type Status = "open" | "confirmed" | "dismissed";
interface Report {
  id: number;
  user_id: string;
  reporter_email: string;
  reason: string;
  details: string;
  status: Status;
  created_at: string;
  analysis_id: number;
  job_id: number | null;
  title: string;
  company: string;
  posting: Record<string, string | boolean>;
  fraud_probability: number;
  risk_category: Risk;
  location: string | null;
  label: "fraudulent" | "legitimate" | null;
  times_reported: number;
}

const REASONS: Record<string, string> = {
  fake_company: "Company looks fake",
  asks_for_money: "Asks for money or bank details",
  personal_details: "Asks for ID or personal details",
  too_good: "Too good to be true",
  other: "Something else",
};
const TILE_ICONS: Record<string, React.ReactNode> = {
  all: <Inbox size={18} aria-hidden="true" />,
  open: <Flag size={18} aria-hidden="true" />,
  confirmed: <CircleAlert size={18} aria-hidden="true" />,
  dismissed: <Check size={18} aria-hidden="true" />,
};
const STATUS: Record<Status, string> = { open: "Open", confirmed: "Confirmed fraud", dismissed: "Dismissed" };

export default function Admin() {
  const [signedIn, setSignedIn] = useState(!!adminToken.get());
  return (
    <>
      <header>
        <div className="bar">
          <Link to="/" className="brand"><ShieldCheck size={22} aria-hidden="true" />Fraudulent Job Postings Detection System</Link>
          <span className="tag">Admin</span>
          {signedIn && (
            <button
              className="plain"
              onClick={async () => {
                await adminApi("/api/admin/logout", { method: "POST" }).catch(() => {});
                adminToken.clear();
                setSignedIn(false);
              }}
            >
              <LogOut size={16} aria-hidden="true" />
              Sign out
            </button>
          )}
        </div>
      </header>
      {signedIn ? <Reports onExpired={() => { adminToken.clear(); setSignedIn(false); }} /> : <Login onDone={() => setSignedIn(true)} />}
    </>
  );
}

function Login({ onDone }: { onDone: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await adminApi<{ token: string }>("/api/admin/login", { method: "POST", body: JSON.stringify({ email, password }) });
      adminToken.set(r.token);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <form className="card narrow" onSubmit={submit}>
        <h1>Admin sign in</h1>
        <p className="sub">Review job postings that users reported.</p>
        <label>Email <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label style={{ marginTop: 12 }}>
          Password <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <button className="primary" disabled={busy} style={{ marginTop: 20 }}>{busy ? "Signing in…" : "Sign in"}</button>
        <p className="error" role="alert">{error}</p>
      </form>
    </main>
  );
}

function Reports({ onExpired }: { onExpired: () => void }) {
  const [filter, setFilter] = useState<"" | Status>("open");
  const [data, setData] = useState<{ counts: Partial<Record<Status, number>>; items: Report[] } | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    adminApi<typeof data>(`/api/admin/reports?status=${filter}`)
      .then(setData)
      .catch((e) => (e instanceof ApiError && e.status === 401 ? onExpired() : setError(e.message)));
  }, [filter, onExpired]);
  useEffect(load, [load]);

  async function setStatus(id: number, status: Status) {
    await adminApi(`/api/admin/reports/${id}`, { method: "PATCH", body: JSON.stringify({ status }) });
    load();
  }

  const counts = data?.counts ?? {};
  const total = Object.values(counts).reduce((a, b) => a + (b ?? 0), 0);

  return (
    <main>
      <h1>Reported job postings</h1>
      <p className="sub">Postings users flagged as suspicious, with the model's score at the time.</p>
      {error && <p className="error">{error}</p>}
      <div className="tiles">
        {([["", "All reports", total], ...(Object.keys(STATUS) as Status[]).map((s) => [s, STATUS[s], counts[s] ?? 0])] as [
          "" | Status, string, number][]).map(([key, label, n]) => (
          <button key={label} className={`tile${filter === key ? " selected" : ""}`} onClick={() => setFilter(key)}>
            <span className={`tile-icon ${key || "all"}`}>{TILE_ICONS[key || "all"]}</span>
            <b>{n}</b>
            <span>{label}</span>
          </button>
        ))}
      </div>
      <div className="card">
        {data?.items.length === 0 && <p className="sub empty"><Inbox size={28} aria-hidden="true" />No reports here.</p>}
        {data?.items.map((r) => (
          <article key={r.id} className="report">
            <div className="report-head">
              <div>
                <h2>{r.title}</h2>
                <div className="meta">
                  {r.job_id ? `Job listing #${r.job_id}${r.location ? ` · ${r.location}` : ""}` : `Pasted posting${r.company ? ` · ${r.company}` : ""}`}
                  {" · "}reported {formatDate(r.created_at)}
                  {r.times_reported > 1 && <> · <b>reported {r.times_reported} times</b></>}
                </div>
              </div>
              <span className={`status ${r.status}`}>{STATUS[r.status]}</span>
            </div>
            <div className="report-body">
              <span><RiskBadge level={r.risk_category} /> {pct(r.fraud_probability)}</span>
              <span><Flag size={14} aria-hidden="true" /><b>Reason:</b> {REASONS[r.reason] ?? r.reason}</span>
              <span><User size={14} aria-hidden="true" /><b>By:</b> {r.reporter_email || r.user_id}</span>
              {r.label && <span><b>EMSCAD label:</b> {r.label}</span>}
            </div>
            {r.details && <p className="quote">“{r.details}”</p>}
            <div className="actions start">
              <button className="plain" onClick={() => setOpen(open === r.id ? null : r.id)}>
                {open === r.id ? <EyeOff size={15} aria-hidden="true" /> : <Eye size={15} aria-hidden="true" />}
                {open === r.id ? "Hide posting" : "View posting"}
              </button>
              {r.status !== "confirmed" && <button className="plain danger" onClick={() => setStatus(r.id, "confirmed")}><CircleAlert size={15} aria-hidden="true" />Confirm fraud</button>}
              {r.status !== "dismissed" && <button className="plain" onClick={() => setStatus(r.id, "dismissed")}><CircleX size={15} aria-hidden="true" />Dismiss</button>}
              {r.status !== "open" && <button className="plain" onClick={() => setStatus(r.id, "open")}><RotateCcw size={15} aria-hidden="true" />Reopen</button>}
            </div>
            {open === r.id && (
              <dl className="posting">
                {Object.entries(r.posting)
                  .filter(([, v]) => v !== "" && v !== false)
                  .map(([k, v]) => (
                    <div key={k}>
                      <dt>{k.replaceAll("_", " ")}</dt>
                      <dd className="prose">{v === true ? "Yes" : String(v)}</dd>
                    </div>
                  ))}
              </dl>
            )}
          </article>
        ))}
      </div>
    </main>
  );
}
