import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft, Briefcase, Building2, Check, FileText, Gift, GraduationCap, House, ListChecks, MapPin, Search, Send,
  ShieldCheck, Wallet,
} from "lucide-react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, formatDate, type Analysis, type JobDetail, type JobPage, type JobSummary } from "../api";
import { ResultCard } from "../components/Result";
import { OPTIONS } from "./Analyse";

const COLOURS = ["#1b64be", "#008a17", "#b15c00", "#7b3fbf", "#c2185b", "#00796b"];

function Logo({ job }: { job: Pick<JobSummary, "id" | "title" | "department" | "industry"> }) {
  const words = (job.industry || job.department || job.title).split(/\s+/).filter((w) => /^[A-Za-z]/.test(w));
  const initials = words.slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "J";
  return (
    <span className="logo" aria-hidden="true" style={{ background: COLOURS[job.id % COLOURS.length] }}>
      {initials}
    </span>
  );
}

function Chips({ job }: { job: Partial<JobDetail> }) {
  const chips: [React.ReactNode, string][] = [
    [<Briefcase size={13} />, job.employment_type ?? ""],
    [<GraduationCap size={13} />, job.required_experience ?? ""],
    [<House size={13} />, job.telecommuting ? "Remote" : ""],
    [<Wallet size={13} />, job.salary_range ? `Salary ${job.salary_range}` : ""],
  ];
  return (
    <div className="chips">
      {chips.filter(([, c]) => c).map(([icon, c]) => (
        <span key={c} className="chip">{icon}{c}</span>
      ))}
    </div>
  );
}

const place = (j: { location: string; department: string }) =>
  [j.location.replace(/,\s*/g, ", ").replace(/(, )+$/, ""), j.department].filter(Boolean).join(" · ") || "Location not stated";

