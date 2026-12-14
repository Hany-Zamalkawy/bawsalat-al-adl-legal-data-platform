import {
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Download,
  ExternalLink,
  FileSearch,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { exportRowsToCsv, formatNumber } from '../utils/api';

const TEMPORAL_LABELS = {
  effective: ['سارٍ وموثق', 'badge-success'],
  expired: ['منتهي السريان', 'badge-error'],
  not_yet_effective: ['لم يبدأ سريانه بعد', 'badge-warning'],
  unknown: ['تاريخ النفاذ غير محدد', 'badge-warning'],
  unverified: ['قيد المراجعة التحريرية', 'badge-neutral'],
};

const TIER_LABELS = {
  official_gazette: 'الجريدة الرسمية',
  government: 'بوابة حكومية رسمية',
  official_agency: 'جهة رسمية مختصة',
  secondary: 'أرشيف قانوني ثانوي',
  unclassified: 'مصدر غير مصنف',
};

export function VerificationBadge({ isVerified, temporalStatus }) {
  if (temporalStatus && TEMPORAL_LABELS[temporalStatus]) {
    const [label, cls] = TEMPORAL_LABELS[temporalStatus];
    return <span className={`badge ${cls}`}>{label}</span>;
  }
  return isVerified ? (
    <span className="badge badge-success">
      <ShieldCheck size={13} /> موثق بالمصدر
    </span>
  ) : (
    <span className="badge badge-warning">
      <Clock3 size={13} /> قيد المراجعة
    </span>
  );
}

export function TierBadge({ tier }) {
  return <span className="badge badge-neutral">{TIER_LABELS[tier] || tier || 'غير مصنف'}</span>;
}

export function NoticeBanner({ children, variant = 'info' }) {
  if (!children) return null;
  const Icon = variant === 'error' ? ShieldAlert : variant === 'warn' ? AlertTriangle : CheckCircle2;
  return (
    <div className={`notice-banner ${variant}`}>
      <Icon size={17} style={{ flexShrink: 0, marginTop: 2 }} />
      <div>{children}</div>
    </div>
  );
}

export function StatCard({ label, value, note, Icon, tone = 'default', loading = false }) {
  return (
    <article className="kpi-card">
      <div className="kpi-top">
        <span>{label}</span>
        {Icon && <Icon size={18} />}
      </div>
      <div className={`kpi-value ${tone === 'warn' ? 'warn' : tone === 'danger' ? 'danger' : ''}`}>
        {loading && value === undefined ? '—' : typeof value === 'number' ? formatNumber(value) : value ?? '—'}
      </div>
      {note && <span className="kpi-note">{note}</span>}
    </article>
  );
}

export function EmptyState({ title, description }) {
  return (
    <div className="empty-box">
      <FileSearch size={24} />
      <strong>{title}</strong>
      {description && <span style={{ fontSize: 13 }}>{description}</span>}
    </div>
  );
}

export function CsvExportButton({ filename, columns, rows, label = 'تصدير CSV' }) {
  if (!rows || !rows.length) return null;
  return (
    <button
      type="button"
      className="btn btn-secondary"
      onClick={() => exportRowsToCsv(filename, columns, rows)}
    >
      <Download size={15} />
      {label} ({formatNumber(rows.length)})
    </button>
  );
}

export function SourceList({ items = [], citationPrefix = 'S' }) {
  if (!items.length) return null;
  return (
    <div className="sources-stack">
      {items.map((s, idx) => (
        <article className="source-card" key={s.version_id || `${s.law_id}-${s.article_number}-${idx}`}>
          <header className="source-card-head">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span className="mono badge badge-neutral">
                [{citationPrefix}
                {idx + 1}]
              </span>
              <strong>
                {s.title} — قانون {s.law_number}/{s.year}
                {s.article_number ? ` · المادة ${s.article_number}` : ''}
              </strong>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
              <TierBadge tier={s.source_tier} />
              <VerificationBadge isVerified={s.is_verified} temporalStatus={s.temporal_status} />
            </div>
          </header>
          <div className="source-card-body">
            <div className="statutory-excerpt">{s.content}</div>
            {s.currentness_note && <NoticeBanner variant="warn">{s.currentness_note}</NoticeBanner>}
            <div className="source-meta-bar">
              <span>
                حالة النص: <strong>{s.text_status || 'غير مسجلة'}</strong> · السريان الموثق:{' '}
                <span className="mono">{s.effective_from || 'غير محدد'}</span> إلى{' '}
                <span className="mono">{s.effective_to || 'مستمر / غير محدد'}</span> · تاريخ الجمع:{' '}
                <span className="mono">{(s.retrieved_on || s.retrieved_at || '').slice(0, 10) || '—'}</span>
              </span>
              {s.source_url && (
                <a href={s.source_url} target="_blank" rel="noreferrer" style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 600 }}>
                  فتح المصدر الرسمي <ExternalLink size={14} />
                </a>
              )}
            </div>
          </div>
        </article>
      ))}
    </div>
  );
}

export function ResponsiveTable({ ariaLabel, columns, rows, rowKey }) {
  if (!rows || !rows.length) return null;
  return (
    <div tabIndex={0} role="region" aria-label={ariaLabel} className="table-wrapper">
      <table className="data-table">
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key} scope="col">
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, idx) => (
            <tr key={rowKey ? rowKey(row, idx) : idx}>
              {columns.map((col) => (
                <td key={col.key} data-label={col.label}>
                  {col.render ? col.render(row) : row[col.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
