import { useState } from 'react';
import {
  Activity,
  ArrowLeft,
  BookOpenCheck,
  Clock3,
  GitCompareArrows,
  Network,
  Scale,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { ResponsiveTable, VerificationBadge } from '../components/UI';
import { formatNumber } from '../utils/api';

const STATUTE_SAMPLES = {
  civil: {
    label: 'القانون المدني — مادة 147',
    title: 'القانون المدني رقم 131 لسنة 1948 — المادة 147',
    status: 'سارٍ وموثق بالمصدر',
    text: '«1- العقد شريعة المتعاقدين، فلا يجوز نقضه ولا تعديله إلا باتفاق الطرفين، أو للأسباب التي يقررها القانون.\n2- ومع ذلك إذا طرأت حوادث استثنائية عامة لم يكن في الوسع توقعها وترتب على حدوثها أن تنفيذ الالتزام التعاقدي، وإن لم يصبح مستحيلًا، صار مرهقًا للمدين بحيث يهدده بخسارة فادحة، جاز للقاضي تبعًا للظروف وبعد الموازنة بين مصلحة الطرفين أن يرد الالتزام المرهق إلى الحد المعقول.»',
    source: 'الوقائع المصرية — العدد 108 مكرر (أ)',
    effective: '1949-10-15',
  },
  labor: {
    label: 'قانون العمل 14/2025',
    title: 'قانون العمل الجديد رقم 14 لسنة 2025 — المادة 12',
    status: 'مستخرج من الجريدة الرسمية',
    text: '«يستحق العاملون الذين تسري في شأنهم أحكام هذا القانون علاوة سنوية دورية في تاريخ استحقاقها لا تقل عن (3%) من الأجر التأميني، وتستحق تلك العلاوة بانقضاء سنة من تاريخ التعيين، أو من تاريخ استحقاق العلاوة الدورية السابقة.»',
    source: 'الجريدة الرسمية — العدد 18 (تابع) في 3 مايو 2025',
    effective: '2025-09-01',
  },
  competition: {
    label: 'حماية المنافسة 3/2005 (SCD2)',
    title: 'قانون حماية المنافسة رقم 3 لسنة 2005 وتعديلاته المتعاقبة',
    status: 'سلسلة زمنية موثقة (6 نسخ)',
    text: '«سلسلة سريان تاريخية موثقة في مستودع البيانات (SCD Type 2): النص الأساسي 3/2005 (نافذ 2005-05-16) ← تعديل 193/2008 ← تعديل 190/2008 ← تعديل 56/2014 ← تعديل 15/2019 ← تعديل التركز الاقتصادي 175/2022.»',
    source: 'الجريدة الرسمية + فهرس سلاسل التعديل',
    effective: '2005-05-16 → 2022-12-30',
  },
};

export default function OverviewPortal({ analytics, relations, onQuickSearch, onNavigate }) {
  const [sampleKey, setSampleKey] = useState('civil');
  const [heroQuery, setHeroQuery] = useState('');
  const sample = STATUTE_SAMPLES[sampleKey];
  const metrics = analytics?.metrics || {};
  const edges = relations?.edges || [];

  const capabilities = [
    ['search', 'البحث العربي المطبّع والهجين', 'توحيد الهمزات والأرقام العربية وترتيب النتائج بمزج البحث المعجمي والمتجهي (RRF).', Search],
    ['timeline', 'حسم النسخة السارية زمنيًا (SCD2)', 'تحديد النسخة القانونية النافذة في أي تاريخ سابق دون تخمين التواريخ المجهولة.', Clock3],
    ['compare', 'المقارنة النصية للمواد', 'عرض الفروقات جنباً إلى جنب مع ترتيب رقمي وقانوني للمواد المكررة.', GitCompareArrows],
    ['assistant', 'المساعد القانوني المقيد بالمصدر', 'استرجاع وإجابة مشروطة بوجود نسخ موثقة واستشهادات [S#] مع الامتناع الآمن.', Scale],
    ['graph', 'شبكة العلاقات والتعديلات', 'تمثيل بصري وجدولي لعلاقات التعديل والإلغاء واللوائح التنفيذية.', Network],
    ['analytics', 'مستودع البيانات وجودة dbt', 'مراقبة حية لخطوط Airflow وعقود dbt وبصمات SHA-256 وحداثة المصادر.', Activity],
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 26 }}>
      <section className="grid-hero">
        <div className="surface-card" style={{ gap: 18, padding: 26 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBlockEnd: '1px solid var(--outline-variant)', paddingBlockEnd: 10 }}>
            <span className="eyebrow" style={{ margin: 0 }}>البوابة التشريعية الموثقة · هندسة البيانات القانونية</span>
            <span className="mono" style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>
              آخر تحديث للمصادر: {metrics.last_source_update || 'محلي'}
            </span>
          </div>

          <h1 style={{ fontSize: 31, lineHeight: 1.3 }}>
            فهم التشريعات المصرية من مصادرها الرسمية وتاريخ نفاذها الفعلي
          </h1>

          <p style={{ fontSize: 15, color: 'var(--on-surface-variant)', lineHeight: 1.75 }}>
            منصة بحث ومستودع بيانات قانوني (PostgreSQL + pgvector + dbt + Airflow + FastAPI) تتيح للباحثين
            والمهندسين القانونيين استكشاف المواد التشريعية، حسم النسخة السارية في تاريخ محدد، ومقارنة التعديلات
            المتعاقبة بشفافية كاملة حول حالة التوثيق.
          </p>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (heroQuery.trim()) onQuickSearch(heroQuery.trim());
              else onNavigate('search');
            }}
            style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}
          >
            <div className="input-icon-wrap" style={{ flex: 1, minInlineSize: 230 }}>
              <Search size={18} />
              <input
                type="search"
                value={heroQuery}
                onChange={(e) => setHeroQuery(e.target.value)}
                placeholder="ابحث برقم القانون أو المادة أو موضوع تشريعي (مثال: إجازة وضع، المادة 147، المنافسة)..."
              />
            </div>
            <button type="submit" className="btn btn-primary">
              <Search size={16} /> بحث في التشريعات
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => onNavigate('dashboard')}>
              مساحة العمل <ArrowLeft size={15} />
            </button>
          </form>

          <div className="grid-3" style={{ paddingBlockStart: 12, borderBlockStart: '1px solid var(--outline-variant)' }}>
            <div>
              <div className="kpi-value" style={{ fontSize: 24 }}>{formatNumber(metrics.laws ?? 33)}</div>
              <span className="kpi-note">تشريع ولائحة مفهرسة بالمستودع</span>
            </div>
            <div>
              <div className="kpi-value" style={{ fontSize: 24 }}>{formatNumber(metrics.articles ?? 396)}</div>
              <span className="kpi-note">مادة قانونية مهيكلة وقابلة للبحث</span>
            </div>
            <div>
              <div className="kpi-value" style={{ fontSize: 24 }}>{formatNumber(metrics.scd2_version_windows ?? 9)}</div>
              <span className="kpi-note">نوافذ سريان زمنية موثقة (SCD2)</span>
            </div>
          </div>
        </div>

        {/* Authentic Statute Preview Card (Stitch Screen _11) */}
        <article className="surface-card" style={{ padding: 0, overflow: 'hidden', gap: 0 }}>
          <header style={{ background: 'var(--surface-low)', padding: '12px 18px', borderBlockEnd: '1px solid var(--outline-variant)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <strong style={{ fontSize: 14 }}>نموذج توثيق نص تشريعي بالمستودع</strong>
            <span className="mono" style={{ fontSize: 12, color: 'var(--on-surface-variant)' }}>SHA-256 Lineage</span>
          </header>
          <div style={{ padding: 18, display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div role="tablist" aria-label="نماذج تشريعية" style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {Object.entries(STATUTE_SAMPLES).map(([key, item]) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={sampleKey === key}
                  className={`chip ${sampleKey === key ? 'active' : ''}`}
                  onClick={() => setSampleKey(key)}
                >
                  {item.label}
                </button>
              ))}
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
              <strong style={{ color: 'var(--primary)', fontSize: 15 }}>{sample.title}</strong>
              <span className="badge badge-success">{sample.status}</span>
            </div>

            <div className="statutory-excerpt" style={{ fontSize: 14 }}>{sample.text}</div>

            <div className="grid-2" style={{ paddingBlockStart: 10, borderBlockStart: '1px solid var(--outline-variant)', fontSize: 12 }}>
              <div>
                <div style={{ color: 'var(--on-surface-variant)' }}>المصدر المسجل</div>
                <strong>{sample.source}</strong>
              </div>
              <div>
                <div style={{ color: 'var(--on-surface-variant)' }}>فترة النفاذ الموثقة</div>
                <strong className="mono">{sample.effective}</strong>
              </div>
            </div>
          </div>
        </article>
      </section>

      {/* Capabilities Matrix */}
      <section className="surface-card">
        <div className="card-header-row">
          <div>
            <h2>قدرات المنصة وهندسة البيانات</h2>
            <p>تكامل كامل بين خطوط استيعاب البيانات ومستودع dbt التحليلي وواجهة البحث القانوني.</p>
          </div>
          <span className="badge badge-neutral">
            <ShieldCheck size={14} /> معمارية Mid-Level متكاملة
          </span>
        </div>
        <div className="grid-3">
          {capabilities.map(([target, title, desc, Icon]) => (
            <button
              key={target}
              type="button"
              onClick={() => onNavigate(target)}
              className="surface-subtle"
              style={{ textAlign: 'start', cursor: 'pointer', display: 'flex', flexDirection: 'column', gap: 8 }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', color: 'var(--primary)' }}>
                <strong style={{ fontSize: 15 }}>{title}</strong>
                <Icon size={18} />
              </div>
              <p style={{ fontSize: 13, color: 'var(--on-surface-variant)', lineHeight: 1.6 }}>{desc}</p>
            </button>
          ))}
        </div>
      </section>

      {/* Live Gazette Amendments Ledger */}
      <section className="surface-card">
        <div className="card-header-row">
          <div>
            <h2>سجل العلاقات والتعديلات التشريعية بالمستودع</h2>
            <p>روابط التعديل واللوائح التنفيذية المسجلة مع حالة التحقق وتاريخ النفاذ.</p>
          </div>
          <button type="button" className="btn btn-ghost" onClick={() => onNavigate('graph')}>
            فتح خريطة العلاقات <ArrowLeft size={15} />
          </button>
        </div>
        {edges.length > 0 ? (
          <ResponsiveTable
            ariaLabel="سجل التعديلات التشريعية"
            rowKey={(r) => r.amendment_id}
            columns={[
              {
                key: 'target',
                label: 'التشريع الأساسي',
                render: (r) => (
                  <strong>
                    {r.old_title} ({r.old_number}/{r.old_year})
                  </strong>
                ),
              },
              {
                key: 'amending',
                label: 'التشريع المعدِّل / اللائحة',
                render: (r) => (
                  <span>
                    {r.new_title} ({r.new_number}/{r.new_year})
                  </span>
                ),
              },
              {
                key: 'effective_date',
                label: 'تاريخ النفاذ',
                render: (r) => <span className="mono">{r.effective_date || r.published_on || 'غير محدد'}</span>,
              },
              {
                key: 'status',
                label: 'الحالة',
                render: (r) => <VerificationBadge isVerified={r.is_verified} />,
              },
            ]}
            rows={edges.slice(0, 8)}
          />
        ) : (
          <p style={{ fontSize: 13, color: 'var(--on-surface-variant)' }}>
            شغّل قاعدة البيانات لتحميل علاقات التعديل الحية من المستودع، أو انتقل إلى مساحة العمل لاستكشاف الأدوات.
          </p>
        )}
      </section>
    </div>
  );
}
