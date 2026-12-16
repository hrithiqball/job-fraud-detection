import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, formatDate, pct, type Analysis } from "../api";
import { ResultCard, RiskBadge } from "../components/Result";

export default function History() {
  const [items, setItems] = useState<Analysis[] | null>(null);
  const [risk, setRisk] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const load = () =>
    api<Analysis[]>("/api/analyses").then(setItems).catch((e) => setError(`Couldn't load your history (${e.message}).`));
  useEffect(() => {
    load();
  }, []);

  async function clear() {
    if (!confirm("Clear your analysis history? Postings you reported are kept for the admin team.")) return;
    const r = await api<{ deleted: number; kept: number }>("/api/analyses", { method: "DELETE" });
    setNote(r.kept ? `Cleared ${r.deleted}. ${r.kept} reported posting${r.kept === 1 ? " was" : "s were"} kept.` : "");
    setSelected(null);
    load();
  }

  const shown = (items ?? []).filter((a) => !risk || a.risk_category === risk);
  const current = items?.find((a) => a.id === selected);

  return (
    <main>
      <h1>Your analyses</h1>
      <p className="sub">Every posting you analysed, kept to your account.</p>
      {error && <p className="error">{error}</p>}
      <div className={current ? "split" : ""}>
        <div className="card">
          <div className="filters">
            <label>
              Risk level
              <select value={risk} onChange={(e) => setRisk(e.target.value)}>
                <option value="">All risk levels</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </label>
            {items && <span>{shown.length} of {items.length}</span>}
            {!!items?.length && <button className="plain" onClick={clear}>Clear history</button>}
          </div>
          {note && <p className="note">{note}</p>}
          <div className="scroll">
            <table>
              <thead>
                <tr><th>Job title</th><th>Source</th><th className="num">Probability</th><th>Risk</th><th>Date</th></tr>
              </thead>
              <tbody>
                {shown.map((a) => (
                  <tr key={a.id} className={`clickable${a.id === selected ? " selected" : ""}`} onClick={() => setSelected(a.id)}>
                    <td>
                      <button className="link" onClick={() => setSelected(a.id)}>{a.title}</button>
                      {a.reported && <span className="tag">Reported</span>}
                    </td>
                    <td>
                      {a.job_id ? (
                        <Link to={`/jobs/${a.job_id}`} onClick={(e) => e.stopPropagation()}>Job listing</Link>
                      ) : (
                        a.company || "Pasted posting"
                      )}
                    </td>
                    <td className="num">{pct(a.fraud_probability)}</td>
                    <td><RiskBadge level={a.risk_category} /></td>
                    <td>{formatDate(a.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {items?.length === 0 && (
            <p className="sub">Nothing here yet. <Link to="/analyse">Analyse a posting</Link> or check one from <Link to="/jobs">Job Applications</Link>.</p>
          )}
        </div>
        {current && (
          <section className="card">
            <h2>{current.title}</h2>
            <ResultCard key={current.id} result={current} onReported={load} />
          </section>
        )}
      </div>
    </main>
  );
}
