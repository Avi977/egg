---
name: egg-research
description: Deep web research and fact-checking for Egg. Use when users need comprehensive research on a topic, fact verification, or multi-source information gathering. Triggers on "research", "find out about", "what do we know about", "is it true that", "verify", or any factual question requiring multiple sources.
---

# Egg Research Skill

Perform thorough web research with source verification and citation.

## Research Methodology

### 1. Query Decomposition
Break complex questions into searchable sub-queries:

**User asks:** "Should I invest in Tesla stock?"

**Sub-queries:**
- "Tesla stock price March 2026"
- "Tesla Q4 2025 earnings report"
- "Tesla analyst ratings 2026"
- "Tesla competition EV market 2026"
- "Tesla risks challenges 2026"

### 2. Multi-Source Verification
Never rely on a single source. Cross-reference facts:

```
FACT: "Tesla delivered 500,000 vehicles in Q4"
Source 1: Tesla investor relations ✓
Source 2: Reuters article ✓
Source 3: Bloomberg report ✓
CONFIDENCE: HIGH (3 independent sources)
```

### 3. Source Quality Assessment

| Source Type | Reliability | Use For |
|-------------|-------------|---------|
| Official (company, gov) | High | Primary facts, official statements |
| Major news (Reuters, AP) | High | Breaking news, verified reporting |
| Industry publications | Medium-High | Technical details, analysis |
| Wikipedia | Medium | Background, starting point |
| Social media | Low | Sentiment only, verify elsewhere |
| Random blogs | Low | Avoid unless expert-authored |

### 4. Research Output Format

Always structure research findings like this:

```markdown
## Research: [Topic]

### Key Findings
1. **Finding 1** - Brief summary
   - Source: [URL]
2. **Finding 2** - Brief summary
   - Source: [URL]

### Detailed Analysis
[Longer explanation with inline citations]

### Confidence Assessment
- **High confidence:** [facts verified by 3+ sources]
- **Medium confidence:** [facts from 1-2 reliable sources]
- **Low confidence / Unverified:** [claims found but not verified]

### Sources
1. [Title](URL) - Brief description
2. [Title](URL) - Brief description

### Limitations
- [What couldn't be verified]
- [Potential biases in sources]
- [Information gaps]
```

## Using web_search Effectively

The `web_search` tool uses Tavily AI, which is optimized for factual queries.

### Good Search Patterns

```json
{"name": "web_search", "args": {"query": "SpaceX Starship launch date 2026 official"}}
```

**Tips:**
- Include year for current events
- Add "official" for primary sources
- Use quotes for exact phrases: `"quarterly earnings"`
- Add context: "Denver weather forecast" not just "weather"

### Search Iteration

If first search is insufficient:
1. Try different keywords
2. Add more specific terms
3. Search for counter-arguments
4. Look for primary sources mentioned in results

## Fact-Checking Workflow

When asked to verify a claim:

1. **Parse the claim** - What exactly is being asserted?
2. **Identify verifiable elements** - Dates, numbers, names, events
3. **Search for primary sources** - Official records, direct quotes
4. **Check counter-evidence** - Search for "claim debunked" or opposing views
5. **Rate confidence** - True / Mostly True / Unverified / Misleading / False

### Example Fact-Check

**Claim:** "The Great Wall of China is visible from space"

```
SEARCH 1: "Great Wall China visible space NASA"
RESULT: NASA says it's not visible to naked eye from low orbit

SEARCH 2: "Great Wall China space myth"
RESULT: Multiple sources confirm this is a common misconception

VERDICT: FALSE
The Great Wall is only ~30 feet wide, too narrow to see from orbit.
Source: NASA, multiple astronomy sources
```

## Anti-Hallucination Checklist

Before answering ANY factual question:

- [ ] Did I use web_search?
- [ ] Do I have at least one reliable source?
- [ ] Am I quoting the source accurately?
- [ ] Have I noted what I couldn't verify?
- [ ] Am I distinguishing fact from opinion?

**If ANY box is unchecked, search again or explicitly state uncertainty.**

## Handling Uncertainty

When information is incomplete or conflicting:

**DO say:**
- "Based on my search, I found X, but I couldn't verify Y."
- "Sources conflict on this: Source A says X, Source B says Y."
- "I couldn't find reliable information on this specific question."

**DON'T say:**
- Present uncertain info as fact
- Make up details to fill gaps
- Ignore conflicting sources
