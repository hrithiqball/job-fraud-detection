import { useUser } from "@clerk/react";
import { CircleCheck, Flag } from "lucide-react";
import { useRef, useState } from "react";
import { api, pct, type Analysis, type Risk } from "../api";

const RISK: Record<Risk, [string, string]> = {
  low: ["Low", "--good"],
  medium: ["Medium", "--warning"],
  high: ["High", "--critical"],
};

const SHAPES: Record<Risk, React.ReactNode> = {
  low: <circle cx="6" cy="6" r="5" />,
  medium: <path d="M6 0l6 6-6 6-6-6z" />,
  high: <path d="M6 1l6 10H0z" />,
};

/** Shape as well as colour, so the level is readable without colour vision. */
export function RiskBadge({ level }: { level: Risk }) {
  return (
    <span className="risk">
      <svg width="12" height="12" aria-hidden="true" fill={`var(${RISK[level][1]})`}>
        {SHAPES[level]}
      </svg>
      {RISK[level][0]} risk
    </span>
  );
}

const ADVICE: Record<Risk, string> = {
  low: "Few warning signs, but some scams still score low. Check the employer before you share personal details.",
  medium: "Some warning signs. Check the company's website and contact details before applying.",
  high: "Strong warning signs. Don't send money, bank details or identity documents.",
};

export function ResultCard({ result, onReported }: { result: Analysis; onReported?: () => void }) {
  const colour = `var(${RISK[result.risk_category][1]})`;
  return (
    <div className="result">
      <div className="score">{pct(result.fraud_probability)}</div>
      <div>fraud probability</div>
      <div className="meter">
        <i style={{ width: `${result.fraud_probability * 100}%`, background: colour }} />
        <b style={{ left: "35%" }} />
        <b style={{ left: "65%" }} />
      </div>
      <div className="scale">
        <span style={{ left: "35%" }}>35%</span>
        <span style={{ left: "65%" }}>65%</span>
      </div>
      <p>
        <RiskBadge level={result.risk_category} />
      </p>
      <p>{ADVICE[result.risk_category]}</p>
      <Reasons title="What raised the score" items={result.raises_risk} />
      <Reasons title="What lowered the score" items={result.lowers_risk} />
      <p className="sub" style={{ margin: "20px 0 12px" }}>
        Scored by Random Forest
      </p>
      <ReportButton analysis={result} onReported={onReported} />
    </div>
  );
}

function Reasons({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <>
      <h3>{title}</h3>
      <ul>
        {items.map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ul>
    </>
  );
}

const REASONS = {
  fake_company: "The company looks fake or can't be found",
  asks_for_money: "Asks for money, fees or bank details",
  personal_details: "Asks for ID or personal details too early",
  too_good: "Pay or terms are too good to be true",
  other: "Something else",
} as const;

export function ReportButton({ analysis, onReported }: { analysis: Analysis; onReported?: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { user } = useUser();
  const [reason, setReason] = useState<keyof typeof REASONS>("fake_company");
  const [details, setDetails] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "done" | string>(analysis.reported ? "done" : "idle");

  if (state === "done")
    return <p className="note"><CircleCheck size={16} aria-hidden="true" />You reported this posting. The admin team will review it.</p>;

  async function send(e: React.FormEvent) {
    e.preventDefault();
    setState("sending");
    try {
      await api("/api/reports", {
        method: "POST",
        body: JSON.stringify({
          analysis_id: analysis.id,
          reason,
          details,
          reporter_email: user?.primaryEmailAddress?.emailAddress ?? "",
        }),
      });
      dialog.current?.close();
      setState("done");
      onReported?.();
    } catch (error) {
      setState(`Couldn't send the report (${(error as Error).message}).`);
    }
  }

  return (
    <>
      <button type="button" className="plain danger" onClick={() => dialog.current?.showModal()}>
        <Flag size={15} aria-hidden="true" />
        Report this posting
      </button>
      <dialog ref={dialog} className="card">
        <form onSubmit={send}>
          <h2><Flag size={18} aria-hidden="true" />Report “{analysis.title}”</h2>
          <p className="sub">Reports go to the admin team, who check suspicious postings.</p>
          <fieldset>
            <legend>What's wrong with it?</legend>
            {Object.entries(REASONS).map(([value, label]) => (
              <label key={value} className="inline block">
                <input
                  type="radio"
                  name="reason"
                  value={value}
                  checked={reason === value}
                  onChange={() => setReason(value as keyof typeof REASONS)}
                />
                {label}
              </label>
            ))}
          </fieldset>
          <label style={{ marginTop: 16 }}>
            Anything else the admin should know? <small>(optional)</small>
            <textarea rows={3} maxLength={2000} value={details} onChange={(e) => setDetails(e.target.value)} />
          </label>
          {state !== "idle" && state !== "sending" && <p className="error">{state}</p>}
          <div className="actions">
            <button type="button" className="plain" onClick={() => dialog.current?.close()}>
              Cancel
            </button>
            <button className="primary" disabled={state === "sending"}>
              Send report
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