export default function Jobs() {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const [page, setPage] = useState<JobPage | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState(params.get("q") ?? "");
  const navigate = useNavigate();
  const detailPane = useRef<HTMLElement>(null);
  const listPane = useRef<HTMLElement>(null);

  const applied = params.get("applied") === "true";

  // A newly opened job starts at its top; on phones, so does the page.
  useEffect(() => {
    detailPane.current?.scrollTo(0, 0);
    if (matchMedia("(max-width: 900px)").matches) scrollTo(0, 0);
  }, [id]);
  const search = params.toString();

  useEffect(() => {
    let cancelled = false;
    setError("");
    api<JobPage>(`/api/jobs?${search}`)
      .then((p) => {
        if (cancelled) return;
        setPage(p);
        listPane.current?.scrollTo(0, 0);
      })
      .catch((e) => !cancelled && setError(`Couldn't load jobs (${e.message}).`));
    return () => {
      cancelled = true;
    };
  }, [search]);

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) (v ? next.set(k, v) : next.delete(k));
    if (!("page" in changes)) next.delete("page");
    setParams(next);
  }

  function markApplied(jobId: number, at: string) {
    setPage((p) => p && { ...p, items: p.items.map((j) => (j.id === jobId ? { ...j, applied_at: at } : j)) });
  }

  const pages = page ? Math.max(1, Math.ceil(page.total / page.page_size)) : 1;
  const suffix = search ? `?${search}` : "";

  return (
    <main className="wide-main jobs-page">
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={!applied} onClick={() => update({ applied: "" })}>All jobs</button>
        <button role="tab" aria-selected={applied} onClick={() => update({ applied: "true" })}>Applied</button>
      </div>
      <form
        className="searchbar card"
        onSubmit={(e) => {
          e.preventDefault();
          update({ q: query.trim() });
        }}
      >
        <Search size={18} className="search-icon" aria-hidden="true" />
        <input
          aria-label="Search jobs"
          placeholder="Search by title, location, industry or function"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <select
          aria-label="Employment type"
          value={params.get("employment_type") ?? ""}
          onChange={(e) => update({ employment_type: e.target.value })}
        >
          <option value="">Any employment type</option>
          {OPTIONS.employment_type.map((t) => <option key={t}>{t}</option>)}
        </select>
        <label className="inline">
          <input
            type="checkbox"
            checked={params.get("remote") === "true"}
            onChange={(e) => update({ remote: e.target.checked ? "true" : "" })}
          />
          Remote only
        </label>
        <button className="primary">Search</button>
      </form>

      <div className={`board${id ? " has-detail" : ""}`}>
        <section className="list" aria-label="Job listings" ref={listPane}>
          {error && <p className="error">{error}</p>}
          {page && (
            <p className="sub count">
              {page.total.toLocaleString()} {applied ? "applied " : ""}job{page.total === 1 ? "" : "s"}
            </p>
          )}
          {page?.items.map((job) => (
            <Link
              key={job.id}
              to={`/jobs/${job.id}${suffix}`}
              className={`job-card${String(job.id) === id ? " selected" : ""}`}
            >
              <Logo job={job} />
              <div>
                <h2>{job.title}</h2>
                <div className="meta"><MapPin size={14} aria-hidden="true" />{place(job)}</div>
                {job.industry && <div className="meta"><Building2 size={14} aria-hidden="true" />{job.industry}</div>}
                <Chips job={job} />
                {job.applied_at && <span className="applied"><Check size={14} aria-hidden="true" />Applied</span>}
              </div>
            </Link>
          ))}
          {page && page.total === 0 && (
            <p className="sub">{applied ? "You haven't applied to any jobs yet." : "No jobs match your search."}</p>
          )}
          {page && pages > 1 && (
            <div className="pager">
              <button className="plain" disabled={page.page <= 1} onClick={() => update({ page: String(page.page - 1) })}>
                Previous
              </button>
              <span>Page {page.page} of {pages.toLocaleString()}</span>
              <button className="plain" disabled={page.page >= pages} onClick={() => update({ page: String(page.page + 1) })}>
                Next
              </button>
            </div>
          )}
        </section>
        <section className="detail" aria-live="polite" ref={detailPane}>
          {id ? (
            <JobView key={id} id={id} onBack={() => navigate(`/jobs${suffix}`)} onApplied={markApplied} />
          ) : (
            <div className="card empty-detail">
              <p className="sub">Pick a job to see its full details.</p>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}

function JobView({ id, onBack, onApplied }: { id: string; onBack: () => void; onApplied: (id: number, at: string) => void }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"" | "analyse" | "apply">("");

  useEffect(() => {
    api<JobDetail>(`/api/jobs/${id}`).then(setJob).catch((e) => setError(`Couldn't load this job (${e.message}).`));
  }, [id]);

  if (error) return <div className="card"><p className="error">{error}</p></div>;
  if (!job) return <div className="card"><p className="sub">Loading…</p></div>;

  async function analyse() {
    setBusy("analyse");
    try {
      const analysis = await api<Analysis>(`/api/jobs/${id}/analyse`, { method: "POST" });
      setJob((j) => j && { ...j, analysis });
    } catch (e) {
      setError(`Couldn't analyse this job (${(e as Error).message}).`);
    } finally {
      setBusy("");
    }
  }

  async function apply() {
    setBusy("apply");
    try {
      const r = await api<{ applied_at: string }>(`/api/jobs/${id}/apply`, { method: "POST" });
      setJob((j) => j && { ...j, applied_at: r.applied_at });
      onApplied(Number(id), r.applied_at);
    } catch (e) {
      setError(`Couldn't apply (${(e as Error).message}).`);
    } finally {
      setBusy("");
    }
  }

  const sections: [string, string, typeof Building2][] = [
    ["About the company", job.company_profile, Building2],
    ["Job description", job.description, FileText],
    ["Requirements", job.requirements, ListChecks],
    ["Benefits", job.benefits, Gift],
  ];
  const facts: [string, string][] = [
    ["Industry", job.industry],
    ["Function", job.function],
    ["Education", job.required_education],
    ["Screening questions", job.has_questions ? "Yes" : "No"],
  ];

  return (
    <article className="card job-detail">
      <button className="plain back" onClick={onBack}><ArrowLeft size={16} aria-hidden="true" />Back to jobs</button>
      <div className="job-head">
        <Logo job={job} />
        <div>
          <h1>{job.title}</h1>
          <div className="meta"><MapPin size={14} aria-hidden="true" />{place(job)}</div>
          {job.industry && <div className="meta"><Building2 size={14} aria-hidden="true" />{job.industry}</div>}
        </div>
      </div>
      <Chips job={job} />
      <div className="actions start">
        <button className="primary" onClick={analyse} disabled={busy !== ""}>
          <ShieldCheck size={17} aria-hidden="true" />
          {busy === "analyse" ? "Analysing…" : job.analysis ? "Analyse again" : "Analyse for fraud"}
        </button>
        {job.applied_at ? (
          <button className="plain applied-btn" disabled><Check size={17} aria-hidden="true" />Applied {formatDate(job.applied_at)}</button>
        ) : (
          <button className="plain" onClick={apply} disabled={busy !== ""}>
            <Send size={16} aria-hidden="true" />
            {busy === "apply" ? "Applying…" : "Apply"}
          </button>
        )}
      </div>
      {job.analysis && (
        <section className="inset">
          <h2><ShieldCheck size={18} aria-hidden="true" />Fraud check</h2>
          <ResultCard key={job.analysis.id} result={job.analysis} />
        </section>
      )}
      {sections.map(([title, body, Icon]) =>
        body ? (
          <section key={title}>
            <h2><Icon size={18} aria-hidden="true" />{title}</h2>
            <p className="prose">{body}</p>
          </section>
        ) : null,
      )}
      <dl className="facts">
        {facts.filter(([, v]) => v).map(([k, v]) => (
          <div key={k}><dt>{k}</dt><dd>{v}</dd></div>
        ))}
      </dl>
    </article>
  );
}
