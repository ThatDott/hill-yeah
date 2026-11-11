"""Forward-chaining inference engine.                                        [Member 2 - YOUR CODE]

Contract (tests/test_expert_system.py relies on it):
    forward_chain(facts: dict, rules: list[Rule]) -> (final_facts: dict, fired: list[Rule])
  - repeat: find rules whose condition holds and that have not fired yet; fire them
    (add their `asserts` to the facts); stop when no new rule fires (fixed point)
  - each rule fires at most once
  - `fired` keeps firing order, so the explanation can show the reasoning chain
  - a rule whose condition raises KeyError (fact not known yet) simply does not fire
"""


def forward_chain(facts: dict, rules: list):
    """TODO(member 2): implement."""
    raise NotImplementedError("forward_chain: write this yourselves")
