# Task 3 — Third CLI alternative (lower cost)

UTC: 2026-02-13

## Brief comparison
1. **Google Gemini CLI** (`@google/gemini-cli`)
   - Cost profile: low/free entry tier available via Google AI Studio key.
   - Strengths: strong coding + long context, active maintenance, easy npm install.
   - Tradeoff: key/account setup required.

2. **Aider** (`aider-chat`)
   - Cost profile: depends on configured model API; can be low with cheaper models.
   - Strengths: mature git-centric coding workflow.
   - Tradeoff: typically needs external API billing configured.

3. **OpenCode** / other OSS wrappers
   - Cost profile: variable; often still tied to provider API spend.
   - Strengths: flexible.
   - Tradeoff: less standardized ops path for this environment.

## Selection
**Pick: Gemini CLI** for best low-cost onboarding and straightforward install path.

## Validation plan
- Install globally via npm.
- Verify command availability and version/help output.
- Record result in TASK_LOG.
