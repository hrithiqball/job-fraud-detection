import { ScanSearch } from "lucide-react";
import { useState } from "react";
import { api, type Analysis } from "../api";
import { ResultCard } from "../components/Result";

// The categories the model was trained on.
export const OPTIONS: Record<string, string[]> = {
  employment_type: ["Full-time", "Part-time", "Contract", "Temporary", "Other"],
  required_experience: ["Internship", "Entry level", "Associate", "Mid-Senior level", "Director", "Executive", "Not Applicable"],
  required_education: [
    "Some High School Coursework", "High School or equivalent", "Vocational", "Certification",
    "Some College Coursework Completed", "Associate Degree", "Bachelor's Degree", "Master's Degree", "Doctorate",
    "Professional", "Unspecified",
  ],
  function: [
    "Accounting/Auditing", "Administrative", "Advertising", "Art/Creative", "Business Analyst", "Business Development",
    "Consulting", "Customer Service", "Data Analyst", "Design", "Distribution", "Education", "Engineering", "Finance",
    "Financial Analyst", "General Business", "Health Care Provider", "Human Resources", "Information Technology",
    "Legal", "Management", "Manufacturing", "Marketing", "Product Management", "Production", "Project Management",
    "Public Relations", "Purchasing", "Quality Assurance", "Research", "Sales", "Science", "Strategy/Planning",
    "Supply Chain", "Training", "Writing/Editing", "Other",
  ],
};

const EMPTY = {
  title: "", company_name: "", description: "", company_profile: "", requirements: "", benefits: "",
  employment_type: "", required_experience: "", required_education: "", function: "", industry: "", salary_range: "",
  has_company_logo: false, has_questions: false, telecommuting: false,
};
type Posting = typeof EMPTY;

const EXAMPLES: Record<string, Partial<Posting>> = {
  scam: {
    title: "Data Entry Clerk - Work From Home", company_name: "Example only",
    description: "Earn $5,000 weekly from home. No experience needed, immediate start. Email hr.jobs@example.com with your bank details to begin.",
    requirements: "Computer and internet", benefits: "Weekly pay", employment_type: "Part-time", telecommuting: true,
  },
  real: {
    title: "Backend Engineer", company_name: "Example only",
    company_profile: "We are a growing software company building payment tools for small businesses, with a passionate team of 40 engineers.",
    description: "You will design and maintain Python services, review code and work with product managers.",
    requirements: "3 years of experience with Python and SQL. Bachelor's degree in Computer Science.",
    benefits: "Health insurance, training budget", employment_type: "Full-time", required_experience: "Mid-Senior level",
    required_education: "Bachelor's Degree", function: "Engineering", industry: "Computer Software",
    has_company_logo: true, has_questions: true,
  },
};

const LABELS: Record<string, string> = {
  employment_type: "Employment type", required_experience: "Experience", required_education: "Education", function: "Function",
};

export default function Analyse() {
  const [form, setForm] = useState<Posting>(EMPTY);
  const [result, setResult] = useState<Analysis | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const text = (name: keyof Posting) => ({
    name,
    value: form[name] as string,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setForm({ ...form, [name]: e.target.value }),
  });
  const flag = (name: keyof Posting) => ({
    type: "checkbox",
    checked: form[name] as boolean,
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [name]: e.target.checked }),
  });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      setResult(await api<Analysis>("/api/predict", { method: "POST", body: JSON.stringify(form) }));
      if (matchMedia("(max-width: 800px)").matches)
        document.getElementById("result")?.scrollIntoView({ behavior: "smooth" });
    } catch (err) {
      setError(`Couldn't analyse this posting (${(err as Error).message}). Please try again.`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>Analyse job posting</h1>
      <p className="sub">Paste a job advertisement to get its fraud probability. It's saved to your history.</p>
      <div className="split">
        <form className="card" onSubmit={submit}>
          <div className="examples">
            <span>Try an example:</span>
            {[["scam", "Suspicious"], ["real", "Legitimate"]].map(([key, label]) => (
              <button key={key} type="button" className="plain" onClick={() => setForm({ ...EMPTY, ...EXAMPLES[key] })}>
                {label}
              </button>
            ))}
          </div>
          <div className="grid">
            <label>Job title <input required maxLength={500} {...text("title")} /></label>
            <label>
              Company name <input maxLength={200} {...text("company_name")} />
              <small>For your history only, not scored</small>
            </label>
            <label className="wide">Job description <textarea rows={7} required maxLength={30000} {...text("description")} /></label>
            <label className="wide">Company profile <textarea rows={3} maxLength={30000} {...text("company_profile")} /></label>
            <label>Requirements <textarea rows={3} maxLength={30000} {...text("requirements")} /></label>
            <label>Benefits <textarea rows={3} maxLength={30000} {...text("benefits")} /></label>
            {Object.entries(OPTIONS).map(([name, values]) => (
              <label key={name}>
                {LABELS[name]}
                <select {...text(name as keyof Posting)}>
                  <option value="">Not stated</option>
                  {values.map((v) => <option key={v}>{v}</option>)}
                </select>
              </label>
            ))}
            <label>Industry <input maxLength={200} {...text("industry")} /></label>
            <label>Salary range <input maxLength={100} {...text("salary_range")} /></label>
          </div>
          <fieldset>
            <legend>Tick what applies to the posting</legend>
            <label className="inline"><input {...flag("has_company_logo")} /> Has company logo</label>
            <label className="inline"><input {...flag("has_questions")} /> Has screening questions</label>
            <label className="inline"><input {...flag("telecommuting")} /> Remote work</label>
          </fieldset>
          <button className="primary" disabled={busy} style={{ marginTop: 20 }}>
            <ScanSearch size={17} aria-hidden="true" />
            {busy ? "Analysing…" : "Analyse posting"}
          </button>
          <p className="error" role="alert">{error}</p>
        </form>
        <section className="card" aria-live="polite" id="result">
          <h2>Result</h2>
          {result ? <ResultCard key={result.id} result={result} /> : <p className="sub">Your result will appear here.</p>}
        </section>
      </div>
    </main>
  );
}
