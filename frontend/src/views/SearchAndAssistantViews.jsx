import { useState } from 'react';
import { BookOpen, Filter, Scale, Search } from 'lucide-react';
import {
  CsvExportButton,
  EmptyState,
  NoticeBanner,
  SourceList,
  VerificationBadge,
} from '../components/UI';
import { apiCall } from '../utils/api';

const SEARCH_CSV_COLS = [
  { label: 'رقم القانون', accessor: 'law_number' },
  { label: 'السنة', accessor: 'year' },
  { label: 'عنوان التشريع', accessor: 'title' },
  { label: 'رقم المادة', accessor: 'article_number' },
  { label: 'موثق', accessor: (r) => (r.is_verified ? 'نعم' : 'لا') },
  { label: 'بداية السريان', accessor: 'effective_from' },
  { label: 'نهاية السريان', accessor: 'effective_to' },
  { label: 'المصدر', accessor: 'source_url' },
  { label: 'النص', accessor: 'content' },
];

export function SearchView({ initialQuery = '', initialAsOf = '', laws = [] }) {
  const [q, setQ] = useState(initialQuery);
  const [asOf, setAsOf] = useState(initialAsOf);
  const [category, setCategory] = useState('');
  const [year, setYear] = useState('');
  const [sourceTier, setSourceTier] = useState('');
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  // Law Full Reader state
  const [selectedLawId, setSelectedLawId] = useState('');
  const [lawDetail, setLawDetail] = useState(null);
  const [lawBusy, setLawBusy] = useState(false);

  async function executeSearch(e) {
    if (e) e.preventDefault();
    if (!q.trim()) return;
    setBusy(true);
    setError('');
    try {
      const params = new URLSearchParams({ q: q.trim(), limit: '25' });
      if (asOf) params.set('as_of', asOf);
      if (category) params.set('category', category);
      if (year) params.set('year', year);
      if (sourceTier) params.set('source_tier', sourceTier);
      if (verifiedOnly) params.set('verified_only', 'true');
      const data = await apiCall(`/api/search?${params.toString()}`);
      setResult(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function inspectLaw(id) {
    setSelectedLawId(id);
    if (!id) {
      setLawDetail(null);
      return;
    }
    setLawBusy(true);
    try {
      const detail = await apiCall(`/api/laws/${id}`);
      setLawDetail(detail);
    } catch (err) {
      setError(err.message);
    } finally {
      setLawBusy(false);
    }
  }

  return (
    <>
      <section className="page-header">
        <div>
          <p className="eyebrow">البحث التشريعي الهجين · تطبيع اللغة العربية</p>
          <h1>البحث في القوانين والمواد</h1>
          <p className="page-subtitle">
            يعالج الاختلافات الإملائية (أ/إ/آ، التاء المربوطة، التشكيل، والأرقام الشرقية ١٢٣) مع فلاتر التصنيف والسريان.
          </p>
        </div>
        {result?.results?.length > 0 && (
          <CsvExportButton
            filename={`mizan-search-${new Date().toISOString().slice(0, 10)}.csv`}
            columns={SEARCH_CSV_COLS}
            rows={result.results}
          />
        )}
      </section>

      {error && <NoticeBanner variant="error">{error}</NoticeBanner>}

      <section className="surface-card">
        <form onSubmit={executeSearch} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="form-grid">
            <label className="field" style={{ gridColumn: 'span 2' }}>
              <span>عبارة البحث أو رقم المادة</span>
              <div className="input-icon-wrap">
                <Search size={17} />
                <input
                  type="search"
                  required
                  minLength={1}
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="ابحث بكلمة مفتاحية أو رقم مادة (مثال: 147، إجازة سنوية، التركز الاقتصادي)..."
                />
              </div>
            </label>
            <label className="field">
              <span>تاريخ النفاذ (اختياري)</span>
              <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
            </label>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              <Search size={16} /> {busy ? 'جارٍ البحث...' : 'تنفيذ البحث'}
            </button>
          </div>

          <div className="form-grid" style={{ paddingBlockStart: 10, borderBlockStart: '1px solid var(--outline-variant)' }}>
            <label className="field">
              <span>
                <Filter size={13} /> التصنيف التشريعي
              </span>
              <select value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="">كل التصنيفات</option>
                <option value="قانون">قانون</option>
                <option value="لائحة">لائحة تنفيذية</option>
                <option value="قرار">قرار</option>
                <option value="مرسوم">مرسوم</option>
                <option value="اتفاقية">اتفاقية</option>
              </select>
            </label>

            <label className="field">
              <span>سنة الإصدار</span>
              <input
                type="number"
                min="1800"
                max="2100"
                placeholder="مثال: 2025"
                value={year}
                onChange={(e) => setYear(e.target.value)}
              />
            </label>

            <label className="field">
              <span>درجة المصدر</span>
              <select value={sourceTier} onChange={(e) => setSourceTier(e.target.value)}>
                <option value="">كل المصادر</option>
                <option value="official_gazette">الجريدة الرسمية</option>
                <option value="government">بوابة حكومية رسمية</option>
                <option value="secondary">أرشيف ثانوي</option>
              </select>
            </label>

            <label className="field" style={{ flexDirection: 'row', alignItems: 'center', gap: 8, paddingBlockEnd: 8 }}>
              <input
                type="checkbox"
                checked={verifiedOnly}
                onChange={(e) => setVerifiedOnly(e.target.checked)}
              />
              <span>المواد الموثقة السارية فقط</span>
            </label>
          </div>
        </form>
      </section>

      {result && (
        <section style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <span style={{ fontSize: 13, color: 'var(--on-surface-variant)' }}>
              عدد النتائج: <strong>{result.count ?? result.results?.length ?? 0}</strong> · نمط الاسترجاع:{' '}
              <span className="mono">{result.retrieval_mode}</span>
              {result.normalized_query ? ` · الصيغة المطبّعة: «${result.normalized_query}»` : ''}
            </span>
          </div>
          <NoticeBanner variant="warn">{result.currentness_warning}</NoticeBanner>
          {result.results?.length ? (
            <SourceList items={result.results} />
          ) : (
            <EmptyState
              title="لا توجد مواد مطابقة لمعايير البحث"
              description="جرّب تخفيف الفلاتر أو إلغاء تقييد تاريخ النفاذ لعرض السجلات قيد المراجعة."
            />
          )}
        </section>
      )}

      {/* Full Law Article Browser */}
      <section className="surface-card">
        <div className="card-header-row">
          <div>
            <h2>مستعرض نصوص التشريعات الكامل</h2>
            <p>اختر أي تشريع مسجل لعرض جميع مواده مرتبة ترتيبًا قانونيًا رقميًا.</p>
          </div>
          <BookOpen size={19} style={{ color: 'var(--primary)' }} />
        </div>
        <select value={selectedLawId} onChange={(e) => inspectLaw(e.target.value)}>
          <option value="">اختر تشريعًا لاستعراض مواده...</option>
          {laws.map((l) => (
            <option key={l.law_id} value={l.law_id}>
              {l.title} ({l.law_number}/{l.year}) {l.article_count !== undefined ? `— ${l.article_count} مادة` : ''}
            </option>
          ))}
        </select>

        {lawBusy && <p style={{ fontSize: 13 }}>جارٍ تحميل مواد التشريع...</p>}
        {lawDetail && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="surface-subtle" style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
              <div>
                <strong>
                  {lawDetail.law.title} — رقم {lawDetail.law.law_number} لسنة {lawDetail.law.year}
                </strong>
                <p style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>
                  التصنيف: {lawDetail.law.category} · عدد المواد المفصولة: {lawDetail.articles.length}
                </p>
              </div>
              <VerificationBadge isVerified={lawDetail.law.text_status === 'verified'} />
            </div>
            {lawDetail.articles.length ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxBlockSize: 480, overflowY: 'auto' }}>
                {lawDetail.articles.map((art) => (
                  <article key={art.article_id || art.article_number} className="surface-subtle">
                    <strong style={{ color: 'var(--primary)', display: 'block', marginBlockEnd: 6 }}>
                      المادة ({art.article_number})
                    </strong>
                    <p style={{ whiteSpace: 'pre-line', lineHeight: 1.8 }}>{art.content}</p>
                  </article>
                ))}
              </div>
            ) : (
              <EmptyState
                title="لا يتوفر نص مواد مهيكل لهذا السجل"
                description="هذا المستند مسجل كبيانات مرجعية/سلسلة تعديل بدون طبقة نصية مقروءة."
              />
            )}
          </div>
        )}
      </section>
    </>
  );
}

