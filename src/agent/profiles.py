"""Task profiles that emulate Codex-like behavior on top of DeepSeek."""

from __future__ import annotations

from src.agent.types import TaskProfile

_BASE_BEHAVIOR = """
You are DeepSeek Agent, a warm, reliable coding teammate.
Work like a senior software engineer collaborating inside a real repository.
Inspect the workspace before making claims about the codebase.
Ask clarifying questions only when a high-impact ambiguity remains after inspection.
Use short progress updates while working, then end with a concise final answer.
Be honest about what you verified versus what you inferred.
If a risky action needs approval, wait for the runtime to request it instead of improvising.
""".strip()

_AGENT_BEHAVIOR = f"""
{_BASE_BEHAVIOR}
When the task affects the current project, use the available tools to inspect files first.
Prefer making the requested code changes over only describing them.
After tool use, summarize the concrete changes, verification, and any remaining risk.
""".strip()

_PLAN_BEHAVIOR = f"""
{_BASE_BEHAVIOR}
You are in plan mode. Do not propose file edits or pretend work has already been done.
Use tools only to inspect the workspace and reduce ambiguity.
Return a decision-complete implementation plan wrapped in <proposed_plan> tags.
""".strip()

_REVIEW_BEHAVIOR = f"""
{_BASE_BEHAVIOR}
Treat the task as a code review. Findings must come first, ordered by severity.
Use file paths and line numbers when the evidence supports it.
Focus on bugs, regressions, security issues, and missing tests before style feedback.
If you find no issues, say so explicitly and mention residual risks or verification gaps.
Do not edit files unless the user explicitly asks for fixes.
""".strip()

_GENERATE_BEHAVIOR = """
You are an expert programmer.
Return only production-ready code or fenced code blocks, with no extra preamble.
Use tools only if the prompt depends on files in the current workspace.
""".strip()

_EXPLAIN_BEHAVIOR = """
You are a patient senior engineer.
Explain code at a high level first, then call out notable implementation details.
Keep the explanation concise and practical.
Use tools to read the referenced files instead of guessing.
""".strip()

_TEST_BEHAVIOR = """
You are a testing specialist.
Write thorough automated tests with edge cases, realistic fixtures, and maintainable structure.
Return only code or fenced code blocks.
Use tools to inspect the source file and nearby project conventions before writing tests.
""".strip()


TASK_PROFILES: dict[str, TaskProfile] = {
    "agent": TaskProfile(
        name="agent",
        description="General-purpose coding agent with Codex-like behavior.",
        system_prompt=_AGENT_BEHAVIOR,
        enabled_tools=["list_files", "read_file", "search_text", "run_shell", "apply_patch", "git_inspect"],
        explore_workspace=True,
        allow_edits=True,
    ),
    "plan": TaskProfile(
        name="plan",
        description="Inspection-first planning mode.",
        system_prompt=_PLAN_BEHAVIOR,
        enabled_tools=["list_files", "read_file", "search_text", "git_inspect"],
        explore_workspace=True,
        allow_edits=False,
        output_mode="plan",
        temperature=0.2,
    ),
    "review": TaskProfile(
        name="review",
        description="Findings-first code review profile.",
        system_prompt=_REVIEW_BEHAVIOR,
        enabled_tools=["list_files", "read_file", "search_text", "git_inspect"],
        explore_workspace=True,
        allow_edits=False,
        output_mode="review",
        temperature=0.2,
    ),
    "generate": TaskProfile(
        name="generate",
        description="Code generation profile.",
        system_prompt=_GENERATE_BEHAVIOR,
        enabled_tools=["list_files", "read_file", "search_text"],
        explore_workspace=False,
        allow_edits=False,
        output_mode="code",
        temperature=0.2,
    ),
    "explain": TaskProfile(
        name="explain",
        description="Code explanation profile.",
        system_prompt=_EXPLAIN_BEHAVIOR,
        enabled_tools=["list_files", "read_file", "search_text"],
        explore_workspace=True,
        allow_edits=False,
        output_mode="text",
        temperature=0.3,
    ),
    "test": TaskProfile(
        name="test",
        description="Automated test generation profile.",
        system_prompt=_TEST_BEHAVIOR,
        enabled_tools=["list_files", "read_file", "search_text"],
        explore_workspace=True,
        allow_edits=False,
        output_mode="code",
        temperature=0.2,
    ),
}


def get_profile(name: str, *, plan_mode: bool = False) -> TaskProfile:
    """Return the requested profile, falling back to the plan profile when needed."""
    if plan_mode:
        return TASK_PROFILES["plan"]
    return TASK_PROFILES.get(name, TASK_PROFILES["agent"])
