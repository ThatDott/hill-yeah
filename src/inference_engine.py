"""Forward-chaining inference engine.

Contract (tests/test_expert_system.py relies on it):
    forward_chain(facts: dict, rules: list[Rule]) -> (final_facts: dict, fired: list[Rule])
  - each cycle, match every not-yet-fired rule against the current facts, then fire all
    matches in rule-list order (add their `asserts` to the facts)
  - stop when a cycle fires nothing (fixed point)
  - each rule fires at most once, so the loop always terminates
  - `fired` keeps firing order, so the explanation can show the reasoning chain
  - a rule whose condition raises KeyError (fact not known yet) simply does not fire
"""


def _matches(rule, facts: dict) -> bool:
    """True if the rule's condition holds; a missing fact means it does not hold yet."""
    try:
        return bool(rule.condition(facts))
    except KeyError:
        return False


def forward_chain(facts: dict, rules: list, trace: list = None):
    """Run rules to a fixed point. Returns (final facts, fired rules in firing order).

    The input facts dict is not modified. Firing order is deterministic: by cycle, then by
    position in `rules`. If `trace` is a list, one list of fired rules is appended per cycle.
    """
    facts = dict(facts)
    fired = []
    pending = list(rules)

    while True:
        # Match phase: decide against a stable view of the facts for this cycle.
        matched = [rule for rule in pending if _matches(rule, facts)]
        if not matched:
            return facts, fired
        if trace is not None:
            trace.append(matched)

        # Act phase: assert new facts; rules that fire now may enable others next cycle.
        for rule in matched:
            facts.update(rule.asserts)
            fired.append(rule)
            pending.remove(rule)
