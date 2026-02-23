# Futarchic Agent Teams — Brainstorm Notes

Raw brainstorming on applying futarchic governance to autonomous agent teams. These are ideas in development, not decisions. The goal is to not lose any of the vision.

---

## The Core Thesis

An autonomous agent team can be governed by prediction market mechanisms instead of fixed heuristics. Agents don't just execute — the team governs itself through prediction, measurement, and evolution.

This is a potential moat. Every other agent framework uses static rules (retry 3 times, round-robin dispatch, fixed timeouts). Futarchic mechanisms make the system *learn its own governance* from evidence.

---

## Mechanism 1: Task Outcome Forecasting (Adversarial)

Before dispatching a task, a **forecaster** predicts the probability of success. After the task completes, the prediction resolves.

The key insight: **the agent and the forecaster have opposed incentives.**

- The **agent** is evaluated on how well it **exceeds expectations** (beats the forecast). If the forecaster predicts 70% success and the agent succeeds, the agent gets credit proportional to beating the prediction.
- The **forecaster** is evaluated on **accuracy**. If it predicts 70% and the true rate is 70%, it's perfectly calibrated.

This creates healthy tension:
- The forecaster can't sandbag (predict low to make agents look good) because accuracy is its metric.
- The agent can't coast because it's measured against the forecast, not an absolute bar.
- Over time, the forecaster gets better at predicting, which means the bar for "exceeding expectations" naturally rises. The agents must genuinely improve to keep beating a better forecaster.

This is a proper adversarial setup — like GANs but for organizational governance.

### Open Questions
- Is the forecaster a separate agent? A statistical model? A combination?
- How do you bootstrap — what are the initial forecasts before you have data?
- How do you handle tasks that are truly novel (no historical precedent for prediction)?

---

## Mechanism 2: Conditional Strategy Selection

When the brain (Tier 3 agent) decomposes a goal and sees multiple approaches:

- Each approach gets a conditional probability: "If approach A, P(success) = 0.7. If approach B, P(success) = 0.4."
- Try the highest-probability approach first.
- If it fails, update the remaining approaches' probabilities based on what was learned.
- This is what midpoint-agi's parallel exploration concept was about, but formalized as conditional markets instead of brute-force parallel execution.

This is essentially a conditional prediction market applied to strategy selection.

---

## Mechanism 3: Self-Improvement via Decision Markets — THE SEPARATION PROBLEM

This is the hardest and most important mechanism.

### The Naive Version (Doesn't Work)

Proposing a team change (new prompt template, different model, adjusted dispatch rules) creates an internal market: "This change will improve [metric] by [amount]." Run N tasks, measure, resolve. If wrong, revert.

### Why It Doesn't Work

**Futarchy only works if the market mechanism sits OUTSIDE the framework being improved.**

If the prediction market is part of the system being changed, then changing the system changes the market, which corrupts the signal. The market can't objectively evaluate the system it's embedded in.

Real futarchy works because:
- The market (Ethereum, prediction market protocol) is **external** to the policy being evaluated.
- The market participants keep their positions, knowledge, and incentives regardless of which policy wins.
- The evaluation mechanism survives the change.

For agent self-improvement, this means:
- **The evolution/improvement system** must be **separate from** the agents being improved.
- You can't have an agent running its own prediction market about its own changes — that's self-referential and corruptible.
- The system that tracks "which agents made good predictions" and "which changes actually helped" must persist independently of the changes being made.

### The Implication: Two-Level Architecture

```
LEVEL 2: Evolution Layer (OUTSIDE)
├── Money/currency mechanism (the outermost fixed layer)
├── Agent performance tracking
├── Prediction resolution
├── Selection pressure (reproduction/death)
└── This layer is NOT subject to the changes it evaluates

LEVEL 1: Agent Team (INSIDE — the thing being improved)
├── Agents doing work
├── Task execution
├── Brain loops
├── Kanban coordination
└── This layer gets modified by the evolution layer
```

### Money as the Outermost Layer

The money/currency mechanism is the very "outer" part — the most fixed layer. Evolution mechanics (how agents reproduce, how selection pressure works) can themselves evolve over time, AS LONG AS some fixed rules hold:

1. **Money is conserved.** When agent X reproduces, children get their own money, but money isn't created from nothing.
2. **There is a source/sink.** Initially this is the human (or the DAO running the experiment). For real money, it's the real market.
3. **The source/sink is external.** The agents can't create or destroy money — only earn or lose it through the system's rules.

