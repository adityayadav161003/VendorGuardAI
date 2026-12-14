import { useEffect, useState } from 'react';
import { api } from '../services/api';

type Check = {
  kind: string; status: string; value?: string; message: string; source: string;
  url?: string; page?: number; observed_at?: string;
};
type CheckedFile = {
  id: string; name: string; hash?: string; ocr_pages: number[]; checks: Check[];
};

function badge(status: string) {
  if (['INVALID', 'NAME_MISMATCH'].includes(status)) return 'bg-red-100 text-red-900';
  if (['NAME_MATCH', 'MATCH', 'BRANCH_FOUND'].includes(status)) return 'bg-green-100 text-green-900';
  return 'bg-amber-100 text-amber-900';
}

export function DocumentChecks({ supplierId, revision, onRefresh }: {
  supplierId: string; revision: number; onRefresh: () => void;
}) {
  const [documents, setDocuments] = useState<CheckedFile[]>([]);
  const [checking, setChecking] = useState('');
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    let active = true;
    api.documentChecks(supplierId).then(data => {
      if (active) { setDocuments(data); setError(''); }
    }).catch(() => { if (active) setError('Unable to refresh document checks.'); });
    return () => { active = false; };
  }, [supplierId, revision, refresh]);

  async function recheck(id: string) {
    setChecking(id);
    setError('');
    try {
      await api.verifyDocument(supplierId, id);
      setRefresh(x => x + 1);
      onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Document check unavailable.');
    } finally { setChecking(''); }
  }

  if (!documents.length && !error) return null;
  return <section className="space-y-3 border-t pt-4" aria-label="Document verification">
    <h3 className="font-display text-lg font-semibold">Document checks</h3>
    <p className="text-xs leading-5">These checks compare fields. They cannot certify a file or confirm account ownership. Rechecking sends CIN to GLEIF and IFSC to Razorpay.</p>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    {documents.map((doc, i) => <details key={doc.id} open={i === 0} className="rounded-xl border border-olive-200 p-3">
      <summary className="cursor-pointer break-all text-sm font-semibold">{doc.name} ({doc.checks.length})</summary>
      {doc.ocr_pages.length > 0 && <p className="mt-2 text-xs">OCR on pages {doc.ocr_pages.join(', ')}. Compare with the original.</p>}
      {doc.hash && <p className="mt-2 break-all font-mono text-xs">SHA-256 {doc.hash}</p>}
      <ul className="divide-y">
        {doc.checks.map((row, n) => <li key={n} className="py-3 text-sm break-words">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <strong>{row.kind} {row.value} {row.page && <small>p. {row.page}</small>}</strong>
            <span className={'rounded-md px-2 py-1 text-xs font-semibold ' + badge(row.status)}>
              {row.status.replace(/_/g, ' ')}
            </span>
          </div>
          <p className="my-1">{row.message}</p>
          <small>{row.source} {row.observed_at && new Date(row.observed_at).toLocaleString()} {row.url &&
            <a href={row.url} className="underline" target="_blank" rel="noreferrer">{row.kind === 'GSTIN' ? 'Open GST portal' : 'View source'}</a>}</small>
        </li>)}
      </ul>
      <button type="button" className="btn-primary mt-2 text-xs" disabled={!!checking}
        onClick={() => recheck(doc.id)}>
        {checking === doc.id ? 'Checking...' : 'Recheck file and look up CIN / IFSC'}
      </button>
    </details>)}
  </section>;
}
