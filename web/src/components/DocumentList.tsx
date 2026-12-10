import type { Doc, Missing } from "../lib/api";

/** Always says something once a report or an error is in: silence looked like "complete". */
function MissingSummary({
  missing,
  error,
}: {
  missing: Missing | null;
  error: string | null;
}) {
  if (error) {
    return <div className="bar"><span className="pill miss">{error}</span></div>;
  }
  if (!missing) return null;

  if (missing.status === "cannot_evaluate") {
    const text =
      missing.reason === "no_checklist"
        ? "No checklist is configured for this product."
        : "Cannot assess required documents until a loan product is selected.";
    return <div className="bar"><span className="pill miss">{text}</span></div>;
  }

  const pending = missing.unclassified_document_count;
  return (
    <div className="bar">
      {missing.status === "complete" ? (
        <span style={{ fontSize: 12 }}>All required documents present.</span>
      ) : (
        <>
          <span style={{ color: "var(--muted)", fontSize: 12 }}>Missing:</span>
          {missing.missing.map((m) => (
            <span key={m} className="pill miss">{m}</span>
          ))}
        </>
      )}
      {pending > 0 && (
        <span style={{ color: "var(--muted)", fontSize: 12 }}>
          {pending} document{pending === 1 ? "" : "s"} not yet classified; this list may change.
        </span>
      )}
    </div>
  );
}

export default function DocumentList({
  docs,
  missing,
  missingError,
}: {
  docs: Doc[];
  missing: Missing | null;
  missingError: string | null;
}) {
  return (
    <div className="card">
      <h2>Documents</h2>
      <MissingSummary missing={missing} error={missingError} />
      {docs.length === 0 ? (
        <div className="empty">Select a loan file.</div>
      ) : (
        <table>
          <thead>
            <tr>
              <th>File</th>
              <th>Type</th>
              <th>Conf.</th>
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.id}>
                <td><code>{d.filename}</code></td>
                <td>
                  {d.doc_type ?? <span className="pill none">unclassified</span>}
                </td>
                <td><code>{d.confidence ?? "-"}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