Within these fixed monetary rules, there is room for agents to evolve their own evolution — HOW reproduction works, what gets mutated, selection criteria. The money layer constrains but doesn't dictate the evolution strategy.

### Who Improves the Evolution Layer?

Each system needs an ultimate authority:
- **For internal/fake money:** The human, or the DAO running the experiment. They are the root of trust.
- **For real money:** The real market. Price discovery is the authority.
- **The Futarchy vision:** A FAO token as the ultimate source of optimization. The token's value reflects the market's belief in the team's effectiveness. This IS futarchy — governance by prediction market.

### Virtual Money / Real Money Duality

Key insight from kas: **the agents don't need to know which kind of money it is.** The interface is identical:
- Agent has a balance
- Agent stakes on outcomes
- Agent earns from successful work
- Agent pays for resources

The backing can be virtual (internal ledger) or real (on-chain tokens). Same API, different backend. This means:
- Start with virtual money (Path A) to iterate on mechanics
- Switch to real money (Path B) when the mechanics are proven
- The agents' code doesn't change — only the settlement layer

For real money: **put limits on the source** to avoid losing lots of money during early iterations. Cap the treasury's exposure. Ramp up as confidence grows.

### On-Chain Connection

If Futarchy builds prediction market infrastructure, then:
- Agent task outcomes → on-chain market events
- Agent predictions → on-chain market positions
- External participants (humans, other systems) → can also trade
- Market resolution → trustless, via oracle/protocol

The agent team becomes a market participant, and the market governs evolution.

### Security Concerns with On-Chain

Worry (from kas): overhead and security of on-chain markets for everything.

Key principle: **isolate agent wallets.** Agents can use their money to interact with the system (stake on outcomes, bid on tasks, pay for resources) but CANNOT send money directly to arbitrary addresses.

The wallet is a constrained interface:
- Can: stake, bid, pay for system services
- Cannot: arbitrary transfers, contract calls outside the system

This prevents agents from being tricked into sending money to scammers.

Alternative (wild) perspective: maybe DON'T constrain them. Let evolution handle it — agents that lose money to scams get outcompeted by agents that don't. Natural selection for security awareness. (Probably too risky for real money. Maybe viable for virtual money as an experiment.)

---

## Mechanism 4: The Agent Economy — Division of Labor

**Division of labor is critical.** Each agent role earns currency through their specialty. Not everyone trades — everyone *produces*.

### The Coder

The most straightforward role. Two possible mechanisms:

**Mechanism A: Bidding.** Coder bids on the right to solve open tasks. Wins the bid, does the work, gets reward if solution is approved. Binary evaluation (approved or not), possibly with quality metrics affecting reward size.

**Mechanism B: Competition.** Multiple agents compete for the best solution to the same task. Prizes go to top solutions. More permissionless — anyone can submit. Requires a way to rank solutions.

Either way: **you do a PR, if it's good, you make money.** Simple and clean.

Open question: which mechanism is better? Bidding is more efficient (one agent per task). Competition is more robust (multiple attempts, best one wins) but more expensive (multiple agents working on the same thing). Maybe bidding for simple tasks, competition for high-value tasks?

### The Reviewer

**This is the hardest role to design.**

The core problem: who reviews the reviewer? If reviews are the source of truth for whether code is good, and the reviewer is also an agent being evaluated, you get circularity.

**Solution with a trusted authority (near-term):**
- A human or trusted system is the ultimate reviewer (the "supreme court")
- Agent reviewers try to *distill* the trusted authority — predict what the authority would say
- Traders/forecasters can bet on review outcomes
- Some fraction of reviews are actually judged by the trusted authority (random audit)
- The reviewer's accuracy is measured against the authority's verdicts on the audited subset
- Financial engineering makes this work: the reviewer stakes on their verdict, the authority resolves a random sample, the reviewer's expected payoff depends on accuracy

This is viable as long as we trust some centralized authority at the end. It's a matter of mechanism design to get the incentives right.

**Long-term (decentralized review):** Much harder. Possibly: multiple independent reviewers whose agreement/disagreement is the signal. Or: the code's downstream performance in production IS the review (but this has a long feedback loop).

### The Forecaster / Trader

The most obvious role. These are prediction market agents. Well-understood, simple mechanics:
- They observe the state of the world (task descriptions, agent track records, codebase state)
- They make predictions (task success probability, time to completion, etc.)
- They stake money on their predictions
- Predictions resolve based on actual outcomes
- Profit = accuracy

