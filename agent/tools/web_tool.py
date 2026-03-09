"""
web_tool.py — Web search tool using Tavily AI Search API

Tavily is designed specifically for AI agents and returns
structured, grounded search results with source citations.
"""

import os
from typing import Optional

# Try to import tavily, fall back gracefully
try:
    from tavily import TavilyClient
    TAVILY_AVAILABLE = True
except ImportError:
    TAVILY_AVAILABLE = False


def get_tavily_client() -> Optional["TavilyClient"]:
    """Get Tavily client if API key is configured."""
    api_key = os.environ.get("TAVILY_API_KEY")
    if not api_key:
        return None
    if not TAVILY_AVAILABLE:
        return None
    return TavilyClient(api_key=api_key)


def web_search(query: str, max_results: int = 5) -> str:
    """
    Perform a web search using Tavily AI Search API.

    Returns structured results with titles, snippets, and source URLs.
    Results are optimized for LLM consumption and fact-grounding.

    Args:
        query: The search query
        max_results: Maximum number of results to return (default 5)

    Returns:
        Formatted search results string with sources, or error message
    """
    client = get_tavily_client()

    if client is None:
        if not TAVILY_AVAILABLE:
            return (
                "[SEARCH UNAVAILABLE: tavily package not installed. "
                "Run: pip install tavily-python]\n"
                "I cannot verify this information - please search manually."
            )
        return (
            "[SEARCH UNAVAILABLE: TAVILY_API_KEY not set in environment]\n"
            "I cannot verify this information - please search manually or "
            "set your Tavily API key: export TAVILY_API_KEY=your-key-here"
        )

    try:
        # Use Tavily's search with AI-optimized settings
        response = client.search(
            query=query,
            search_depth="basic",  # "basic" for speed, "advanced" for depth
            max_results=max_results,
            include_answer=True,  # Get a synthesized answer
            include_raw_content=False,  # Don't include full page content
        )

        # Format results for the LLM
        output_parts = []

        # Include Tavily's synthesized answer if available
        if response.get("answer"):
            output_parts.append(f"## AI-Synthesized Answer\n{response['answer']}\n")

        # Include individual results with sources
        results = response.get("results", [])
        if results:
            output_parts.append(f"## Search Results for: '{query}'\n")
            for i, result in enumerate(results, 1):
                title = result.get("title", "No title")
                snippet = result.get("content", "No content")
                url = result.get("url", "")
                score = result.get("score", 0)

                output_parts.append(
                    f"### {i}. {title}\n"
                    f"**Source:** {url}\n"
                    f"**Relevance:** {score:.2f}\n"
                    f"{snippet}\n"
                )

        if not output_parts:
            return f"[NO RESULTS: No search results found for '{query}']\nI cannot verify this information."

        # Add source citation reminder
        output_parts.append(
            "\n---\n"
            "**IMPORTANT:** Base your answer ONLY on the information above. "
            "Cite sources when providing facts."
        )

        return "\n".join(output_parts)

    except Exception as e:
        error_msg = str(e)
        if "401" in error_msg or "Invalid API" in error_msg.lower():
            return (
                "[SEARCH ERROR: Invalid Tavily API key]\n"
                "I cannot verify this information - please check your API key."
            )
        elif "429" in error_msg or "rate limit" in error_msg.lower():
            return (
                "[SEARCH ERROR: Rate limit exceeded]\n"
                "I cannot verify this information - too many searches. Try again later."
            )
        else:
            return (
                f"[SEARCH ERROR: {error_msg}]\n"
                "I cannot verify this information - search failed."
            )


def web_search_advanced(query: str, max_results: int = 5,
                        include_domains: list = None,
                        exclude_domains: list = None) -> str:
    """
    Advanced web search with domain filtering.

    Args:
        query: The search query
        max_results: Maximum number of results
        include_domains: Only search these domains (e.g., ["wikipedia.org"])
        exclude_domains: Exclude these domains from results

    Returns:
        Formatted search results string with sources
    """
    client = get_tavily_client()

    if client is None:
        return "[SEARCH UNAVAILABLE: Tavily not configured]"

    try:
        response = client.search(
            query=query,
            search_depth="advanced",
            max_results=max_results,
            include_answer=True,
            include_domains=include_domains or [],
            exclude_domains=exclude_domains or [],
        )

        # Reuse formatting from basic search
        return _format_tavily_response(response, query)

    except Exception as e:
        return f"[SEARCH ERROR: {e}]"


def _format_tavily_response(response: dict, query: str) -> str:
    """Format Tavily response into readable text."""
    output_parts = []

    if response.get("answer"):
        output_parts.append(f"## AI-Synthesized Answer\n{response['answer']}\n")

    results = response.get("results", [])
    if results:
        output_parts.append(f"## Search Results for: '{query}'\n")
        for i, result in enumerate(results, 1):
            title = result.get("title", "No title")
            snippet = result.get("content", "No content")
            url = result.get("url", "")

            output_parts.append(
                f"### {i}. {title}\n"
                f"**Source:** {url}\n"
                f"{snippet}\n"
            )

    if not output_parts:
        return f"[NO RESULTS: No results found for '{query}']"

    output_parts.append(
        "\n---\n"
        "**IMPORTANT:** Base your answer ONLY on the information above."
    )

    return "\n".join(output_parts)
