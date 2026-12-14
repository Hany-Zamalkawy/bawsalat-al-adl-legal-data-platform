"""Configured target legal data sources for Egyptian legislation ingestion."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TargetSource:
    """Descriptor for a configured legal taxonomy or archive endpoint."""

    name: str
    base_url: str
    category: str
    target_years: tuple[int, ...]
    description: str
    term_id: int | None = None
    custom_endpoint: str | None = None


# Verify scraped texts against the Official Gazette before case-specific reliance.
TARGET_LEGAL_SOURCES: dict[str, TargetSource] = {
    "contemporary_laws": TargetSource(
        name="الجريدة الرسمية - القوانين الصادرة حديثاً (2025 - 2026)",
        base_url="https://manshurat.org",
        category="قانون",
        term_id=23,
        target_years=(2025, 2026),
        description="تشمل قانون الإجراءات الجنائية رقم 174 لسنة 2025 وقانون العمل الجديد رقم 14 لسنة 2025.",
    ),
    "presidential_decrees": TargetSource(
        name="القرارات الجمهورية وقرارات رئيس الجمهورية (2024 - 2026)",
        base_url="https://manshurat.org",
        category="قرار رئاسي",
        term_id=7,
        target_years=(2024, 2025, 2026),
        description="قرارات تشكيل الحكومة، تفويضات رئيس الوزراء، والقرارات الرئاسية السيادية.",
    ),
    "economic_regulations": TargetSource(
        name="اللوائح التنفيذية والتشريعات الاقتصادية والمالية الحديثة",
        base_url="https://manshurat.org",
        category="لائحة",
        term_id=25,
        target_years=(2024, 2025, 2026),
        description="لوائح حماية المنافسة، لوائح قوانين إلغاء الإعفاءات الضريبية للأنشطة الاستثمارية.",
    ),
    "ministerial_decisions": TargetSource(
        name="الوقائع المصرية - القرارات الوزارية والأنشطة الاقتصادية",
        base_url="https://manshurat.org",
        category="قرار وزاري",
        term_id=6,
        target_years=(2024, 2025, 2026),
        description="قرارات المناطق الحرة لقناة السويس، تنظيم الإعلانات، وضوابط الشركات.",
    ),
    "international_treaties": TargetSource(
        name="المعاهدات والاتفاقيات الدولية والقوانين التاريخية",
        base_url="https://manshurat.org",
        category="اتفاقية دولية",
        term_id=24,
        target_years=(2017, 2020, 2024, 2025),
        description="الاتفاقيات الاقتصادية الدولية والشراكات الأوروبية ومصادر التشريعات العامة.",
    ),
}


def get_active_sources() -> list[TargetSource]:
    """Return all configured target legal sources."""
    return list(TARGET_LEGAL_SOURCES.values())


def get_category_term_map() -> dict[str, int]:
    """Return a mapping of Arabic legal category label to Manshurat taxonomy term ID."""
    return {
        source.category: source.term_id
        for source in TARGET_LEGAL_SOURCES.values()
        if source.term_id is not None
    }