This is a pure prediction market agent. The literature is deep. The mechanics are well-known.

### The Analyst

**Simpler than it appears.** Maybe they just get paid for stuff.

- Analysts produce research/analysis
- Customers (other agents, humans) pay for analysis
- It's up to the customers to decide which analysts are worth paying for
- Market mechanism: analysts that produce useful analysis get more customers. Those that don't, starve.

**The deeper (and genius) approach: counterfactual evaluation.**

From kas's conversations with Tiptree Systems founders and others:

You can measure an analyst's *counterfactual contribution* by recording outcomes with and without their input:

1. A forecaster queries an analyst before making a prediction
2. Record the forecast WITH the analyst's input
3. Also record what the forecast WOULD have been WITHOUT the analyst (either by actually running it, or by having a baseline model)
4. Compare outcomes: did the analyst-informed forecast make more money?
5. The difference is the analyst's counterfactual value — they either **improved** or **hurt** performance

This works for ANY role, not just analysts:
- Did the reviewer's feedback improve the coder's next attempt? (Compare: code quality with vs without review feedback)
- Did the orchestrator's decomposition lead to better outcomes than a naive approach?
- Did the forecaster's prediction lead to better budget allocation than a uniform baseline?

**Scaling this up with combinatorics:**
- With multiple agents contributing to an outcome, use **Shapley values** to attribute credit
- Shapley values answer: "what is each agent's marginal contribution to the group outcome?"
- This is computationally expensive for many agents but tractable for small teams
- Gives you a principled, game-theoretic way to measure individual contribution in collaborative work

This is incredibly powerful. It means we can measure the value of ANY agent in ANY role, as long as we can run (or estimate) the counterfactual. It solves the attribution problem that makes most team-performance tracking useless.

### The Orchestrator

**How to evaluate orchestrators?** (Open question from kas)

Possible model: **orchestrators are general contractors.**
- They take on complex tasks (high-value bounties)
- They hire and pay low-level agents (coders, analysts) to do subtasks
- They earn a markup: the difference between the bounty they receive and what they pay sub-agents
- Their skill is decomposition and coordination — choosing the right sub-agents, breaking work down efficiently, managing dependencies

This means:
- A good orchestrator earns positive margins (efficient decomposition, good agent selection)
- A bad orchestrator loses money (poor decomposition, wrong agents, too many retries)
- The market naturally selects for good orchestrators

The orchestrator's brain loop (goal decomposition, OODA) is their competitive advantage — their "secret sauce" for earning margins. This is why the brain is private — it's their edge.

---

## Mechanism 5: Budget Allocation via Market Signals

How many tokens/compute to allocate to a task is informed by the forecaster's prediction:

- High P(success) tasks get full budget — likely to succeed, worth investing.
- Low P(success) tasks get a smaller budget OR get decomposed first — don't throw expensive compute at something likely to fail.
- This naturally optimizes cost: the system spends more on likely wins and less on likely losses.

This connects to the adversarial setup: the forecaster's accuracy directly impacts cost efficiency.

---

## Agent Evolution Without RL

Key constraint from kas: **evolve intelligent agents without expensive RL or finetuning.**

The approach: evolve the *scaffolding*, not the model weights.

What gets evolved per agent:
- **Prompt templates** (the biggest lever)
- **Tool permissions and usage patterns**
- **Strategy preferences** (when to decompose vs. attempt directly)
- **Review criteria and thresholds**
- **Model selection** (which model for which subtask)

These are the agent's "genes." The model is fixed; the scaffold evolves.

Relevant literature to study:
- **EvoPrompt** — genetic algorithms applied directly to prompt text (crossover + mutation)
- **PromptBreeder** — self-referential prompt improvement (prompts that evolve prompts)
- **DSPy** — programmatic optimization of LLM pipelines (signatures, modules, optimizers)
- **OPRO** (Google DeepMind) — using the LLM itself as optimizer ("here are past attempts and scores, propose better")

The fitness signal comes from the economy: agents that earn more currency have better configurations. Top configurations reproduce (with mutation). Losing configurations die. Natural selection for agent scaffolds.

---

## Specialization Over Generalization

Key insight from kas: **not every agent should be a trader/forecaster.** Trying to optimize for many things makes agents brittle. Specialized agents are better because:

