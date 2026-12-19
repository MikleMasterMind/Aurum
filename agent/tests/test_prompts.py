"""System prompt tests: session facts and the non-negotiable rules."""

from __future__ import annotations

from aurum_agent.prompts import build_system_prompt


def test_prompt_includes_session_facts() -> None:
    prompt = build_system_prompt(today="2026-11-21", currency="USD")

    assert "Today is 2026-11-21" in prompt
    assert "USD" in prompt


def test_prompt_pins_confirmation_etiquette() -> None:
    prompt = build_system_prompt(today="2026-11-21", currency="RUB")

    # No silent retries of declined writes, and duplicate warnings are
    # the user's call — both are the graph's contracts restated.
    assert "declines" in prompt
    assert "duplicate" in prompt
    assert "never guess" in prompt


def test_prompt_pins_budget_and_goal_rules() -> None:
    prompt = build_system_prompt(today="2026-11-21", currency="USD")

    # Budget questions go to the status endpoint, not to manual sums;
    # goal progress is contribution-log arithmetic, never a settable
    # balance — both rules mirror what the API actually allows.
    assert "get_budget_status" in prompt
    assert "contributions" in prompt
    assert "monthly limit per expense category" in prompt


def test_prompt_pins_analytics_rules() -> None:
    prompt = build_system_prompt(today="2026-11-21", currency="USD")

    # Spend questions go to the aggregation endpoints first; insights
    # and advice carry key+params, so the model words them itself.
    assert "get_dashboard_summary" in prompt
    assert "instead of paging through" in prompt
    assert "key+params" in prompt


def test_prompt_pins_recurring_rules() -> None:
    prompt = build_system_prompt(today="2026-11-21", currency="USD")

    # No background scheduler exists; posting is explicit and writes
    # a real transaction today; pausing is is_active=false.
    assert "no scheduler" in prompt
    assert "dated today" in prompt
    assert "is_active=false" in prompt


def test_prompt_pins_advisor_rules() -> None:
    prompt = build_system_prompt(today="2026-11-21", currency="USD")

    # The consultant contract: state answers are assembled from real
    # calls, budget and savings math runs through the deterministic
    # tools, and optimization advice never invents its numbers.
    assert "assembled, not guessed" in prompt
    assert "get_net_worth" in prompt
    assert "suggest_budgets" in prompt
    assert "savings_forecast" in prompt
    assert "no investment advice" in prompt


def test_prompt_defaults_new_transactions_to_main_account() -> None:
    prompt = build_system_prompt(today="2026-11-21", currency="USD")

    assert 'When creating a transaction, use "Main Account" by default' in prompt
    assert "unless the user explicitly specifies another account" in prompt
    assert "ask the user which account to use" in prompt


def test_prompt_checks_history_before_asking_for_category() -> None:
    prompt = build_system_prompt(today="2026-11-21", currency="RUB")
    assert "find_similar_transactions BEFORE asking" in prompt
    assert "suggested_category_id" in prompt
    assert "Explicit user choices always win" in prompt
