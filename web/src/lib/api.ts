const BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

export type Loan = {
  id: number;
  reference: string;
  borrower_name: string;
  product: string | null;
  status: string | null;
  opened_at: string;
  document_count: number;
};

export type Doc = {
  id: number;
  loan_file_id: number;
  filename: string;
  doc_type: string | null;
  confidence: string | null;
  uploaded_at: string;
  classified_at: string | null;
};

export type Missing = {
  loan_file_id: number;
  reference: string;
  product: string | null;
  // cannot_evaluate means "we can't tell", not "nothing missing".
  status: "complete" | "incomplete" | "cannot_evaluate";
  reason: "no_product" | "no_checklist" | null;
  missing: string[];
  // Above zero, the result is provisional: an unclassified doc may be the missing one.
  unclassified_document_count: number;
};

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

async function post<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { method: "POST" });
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

export const listLoans = () => get<Loan[]>("/loans");
export const getLoan = (id: number) =>
  get<Loan & { documents: Doc[] }>(`/loans/${id}`);
export const getMissing = (id: number) => get<Missing>(`/loans/${id}/missing`);
export type ClassifyResult = { doc_type: string | null; confidence: number | null };

export const classifyDoc = (id: number) =>
  post<ClassifyResult>(`/documents/${id}/classify`);
export const classifyPending = () =>
  post<{ classified: ClassifyResult[] }>("/documents/classify-pending");
