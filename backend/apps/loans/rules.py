"""The loan rule that applies to an item: its rule profile, falling back field by field to
the library's general rule (LoanSettings)."""

from dataclasses import dataclass

from apps.catalog.models import Book, Issue, Magazine
from apps.core.request_cache import remember

from .models import Loan, LoanRuleProfile, LoanSettings


@dataclass(frozen=True)
class Rules:
    local_only: bool
    loan_days: int
    renewals_allowed: int
    fine_days: int


def general_rules(library) -> LoanSettings:
    """The library's general rule (a Library or its id), read once per request."""
    library_id = getattr(library, "pk", library)

    def read() -> LoanSettings:
        return LoanSettings.objects.get_or_create(library_id=library_id)[0]

    return remember(("loan_settings", library_id), read)


def profile_of(item: Book | Magazine | Issue) -> LoanRuleProfile | None:
    record = item.magazine if isinstance(item, Issue) else item
    profile = record.rule_profile
    return profile if profile is not None and profile.is_active else None


def merge(profile: LoanRuleProfile | None, general: LoanSettings) -> Rules:
    if profile is None:
        return Rules(False, general.loan_days, general.renewals_allowed, general.fine_days)

    def pick(field: str) -> int:
        value = getattr(profile, field)
        return getattr(general, field) if value is None else value

    return Rules(profile.local_only, pick("loan_days"), pick("renewals_allowed"), pick("fine_days"))


def rules_for(item: Book | Magazine | Issue, general: LoanSettings | None = None) -> Rules:
    record = item.magazine if isinstance(item, Issue) else item
    return merge(profile_of(item), general or general_rules(record.library_id))


def loan_rules(loan: Loan, general: LoanSettings | None = None) -> Rules:
    """The rules a loan was picked up under (see Loan.rule_*), else the item's current ones.
    Pass the library's `general` rules when computing many loans, to read them only once."""
    if loan.rule_loan_days is not None:
        return Rules(False, loan.rule_loan_days, loan.rule_renewals, loan.rule_fine_days)
    copy = loan.copy
    return rules_for(copy.book if copy.book_id else copy.issue, general)


def differences(rules: Rules, general: LoanSettings) -> dict:
    """What members need to know: only what differs from the general rule (None = same)."""
    if rules.local_only:
        return {"local_only": True, "loan_days": None, "renewals_allowed": None}
    return {
        "local_only": False,
        "loan_days": rules.loan_days if rules.loan_days != general.loan_days else None,
        "renewals_allowed": (
            rules.renewals_allowed if rules.renewals_allowed != general.renewals_allowed else None
        ),
    }
