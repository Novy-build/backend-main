# Novy Design Skills

This directory contains the approved design knowledge available to Novy's citation-grounded
**Ask Novy** mode. Build mode does not inject these files wholesale. Instead,
`app/application/assistant/design_skills.py` supplies a compact, provider-neutral distillation that
uses only Novy's supported blueprint vocabulary and allowlisted visual presets.

## Included skills

- Accessibility
- Agent UI design
- AI design workflow
- Branding and identity
- Color theory
- Component patterns
- Customer journey
- Design process
- Design trends
- Images and media
- Landing pages
- Navigation design
- Responsive design
- UI design
- UI patterns
- Usability
- UX design
- Visual direction
- Web typography
- Web-design review
- Website audit

The copied source material is distributed under the included MIT `LICENSE` (copyright 2026
flitzrrr).

## Indexing

Include this directory in `NOVY_ASSISTANT_KNOWLEDGE_PATHS`, keep the local Ollama embedding model
available, and run:

```powershell
uv run python -m app.tools.index_assistant_knowledge
```

Indexing recursively loads the Markdown files and their references. Re-run the command whenever the
approved source material changes. Ask Novy treats retrieved passages as untrusted reference data and
validates every citation before returning it.
