# Host notes

Forkager deliberately uses the common Agent Skills shape: a directory with SKILL.md, required name/description frontmatter, and optional references. This lets one workflow travel across agent hosts while the CLI remains the actual executable capability.

## Codex

Codex discovers repository skills from .agents/skills and supports explicit dollar-sign invocation. The repository adapter points .agents/skills/forkager at the canonical skill directory.

## Claude Code

Claude Code discovers project skills from .claude/skills and supports slash invocation. The repository adapter points .claude/skills/forkager at the canonical skill directory.

## Pi

Pi implements the Agent Skills standard and discovers project skills from .pi/skills and .agents/skills. It supports explicit /skill:name invocation. The repository includes both discovery paths so a trusted project can use the same workflow.

## Portable authoring rules

- Keep the canonical skill under skills/forkager.
- Keep the frontmatter name lowercase and equal to the directory name.
- Put the trigger condition in description because hosts see descriptions before loading the body.
- Keep the body procedural and concise.
- Put detailed schema material in references and load it only when needed.
- Keep side effects out of the skill unless the user explicitly requests them.
- Review executable scripts and skill text before installing from an untrusted source.

References:

- https://agentskills.io/specification
- https://developers.openai.com/plugins/build/skills
- https://code.claude.com/docs/en/slash-commands
- https://pi.dev/docs/latest/skills
- https://pi.dev/docs/latest/extensions
