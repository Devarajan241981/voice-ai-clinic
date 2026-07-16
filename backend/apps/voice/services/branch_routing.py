from __future__ import annotations

from apps.branches.models import Branch


def resolve_branch_for_dialed_number(to_number: str) -> Branch | None:
    """Maps the DID a caller dialed to the Branch it's provisioned for in Retell."""
    return Branch.objects.filter(retell_phone_number=to_number, is_active=True).first()
