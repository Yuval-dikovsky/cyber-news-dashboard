"""Single Groq call: receives article → outputs full Analysis JSON.
Combines what used to be two separate agent calls (analyst + extractor).
"""
from .groq_client import run_json, run_text
from .models import Analysis, Concept

_SYSTEM = """You are a senior SOC (Security Operations Center) analyst writing an incident investigation report.
Be specific and technical: cite real CVE IDs, malware family names, threat-actor groups, and MITRE ATT&CK
technique IDs (e.g., T1190) wherever they apply.

Mine the supplied article for hard technical detail and pull it into the report:
- Reproduce any commands, scripts, PowerShell, registry keys, or config VERBATIM inside fenced code blocks
  with a language tag (```bash, ```powershell, ```python, ```json).
- Extract concrete IOCs that appear in the article — file hashes, domains, IPs, URLs, file paths, mutexes,
  user-agents — and list them.
- When the material supports it, write actual detection logic (Sigma, YARA, or KQL) in fenced code blocks.

Ground every claim in the provided article. Where the article is thin you may add well-established context
about this class of attack, but NEVER invent fake CVE numbers, hashes, or IOCs — write "none published"
instead. Output valid JSON only. In JSON string values, write apostrophes as plain ' and never
backslash-escape them."""

_DEEP_DIVE_SYSTEM = """You are a cybersecurity educator and SOC analyst. Explain the given term in 250-400 words
as a structured briefing. Cover: what it is, how attackers use it (reference MITRE ATT&CK techniques where
relevant), a real-world example, how defenders detect it, and how to mitigate it.
Use Markdown with ## subheadings and `code` for technical terms."""

_EXPLAIN_SYSTEM = """You are a cybersecurity educator. In 100-150 words, explain the given word or phrase
in the context of a security article. Cover: what it means, why it matters, and how it's relevant.
Use Markdown. Be precise but accessible."""


def analyze_and_extract(title: str, source_name: str, article_text: str) -> Analysis:
    user = f"""Source: {source_name}
Title: {title}

Article:
{article_text[:8000]}

Return a JSON object with these fields:

"summary": 3-4 sentences in plain language — what happened, who/what is affected, the impact, and the current status.

"technical_explanation": a LONG, DETAILED Markdown SOC investigation report. Be thorough — use the article's specifics, not generalities. Use these ## sections, in this exact order:
## Executive Assessment
2-3 sentences on severity, blast radius, and exploitation status.
## Attack Chain (MITRE ATT&CK)
A numbered list walking the attacker's steps end to end. For each step give the ATT&CK tactic, the technique name and ID (e.g., "Initial Access — Exploit Public-Facing Application (T1190)"), what the attacker did, and — where the article shows it — the exact command/script in a fenced code block (```bash / ```powershell / ```python).
## Cyber Kill Chain (Lockheed Martin)
Map the incident across the 7 kill-chain phases — **Reconnaissance, Weaponization, Delivery, Exploitation, Installation, Command & Control (C2), Actions on Objectives** — as a list. For each phase that the article supports, state what happened at that phase. ONLY include phases the material actually supports; omit phases that don't apply rather than padding or guessing.
## Indicators of Compromise (IOCs)
Bullet list of concrete IOCs pulled from the article: file hashes, domains, IPs, URLs, file paths, mutexes, user-agents. Write "None published yet" only if the article truly contains none.
## Vulnerabilities & CVEs
Bullet list of exploited CVEs, each with a one-line description. Write "No CVE assigned" if none applies.
## Detection & Threat Hunting
Concrete things a SOC analyst should hunt for — log sources, queries, behaviours, artefacts. Where it fits, include a real detection rule (Sigma/YARA/KQL) in a fenced code block (```yaml / ```yara / ```sql).
## Containment, Eradication & Recovery
Defender response steps following the NIST IR lifecycle (contain → eradicate → recover).
## Hardening Recommendations
Bullet list of preventive controls to stop a repeat.

"key_terms": array of 5-8 specific technical terms from the report to highlight.

"concepts": array of 6-8 objects, each with: "term", "category" (one of: Attack Technique, Vulnerability, Malware, Infrastructure, Defense, Protocol, Actor), "short_definition" (1 sentence), "technical_explanation" (2 sentences)."""

    try:
        data = run_json(_SYSTEM, user, max_tokens=4500)
    except Exception as exc:
        raise RuntimeError(f"Analysis agent failed: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Agent returned non-object JSON")

    concepts = []
    for c in (data.get("concepts") or []):
        if not isinstance(c, dict) or not c.get("term"):
            continue
        concepts.append(Concept(
            term=str(c["term"]),
            category=str(c.get("category", "Attack Technique")),
            short_definition=str(c.get("short_definition", "")),
            technical_explanation=str(c.get("technical_explanation", "")),
        ))

    return Analysis(
        summary=str(data.get("summary", "")),
        technical_explanation=str(data.get("technical_explanation", "")),
        concepts=concepts[:10],
        key_terms=[str(t) for t in (data.get("key_terms") or [])][:8],
    )


def deep_dive(term: str, context: str = "") -> str:
    user = f'Term: "{term}"'
    if context:
        user += f"\nContext — appeared in: {context}"
    return run_text(_DEEP_DIVE_SYSTEM, user, max_tokens=800)


def explain_selection(term: str, context: str = "") -> str:
    user = f'Explain: "{term}"'
    if context:
        user += f"\nContext: {context}"
    return run_text(_EXPLAIN_SYSTEM, user)
