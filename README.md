# re-consider-ed

Curated [Claude Code](https://claude.ai/claude-code) skills — think before you act.

A registry of reusable skills for Claude Code that help you make better decisions by structuring your thinking process.

## Skills

| Skill | Description | Category |
|-------|-------------|----------|
| [`/think`](skills/think/SKILL.md) | Unified epistemic checkpoint — structure decisions before execution | epistemic-protocols |

## Installation

Copy a skill into your Claude Code skills directory:

```bash
# Clone the registry
git clone https://github.com/bongho/re-consider-ed.git

# Copy a skill to your project
cp -r re-consider-ed/skills/think .claude/skills/think
```

Or install directly:

```bash
# One-liner for /think skill
mkdir -p .claude/skills/think/references && \
curl -sL https://raw.githubusercontent.com/bongho/re-consider-ed/main/skills/think/SKILL.md -o .claude/skills/think/SKILL.md && \
curl -sL https://raw.githubusercontent.com/bongho/re-consider-ed/main/skills/think/references/heuristics.md -o .claude/skills/think/references/heuristics.md && \
curl -sL https://raw.githubusercontent.com/bongho/re-consider-ed/main/skills/think/references/phase-specs.md -o .claude/skills/think/references/phase-specs.md && \
curl -sL https://raw.githubusercontent.com/bongho/re-consider-ed/main/skills/think/references/ask-patterns.md -o .claude/skills/think/references/ask-patterns.md
```

## `/think` Skill

A 6-phase epistemic protocol that detects cognitive deficits in your requests and guides you through structured decision-making:

```
/think                    # Auto-detect deficits, run only needed phases
/think "context"          # Start with explicit context
/think --phase clarify    # Run specific phases
/think --full             # Run all 6 phases
/think --dry-run          # Preview which phases would activate
/think --quiet            # Suppress narration
```

### Phases

| Phase | Name | Core Principle | When Active |
|-------|------|---------------|-------------|
| 0 | ATTEND | Awareness over Assumption | Risk signals detected (destructive ops, security, scope escalation) |
| 1 | CLARIFY | Articulation over Assumption | Ambiguous or imprecise expressions |
| 2 | DEFINE | Precision over Presumption | 2+ undefined goal dimensions |
| 3 | SCOPE | Evidence over Intuition | Unknown blast radius, missing context |
| 4 | VALIDATE | Verification over Trust | Unaudited assumptions, untested patterns |
| 5 | VERIFY | Understanding over Completion | Post-execution understanding gaps |

### Key Differentiator: Metacognitive Transparency

Unlike traditional prompting, `/think` narrates its detection process in real-time, making the AI's reasoning visible:

```
[Scan] Analyzing "improve performance"...
  - Signal S1b (imprecision) detected: target/scope/criteria unspecified
  - confidence: High (0.85)

[Phase 1 activated] Clarify (Articulation over Assumption)
  - Basis: S1b — "performance" target unspecified (latency? throughput? memory?)
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on submitting new skills.

## Acknowledgments

`/think` is inspired by [jongwony/epistemic-protocols](https://github.com/jongwony/epistemic-protocols) (MIT License). The original work provided the foundational epistemic framework; this implementation extends it with metacognitive narration, adaptive phase activation, and UX fatigue prevention.

## License

[MIT](LICENSE)
