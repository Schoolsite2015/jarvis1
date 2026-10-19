# Reusable Global Rules and Skills in Antigravity

This guide explains how to configure global, cross-project rules and skills in Antigravity without exposing secrets or hardcoding project-specific file paths.

---

## 1. Antigravity Customization Hierarchy and Precedence

Antigravity resolves customizations in the following order of precedence (highest to lowest):
1. **Workspace Project**: `.agents/` or root `AGENTS.md` / `GEMINI.md` in the current project root.
2. **Workspace Declared Configurations**: `skills.json` or `plugins.json` in the workspace.
3. **Global Discovery**: `~/.gemini/config/` (machine-wide across all your projects).
4. **Built-in Customizations**: Antigravity built-in skills mounted by name.
5. **Global Declared Configurations**: Global JSON configs.

---

## 2. Setting Up Global Rules (Cross-Project)

To apply global coding rules, safety protocols, or style guidelines across **all** your projects on this machine:

1. Locate your global config directory:
   - Windows path: `C:\Users\<username>\.gemini\config\` (i.e. `~/.gemini/config/`)
2. Create or edit rules:
   - Main global rule file: `~/.gemini/config/rules/AGENTS.md` or `~/.gemini/config/GEMINI.md`
   - Specific modular rules: `~/.gemini/config/rules/*.md`
3. Frontmatter configuration for conditional vs unconditional rules:
   - For rules that should always be active:
     ```markdown
     ---
     trigger: always_on
     ---
     # Global Developer Standards
     - Never commit credentials.
     - Always test code before reporting completion.
     ```
   - For rules triggered only when relevant:
     ```markdown
     ---
     trigger: model_decision
     description: Apply when working on Python backend services.
     ---
     ```

---

## 3. Creating Reusable Global Skills

To give Antigravity reusable procedural capabilities across any project:

1. Create a skill directory inside `~/.gemini/config/skills/<skill-name>/`
2. Create the skill definition `SKILL.md`:
   ```markdown
   ---
   name: my-automation-skill
   description: Use when generating scaffolding or running project health diagnostics.
   ---
   # Procedural Instructions
   1. Inspect environment prerequisites.
   2. Execute diagnostics.
   ```
3. Because Antigravity uses **progressive disclosure**, skills do not consume context window until activated by name or description relevance.

---

## 4. Best Practices: Avoiding Secret Leaks and Path Couplings

- **Zero Secrets in Global Files**: Never put API keys, tokens, or personal identifiers in `~/.gemini/config/`. Use environment variables or Windows Credential Manager.
- **No Hardcoded Absolute Paths**: Write rules and skills using relative terms (e.g. "look for `pyproject.toml` or `package.json` in the project root") rather than `C:\Users\pc\Documents\...`.
- **Deduplication**: Antigravity automatically deduplicates rules by resolved file paths so a rule is never injected twice in one conversation turn.
