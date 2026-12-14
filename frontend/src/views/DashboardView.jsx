import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CalendarClock,
  CheckCircle2,
  Clock3,
  ExternalLink,
  FileCheck2,
  GitCompareArrows,
  Landmark,
  RefreshCw,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { EmptyState, NoticeBanner, StatCard, TierBadge } from '../components/UI';
import { apiCall, formatNumber } from '../utils/api';

export default function DashboardView({
  analytics,
  relations,
  loading,
  onRefresh,
  query,
  setQuery,
  asOf,
  setAsOf,
  onSearch,
  onNavigate,
}) {
  const metrics = analytics?.metrics || {};
  const edges = relations?.edges || [];
  const sources = analytics?.source_freshness || [];

  // Point-in-Time SCD2 In-Force Resolver State (Qanun Pulse flagship question!)
  const [chainsMeta, setChainsMeta] = useState([]);
  const [selectedChain, setSelectedChain] = useState('law_3_2005');
  const [inForceDate, setInForceDate] = useState('2016-01-01');
  const [inForceResult, setInForceResult] = useState(null);
  const [inForceBusy, setInForceBusy] = useState(false);

  useEffect(() => {
    apiCall('/api/scd2/chains')
      .then((res) => {
        if (res.base_documents?.length) {
          setChainsMeta(res.base_documents);
          setSelectedChain(res.base_documents[0].base_doc_id);
        }
      })
      .catch(() => {});
  }, []);

  async function checkInForce(e) {
    if (e) e.preventDefault();
    if (!selectedChain || !inForceDate) return;
    setInForceBusy(true);
    try {
      const res = await apiCall(
        `/api/scd2/in-force?base_doc_id=${encodeURIComponent(selectedChain)}&as_of=${encodeURIComponent(inForceDate)}`
      );
      setInForceResult(res);
    } catch {
      setInForceResult(null);
    } finally {
      setInForceBusy(false);
    }
  }

  return (
    <>
      <section className="page-header">
        <div>
          <p className="eyebrow">بوصلة العدل · مساحة العمل التشريعية</p>
          <h1>لوحة المعلومات القانونية</h1>
          <p className="page-subtitle">
            ابحث في التشريعات، احسم النسخة السارية في أي تاريخ، وراجع علاقات التعديل وحداثة المصادر.
          </p>
        </div>
        <div className="header-actions">
          <button type="button" className="btn btn-secondary" onClick={() => onNavigate('compare')}>
            <GitCompareArrows size={16} /> مقارنة قانونين
          </button>
          <button type="button" className="btn btn-primary" onClick={() => onNavigate('search')}>
            <Search size={16} /> بحث متقدم
          </button>
        </div>
      </section>

      {/* Primary Search Workbench */}
      <section className="surface-card">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            onSearch(query, asOf);
          }}
          className="form-grid"
        >
          <label className="field" style={{ gridColumn: 'span 2' }}>
            <span>عبارة البحث أو رقم المادة (يدعم تطبيع الهمزات والأرقام العربية)</span>
            <div className="input-icon-wrap">
              <Search size={17} />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="مثال: المادة ١٤٧ مدني، إجازة الوضع، حماية المنافسة، الضريبة العقارية..."
              />
            </div>
          </label>
          <label className="field">
            <span>تاريخ النفاذ المطلوب (اختياري)</span>
            <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
          </label>
          <button type="submit" className="btn btn-primary">
            <Search size={16} /> بحث في المواد
          </button>
        </form>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>عمليات بحث سريعة:</span>
          {['المادة 147', 'قانون العمل', 'إجازة', 'حماية المنافسة', 'التأمينات الاجتماعية'].map((chip) => (
            <button key={chip} type="button" className="chip" onClick={() => onSearch(chip, asOf)}>
              {chip}
            </button>
          ))}
        </div>
      </section>

      {/* KPI Metrics Row */}
      <section className="kpi-grid" aria-label="مؤشرات المستودع">
        <StatCard
          label="التشريعات المسجلة"
          value={metrics.laws}
          note={`${formatNumber(metrics.laws_with_articles || 0)} تشريع بنص مواد مهيكل`}
          Icon={Landmark}
          loading={loading}
        />
        <StatCard
          label="المواد والنسخ النصية"
          value={metrics.versions ?? metrics.articles}
          note={`${formatNumber(metrics.articles || 0)} مادة فريدة مفصولة`}
          Icon={FileCheck2}
          loading={loading}
        />
        <StatCard
          label="النسخ الموثقة بالمصدر"
          value={metrics.verified_versions}
          note={`${formatNumber(metrics.scd2_version_windows || 0)} نافذة سريان زمنية (SCD2)`}
          Icon={ShieldCheck}
          loading={loading}
        />
        <StatCard
          label="ملاحظات فحص الجودة"
          value={metrics.failed_quality_checks}
          note="سجلات محجورة أو تحتاج مراجعة محرر"
          Icon={AlertTriangle}
          tone={Number(metrics.failed_quality_checks) > 0 ? 'warn' : 'default'}
          loading={loading}
        />
      </section>

      {/* Point-in-Time SCD2 Resolver Widget */}
      <section className="surface-card accent-border">
        <div className="card-header-row">
          <div>
            <h2>ما النسخة السارية من التشريع في تاريخ محدد؟ (SCD Type 2 Resolver)</h2>
            <p>استعلام حتمي على نوافذ السريان الموثقة بالمستودع دون تخمين التواريخ غير المؤكدة.</p>
          </div>
          <CalendarClock size={20} style={{ color: 'var(--primary)' }} />
        </div>

        <form onSubmit={checkInForce} className="form-grid">
          <label className="field" style={{ gridColumn: 'span 2' }}>
            <span>السلسلة التشريعية الموثقة</span>
            <select value={selectedChain} onChange={(e) => setSelectedChain(e.target.value)}>
              {chainsMeta.length ? (
                chainsMeta.map((b) => (
                  <option key={b.base_doc_id} value={b.base_doc_id}>
                    {b.title_ar} ({b.doc_number}/{b.doc_year})
                  </option>
                ))
              ) : (
                <>
                  <option value="law_3_2005">قانون حماية المنافسة ومنع الممارسات الاحتكارية (3/2005)</option>
                  <option value="reg_1316_2005">اللائحة التنفيذية لقانون حماية المنافسة (1316/2005)</option>
                </>
              )}
            </select>
          </label>
          <label className="field">
            <span>التاريخ محل الفحص</span>
            <input type="date" value={inForceDate} onChange={(e) => setInForceDate(e.target.value)} required />
          </label>
          <button type="submit" className="btn btn-primary" disabled={inForceBusy}>
            {inForceBusy ? 'جارٍ الحسم...' : 'احسم النسخة السارية'}
          </button>
        </form>

        {inForceResult && (
          <div className="surface-subtle" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {inForceResult.in_force_version ? (
              <>
                <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                  <strong>
                    النسخة النافذة في <span className="mono">{inForceResult.as_of}</span>:{' '}
                    {inForceResult.in_force_version.title_ar} — رقم{' '}
                    {inForceResult.in_force_version.doc_number}/{inForceResult.in_force_version.doc_year}
                  </strong>
                  <span className="badge badge-success">
                    نافذ من {inForceResult.in_force_version.valid_from} إلى{' '}
                    {inForceResult.in_force_version.valid_to || 'الآن (مفتوح)'}
                  </span>
                </div>
                {inForceResult.in_force_version.source_note && (
                  <p style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>
                    ملاحظة المصدر: {inForceResult.in_force_version.source_note}
                  </p>
                )}
              </>
            ) : (
              <strong>لا توجد نسخة مؤرخة سارية قبل التاريخ المحدد ({inForceResult.as_of}).</strong>
            )}
            <p style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>{inForceResult.note}</p>
          </div>
        )}
      </section>

      {/* Two-Column Relations + Source Freshness */}
      <div className="grid-2">
        <section className="surface-card">
          <div className="card-header-row">
            <div>
              <h2>العلاقات التشريعية المسجلة</h2>
              <p>روابط التعديل واللوائح المرتبطة في قاعدة البيانات.</p>
            </div>
            <button type="button" className="btn btn-ghost" onClick={() => onNavigate('graph')}>
              خريطة العلاقات <ArrowLeft size={15} />
            </button>
          </div>
          {edges.length ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {edges.slice(0, 5).map((edge) => (
                <article
                  key={edge.amendment_id}
                  className="surface-subtle"
                  style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}
                >
                  <div>
                    <strong style={{ fontSize: 13 }}>
                      {edge.old_title} ← {edge.new_title}
                    </strong>
                    <p style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>
                      {edge.relationship} · {edge.evidence_note || 'علاقة تشريعية موثقة'}
                    </p>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <time style={{ fontSize: 12 }}>{edge.effective_date || edge.published_on || 'غير محدد'}</time>
                    {edge.source_url && (
                      <a href={edge.source_url} target="_blank" rel="noreferrer" aria-label="فتح المصدر">
                        <ExternalLink size={14} />
                      </a>
                    )}
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <EmptyState
              title="لا توجد علاقات معتمدة معروضة بعد"
              description="تظهر هنا علاقات التعديل المعتمدة فور تحميل قاعدة البيانات."
            />
          )}
        </section>

        <section className="surface-card">
          <div className="card-header-row">
            <div>
              <h2>حداثة المصادر القانونية</h2>
              <p>توزيع النسخ النصية وتاريخ آخر جمع لكل مصدر.</p>
            </div>
            <CheckCircle2 size={18} style={{ color: 'var(--success)' }} />
          </div>
          {sources.length ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 9 }}>
              {sources.slice(0, 5).map((src, i) => (
                <div
                  key={`${src.source_url}-${i}`}
                  className="surface-subtle"
                  style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}
                >
                  <div style={{ minInlineSize: 0 }}>
                    <strong style={{ fontSize: 13, display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {src.source_name || src.source_url}
                    </strong>
                    <span style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>
                      {formatNumber(src.versions)} نسخة · موثق: {formatNumber(src.verified_count || 0)}
                    </span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <TierBadge tier={src.source_tier} />
                    <time style={{ fontSize: 12 }}>{src.last_seen ? String(src.last_seen).slice(0, 10) : '—'}</time>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="لا توجد مؤشرات مصادر بعد"
              description="ستظهر إحصاءات المصادر بعد تشغيل الترحيلات ومحمّل البذور."
            />
          )}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12, color: 'var(--on-surface-variant)', paddingBlockStart: 8, borderBlockStart: '1px solid var(--outline-variant)' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <Clock3 size={14} /> آخر تشغيل لخط الأنابيب:
            </span>
            <strong className="mono">
              {metrics.last_pipeline_run ? String(metrics.last_pipeline_run).slice(0, 10) : 'غير مسجل'}
            </strong>
          </div>
        </section>
      </div>

      <NoticeBanner>
        <strong>منهج بوصلة العدل:</strong> المؤشرات مأخوذة مباشرة من قاعدة البيانات PostgreSQL دون أرقام
        تجريبية. النصوص غير المراجعة تظل موسومة بوضوح ولا تُقدّم كحقيقة قانونية نافذة.
        <button
          type="button"
          className="btn btn-ghost"
          style={{ marginInlineStart: 12 }}
          disabled={loading}
          onClick={onRefresh}
        >
          <RefreshCw size={14} /> تحديث المؤشرات
        </button>
      </NoticeBanner>
    </>
  );
}
