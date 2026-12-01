"""Static roster and constants for the synthetic dataset."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from pme_finance_mcp.data.schema import ExpenseCategory, PayrollRole, ServiceType
from pme_finance_mcp.money import Cents, to_cents


@dataclass(frozen=True, slots=True)
class ContractSpec:
    service_type: ServiceType
    monthly_fee_cents: Cents
    start: date | None
    end: date | None


@dataclass(frozen=True, slots=True)
class ClientSpec:
    client_id: str
    name: str
    segment: str
    since: date
    contracts: tuple[ContractSpec, ...]


@dataclass(frozen=True, slots=True)
class EmployeeSpec:
    employee_id: str
    role: PayrollRole
    gross_salary_cents: Cents


@dataclass(frozen=True, slots=True)
class PartnerSpec:
    employee_id: str
    pro_labore_cents: Cents


@dataclass(frozen=True, slots=True)
class RecurringExpenseSpec:
    category: ExpenseCategory
    subcategory: str
    vendor: str
    amount_cents: Cents
    day: int
    allocated_client_id: str | None = None
    jitter_pct: Decimal = Decimal(0)


COMPANY: Mapping[str, str] = MappingProxyType(
    {
        "name": "Ipê Studio Digital Ltda.",
        "cnpj": "12.345.678/0001-95",
        "cnpj_note": "fictitious",
        "activity": "digital services agency",
        "regime": "Simples Nacional",
        "municipality": "Porto Alegre/RS",
    }
)

CLIENTS: tuple[ClientSpec, ...] = (
    ClientSpec(
        "C01",
        "Atlântica Logística S.A.",
        "logistics",
        date(2023, 3, 1),
        (
            ContractSpec("social_media", to_cents(13500), None, None),
            ContractSpec("performance_ads", to_cents(11000), None, None),
            ContractSpec("consulting", to_cents(10500), None, None),
        ),
    ),
    ClientSpec(
        "C02",
        "Verde Vale Orgânicos",
        "food",
        date(2024, 1, 1),
        (
            ContractSpec("social_media", to_cents(5200), None, None),
            ContractSpec("website", to_cents(6000), date(2025, 5, 1), date(2025, 7, 31)),
        ),
    ),
    ClientSpec(
        "C03",
        "Clínica Sorriso Pleno",
        "health",
        date(2023, 8, 1),
        (
            ContractSpec("social_media", to_cents(4800), None, None),
            ContractSpec("maintenance", to_cents(1500), None, None),
        ),
    ),
    ClientSpec(
        "C04",
        "Ferragens Nordeste",
        "retail",
        date(2024, 5, 1),
        (ContractSpec("performance_ads", to_cents(4500), None, None),),
    ),
    ClientSpec(
        "C05",
        "Escola Caminhos do Saber",
        "education",
        date(2022, 11, 1),
        (
            ContractSpec("social_media", to_cents(5500), None, None),
            ContractSpec("maintenance", to_cents(1800), None, None),
        ),
    ),
    ClientSpec(
        "C06",
        "Pousada Maré Alta",
        "hospitality",
        date(2024, 2, 1),
        (ContractSpec("social_media", to_cents(3900), None, None),),
    ),
    ClientSpec(
        "C07",
        "Studio Pilates Equilíbrio",
        "fitness",
        date(2024, 9, 1),
        (ContractSpec("social_media", to_cents(2800), None, None),),
    ),
    ClientSpec(
        "C08",
        "Moura & Lins Advocacia",
        "legal",
        date(2023, 1, 1),
        (
            ContractSpec("consulting", to_cents(6000), None, None),
            ContractSpec("maintenance", to_cents(1400), None, None),
            ContractSpec("website", to_cents(7000), date(2026, 9, 1), date(2026, 11, 30)),
        ),
    ),
    ClientSpec(
        "C09",
        "Café Grão Nobre",
        "food",
        date(2024, 6, 1),
        (ContractSpec("social_media", to_cents(3600), None, None),),
    ),
    ClientSpec(
        "C10",
        "Imobiliária Horizonte",
        "real_estate",
        date(2023, 10, 1),
        (
            ContractSpec("performance_ads", to_cents(5800), None, None),
            ContractSpec("maintenance", to_cents(1600), None, None),
        ),
    ),
    ClientSpec(
        "C11",
        "Moda Brisa",
        "fashion",
        date(2024, 4, 1),
        (
            ContractSpec("social_media", to_cents(4200), None, date(2026, 11, 30)),
            ContractSpec("performance_ads", to_cents(3800), None, date(2026, 11, 30)),
        ),
    ),
    ClientSpec(
        "C12",
        "Construtora Pedra Firme",
        "construction",
        date(2025, 3, 1),
        (ContractSpec("consulting", to_cents(7000), date(2025, 3, 1), date(2026, 2, 28)),),
    ),
    ClientSpec(
        "C13",
        "Pet Shop Amigo Fiel",
        "pets",
        date(2025, 6, 1),
        (ContractSpec("social_media", to_cents(3300), None, None),),
    ),
    ClientSpec(
        "C14",
        "Ótica Visão Clara",
        "retail",
        date(2025, 9, 1),
        (ContractSpec("performance_ads", to_cents(3500), None, None),),
    ),
    ClientSpec(
        "C15",
        "Laboratório BioAnálise",
        "health",
        date(2026, 2, 1),
        (
            ContractSpec("social_media", to_cents(5000), None, None),
            ContractSpec("maintenance", to_cents(1500), None, None),
        ),
    ),
    ClientSpec(
        "C16",
        "Academia Força Total",
        "fitness",
        date(2025, 1, 1),
        (ContractSpec("social_media", to_cents(3000), date(2025, 1, 1), date(2025, 10, 31)),),
    ),
    ClientSpec(
        "C17",
        "Restaurante Sabor da Serra",
        "food",
        date(2025, 3, 1),
        (ContractSpec("website", to_cents(7500), date(2025, 3, 1), date(2025, 5, 31)),),
    ),
    ClientSpec(
        "C18",
        "Hotel Vista Mar",
        "hospitality",
        date(2025, 8, 1),
        (ContractSpec("website", to_cents(9000), date(2025, 8, 1), date(2025, 10, 31)),),
    ),
    ClientSpec(
        "C19",
        "Rota Certa Tecnologia",
        "technology",
        date(2026, 4, 1),
        (ContractSpec("website", to_cents(10000), date(2026, 4, 1), date(2026, 6, 30)),),
    ),
    ClientSpec(
        "C20",
        "Cervejaria Lúpulo Sul",
        "food",
        date(2026, 8, 1),
        (ContractSpec("website", to_cents(8000), date(2026, 8, 1), date(2026, 10, 31)),),
    ),
)

EMPLOYEES: tuple[EmployeeSpec, ...] = (
    EmployeeSpec("EMP01", "designer", to_cents(2400)),
    EmployeeSpec("EMP02", "designer", to_cents(2700)),
    EmployeeSpec("EMP03", "developer", to_cents(3300)),
    EmployeeSpec("EMP04", "developer", to_cents(3700)),
    EmployeeSpec("EMP05", "social_media", to_cents(2000)),
    EmployeeSpec("EMP06", "social_media", to_cents(2100)),
    EmployeeSpec("EMP07", "account_manager", to_cents(2800)),
    EmployeeSpec("EMP08", "ads_analyst", to_cents(2400)),
)

PARTNERS: tuple[PartnerSpec, ...] = (
    PartnerSpec("PTN01", to_cents(1518)),
    PartnerSpec("PTN02", to_cents(1518)),
)

RECURRING_EXPENSES: tuple[RecurringExpenseSpec, ...] = (
    RecurringExpenseSpec("rent", "office_rent", "Central Imóveis Comerciais", to_cents(6800), 5),
    RecurringExpenseSpec(
        "utilities",
        "electricity",
        "Energia Sul Distribuidora",
        to_cents(650),
        12,
        jitter_pct=Decimal("0.15"),
    ),
    RecurringExpenseSpec("utilities", "internet", "NetFibra Telecom", to_cents(300), 15),
    RecurringExpenseSpec("software", "workspace", "Workspace Suite", to_cents(420), 2),
    RecurringExpenseSpec("software", "design", "DesignCloud", to_cents(1350), 3),
    RecurringExpenseSpec("software", "project_management", "ProjectBoard", to_cents(380), 4),
    RecurringExpenseSpec("software", "social_scheduling", "SocialScheduler", to_cents(690), 6),
    RecurringExpenseSpec("software", "hosting", "HostingPro", to_cents(520), 8),
    RecurringExpenseSpec("software", "analytics", "AdsAnalytics", to_cents(450), 9),
    RecurringExpenseSpec("accounting", "bookkeeping", "Contábil Alfa", to_cents(1800), 10),
    RecurringExpenseSpec(
        "contractors", "video_editing", "Freela Video Lab", to_cents(2400), 25, "C07"
    ),
    RecurringExpenseSpec(
        "contractors", "copywriting", "Copy Criativa ME", to_cents(3200), 25, "C01"
    ),
    RecurringExpenseSpec(
        "contractors", "motion_design", "Motion Frame Studio", to_cents(2000), 25, "C01"
    ),
    RecurringExpenseSpec("marketing", "own_ads", "Meta Ads", to_cents(1200), 3),
    RecurringExpenseSpec("bank_fees", "account_fees", "Banco Horizonte", to_cents(189), 1),
)

ROLE_SERVICES: Mapping[str, tuple[ServiceType, ...]] = MappingProxyType(
    {
        "designer": ("social_media", "website"),
        "developer": ("website", "maintenance"),
        "social_media": ("social_media",),
        "account_manager": (
            "social_media",
            "performance_ads",
            "consulting",
            "maintenance",
            "website",
        ),
        "ads_analyst": ("performance_ads",),
        "partner": (),
    }
)

OPENING_BALANCE_CENTS: Cents = to_cents(95000)
FGTS_RATE: Decimal = Decimal("0.08")
HOURS_PER_MONTH = 160
ALLOCATABLE_HOURS = 136
FEE_ANNUAL_INCREASE: Decimal = Decimal("0.05")
SOFTWARE_ANNUAL_INCREASE: Decimal = Decimal("0.06")
RENT_ANNUAL_INCREASE: Decimal = Decimal("0.045")
PRO_LABORE_RAISED_CENTS: Cents = to_cents(9000)
PRO_LABORE_RAISE_MONTH = "2026-03"
PRIOR_REVENUE_START_CENTS: Cents = to_cents(96000)
PRIOR_REVENUE_END_CENTS: Cents = to_cents(104000)
PRIOR_PAYROLL_MONTHLY_CENTS: Cents = to_cents(24000)
PRIOR_PAYROLL_DECEMBER_CENTS: Cents = to_cents(43000)
DISTRIBUTION_COVER = 2
DISTRIBUTION_STEP_CENTS: Cents = to_cents(5000)
OVERSERVED_CLIENT_ID = "C07"
OVERSERVED_WEIGHT_MULTIPLIER = 4