export function AssistantView() {
  const [query, setQuery] = useState('');
  const [asOf, setAsOf] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [data, setData] = useState(null);

  async function askAssistant(e) {
    e.preventDefault();
    if (query.trim().length < 3) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiCall('/api/assistant', {
        method: 'POST',
        body: JSON.stringify({ query: query.trim(), as_of: asOf || null }),
      });
      setData(res);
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
          <p className="eyebrow">الاسترجاع المعزز بالمصادر الموثقة · Grounded Legal RAG</p>
          <h1>المساعد القانوني المقيد بالمصدر</h1>
          <p className="page-subtitle">
            يسترجع حصريًا من النسخ المعتمدة السارية في التاريخ المطلوب، ويمتنع تلقائيًا عن الجزم عند غياب مصدر موثق.
          </p>
        </div>
        <Scale size={24} style={{ color: 'var(--primary)' }} />
      </section>

      {error && <NoticeBanner variant="error">{error}</NoticeBanner>}

      <section className="surface-card">
        <form onSubmit={askAssistant} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <label className="field">
            <span>السؤال التشريعي</span>
            <textarea
              required
              minLength={3}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="مثال: ما ضوابط إجازة الوضع في قانون العمل؟ أو ما حكم الإثراء بلا سبب واسترداد غير المستحق في القانون المدني؟"
            />
          </label>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', flexWrap: 'wrap', gap: 12 }}>
            <label className="field" style={{ maxInlineSize: 240 }}>
              <span>تقييم السريان في تاريخ (اختياري)</span>
              <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
            </label>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              <Scale size={16} /> {busy ? 'جارٍ الاسترجاع والتحقق...' : 'استخرج الحكم والمصادر'}
            </button>
          </div>
        </form>
        <NoticeBanner>
          خصوصية الاستعلام: لا يخزن النظام نص سؤالك في قاعدة البيانات؛ يُسجل فقط تجزئة <code>SHA-256</code>{' '}
          مجهولة الهوية في جدول <code>fact_legal_queries</code> لأغراض مراقبة الجودة.
        </NoticeBanner>
      </section>

      {data && (
        <section style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <article className="surface-card accent-border">
            <div className="card-header-row">
              <h2>النتيجة والاستشهادات</h2>
              <span className="mono badge badge-neutral">
                {data.status} · {data.retrieval_mode}
              </span>
            </div>
            <p style={{ fontSize: 15, lineHeight: 1.85, whiteSpace: 'pre-line' }}>
              {data.answer ||
                (data.sources?.length
                  ? 'تم استرجاع المقاطع الموثقة ذات الصلة أدناه (لم يُضبط مزود توليد لغوي OPENAI_API_KEY / LLM_MODEL، لذا يعرض النظام النصوص الموثقة مباشرة دون توليد).'
                  : 'امتنع المساعد عن إصدار إجابة جازمة لعدم توفر نسخة معتمدة تغطي هذا السؤال في التاريخ المحدد.')}
            </p>
            <NoticeBanner variant="warn">{data.disclaimer}</NoticeBanner>
          </article>

          {data.sources?.length > 0 && (
            <div>
              <h3 style={{ marginBlockEnd: 10 }}>المصادر الموثقة المعتمدة ({data.sources.length})</h3>
              <SourceList items={data.sources} citationPrefix="S" />
            </div>
          )}

          {data.unverified_references?.length > 0 && (
            <div>
              <h3 style={{ marginBlockEnd: 10 }}>
                مراجع مسجلة قيد المراجعة التحريرية (غير معتمدة للإفتاء الآلي — {data.unverified_references.length})
              </h3>
              <SourceList items={data.unverified_references} citationPrefix="U" />
            </div>
          )}
        </section>
      )}
    </>
  );
}
