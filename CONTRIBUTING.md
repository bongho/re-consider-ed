# Contributing to re-consider-ed

Thank you for your interest in contributing a skill to re-consider-ed!

## Skill Structure

Every skill lives under `skills/<skill-name>/` and must include:

```
skills/<skill-name>/
├── SKILL.md              # Main protocol with frontmatter metadata
└── references/           # Optional supporting documents
    └── *.md
```

### SKILL.md Frontmatter

```yaml
---
name: <skill-name>
version: <semver>
author: <github-username>
license: MIT
description: "<one-line description>"
category: <category>
tags: [tag1, tag2]
type: <type-signature>
inspired_by: "<credit if applicable>"
---
```

### Required Fields

| Field | Description |
|-------|-------------|
| `name` | Skill name (lowercase, hyphens) |
| `version` | Semantic versioning (e.g., `1.0.0`) |
| `author` | GitHub username |
| `license` | Must be MIT for inclusion |
| `description` | One-line description |
| `category` | Skill category |
| `tags` | Searchable tags |

## Submission Process

1. **Open an issue** using the [New Skill template](.github/ISSUE_TEMPLATE/new-skill.md)
2. **Fork** this repository
3. **Create** your skill under `skills/<skill-name>/`
4. **Test** the skill in your own Claude Code environment
5. **Submit** a pull request referencing the issue

## Guidelines

- Skills should be self-contained and reusable across projects
- Use the [skill template](templates/SKILL_TEMPLATE.md) as a starting point
- Include concrete examples in your SKILL.md
- Document any tool dependencies (Read, Grep, Bash, etc.)
- Keep the total skill size under 50KB (Claude Code context budget)
- Write in English for the protocol, but examples can be multilingual

## Code of Conduct

Be respectful, constructive, and inclusive. We're building tools for better thinking.
