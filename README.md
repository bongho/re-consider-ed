# re-consider-ed

Curated [Claude Code](https://claude.ai/claude-code) skills — think before you act.

A marketplace of reusable skills for Claude Code.

## Quick Start

```bash
# Add marketplace
claude plugin marketplace add bongho/re-consider-ed

# Install a plugin
claude plugin install think@re-consider-ed
claude plugin install akiflow@re-consider-ed
```

## Plugins

| Plugin | Description | Category |
|--------|-------------|----------|
| [`think`](plugins/think/skills/think/SKILL.md) | Unified epistemic checkpoint — structure decisions before execution | epistemic-protocols |
| [`akiflow`](plugins/akiflow/skills/akiflow/SKILL.md) | Akiflow task management — create, list, complete, delete, move tasks | productivity |

---

## `/think`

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

---

## `/akiflow`

Akiflow API v5 task management via Python CLI. Pure stdlib, no external dependencies.

```
/akiflow PR 리뷰하기 태스크 추가해줘
/akiflow 오늘 할 일 목록 보여줘
/akiflow "데이터 파이프라인 점검" 내일로 추가해줘, 우선순위 높음
/akiflow 이 태스크 완료 처리해줘
/akiflow 라벨 목록 보여줘
```

### Commands

| Command | Description |
|---------|-------------|
| `auth` | Setup authentication (auto-extract from browsers) |
| `add` | Create a new task with date, priority, label |
| `list` | List tasks with filters (today, date, all) |
| `done` | Mark task as complete |
| `delete` | Soft-delete a task |
| `move` | Change task date |
| `labels` | List all projects/labels |
| `check` | Verify auth status |

### Requirements

- Python 3.8+ (stdlib only)
- Akiflow account with active web session for initial auth

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on submitting new skills.

## Acknowledgments

`/think` is inspired by [jongwony/epistemic-protocols](https://github.com/jongwony/epistemic-protocols) (MIT License). The original work provided the foundational epistemic framework; this implementation extends it with metacognitive narration, adaptive phase activation, and UX fatigue prevention.

## License

[MIT](LICENSE)
