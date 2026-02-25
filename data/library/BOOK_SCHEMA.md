# Book Extraction Schema

When a book is deeply read, this is the complete structure we fill out. Designed to support any future retrieval approach — keyword, semantic, analogical, conceptual, or in-context.

---

## 1. Book Card

Top-level intelligence about the book as a whole.

```yaml
book:
  md5: "..."
  title: "The Innovator's Dilemma"
  author: "Clayton Christensen"
  year: 1997

  # One-paragraph thesis
  thesis: >
    Successful companies fail not because of bad management but because
    good management practices — listening to customers, investing in
    high-margin products — systematically blind them to disruptive
    technologies that start in low-end or new markets.

  # What this book uniquely contributes (not available elsewhere)
  unique_contribution: >
    The asymmetry between sustaining and disruptive innovation, and why
    rational resource allocation processes are the mechanism of failure.

  # Compressed card for "library mind" context (~150 tokens max)
  mind_card: >
    Innovator's Dilemma (Christensen): Good management kills companies.
    Disruptive tech starts worse and cheaper in markets incumbents ignore.
    Incumbents can't respond because their customers, margins, and
    processes all point away from the disruption. The rational thing to
    do (listen to current customers, invest in proven markets) is exactly
    wrong. Solution: autonomous units with different cost structures and
    success metrics. Key test: is the new thing improving faster than
    the market demands?

  # When should an agent reach for this book?
  retrieval_cues:
    - "We're winning but something feels off about the market"
    - "A competitor with a worse product is gaining traction somewhere"
    - "Our best customers are telling us to ignore a new technology"
    - "We need to decide whether to invest in our core or something new"

  # What domain(s) does this book primarily address?
  domains:
    - innovation_strategy
    - competitive_dynamics
    - organizational_failure

  # Related books (by structural similarity, not topic)
  related:
    - title: "Crossing the Chasm"
      relationship: "complementary — Chasm covers how disruptors win; Dilemma covers why incumbents lose"
    - title: "Only the Paranoid Survive"
      relationship: "Grove's version from inside Intel — the practitioner's response to Christensen's theory"
    - title: "Zero to One"
      relationship: "Thiel argues for creating new markets entirely rather than disrupting existing ones"
```

---

## 2. Principles

The core insights extracted from the book. Each one is a standalone unit of knowledge.

```yaml
principles:
  - id: "innovators-dilemma-001"

    # The principle itself — clear, standalone, quotable
    statement: >
      Organizations optimized for their current market cannot rationally
      allocate resources to disruptive innovations, because disruptions
      initially serve smaller markets with lower margins.

    # Multi-level abstraction (for Approach 1)
    abstraction:
      narrative: >
        Disk drive companies that dominated 14-inch drives couldn't
        transition to 8-inch, then 5.25-inch, then 3.5-inch — each time,
        the new size was worse on the metrics their customers cared about.
      pattern: >
        An organization's success criteria prevent it from pursuing
        opportunities that don't meet those criteria, even when those
        opportunities represent the future.
      dynamic: "Optimization for the present creates blindness to the future"
      archetype: "Success as the seed of failure / competency trap"

    # Conceptual atoms (for Approach 2) — weighted 0.0-1.0
    atoms:
      creative_destruction: 0.9
      local_vs_global_optima: 0.9
      path_dependence: 0.8
      selection_pressure: 0.7
      asymmetric_information: 0.6
      sunk_cost_trap: 0.5
      principal_agent: 0.4
      phase_transition: 0.4

    # What kind of principle is this?
    type: "causal_mechanism"
    # One of: causal_mechanism, heuristic, framework, warning_sign,
    #         decision_rule, mental_model, counterintuitive_finding,
    #         design_principle, diagnostic_tool

    # Supporting evidence from the book
    evidence:
      - "Disk drive industry data showing each generation's leaders failed at the next"
      - "Steel minimills starting at rebar (lowest margin) and moving upmarket"
      - "Mechanical excavator → hydraulic excavator transition"

    # The emotional/experiential signature of being in this situation
    feels_like: >
      Everything is going well. Metrics are up. Customers are happy. But
      there's a nagging signal from a small, unprofitable corner of the
      market that doesn't fit. Everyone agrees it's not worth pursuing.
      That agreement is the danger sign.

    # Conditions under which this principle is MORE applicable
    amplified_by:
      - "Organization has strong existing customers with clear demands"
      - "Resource allocation is driven by margin analysis"
      - "The disruption looks like a toy or inferior product"
      - "Middle management filters what reaches leadership"

    # Conditions under which this principle is LESS applicable
    attenuated_by:
      - "Organization is a startup with nothing to lose"
      - "Leadership has explicit mandate to explore"
      - "Market is early/forming (no incumbency to protect)"

    # What should you DO if this principle applies?
    action_implications:
      - "Create an autonomous unit with its own P&L and different success metrics"
      - "Fund the disruption from corporate, but let it compete in its own market"
      - "Don't force the disruption to serve existing customers"

    # Tags for fast filtering
    tags:
      situation_type: [strategic_decision, competitive_response, resource_allocation]
      emotional_tone: [false_confidence, hidden_threat, complacency]
      decision_type: [invest_or_not, build_or_buy, explore_or_exploit]
      time_horizon: [long_term, structural]
      org_stage: [growth, mature, dominant]
```