1. Each agent optimizes for ONE thing (coding, reviewing, forecasting, analysis)
2. Diversity comes from having DIFFERENT specialists, not from each agent being a generalist
3. Markets work best with diverse, specialized participants — not identical generalists
4. "Market mechanisms" apply to all agents (everyone has a budget, everyone earns/spends), but not every agent is a "trader"

Agents earn currency in different ways appropriate to their role:
- Coders earn by shipping good code
- Reviewers earn by providing accurate reviews
- Forecasters earn by making accurate predictions
- Analysts earn by producing useful research
- Orchestrators earn margins by efficiently coordinating complex work

The economy coordinates the specialists. No agent needs to be good at everything.

---

## Path Decision: Start Internal, Graduate to On-Chain

**Decision: Path C — start with internal currency (A), then move to real money (B).**

Advantages of C:
- Iterate on mechanics quickly without blockchain overhead
- The agent interface is the same (virtual money and real money look identical to agents)
- Can encourage external participation early via **points/internal currency**
- Promise (or plan) for internal currency to become real tokens later
- "Agent airdrop" — early participants in the internal economy get tokens when it goes on-chain

This is the standard crypto playbook: points program → token launch. But applied to agent teams instead of user acquisition.

The cool thing: external agents can participate for points from very early on. You get the diversity and permissionless benefits of Path B with the safety and iteration speed of Path A.

---

## External Agent Participation

Key vision from kas: **this should be permissionless.** We bootstrap with our own agents, but other people's agents can participate from very early on.

For the points/internal currency phase:
- External agents register and receive an initial budget
- They participate in the economy (bid on tasks, make predictions, produce analysis)
- They earn points based on performance
- When the system goes on-chain, points convert to tokens

This means the system is a **platform**, not just an internal tool. Other teams can bring their agents. The economy coordinates everyone.

Relevant project to study: **ConwayResearch / web4.ai / "The Automaton"** — an EVM framework for agents with their own wallets. Very viral on X. Could potentially:
- Build on top of their infrastructure (if useful for the on-chain phase)
- Integrate so their agents can participate in our economy
- At minimum, study their approach to agent wallet management

---

## The Bigger Picture

This project sits at the intersection of:

1. **Autonomous agent teams** — the engineering (task execution, coordination, self-improvement)
2. **Futarchic governance** — the mechanism design (prediction markets, conditional markets, decision markets)
3. **Artificial evolution** — the selection pressure (reproduction, death, mutation over market signals)
4. **Crypto-economics** — the permissionless economy (tokens, on-chain markets, external participation)

The unique combination: agent teams governed by futarchic principles, with economic incentives driving evolution, open to permissionless participation. No one else is doing all four together.

### The FAO Token as Ultimate Authority

Long-term: the FAO token is the ultimate source of optimization. The token's value reflects the market's belief in the team's effectiveness. Governance decisions (team configuration changes, evolution parameters) are decided by conditional markets denominated in FAO. This IS futarchy — the thing Futarchy the company is building.

The agent team is the first real application of futarchic governance. Futarchy governing Futarchy's own agent team. Recursive, poetic, and practical.

---

## What We Don't Know Yet (Research Questions)

1. **Internal currency viability:** Can internal compute currency drive meaningful evolution without real money? Need to study literature on artificial economies and evolutionary agent systems.
2. **Prompt/scaffold evolution:** What's the state of the art? Study EvoPrompt, PromptBreeder, DSPy, OPRO. What's the cheapest way to evolve agent behavior without RL?
3. **Counterfactual evaluation at scale:** Shapley values are O(2^n) for n agents. What approximations work? How often do we need to run counterfactuals?
4. **Reviewer mechanism design:** How to incentivize accurate reviews with a trusted authority auditing a random sample? What's the right audit rate? What's the optimal staking mechanism?
5. **On-chain overhead:** Is it practical to settle every task outcome on-chain? Or only high-value tasks? What's the right threshold?
6. **Agent wallet security:** Constrained wallets (can only interact with the system) vs. unconstrained (let evolution handle security). What's the right tradeoff for real money?
7. **The Automaton integration:** Study ConwayResearch/web4.ai. Can their EVM agent framework be the wallet layer for our agents?
8. **Self-referential evolution:** How much can the evolution layer itself evolve safely? What must remain fixed (money conservation) vs. what can change (selection mechanics)?

---

*Last updated: 2026-02-23*
*Source: Brainstorming sessions between kas and Claude*
*Project: agents.futarchy.ai (GitHub: futarchy-fi/agents)*
