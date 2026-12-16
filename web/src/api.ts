import { getToken } from "@clerk/react";

export type Risk = "low" | "medium" | "high";

export interface Analysis {
  id: number;
  job_id: number | null;
  title: string;
  company: string;
  created_at: string;
  fraud_probability: number;
  risk_category: Risk;
  is_fraudulent: boolean;
  raises_risk: string[];
  lowers_risk: string[];
  reported: boolean;
}

export interface JobSummary {
  id: number;
  title: string;
  location: string;
  department: string;
  salary_range: string;
  employment_type: string;
  required_experience: string;
  industry: string;
  function: string;
  telecommuting: boolean;
  has_company_logo: boolean;
  snippet: string;
  applied_at: string | null;
}

export interface JobDetail extends Omit<JobSummary, "snippet"> {
  company_profile: string;
  description: string;
  requirements: string;
  benefits: string;
  required_education: string;
  has_questions: boolean;
  analysis: Analysis | null;
}

export interface JobPage {
  total: number;
  page: number;
  page_size: number;
  items: JobSummary[];
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit, token: string | null): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("authorization", `Bearer ${token}`);
  if (init.body) headers.set("content-type", "application/json");
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    let message = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(response.status, message);
  }
  return response.json();
}

/** Calls the API as the signed-in Clerk user. */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  return request<T>(path, init, await getToken());
}

/** Public endpoints, no sign-in needed. */
export function publicApi<T>(path: string): Promise<T> {
  return request<T>(path, {}, null);
}

const ADMIN_KEY = "job-fraud-admin-token";
export const adminToken = {
  get: () => sessionStorage.getItem(ADMIN_KEY),
  set: (t: string) => sessionStorage.setItem(ADMIN_KEY, t),
  clear: () => sessionStorage.removeItem(ADMIN_KEY),
};

/** Calls the admin API with the admin session from /admin. */
export function adminApi<T>(path: string, init: RequestInit = {}): Promise<T> {
  return request<T>(path, init, adminToken.get());
}

export const pct = (v: number, digits = 1) => `${(v * 100).toFixed(digits)}%`;

export const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
