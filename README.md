# ⚖️ ميزان — بوصلة العدل | Mizan — Bawsalat Al-Adl (`mizan-egyptian-laws`)

**منصة متكاملة لهندسة البيانات القانونية ومستودع التشريعات المصرية والبحث الذكي المقيد بالمصدر**  
*End-to-End Egyptian Legal Data Engineering Warehouse (Airflow · dbt · PostgreSQL/pgvector) & Full-Stack Legal Intelligence Platform (FastAPI · React 18 RTL)*

[![CI Pipeline](https://github.com/Hany-Zamalkawy/mizan-egyptian-laws/actions/workflows/ci.yml/badge.svg)](https://github.com/Hany-Zamalkawy/mizan-egyptian-laws/actions)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-0E4D45)
![PostgreSQL 16 + pgvector](https://img.shields.io/badge/PostgreSQL_16-pgvector_%2B_dbt-00352F)
![FastAPI + React RTL](https://img.shields.io/badge/Full--Stack-FastAPI_%2B_React_18_RTL-1B6E4F)

---

## 🌟 نظرة عامة | Executive Summary

يعالج مشروع **ميزان — بوصلة العدل** مشكلة تشتت النصوص التشريعية المصرية وصعوبة التحقق من **النسخة القانونية السارية في تاريخ محدد** أو تتبع سلاسل التعديلات واللوائح التنفيذية. يجمع المشروع بين **هندسة البيانات الحديثة (Medallion Architecture + dbt SCD Type 2 + Apache Airflow)** و**هندسة البرمجيات المتكاملة (Modular FastAPI + React RTL Design System)** في مستودع واحد جاهز للتشغيل المحلي والسحابي.

### ماذا يقدم النظام؟ (Key Engineering Capabilities)
- **خط استيعاب ومعالجة نصوص الجريدة الرسمية (Bronze → Silver):** كشط آلي مع إعادة المحاولة (`Tenacity`)، فك ترميز نصوص PDF العربية المعكوسة بصريًا (`Visual-Order Presentation Forms Decoder`)، بديل `Tesseract Arabic OCR`، تقسيم المواد بالأرقام والترتيب اللفظي (`المادة الأولى`، `مادة 12 مكرر ب`)، وإزالة التكرار الحتمية ببصمة `SHA-256`.
- **مستودع بيانات تحليلي ونوافذ سريان زمنية (`dbt` + `SCD Type 2`):** نماذج `staging → intermediate → marts` تحسب فترات نفاذ القوانين المتعاقبة (`valid_from` / `valid_to`) لحسم سؤال: *«أي نسخة من القانون كانت نافذة بتاريخ معين؟»* مع 25+ اختبار عقد وثابت قانوني يمنع اختلاق التواريخ المجهولة.
- **واجهة خلفية معيارية (`FastAPI`):** بحث عربي مطبّع وهجين (`Lexical + pgvector Reciprocal Rank Fusion`)، مساعد قانوني مقيد بالمصادر الموثقة (`Grounded RAG` مع استشهادات `[S#]` والامتناع الآمن)، محرك مقارنة مواد مرتب رقميًا، طابور حوكمة ومراجعة تحريرية (`HMAC X-Admin-Token`)، وتحديد معدل الطلبات (`Sliding-Window Rate Limiter`).
- **منصة ويب عربية مؤسسية (`React 18 + Vite RTL`):** 11 شاشة متكاملة مصممة وفق نظام **Bawsalat Al-Adl Legal Intelligence** (الوضع النهاري والليلي القياسي، عارض فروقات النصوص جنباً إلى جنب، مخطط شبكي تفاعلي `SVG` للعلاقات التشريعية، وتصدير `CSV` متوافق مع العربية).

---

## 🏗️ المعمارية الهندسية | System Architecture

```text
┌────────────────────────────────────────────────────────────────────────────────────┐
│                        1. Data Sources & Curated Legal Assets                      │
│  • Official Gazette & Gov Portals   • Manshurat Reshaped Corpus (396+ Articles)    │
│  • Citizen Priority Seed (JSONL)    • Documented SCD2 Amendment Chains (JSON)      │
└─────────────────────────────────────────┬──────────────────────────────────────────┘
                                          ▼
┌────────────────────────────────────────────────────────────────────────────────────┐
│               2. Ingestion & Arabic NLP Quality Gate (Airflow / CLI)               │
│  scraper.py / local_scraper.py ──► fix_visual_order_arabic() ──► ArticleParser     │
│  ──► law_data_quality.py (Non-destructive checks + SHA-256 + Deterministic Dedup)  │
└───────────────────┬─────────────────────────────────────────────┬──────────────────┘
                    ▼                                             ▼
      ┌───────────────────────────┐                 ┌────────────────────────────────┐
      │   Bronze Raw Archive      │                 │ PostgreSQL 16 + pgvector + FTS │
      │ Local raw_data/ & GCS     │                 │ Operational Silver Tables      │
      └───────────────────────────┘                 └─────────────┬──────────────────┘
                                                                  ▼
┌────────────────────────────────────────────────────────────────────────────────────┐
│                   3. Gold Analytical Warehouse (dbt-postgres)                      │
│  wh_staging ──► wh_intermediate (int_law_scd2_windows) ──► wh_marts                │
│  (dim_law_warehouse, dim_law_version_scd2, fct_article_warehouse, bridge_relation) │
└─────────────────────────────────────────┬──────────────────────────────────────────┘
                                          ▼
┌────────────────────────────────────────────────────────────────────────────────────┐
│             4. Application & Governance Plane (FastAPI + React 18 RTL)             │
│  • Modular FastAPI (/api/laws, /api/search, /api/assistant, /api/compare, /scd2)   │
│  • Stitch RTL Legal Workbench (11 Views + Interactive SVG Graph + CSV Exports)     │
└────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 📊 لقطة البيانات المدمجة | Unified Dataset Snapshot

تحتوي حزمة `Datasets/` المدمجة على بيانات قانونية حقيقية متعددة الطبقات:
- **`egypt_citizen_law_seed.jsonl`:** 190 سجلًا موثقًا (165 مادة قانونية، 16 علاقة تشريعية، 8 إرشادات خدمات ومواطنين، وسجل ربط مصادر) عبر 33 تشريعًا ذات أولوية (المدني، العمل 14/2025، التأمينات 148/2019، حماية المستهلك، الإثبات، البيانات الشخصية، الضرائب).
- **`manshurat_reshaped_corpus.json`:** 10 تشريعات ولوائح مستخرجة ومفكوكة الترميز البصري من أرشيف «منشورات قانونية» تضم **352 مادة قانونية** بعد إعادة التقسيم الآلي.
- **`amendment_chains.json`:** سلاسل التعديل الزمنية الموثقة (`SCD Type 2`) لقانون حماية المنافسة `3/2005` وتعديلاته المتعاقبة ولائحته التنفيذية `1316/2005` (9 نوافذ سريان زمنية + 8 علاقات تعديل ولائحة).
- **`legal_sources_catalog.json` & `citizen_law_priority_catalog.json`:** فهرس 81 مصدرًا قانونيًا و33 تشريعًا مرتبًا حسب الأولوية.

---

## 🚀 التشغيل السريع | Quick Start

### الخيار الأول: التشغيل المتكامل عبر Docker Compose (موصى به)

```powershell
# 1. إعداد ملف البيئة وتعيين كلمة مرور قاعدة البيانات ورمز المحرر
Copy-Item .env.example .env
# عدّل PG_PASSWORD و ADMIN_TOKEN داخل .env

# 2. بناء وتشغيل قاعدة البيانات (pgvector) + الـ API + الواجهة العربية
docker compose up -d --build

# 3. (اختياري) تشغيل بناء مستودع dbt واختبارات العقود القانونية
docker compose --profile warehouse run --rm dbt
```
- **الواجهة العربية (React RTL Workbench):** `http://localhost:8080`
- **توثيق الـ API التفاعلي (OpenAPI / Swagger):** `http://localhost:8000/docs`
- **فحص الجاهزية:** `http://localhost:8000/api/health`

### الخيار الثاني: التطوير المحلي والاختبارات (Windows PowerShell / Linux)

```powershell
# إنشاء البيئة الافتراضية وتثبيت الحزم
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements_local.txt -r requirements_api.txt

# تشغيل حزمة الاختبارات الشاملة (Data Engineering + SCD2 + FastAPI)
.\scripts\manage.ps1 test

# عرض ملف تعريف البيانات المدمجة بدون قاعدة بيانات
.\scripts\manage.ps1 profile

# بناء الواجهة الأمامية للإنتاج
.\scripts\manage.ps1 frontend-build
```

---

## 🔌 أبرز نقاط نهاية الخدمة | Core API Endpoints

| المسار | الوظيفة |
|---|---|
| `GET /api/health` | فحص جاهزية قاعدة البيانات وحالة إعدادات المساعد والحوكمة |
| `GET /api/laws` | استعراض التشريعات مع فلاتر التصنيف والسنة وتوفر المواد والبحث العربي المطبّع |
| `GET /api/laws/{law_id}` | قراءة بيانات التشريع وكافة مواده مرتبة رقميًا وعلاقاته التشريعية |
| `GET /api/laws/{law_id}/timeline` | الخط الزمني لنسخ المواد وتقييم حالة السريان في تاريخ معين (`as_of`) |
| `GET /api/scd2/in-force` | حسم النسخة السارية قانونيًا من سلسلة تشريعية في أي تاريخ (`?base_doc_id=law_3_2005&as_of=2016-01-01`) |
| `GET /api/search` | بحث هجين (`Arabic Lexical + pgvector RRF`) مع فلاتر التصنيف والسنة ودرجة المصدر |
| `POST /api/assistant` | مساعد قانوني مقيد بالنسخ الموثقة السارية مع استشهادات `[S#]` والامتناع الآمن |
| `GET /api/compare` | مقارنة نصية جنباً إلى جنب بين قانونين بترتيب رقمي للمواد (`1، 1 مكرر، 2، 10`) |
| `GET /api/graph` | بيانات شبكة العلاقات والتعديلات التشريعية |
| `GET /api/analytics` | مؤشرات مستودع البيانات، حداثة المصادر، وسجل فحوص الجودة |
| `GET /api/admin/pending` | طابور المراجعة التحريرية للنسخ والإجراءات والتعديلات المعلقة (`X-Admin-Token`) |

---

## 🧪 الاختبارات وضمان الجودة | Testing & CI/CD

يحتوي المستودع على طبقات فحص متعددة تعمل تلقائيًا عبر `.github/workflows/ci.yml`:
1. **اختبارات معالجة العربية وفك الترميز (`tests/test_text_utils.py`, `tests/test_scd2_and_warehouse.py`):** التحقق من توحيد الأرقام والهمزات، فك النص البصري المعكوس للجريدة الرسمية، وترتيب المواد المكررة.
2. **اختبارات الكشط والتخزين وجودة البيانات (`tests/test_scrapers.py`, `tests/test_storage_and_pipeline.py`, `tests/test_law_data_quality.py`):** التحقق من عدم ضياع السجلات، دقة إزالة التكرار، وحماية مسارات Git من الملفات الحساسة.
3. **اختبارات عقود البيانات ومنطق السريان الزمني (`tests/test_datasets.py`, `dbt/tests/*.sql`):** ضمان عدم تداخل نوافذ السريان وعدم اختلاق تواريخ بداية أو نهاية للنسخ المجهولة.
4. **اختبارات هندسة البرمجيات والـ API (`tests/test_api_architecture.py`, `tests/test_platform_services.py`):** اختبار دمج الترتيب التبادلي `RRF`، المصادقة الزمنية الثابتة `HMAC`، محدد المعدل، وتقييم `RAG`.

---

## 📚 مراجع التوثيق الإضافية | Documentation Index

- [معمارية النظام وهندسة البرمجيات (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)
- [دليل هندسة البيانات ومستودع dbt (`docs/DATA_ENGINEERING.md`)](docs/DATA_ENGINEERING.md)
- [دليل التشغيل والحوكمة التحريرية (`docs/PLATFORM.md`)](docs/PLATFORM.md)
- [سجل تحديثات البيانات القانونية المنسقة (`docs/updates/`)](docs/updates/)

---

> **تنبيه قانوني:** هذه المنصة مشروع هندسي وبحثي لتنظيم واستكشاف المصادر التشريعية المصرية؛ المخرجات والمقارنات النصية لا تُعد استشارة قانونية أو بديلًا عن مراجعة النص المنشور في الجريدة الرسمية.