---

## 3. Frameworks

Structured mental tools / models the book introduces. More procedural than principles.

```yaml
frameworks:
  - id: "innovators-dilemma-fw-001"
    name: "Disruption Litmus Test"
    description: >
      Three-question test for whether a new technology is a sustaining
      or disruptive innovation.
    steps:
      - "Is it initially worse on the metrics mainstream customers value?"
      - "Is it improving faster than the market demands?"
      - "Does it enable a new value network (new customers, new use cases)?"
    interpretation: >
      If all three are yes, it's a disruptive innovation and incumbents
      will systematically underinvest in it.
    applies_to: "Evaluating new technologies, competitors, or market shifts"
    source_chapter: 2
```

---

## 4. Concept Definitions

Terms and ideas the book introduces or redefines.

```yaml
concepts:
  - term: "Disruptive innovation"
    definition: >
      An innovation that starts in a low-end or new market, initially
      underperforms established products on mainstream metrics, but
      improves along a trajectory that eventually overtakes incumbents.
    contrast_with: "Sustaining innovation — improvements along existing performance metrics"
    common_misuse: >
      Often misapplied to any innovation that shakes up a market.
      Christensen specifically means innovations that start worse and
      move upmarket, not just any successful new product.

  - term: "Value network"
    definition: >
      The context within which a firm identifies and responds to
      customers' needs, solves problems, procures input, reacts to
      competitors, and strives for profit. Different value networks
      have different cost structures and performance metrics.
```

---

## 5. Connections

Explicit links to other books, principles, or ideas — the raw material for a concept graph.

```yaml
connections:
  - from: "innovators-dilemma-001"
    to: "crossing-chasm-003"  # (hypothetical principle from another book)
    relationship: "causal_sequence"
    description: >
      Christensen explains why disruptions start in niche markets;
      Moore explains how they cross from niche to mainstream.
      Dilemma is the attacker's origin story, Chasm is the attacker's
      growth playbook.

  - from: "innovators-dilemma-001"
    to: "antifragile-007"  # (hypothetical)
    relationship: "structural_analogy"
    description: >
      Both describe how optimization for stability creates fragility.
      Christensen: optimizing for current customers creates blindness.
      Taleb: optimizing for efficiency removes redundancy needed to
      survive shocks. Same dynamic, different domains.

  - from: "innovators-dilemma-002"
    to: "governing-commons-004"  # (hypothetical)
    relationship: "surprising_parallel"
    description: >
      Resource allocation in a corporation (who gets budget) follows
      similar dynamics to commons governance (who gets access).
      Both break down when individual rational behavior diverges
      from collective optimal behavior.
```

---

## 6. Memorable Passages

Specific quotes or passages worth preserving verbatim.

```yaml
passages:
  - text: >
      "Good management was the most powerful reason they failed to stay
      atop their industries. Precisely because these firms listened to
      their customers, invested aggressively in new technologies that
      would provide their customers more and better products of the sort
      they wanted, and because they carefully studied market trends and
      systematically allocated investment capital to innovations that
      promised the best returns, they lost their positions of leadership."
    chapter: 1
    page: "introduction"
    why_notable: "The core paradox in one paragraph — doing everything right is exactly wrong"
```

---

## Notes on filling this out

- **Claude reads the full markdown** of the book + any reference notes from our repos
- **One session per book** — deep reading, not rushed
- **Principles should be 5-15 per book** — only the genuinely distinct insights, not padding
- **Atoms come from a shared vocabulary** that grows as we read more books
- **Connections are filled retroactively** — as more books are read, connections to earlier books are added
- **The mind_card is the most important single field** — it must be tight enough for "library mind" context loading

## File format

Each extracted book is stored as:
```
data/library/extractions/<md5>.yaml
```

The atom vocabulary is maintained at:
```
data/library/atoms.yaml
```

The full "library mind" document (all mind_cards concatenated) is auto-generated at:
```
data/library/library_mind.md
```
