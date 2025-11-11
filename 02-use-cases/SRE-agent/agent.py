"""
ADK Web Entry Point for SRE Agent

This module serves as the ADK Web discovery entry point.
It imports and exposes the root_agent from the sre_agent package.

ADK Web expects to find root_agent at the top level of each agent directory.
"""

# Import typing constructs to ensure they're available for type hint evaluation
from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict

# Import the root agent
from sre_agent.agent import root_agent
# from sre_agent.agent import app
# from sre_agent.app import app

# Expose typing constructs and root_agent in module namespace
__all__ = [
    "root_agent",
    # "app",
    "Annotated",
    "Any",
    "Dict",
    "List",
    "Literal",
    "Optional",
    "TypedDict",
]
