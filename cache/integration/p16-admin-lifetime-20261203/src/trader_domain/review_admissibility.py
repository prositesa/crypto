"""The shared P4 review action policy, independent of entry risk and execution."""

from trader_domain.manage_vocab import ExitCategory, ManageAction, ReviewOutcome


def review_action_refusal(
    action: ManageAction | None, category: ExitCategory | None
) -> ReviewOutcome | None:
    """Apply the existing code-only and thesis requirements before numerical rules.

    A stop without THESIS_INVALIDATED still needs the ordinary +1R/code-ceiling
    facts. This action policy does not manufacture those facts or approve a stop.
    """
    if action in {ManageAction.ADD_TRAIL, ManageAction.CANCEL_ENTRY}:
        return ReviewOutcome.CODE_ONLY
    if (
        action in {ManageAction.CLOSE, ManageAction.REDUCE}
        and category is not ExitCategory.THESIS_INVALIDATED
    ):
        return ReviewOutcome.NOT_INVALIDATED
    return None
