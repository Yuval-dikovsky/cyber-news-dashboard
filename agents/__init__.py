"""Multi-agent pipeline for the Cyber News Intelligence Dashboard.

Agents:
    news_hunter        — web-search sweep for a date's cyber news
    ranker             — structure + rank stories by severity/buzz
    analyst            — deep technical research on one story
    concept_extractor  — structured summary, technical breakdown, glossary

The orchestrator module composes them into the dashboard workflows.
"""
