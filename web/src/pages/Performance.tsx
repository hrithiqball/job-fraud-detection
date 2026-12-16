import { useEffect, useState } from "react";
import { pct, publicApi } from "../api";
import { RiskBadge } from "../components/Result";

interface Scores {
  accuracy: number;
  precision: number;
  recall: number;
  f1: number;
  confusion: { tp: number; fp: number; fn: number; tn: number };
}
interface Metrics {
  test: { rows: number; fraud: number };
  models: {
    rf: {
      test: Scores;
      unseen_employers_cv: Scores;
      test_risk_tiers: Record<"low" | "medium" | "high", { postings: number; fraud: number }>;
    };
  };
  rf_top_features: { feature: string; importance: number }[];
}

const FEATURE_LABELS: Record<string, string> = {
  missing_company_profile: "Company profile missing",
  has_company_logo: "Company logo",
  has_questions: "Screening questions",
  moneytoken: "Amount of money",
  "moneytoken moneytoken": "Two amounts of money in a row",
};
const HELP: Record<string, string> = {
  Accuracy: "Share of all postings judged correctly. Looks high because most postings are legitimate.",
  Precision: "Of the postings flagged as fraud, the share that really were.",
  Recall: "Of the real scams, the share that was caught.",
  "F1-score": "Balance of precision and recall.",
};

function Bar({ label, value, share, track = false, title = "" }: { label: string; value: string; share: number; track?: boolean; title?: string }) {
  return (
    <div className="hbar" title={title}>
      <span>{label}</span>
      <span className="v">{value}</span>
      <div className={`track${track ? " full" : ""}`}>
        <i style={{ width: `${share * 100}%`, background: "var(--rf)" }} />
      </div>
    </div>
  );
}

export default function Performance() {
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [error, setError] = useState("");
  const [set, setSet] = useState<"test" | "unseen_employers_cv">("test");

  useEffect(() => {
    publicApi<Metrics>("/api/metrics").then(setMetrics).catch((e) => setError(e.message));
  }, []);

  if (!metrics)
    return (
      <main>
        <h1>Model performance</h1>
        <p className="sub">{error ? `Couldn't load the results (${error}). Reload the page to try again.` : "Loading…"}</p>
      </main>
    );

  const m = metrics.models.rf[set], c = m.confusion;
  const tiers = metrics.models.rf.test_risk_tiers;
  const top = metrics.rf_top_features.slice(0, 10), max = top[0].importance;
  const values: Record<string, number> = { Accuracy: m.accuracy, Precision: m.precision, Recall: m.recall, "F1-score": m.f1 };

  return (
    <main>
      <h1>Model performance</h1>
      <p className="sub">Every posting is scored by one Random Forest, using the text and the posting's details. A posting counts as fraud from 50%.</p>
      <div className="split even" style={{ marginTop: 0 }}>
        <section className="card">
          <div className="filters">
            <label>
              Evaluated on
              <select value={set} onChange={(e) => setSet(e.target.value as typeof set)}>
                <option value="test">Test set (20% held out)</option>
                <option value="unseen_employers_cv">Employers never seen in training</option>
              </select>
            </label>
          </div>
          <p className="sub">
            {set === "test"
              ? `${metrics.test.rows.toLocaleString()} real postings the model never saw, ${metrics.test.fraud} of them fraudulent.`
              : "Scammers often reuse a company profile. Here, no employer appears in both training and testing, which is closer to real use. Scores are lower."}
          </p>
          <h2>Random Forest</h2>
          {Object.entries(values).map(([k, v]) => (
            <Bar key={k} label={k} value={pct(v)} share={v} track title={HELP[k]} />
          ))}
          <p className="plain-words">
            Caught {c.tp.toLocaleString()} of {(c.tp + c.fn).toLocaleString()} scams, and wrongly flagged{" "}
            {c.fp.toLocaleString()} of {(c.fp + c.tn).toLocaleString()} legitimate postings.
          </p>
        </section>
        <section className="card">
          <h2>Are the risk levels reliable?</h2>
          <p className="sub">On the test set</p>
          <div className="scroll">
            <table>
              <thead>
                <tr><th>Risk</th><th className="num">Postings</th><th className="num">Were scams</th><th className="num">Scam rate</th></tr>
              </thead>
              <tbody>
                {(["high", "medium", "low"] as const).map((t) => (
                  <tr key={t}>
                    <td><RiskBadge level={t} /></td>
                    <td className="num">{tiers[t].postings.toLocaleString()}</td>
                    <td className="num">{tiers[t].fraud}</td>
                    <td className="num">{pct(tiers[t].fraud / tiers[t].postings)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="plain-words">{tiers.low.fraud} of {metrics.test.fraud} scams were rated Low, so Low risk does not mean safe.</p>
        </section>
      </div>
      <section className="card" style={{ marginTop: 20 }}>
        <h2>What the Random Forest looks at most</h2>
        <p className="sub">Share of the model's total feature importance</p>
        {top.map((f) => (
          <Bar
            key={f.feature}
            label={FEATURE_LABELS[f.feature] ?? (f.feature.includes("=") ? f.feature.replace("=", ": ").replaceAll("_", " ") : `Word: “${f.feature}”`)}
            value={pct(f.importance)}
            share={f.importance / max}
            title="Shows what the model relies on, not whether it raises or lowers the risk."
          />
        ))}
      </section>
    </main>
  );
}
