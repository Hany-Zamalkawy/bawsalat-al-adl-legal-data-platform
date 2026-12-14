import { useState } from 'react';
import { Clock3, GitCompareArrows } from 'lucide-react';
import {
  CsvExportButton,
  EmptyState,
  NoticeBanner,
  ResponsiveTable,
  VerificationBadge,
} from '../components/UI';
import { apiCall, formatNumber } from '../utils/api';

const CHANGE_BADGES = {
  text_changed: ['نص مستبدل / معدّل', 'badge-warning'],
  added: ['مادة مضافة', 'badge-success'],
  missing_in_new_record: ['غير واردة بالسجل المقارن', 'badge-error'],
};

export function CompareView({ laws = [] }) {
  const [oldId, setOldId] = useState('');
  const [newId, setNewId] = useState('');
  const [filterType, setFilterType] = useState('all');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [data, setData] = useState(null);

  async function runCompare(e) {
    e.preventDefault();
    if (!oldId || !newId) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiCall(`/api/compare?old_law_id=${oldId}&new_law_id=${newId}`);
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const summary = data?.summary || {};
  const allChanges = data?.article_changes || [];
  const filteredChanges =
    filterType === 'all' ? allChanges : allChanges.filter((c) => c.change === filterType);

  return (
    <>
      <section className="page-header">
        <div>
          <p className="eyebrow">محرك المقارنة التشريعية · ترتيب رقمي وقانوني للمواد</p>
          <h1>مقارنة القوانين والمواد</h1>
          <p className="page-subtitle">
            مقارنة نصية جنباً إلى جنب بين المواد المتاحة لتوضيح الفروق والبدائل التشريعية دون ادعاء تفسير قضائي.
          </p>
        </div>
        {allChanges.length > 0 && (
          <CsvExportButton
            filename="mizan-law-comparison.csv"
            columns={[
              { label: 'رقم المادة', accessor: 'article_number' },
              { label: 'نوع التغيير', accessor: 'change' },
              { label: 'النص الأصلي', accessor: 'old_text' },
              { label: 'النص المقارن', accessor: 'new_text' },
            ]}
            rows={allChanges}
          />
        )}
      </section>

      {error && <NoticeBanner variant="error">{error}</NoticeBanner>}

      {/* Selector Bar (Stitch Screen _5) */}
      <section className="surface-card">
        <form onSubmit={runCompare} className="form-grid">
          <label className="field">
            <span>التشريع الأصلي (الأساس)</span>
            <select value={oldId} onChange={(e) => setOldId(e.target.value)} required>
              <option value="">اختر القانون الأصلي...</option>
              {laws.map((l) => (
                <option key={l.law_id} value={l.law_id}>
                  {l.title} ({l.law_number}/{l.year})
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>التشريع المقارن</span>
            <select value={newId} onChange={(e) => setNewId(e.target.value)} required>
              <option value="">اختر القانون المقارن...</option>
              {laws.map((l) => (
                <option key={l.law_id} value={l.law_id}>
                  {l.title} ({l.law_number}/{l.year})
                </option>
              ))}
            </select>
          </label>
          <button type="submit" className="btn btn-primary" disabled={!oldId || !newId || busy}>
            <GitCompareArrows size={16} /> {busy ? 'جارٍ المقارنة...' : 'قارن النصين'}
          </button>
        </form>
      </section>

      {data && (
        <>
          <NoticeBanner variant="warn">{data.warning}</NoticeBanner>

          {/* Summary Strip (Stitch Screen _5) */}
          <div
            className="surface-subtle"
            style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 14 }}
          >
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 18, fontSize: 13 }}>
              <span>
                إجمالي الفروق المكتشفة: <strong className="mono">{formatNumber(allChanges.length)}</strong>
              </span>
              <span style={{ color: 'var(--warning)' }}>
                مواد معدّلة: <strong className="mono">{formatNumber(summary.text_changed || 0)}</strong>
              </span>
              <span style={{ color: 'var(--success)' }}>
                مواد مضافة: <strong className="mono">{formatNumber(summary.added || 0)}</strong>
              </span>
              <span style={{ color: 'var(--error)' }}>
                غير واردة بالمقارن:{' '}
                <strong className="mono">{formatNumber(summary.missing_in_new_record || 0)}</strong>
              </span>
              <span>
                مواد متطابقة: <strong className="mono">{formatNumber(summary.unchanged || 0)}</strong>
              </span>
            </div>

            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {[
                ['all', 'الكل'],
                ['text_changed', 'المعدّلة'],
                ['added', 'المضافة'],
                ['missing_in_new_record', 'المحذوفة'],
              ].map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`chip ${filterType === key ? 'active' : ''}`}
                  onClick={() => setFilterType(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* Side-by-Side Statutory Diff Cards */}
          {filteredChanges.length ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              {filteredChanges.map((item) => {
                const [badgeText, badgeCls] = CHANGE_BADGES[item.change] || [item.change, 'badge-neutral'];
                return (
                  <article className="diff-card" key={item.article_number}>
                    <header className="diff-card-header">
                      <strong>المادة ({item.article_number})</strong>
                      <span className={`badge ${badgeCls}`}>{badgeText}</span>
                    </header>
                    <div className="diff-columns">
                      <div className="diff-pane">
                        <span className="diff-pane-label">
                          {data.old_law.title} ({data.old_law.law_number}/{data.old_law.year})
                        </span>
                        {item.old_text ? (
                          <p style={{ whiteSpace: 'pre-line', lineHeight: 1.8 }}>{item.old_text}</p>
                        ) : (
                          <p style={{ color: 'var(--on-surface-variant)', fontStyle: 'italic' }}>
                            لم يرد نص مقابل لهذه المادة في السجل الأصلي.
                          </p>
                        )}
                      </div>
                      <div className="diff-pane">
                        <span className="diff-pane-label" style={{ color: 'var(--primary)' }}>
                          {data.new_law.title} ({data.new_law.law_number}/{data.new_law.year})
                        </span>
                        {item.new_text ? (
                          <p style={{ whiteSpace: 'pre-line', lineHeight: 1.8 }}>{item.new_text}</p>
                        ) : (
                          <p style={{ color: 'var(--on-surface-variant)', fontStyle: 'italic' }}>
                            لم يرد نص مقابل لهذه المادة في السجل المقارن.
                          </p>
                        )}
                      </div>
                    </div>
                    {item.diff?.length > 0 && (
                      <div style={{ padding: '12px 18px', borderBlockStart: '1px solid var(--outline-variant)', display: 'flex', flexDirection: 'column', gap: 4 }}>
                        <span className="diff-pane-label">تفصيل الأسطر المتغيرة:</span>
                        {item.diff.map((d, idx) => (
                          <div key={idx} className={`diff-line ${d.change}`}>
                            <strong>{d.change === 'added' ? '+ ' : '− '}</strong>
                            {d.text}
                          </div>
                        ))}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          ) : (
            <EmptyState
              title="لا توجد فروقات نصية تحت هذا التصنيف"
              description="النصوص المتاحة متطابقة أو أن أحد السجلين لا يحتوي على مواد مفصولة بعد."
            />
          )}
        </>
      )}
    </>
  );
}

export function TimelineView({ laws = [] }) {
  const [lawId, setLawId] = useState('');
  const [asOf, setAsOf] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [timelineData, setTimelineData] = useState(null);
  const [scd2Chains, setScd2Chains] = useState(null);

  async function loadTimeline(e) {
    if (e) e.preventDefault();
    if (!lawId) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiCall(
        `/api/laws/${lawId}/timeline${asOf ? `?as_of=${encodeURIComponent(asOf)}` : ''}`
      );
      setTimelineData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function loadScd2Windows() {
    setBusy(true);
    setError('');
    try {
      const res = await apiCall('/api/scd2/chains');
      setScd2Chains(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className="page-header">
        <div>
          <p className="eyebrow">التتبع التاريخي وسريان النصوص · Temporal Lineage</p>
          <h1>الخط الزمني ونوافذ السريان (SCD2)</h1>
          <p className="page-subtitle">
            فصل صارم بين تاريخ الإصدار وتاريخ النشر وتاريخ بدء النفاذ، مع إبقاء التواريخ المجهولة معلّمة دون تخمين.
          </p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={loadScd2Windows}>
          <Clock3 size={16} /> عرض جدول نوافذ SCD2 بالمستودع
        </button>
      </section>

      {error && <NoticeBanner variant="error">{error}</NoticeBanner>}

      <section className="surface-card">
        <form onSubmit={loadTimeline} className="form-grid">
          <label className="field" style={{ gridColumn: 'span 2' }}>
            <span>اختر التشريع لعرض تاريخ نسخه ومواده</span>
            <select value={lawId} onChange={(e) => setLawId(e.target.value)} required>
              <option value="">اختر قانونًا أو لائحة...</option>
              {laws.map((l) => (
                <option key={l.law_id} value={l.law_id}>
                  {l.title} ({l.law_number}/{l.year})
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>تقييم الحالة بتاريخ (اختياري)</span>
            <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
          </label>
          <button type="submit" className="btn btn-primary" disabled={!lawId || busy}>
            {busy ? 'جارٍ التحميل...' : 'عرض الخط الزمني'}
          </button>
        </form>
      </section>

      {scd2Chains?.chains?.length > 0 && (
        <section className="surface-card">
          <div className="card-header-row">
            <div>
              <h2>سلاسل النسخ الزمنية الموثقة (dbt SCD Type 2 Windows)</h2>
              <p>نوافذ السريان المتتابعة لقانون حماية المنافسة 3/2005 ولائحته التنفيذية 1316/2005.</p>
            </div>
            <CsvExportButton
              filename="mizan-scd2-windows.csv"
              columns={[
                { label: 'السلسلة الأساسية', accessor: 'base_doc_id' },
                { label: 'معرف النسخة', accessor: 'version_doc_id' },
                { label: 'العنوان', accessor: 'title_ar' },
                { label: 'بداية النفاذ', accessor: 'valid_from' },
                { label: 'نهاية النفاذ', accessor: 'valid_to' },
                { label: 'حالة التاريخ', accessor: 'date_status' },
              ]}
              rows={scd2Chains.chains}
            />
          </div>
          <ResponsiveTable
            ariaLabel="نوافذ السريان الزمنية SCD2"
            rowKey={(r) => r.chain_entry_id || `${r.base_doc_id}-${r.version_doc_id}`}
            columns={[
              { key: 'base_doc_id', label: 'السلسلة', render: (r) => <span className="mono">{r.base_doc_id}</span> },
              {
                key: 'title_ar',
                label: 'النسخة التشريعية',
                render: (r) => (
                  <strong>
                    {r.title_ar} ({r.doc_number}/{r.doc_year})
                  </strong>
                ),
              },
              { key: 'issued_on', label: 'تاريخ الإصدار', render: (r) => <span className="mono">{r.issued_on || '—'}</span> },
              { key: 'valid_from', label: 'بداية النفاذ', render: (r) => <span className="mono">{r.valid_from || 'غير معروف'}</span> },
              {
                key: 'valid_to',
                label: 'نهاية النفاذ',
                render: (r) => <span className="mono">{r.valid_to || (r.is_current_known ? 'سارٍ حاليًا' : 'غير معروف')}</span>,
              },
              {
                key: 'date_status',
                label: 'حالة التاريخ',
                render: (r) => (
                  <span className={`badge ${r.date_status === 'known' ? 'badge-success' : 'badge-warning'}`}>
                    {r.date_status === 'known' ? 'موثق التاريخ' : 'تاريخ مجهول (لا يُخمّن)'}
                  </span>
                ),
              },
            ]}
            rows={scd2Chains.chains}
          />
        </section>
      )}

      {timelineData && (
        <section style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <NoticeBanner variant="warn">{timelineData.warning}</NoticeBanner>
          <div className="timeline-list">
            {timelineData.versions.map((v) => (
              <article key={v.version_id} className="timeline-node">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBlockEnd: 8 }}>
                  <strong>
                    {timelineData.law.title} — المادة ({v.article_number || 'كامل النص'})
                  </strong>
                  <VerificationBadge isVerified={v.is_verified} temporalStatus={v.temporal_status} />
                </div>
                <p style={{ fontSize: 12, color: 'var(--on-surface-variant)', marginBlockEnd: 8 }}>
                  النشر: <span className="mono">{v.published_on || 'غير مسجل'}</span> · بدء السريان:{' '}
                  <span className="mono">{v.effective_from || 'غير مسجل'}</span> · انتهاء السريان:{' '}
                  <span className="mono">{v.effective_to || 'مستمر / غير مسجل'}</span>
                </p>
                <div className="statutory-excerpt" style={{ fontSize: 14 }}>{v.content}</div>
              </article>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
