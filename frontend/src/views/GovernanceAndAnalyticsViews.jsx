import { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Bell,
  BookOpenCheck,
  CheckCircle2,
  Database,
  ExternalLink,
  KeyRound,
  Network,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import {
  CsvExportButton,
  EmptyState,
  NoticeBanner,
  ResponsiveTable,
  StatCard,
  TierBadge,
  VerificationBadge,
} from '../components/UI';
import { apiCall, formatNumber } from '../utils/api';

export function ProceduresView() {
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [data, setData] = useState(null);

  async function loadProcedures(queryText = q) {
    setBusy(true);
    setError('');
    try {
      const res = await apiCall(
        `/api/procedures${queryText ? `?q=${encodeURIComponent(queryText)}` : ''}`
      );
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    loadProcedures('');
  }, []);

  return (
    <>
      <section className="page-header">
        <div>
          <p className="eyebrow">الخدمات والإجراءات الحكومية الموثقة</p>
          <h1>دليل الإجراءات القانونية</h1>
          <p className="page-subtitle">
            يعرض حصريًا الإجراءات والمستندات التي راجعها محرر مختص من مصدر حكومي رسمي؛ لا يولّد النظام خطوات إجرائية تلقائيًا.
          </p>
        </div>
        <BookOpenCheck size={24} style={{ color: 'var(--primary)' }} />
      </section>

      {error && <NoticeBanner variant="error">{error}</NoticeBanner>}

      <section className="surface-card">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadProcedures(q);
          }}
          className="form-grid"
        >
          <label className="field" style={{ gridColumn: 'span 3' }}>
            <span>ابحث بموضوع الإجراء أو الجهة المختصة</span>
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="مثال: إصابة عمل، معاش المستحقين، التأمين على العمالة غير المنتظمة..."
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'جارٍ التحميل...' : 'عرض الإجراءات المعتمدة'}
          </button>
        </form>
      </section>

      {data && (
        <>
          {data.pending_unverified_count > 0 && (
            <NoticeBanner variant="warn">
              يوجد حاليًا <strong>{formatNumber(data.pending_unverified_count)}</strong> إجراءً مستوردًا من البذور في
              طابور المراجعة التحريرية؛ يمكنك اعتمادها من تبويب «المراجعة التحريرية» باستخدام رمز المحرر.
            </NoticeBanner>
          )}
          {data.message && <NoticeBanner>{data.message}</NoticeBanner>}
          {data.procedures?.length > 0 && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              {data.procedures.map((p) => (
                <article key={p.procedure_id} className="surface-card">
                  <div className="card-header-row">
                    <div>
                      <h2>{p.title}</h2>
                      <p>
                        المجال: {p.topic} {p.responsible_authority ? `· الجهة: ${p.responsible_authority}` : ''}
                      </p>
                    </div>
                    <VerificationBadge isVerified={true} />
                  </div>
                  <ol style={{ margin: 0, paddingInlineStart: 20, lineHeight: 1.8 }}>
                    {(p.steps || []).map((step, i) => (
                      <li key={i}>{step}</li>
                    ))}
                  </ol>
                  {p.required_documents?.length > 0 && (
                    <div className="surface-subtle">
                      <strong>المستندات المطلوبة:</strong> {p.required_documents.join(' ، ')}
                    </div>
                  )}
                  {p.currentness_note && <NoticeBanner variant="warn">{p.currentness_note}</NoticeBanner>}
                  <div className="source-meta-bar">
                    <span>تاريخ التحقق: <span className="mono">{p.verified_on}</span></span>
                    <a href={p.source_url} target="_blank" rel="noreferrer">
                      المصدر الرسمي <ExternalLink size={13} />
                    </a>
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </>
  );
}

export function GraphView({ laws = [] }) {
  const [lawId, setLawId] = useState('');
  const [includeUnverified, setIncludeUnverified] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [graph, setGraph] = useState(null);

  async function fetchGraph(selectedId = lawId, showAll = includeUnverified) {
    setBusy(true);
    setError('');
    try {
      const params = new URLSearchParams({
        include_unverified: showAll ? 'true' : 'false',
        limit: '200',
      });
      if (selectedId) params.set('law_id', selectedId);
      const res = await apiCall(`/api/graph?${params.toString()}`);
      setGraph(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    fetchGraph('', true);
  }, []);

  const nodes = graph?.nodes || [];
  const edges = graph?.edges || [];

  // Group edges into Stitch Screen _8's 3-column legislative matrix
  const amendsGroup = edges.filter((e) => e.relationship === 'amends' && e.change_type !== 'repeals');
  const regulationsGroup = edges.filter((e) => e.relationship === 'has_regulation' || e.new_category === 'لائحة');
  const otherGroup = edges.filter(
    (e) => !amendsGroup.includes(e) && !regulationsGroup.includes(e)
  );

  // Compute deterministic circular SVG layout for interactive graph visualization
  const svgWidth = 860;
  const svgHeight = 360;
  const cx = svgWidth / 2;
  const cy = svgHeight / 2;
  const rx = 310;
  const ry = 130;
  const positionedNodes = nodes.slice(0, 18).map((n, idx, arr) => {
    const angle = (2 * Math.PI * idx) / Math.max(1, arr.length) - Math.PI / 2;
    return {
      ...n,
      x: Math.round(cx + rx * Math.cos(angle)),
      y: Math.round(cy + ry * Math.sin(angle)),
    };
  });
  const posById = Object.fromEntries(positionedNodes.map((n) => [n.id, n]));

  return (
    <>
      <section className="page-header">
        <div>
          <p className="eyebrow">تحليل الشبكات القانونية · Legislative Lineage Graph</p>
          <h1>علاقات التشريعات والتعديلات</h1>
          <p className="page-subtitle">
            خريطة الروابط القانونية بين التشريعات الأساسية، القوانين المعدِّلة، واللوائح التنفيذية.
          </p>
        </div>
        {edges.length > 0 && (
          <CsvExportButton
            filename="mizan-amendment-graph.csv"
            columns={[
              { label: 'التشريع الأساسي', accessor: 'old_title' },
              { label: 'التشريع المعدل/اللائحة', accessor: 'new_title' },
              { label: 'نوع العلاقة', accessor: 'relationship' },
              { label: 'تاريخ النفاذ', accessor: 'effective_date' },
              { label: 'موثق', accessor: (r) => (r.is_verified ? 'نعم' : 'لا') },
            ]}
            rows={edges}
          />
        )}
      </section>

      {error && <NoticeBanner variant="error">{error}</NoticeBanner>}

      {/* Focal Law Selector Banner (Stitch Screen _8) */}
      <section className="surface-card accent-border">
        <div className="form-grid">
          <label className="field" style={{ gridColumn: 'span 2' }}>
            <span>التشريع المحوري (اختياري لتصفية الشبكة)</span>
            <select
              value={lawId}
              onChange={(e) => {
                setLawId(e.target.value);
                fetchGraph(e.target.value, includeUnverified);
              }}
            >
              <option value="">عرض كامل شبكة العلاقات بالمستودع</option>
              {laws.map((l) => (
                <option key={l.law_id} value={l.law_id}>
                  {l.title} ({l.law_number}/{l.year})
                </option>
              ))}
            </select>
          </label>
          <label className="field" style={{ flexDirection: 'row', alignItems: 'center', gap: 8, paddingBlockEnd: 8 }}>
            <input
              type="checkbox"
              checked={includeUnverified}
              onChange={(e) => {
                setIncludeUnverified(e.target.checked);
                fetchGraph(lawId, e.target.checked);
              }}
            />
            <span>تضمين الروابط قيد المراجعة</span>
          </label>
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            onClick={() => fetchGraph(lawId, includeUnverified)}
          >
            <Network size={16} /> تحديث الشبكة
          </button>
        </div>
      </section>

      {graph?.warning && <NoticeBanner>{graph.warning}</NoticeBanner>}

      {/* Interactive SVG Network Diagram */}
      {positionedNodes.length > 0 && (
        <section className="surface-card">
          <div className="card-header-row">
            <div>
              <h2>المخطط الشبكي التفاعلي للعلاقات ({nodes.length} عقدة · {edges.length} رابط)</h2>
              <p>انقر على أي عقدة لتعيينها تشريعًا محوريًا وتصفية الروابط المرتبطة بها.</p>
            </div>
          </div>
          <div className="graph-svg-wrap">
            <svg
              viewBox={`0 0 ${svgWidth} ${svgHeight}`}
              style={{ inlineSize: '100%', minInlineSize: 640, blockSize: 'auto', display: 'block' }}
              role="img"
              aria-label="مخطط علاقات التشريعات"
            >
              <defs>
                <marker id="arrow-teal" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#0E4D45" />
                </marker>
              </defs>
              {edges.map((e) => {
                const src = posById[e.amending_law_id];
                const tgt = posById[e.amended_law_id];
                if (!src || !tgt) return null;
                return (
                  <line
                    key={e.amendment_id}
                    x1={src.x}
                    y1={src.y}
                    x2={tgt.x}
                    y2={tgt.y}
                    stroke={e.is_verified ? '#0E4D45' : '#8C5A00'}
                    strokeWidth={e.is_verified ? '2' : '1.4'}
                    strokeDasharray={e.is_verified ? undefined : '5,4'}
                    markerEnd="url(#arrow-teal)"
                    opacity="0.78"
                  />
                );
              })}
              {positionedNodes.map((n) => (
                <g
                  key={n.id}
                  transform={`translate(${n.x}, ${n.y})`}
                  style={{ cursor: 'pointer' }}
                  onClick={() => {
                    setLawId(n.id);
                    fetchGraph(n.id, includeUnverified);
                  }}
                >
                  <rect
                    x="-68"
                    y="-18"
                    width="136"
                    height="36"
                    rx="6"
                    fill={lawId === n.id ? '#0E4D45' : '#FFFFFF'}
                    stroke="#0E4D45"
                    strokeWidth="1.5"
                  />
                  <text
                    x="0"
                    y="-2"
                    textAnchor="middle"
                    fill={lawId === n.id ? '#FFFFFF' : '#191C1B'}
                    fontSize="11"
                    fontWeight="600"
                  >
                    {`${n.title || ''}`.slice(0, 20)}
                  </text>
                  <text
                    x="0"
                    y="12"
                    textAnchor="middle"
                    fill={lawId === n.id ? '#CEE5DF' : '#4E635E'}
                    fontSize="10"
                  >
                    {n.number}/{n.year}
                  </text>
                </g>
              ))}
            </svg>
          </div>
        </section>
      )}

      {/* Three-Column Stitch Relation Matrix (Stitch Screen _8) */}
      <div className="grid-3">
        <section className="surface-card">
          <div className="card-header-row">
            <h2>تعديلات تشريعية مباشرة</h2>
            <span className="mono badge badge-warning">{amendsGroup.length}</span>
          </div>
          {amendsGroup.length ? (
            amendsGroup.map((e) => (
              <div key={e.amendment_id} className="surface-subtle" style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <strong style={{ fontSize: 13 }}>
                  {e.new_title} ({e.new_number}/{e.new_year})
                </strong>
                <span style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>
                  يعدّل: {e.old_title} ({e.old_number}/{e.old_year})
                </span>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 4 }}>
                  <span className="mono" style={{ fontSize: 11 }}>{e.effective_date || 'تاريخ غير مسجل'}</span>
                  <VerificationBadge isVerified={e.is_verified} />
                </div>
              </div>
            ))
          ) : (
            <EmptyState title="لا توجد تعديلات مسجلة" />
          )}
        </section>

        <section className="surface-card">
          <div className="card-header-row">
            <h2>اللوائح والقرارات المنفذة</h2>
            <span className="mono badge badge-success">{regulationsGroup.length}</span>
          </div>
          {regulationsGroup.length ? (
            regulationsGroup.map((e) => (
              <div key={e.amendment_id} className="surface-subtle" style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <strong style={{ fontSize: 13 }}>
                  {e.new_title} ({e.new_number}/{e.new_year})
                </strong>
                <span style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>
                  مرتبط بـ: {e.old_title}
                </span>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 4 }}>
                  <span className="mono" style={{ fontSize: 11 }}>{e.effective_date || '—'}</span>
                  <VerificationBadge isVerified={e.is_verified} />
                </div>
              </div>
            ))
          ) : (
            <EmptyState title="لا توجد لوائح مرتبطة" />
          )}
        </section>

        <section className="surface-card">
          <div className="card-header-row">
            <h2>إحالات وعلاقات أخرى</h2>
            <span className="mono badge badge-neutral">{otherGroup.length}</span>
          </div>
          {otherGroup.length ? (
            otherGroup.map((e) => (
              <div key={e.amendment_id} className="surface-subtle">
                <strong style={{ fontSize: 13 }}>{e.new_title}</strong>
                <p style={{ fontSize: 12 }}>{e.evidence_note || e.relationship}</p>
              </div>
            ))
          ) : (
            <EmptyState title="لا توجد إحالات إضافية" description="جميع الروابط مصنفة ضمن التعديلات واللوائح." />
          )}
        </section>
      </div>
    </>
  );
}

export function UpdatesView({ laws = [], subscriberId }) {
  const [lawId, setLawId] = useState('');
  const [topic, setTopic] = useState('');
  const [subs, setSubs] = useState([]);
  const [notifs, setNotifs] = useState([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function refreshAll() {
    setBusy(true);
    try {
      const [subList, notifList] = await Promise.all([
        apiCall(`/api/subscriptions/${subscriberId}/list`),
        apiCall(`/api/subscriptions/${subscriberId}/notifications`),
      ]);
      setSubs(subList);
      setNotifs(notifList);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    refreshAll();
  }, [subscriberId]);

  async function addSubscription(e) {
    e.preventDefault();
    if (!lawId && !topic.trim()) return;
    setBusy(true);
    setError('');
    setMessage('');
    try {
      const res = await apiCall('/api/subscriptions', {
        method: 'POST',
        body: JSON.stringify({
          subscriber_id: subscriberId,
          law_id: lawId || null,
          topic: topic.trim() || null,
        }),
      });
      setMessage(res.created ? 'تم تفعيل متابعة التشريع بنجاح.' : 'أنت تتابع هذا التشريع بالفعل.');
      setTopic('');
      await refreshAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function markRead(notificationId) {
    await apiCall(
      `/api/notifications/${notificationId}/read?subscriber_id=${encodeURIComponent(subscriberId)}`,
      { method: 'PATCH' }
    );
    await refreshAll();
  }

  return (
    <>
      <section className="page-header">
        <div>
          <p className="eyebrow">تنبيهات التعديل الموثقة · بدون بيانات شخصية</p>
          <h1>متابعة التعديلات التشريعية</h1>
          <p className="page-subtitle">
            معرّف المتابعة محلي داخل متصفحك فقط؛ تصدر التنبيهات عند اعتماد نسخ تشريعية جديدة موثقة.
          </p>
        </div>
        <Bell size={24} style={{ color: 'var(--primary)' }} />
      </section>

      {error && <NoticeBanner variant="error">{error}</NoticeBanner>}
      {message && <NoticeBanner>{message}</NoticeBanner>}

      <section className="surface-card">
        <form onSubmit={addSubscription} className="form-grid">
          <label className="field" style={{ gridColumn: 'span 2' }}>
            <span>متابعة تشريع محدد</span>
            <select value={lawId} onChange={(e) => setLawId(e.target.value)}>
              <option value="">اختر قانونًا لمتابعته...</option>
              {laws.map((l) => (
                <option key={l.law_id} value={l.law_id}>
                  {l.title} ({l.law_number}/{l.year})
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>أو متابعة موضوع تشريعي</span>
            <input
              type="text"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="مثال: العمل، الضريبة، التأمينات"
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={(!lawId && !topic.trim()) || busy}>
            <Bell size={16} /> إضافة للمتابعة
          </button>
        </form>
      </section>

      <div className="grid-2">
        <section className="surface-card">
          <div className="card-header-row">
            <h2>التنبيهات غير المقروءة ({notifs.length})</h2>
            <button type="button" className="btn btn-ghost" onClick={refreshAll} disabled={busy}>
              <RefreshCw size={14} /> تحديث
            </button>
          </div>
          {notifs.length ? (
            notifs.map((n) => (
              <article key={n.notification_id} className="surface-subtle" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <strong>
                  {n.title} ({n.law_number}/{n.year}) — المادة {n.article_number}
                </strong>
                <span style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>
                  تاريخ النفاذ: <span className="mono">{n.effective_from || 'غير محدد'}</span>
                </span>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <a href={n.source_url} target="_blank" rel="noreferrer">المصدر الرسمي</a>
                  <button type="button" className="btn btn-secondary" onClick={() => markRead(n.notification_id)}>
                    تحديد كمقروء
                  </button>
                </div>
              </article>
            ))
          ) : (
            <EmptyState title="لا توجد تنبيهات جديدة" description="ستظهر هنا أي نسخة معتمدة جديدة للتشريعات التي تتابعها." />
          )}
        </section>

        <section className="surface-card">
          <h2>اشتراكات المتابعة النشطة ({subs.length})</h2>
          {subs.length ? (
            subs.map((s) => (
              <div key={s.subscription_id} className="surface-subtle" style={{ display: 'flex', justifyContent: 'space-between' }}>
                <strong>{s.law_title ? `${s.law_title} (${s.law_number}/${s.year})` : `موضوع: ${s.topic}`}</strong>
                <span className="mono" style={{ fontSize: 12 }}>{String(s.created_at || '').slice(0, 10)}</span>
              </div>
            ))
          ) : (
            <EmptyState title="لم تضف أي متابعات بعد" />
          )}
        </section>
      </div>
    </>
  );
}

export function AnalyticsView({ initialAnalytics, onRefreshGlobal }) {
  const [data, setData] = useState(initialAnalytics);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (initialAnalytics) setData(initialAnalytics);
  }, [initialAnalytics]);

  async function reload() {
    setBusy(true);
    setError('');
    try {
      const fresh = await apiCall('/api/analytics');
      setData(fresh);
      if (onRefreshGlobal) onRefreshGlobal();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const m = data?.metrics || {};
  const sources = data?.source_freshness || [];
  const quality = data?.quality_breakdown || [];
  const runs = data?.pipeline_runs_by_status || [];

  return (
    <>
      <section className="page-header">
        <div>
          <p className="eyebrow">مراقبة مستودع البيانات · Data Engineering Observability</p>
          <h1>التحليلات وجودة البيانات</h1>
          <p className="page-subtitle">
            مؤشرات حية لطبقات الاستيعاب (Airflow)، عقود الجودة، نوافذ السريان (dbt SCD2)، وحداثة المصادر.
          </p>
        </div>
        <div className="header-actions">
          {sources.length > 0 && (
            <CsvExportButton
              filename="mizan-source-freshness.csv"
              columns={[
                { label: 'المصدر', accessor: 'source_name' },
                { label: 'الرابط', accessor: 'source_url' },
                { label: 'التصنيف', accessor: 'source_tier' },
                { label: 'عدد النسخ', accessor: 'versions' },
                { label: 'النسخ الموثقة', accessor: 'verified_count' },
                { label: 'آخر تحديث', accessor: 'last_seen' },
              ]}
              rows={sources}
            />
          )}
          <button type="button" className="btn btn-primary" onClick={reload} disabled={busy}>
            <RefreshCw size={15} /> {busy ? 'جارٍ التحديث...' : 'تحديث المؤشرات'}
          </button>
        </div>
      </section>

      {error && <NoticeBanner variant="error">{error}</NoticeBanner>}

      {/* Warehouse KPI Grid (Stitch Screen _10) */}
      <section className="kpi-grid">
        <StatCard
          label="إجمالي القوانين واللوائح"
          value={m.laws}
          note={`${formatNumber(m.laws_with_articles || 0)} بنصوص مواد مفصولة`}
          Icon={Database}
        />
        <StatCard
          label="إجمالي المواد المفصولة"
          value={m.articles}
          note={`${formatNumber(m.versions || 0)} لقطة نصية ببصمة SHA-256`}
          Icon={CheckCircle2}
        />
        <StatCard
          label="نوافذ السريان الزمنية (SCD2)"
          value={m.scd2_version_windows}
          note={`${formatNumber(m.verified_amendments || 0)} علاقة تعديل معتمدة`}
          Icon={ShieldCheck}
        />
        <StatCard
          label="فحوص الجودة المحجورة"
          value={m.failed_quality_checks}
          note={`مفاتيح مكررة: ${formatNumber(m.duplicate_law_keys || 0)} · بدون مصدر: ${formatNumber(m.laws_missing_source || 0)}`}
          Icon={AlertTriangle}
          tone={Number(m.failed_quality_checks) > 0 ? 'warn' : 'default'}
        />
      </section>

      <div className="grid-2">
        <section className="surface-card">
          <div className="card-header-row">
            <div>
              <h2>سجل فحوص جودة البيانات (Quality Gate)</h2>
              <p>نتائج الفحص غير المدمّر وحجر السطور المعطوبة قبل التصدير.</p>
            </div>
            <Activity size={18} />
          </div>
          {quality.length ? (
            <ResponsiveTable
              ariaLabel="نتائج فحوص جودة البيانات"
              rowKey={(r) => r.check_name}
              columns={[
                { key: 'check_name', label: 'اسم الفحص', render: (r) => <span className="mono">{r.check_name}</span> },
                { key: 'passed_count', label: 'ناجح', render: (r) => <span className="mono">{formatNumber(r.passed_count)}</span> },
                {
                  key: 'failed_count',
                  label: 'مرفوض / محجور',
                  render: (r) => (
                    <span className={`badge ${r.failed_count > 0 ? 'badge-warning' : 'badge-success'} mono`}>
                      {formatNumber(r.failed_count)}
                    </span>
                  ),
                },
                {
                  key: 'last_checked',
                  label: 'آخر فحص',
                  render: (r) => <span className="mono">{String(r.last_checked || '').slice(0, 10)}</span>,
                },
              ]}
              rows={quality}
            />
          ) : (
            <EmptyState title="لا توجد مخالفات جودة مسجلة" description="جميع السجلات المستوردة اجتازت الفحص الهيكلي." />
          )}
        </section>

        <section className="surface-card">
          <div className="card-header-row">
            <div>
              <h2>حالة تشغيل خطوط البيانات (Pipeline Runs)</h2>
              <p>ملخص تنفيذ مهام Airflow والمحمّل المحلي في جدول scrape_log.</p>
            </div>
          </div>
          {runs.length ? (
            <ResponsiveTable
              ariaLabel="حالة تشغيل خطوط البيانات"
              rowKey={(r) => r.status}
              columns={[
                { key: 'status', label: 'حالة التشغيل', render: (r) => <strong>{r.status}</strong> },
                { key: 'runs', label: 'عدد المرات', render: (r) => <span className="mono">{formatNumber(r.runs)}</span> },
              ]}
              rows={runs}
            />
          ) : (
            <EmptyState
              title="لا توجد تشغيلات مسجلة في scrape_log بعد"
              description={`عدد استعلامات المساعد المجهولة المسجلة: ${formatNumber(m.anonymized_queries_logged || 0)}`}
            />
          )}
        </section>
      </div>

      <section className="surface-card">
        <div className="card-header-row">
          <div>
            <h2>تغطية وحداثة المصادر القانونية</h2>
            <p>توزيع اللقطات النصية حسب المصدر ودرجة الموثوقية.</p>
          </div>
        </div>
        {sources.length ? (
          <ResponsiveTable
            ariaLabel="حداثة المصادر القانونية"
            rowKey={(r, i) => `${r.source_url}-${i}`}
            columns={[
              { key: 'source_name', label: 'المصدر', render: (r) => <strong>{r.source_name}</strong> },
              { key: 'source_tier', label: 'الدرجة', render: (r) => <TierBadge tier={r.source_tier} /> },
              { key: 'versions', label: 'إجمالي النسخ', render: (r) => <span className="mono">{formatNumber(r.versions)}</span> },
              { key: 'verified_count', label: 'موثق', render: (r) => <span className="mono">{formatNumber(r.verified_count)}</span> },
              {
                key: 'last_seen',
                label: 'آخر جمع',
                render: (r) => <span className="mono">{String(r.last_seen || '').slice(0, 10)}</span>,
              },
            ]}
            rows={sources}
          />
        ) : (
          <EmptyState title="لم تُحمّل مصادر بعد" />
        )}
      </section>
    </>
  );
}

export function AdminGovernanceView({ onVerified }) {
  const [token, setToken] = useState(() => sessionStorage.getItem('mizan-admin-token') || '');
  const [pending, setPending] = useState(null);
  const [effectiveDate, setEffectiveDate] = useState(new Date().toISOString().slice(0, 10));
  const [tier, setTier] = useState('official_gazette');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function loadQueue(e) {
    if (e) e.preventDefault();
    if (!token.trim()) return;
    sessionStorage.setItem('mizan-admin-token', token.trim());
    setBusy(true);
    setError('');
    try {
      const res = await apiCall('/api/admin/pending?limit=25', {
        headers: { 'X-Admin-Token': token.trim() },
      });
      setPending(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function approveVersion(versionId) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await apiCall(`/api/admin/versions/${versionId}/verify`, {
        method: 'POST',
        headers: { 'X-Admin-Token': token.trim() },
        body: JSON.stringify({
          effective_from: effectiveDate,
          source_tier: tier,
        }),
      });
      setNotice('تم توثيق النسخة التشريعية واعتماد تاريخ سريانها بنجاح.');
      await loadQueue();
      if (onVerified) onVerified();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function approveProcedure(procedureId) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await apiCall(`/api/admin/procedures/${procedureId}/verify`, {
        method: 'POST',
        headers: { 'X-Admin-Token': token.trim() },
        body: JSON.stringify({ verified_on: effectiveDate }),
      });
      setNotice('تم اعتماد الإجراء ونشره في دليل الإجراءات الموثقة.');
      await loadQueue();
      if (onVerified) onVerified();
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
          <p className="eyebrow">حوكمة البيانات القانونية · Human-in-the-Loop Verification</p>
          <h1>طابور المراجعة والاعتماد التحريري</h1>
          <p className="page-subtitle">
            مراجعة النسخ والإجراءات المستوردة من البذور واعتماد تواريخ نفاذها الرسمية بموجب رمز المحرر (X-Admin-Token).
          </p>
        </div>
        <KeyRound size={24} style={{ color: 'var(--primary)' }} />
      </section>

      {error && <NoticeBanner variant="error">{error}</NoticeBanner>}
      {notice && <NoticeBanner>{notice}</NoticeBanner>}

      <section className="surface-card">
        <form onSubmit={loadQueue} className="form-grid">
          <label className="field">
            <span>رمز المحرر المسؤول (ADMIN_TOKEN)</span>
            <input
              type="password"
              required
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="أدخل قيمة ADMIN_TOKEN المضبوطة في .env..."
            />
          </label>
          <label className="field">
            <span>تاريخ النفاذ / التحقق المعتمد</span>
            <input
              type="date"
              required
              value={effectiveDate}
              onChange={(e) => setEffectiveDate(e.target.value)}
            />
          </label>
          <label className="field">
            <span>درجة المصدر الرسمي</span>
            <select value={tier} onChange={(e) => setTier(e.target.value)}>
              <option value="official_gazette">الجريدة الرسمية (Official Gazette)</option>
              <option value="government">بوابة حكومية رسمية (Government)</option>
              <option value="official_agency">هيئة رسمية مختصة (Official Agency)</option>
            </select>
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'جارٍ التحميل...' : 'فتح طابور المراجعة'}
          </button>
        </form>
      </section>

      {pending && (
        <div className="grid-2">
          <section className="surface-card">
            <h2>نسخ المواد بانتظار التوثيق ({pending.versions?.length || 0})</h2>
            {pending.versions?.length ? (
              pending.versions.map((v) => (
                <article key={v.version_id} className="surface-subtle" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <strong>
                    {v.title} ({v.law_number}/{v.year}) — مادة {v.article_number}
                  </strong>
                  <p style={{ fontSize: 13 }}>{v.content_preview}...</p>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <a href={v.source_url} target="_blank" rel="noreferrer">فحص المصدر <ExternalLink size={12} /></a>
                    <button type="button" className="btn btn-primary" disabled={busy} onClick={() => approveVersion(v.version_id)}>
                      اعتماد النسخة
                    </button>
                  </div>
                </article>
              ))
            ) : (
              <EmptyState title="لا توجد نسخ معلقة" />
            )}
          </section>

          <section className="surface-card">
            <h2>إجراءات الدليل بانتظار الاعتماد ({pending.procedures?.length || 0})</h2>
            {pending.procedures?.length ? (
              pending.procedures.map((p) => (
                <article key={p.procedure_id} className="surface-subtle" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <strong>{p.title}</strong>
                  <span style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>{p.topic}</span>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <a href={p.source_url} target="_blank" rel="noreferrer">فحص المصدر <ExternalLink size={12} /></a>
                    <button type="button" className="btn btn-primary" disabled={busy} onClick={() => approveProcedure(p.procedure_id)}>
                      اعتماد ونشر الإجراء
                    </button>
                  </div>
                </article>
              ))
            ) : (
              <EmptyState title="لا توجد إجراءات معلقة" />
            )}
          </section>
        </div>
      )}
    </>
  );
}
