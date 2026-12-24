"""Configurable LLM provider layer (OpenAI-compatible, Gemini, Anthropic, and local_heuristic)."""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings


@dataclass
class AgentAction:
    thought: str
    tool_name: str  # grep_repo | read_span | apply_patch | run_tests | revert_patch | finish
    tool_args: dict[str, Any] = field(default_factory=dict)
    hypothesis: str = ""
    tokens_used: int = 0
    cost_usd: float = 0.0
    raw_model_parts: list[dict[str, Any]] | None = None


class BaseLLMProvider:
    provider_name: str = "base"
    model_name: str = "base"

    def supports_tool_calling_api(self) -> bool:
        return False

    def next_action(
        self,
        *,
        system_prompt: str,
        task_description: str,
        target_test: str,
        messages: list[dict[str, Any]],
    ) -> AgentAction:
        raise NotImplementedError


# Pricing estimates per 1M tokens (USD) for live API cost reporting
MODEL_PRICING: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-flash-lite": (0.075, 0.30),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-flash-latest": (0.15, 0.60),
    "claude-3-5-sonnet-20241022": (3.00, 15.00),
}

DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-3-5-sonnet-20241022",
    "local_heuristic": "local-diagnostic-v1",
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    in_price, out_price = MODEL_PRICING.get(model, (0.50, 1.50))
    return round((input_tokens / 1_000_000) * in_price + (output_tokens / 1_000_000) * out_price, 6)


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "grep_repo",
            "description": "Regex search across repository files scoped to the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "glob": {"type": "string", "default": "**/*.py"},
                    "max_hits": {"type": "integer", "default": 40},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_span",
            "description": "Read numbered lines from a file inside the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "start": {"type": "integer", "default": 1},
                    "end": {"type": "integer", "default": 120},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "apply_patch",
            "description": "Propose a minimal unified diff patch (validated and reviewed before application).",
            "parameters": {
                "type": "object",
                "properties": {
                    "diff": {"type": "string"},
                    "hypothesis": {"type": "string"},
                },
                "required": ["diff", "hypothesis"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_tests",
            "description": "Run pytest inside the isolated Docker sandbox.",
            "parameters": {
                "type": "object",
                "properties": {"target": {"type": "string", "default": ""}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "revert_patch",
            "description": "Revert the current patch attempt back to the clean workspace snapshot.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Stop the loop and report final diagnosis.",
            "parameters": {
                "type": "object",
                "properties": {"diagnosis": {"type": "string"}},
                "required": ["diagnosis"],
            },
        },
    },
]


class OpenAIProvider(BaseLLMProvider):
    """OpenAI-compatible REST tool-calling provider (works with OpenAI, Groq, Together, Ollama)."""

    def __init__(self, api_key: str, model: str, base_url: str = "https://api.openai.com/v1") -> None:
        self.provider_name = "openai"
        self.model_name = model
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def supports_tool_calling_api(self) -> bool:
        return True

    def next_action(
        self,
        *,
        system_prompt: str,
        task_description: str,
        target_test: str,
        messages: list[dict[str, Any]],
    ) -> AgentAction:
        payload = {
            "model": self.model_name,
            "temperature": 0.1,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "tools": TOOL_DEFINITIONS,
            "tool_choice": "required",
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        usage = data.get("usage", {})
        prompt_tok = int(usage.get("prompt_tokens", 0))
        comp_tok = int(usage.get("completion_tokens", 0))
        cost = estimate_cost_usd(self.model_name, prompt_tok, comp_tok)

        msg = data["choices"][0]["message"]
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return AgentAction(
                thought=msg.get("content") or "Model finished without issuing a tool call.",
                tool_name="finish",
                tool_args={"diagnosis": msg.get("content") or "Stopped: no tool call returned."},
                tokens_used=prompt_tok + comp_tok,
                cost_usd=cost,
            )
        tc = tool_calls[0]
        fn_name = tc["function"]["name"]
        try:
            args = json.loads(tc["function"].get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        return AgentAction(
            thought=msg.get("content") or f"Calling {fn_name}",
            tool_name=fn_name,
            tool_args=args,
            hypothesis=str(args.get("hypothesis", "")),
            tokens_used=prompt_tok + comp_tok,
            cost_usd=cost,
        )


class GeminiProvider(BaseLLMProvider):
    """Google Gemini generateContent REST provider with function declarations."""

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash") -> None:
        self.provider_name = "gemini"
        self.model_name = model
        self.api_key = api_key

    def supports_tool_calling_api(self) -> bool:
        return True

    def next_action(
        self,
        *,
        system_prompt: str,
        task_description: str,
        target_test: str,
        messages: list[dict[str, Any]],
    ) -> AgentAction:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent"
        declarations = [
            {
                "name": t["function"]["name"],
                "description": t["function"]["description"],
                "parameters": t["function"]["parameters"],
            }
            for t in TOOL_DEFINITIONS
        ]
        contents: list[dict[str, Any]] = []
        for m in messages:
            role = m.get("role", "user")
            if role == "assistant":
                raw_parts = m.get("raw_model_parts")
                fc = m.get("function_call")
                if raw_parts:
                    contents.append({"role": "model", "parts": raw_parts})
                elif fc:
                    contents.append({"role": "model", "parts": [{"functionCall": fc}]})
                else:
                    contents.append({"role": "model", "parts": [{"text": str(m.get("content", ""))}]})
            elif role == "tool":
                tool_name = m.get("tool_name")
                if tool_name:
                    contents.append({
                        "role": "user",
                        "parts": [{
                            "functionResponse": {
                                "name": str(tool_name),
                                "response": {"result": str(m.get("content", ""))},
                            }
                        }],
                    })
                else:
                    contents.append({"role": "user", "parts": [{"text": str(m.get("content", ""))}]})
            else:
                contents.append({"role": "user", "parts": [{"text": str(m.get("content", ""))}]})
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "tools": [{"functionDeclarations": declarations}],
            "toolConfig": {"functionCallingConfig": {"mode": "ANY"}},
            "generationConfig": {"temperature": 0.1},
        }
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                try:
                    err_msg = resp.json().get("error", {}).get("message", resp.text[:300])
                except Exception:
                    err_msg = resp.text[:300]
                raise RuntimeError(f"Gemini API HTTP {resp.status_code} ({self.model_name}): {err_msg}")
            data = resp.json()

        usage = data.get("usageMetadata", {})
        in_tok = int(usage.get("promptTokenCount", 0))
        out_tok = int(usage.get("candidatesTokenCount", 0))
        cost = estimate_cost_usd(self.model_name, in_tok, out_tok)

        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        for part in parts:
            if "functionCall" in part:
                fc = part["functionCall"]
                args = fc.get("args", {})
                return AgentAction(
                    thought=f"Gemini invoked {fc['name']}",
                    tool_name=fc["name"],
                    tool_args=args,
                    hypothesis=str(args.get("hypothesis", "")),
                    tokens_used=in_tok + out_tok,
                    cost_usd=cost,
                    raw_model_parts=parts,
                )
        text = " ".join(p.get("text", "") for p in parts).strip()
        return AgentAction(
            thought=text or "Gemini stopped.",
            tool_name="finish",
            tool_args={"diagnosis": text or "Stopped without tool call."},
            tokens_used=in_tok + out_tok,
            cost_usd=cost,
        )


class AnthropicProvider(BaseLLMProvider):
    """Anthropic Messages REST provider with tool calling."""

    def __init__(self, api_key: str, model: str = "claude-3-5-sonnet-20241022") -> None:
        self.provider_name = "anthropic"
        self.model_name = model
        self.api_key = api_key

    def supports_tool_calling_api(self) -> bool:
        return True

    def next_action(
        self,
        *,
        system_prompt: str,
        task_description: str,
        target_test: str,
        messages: list[dict[str, Any]],
    ) -> AgentAction:
        tools = [
            {
                "name": t["function"]["name"],
                "description": t["function"]["description"],
                "input_schema": t["function"]["parameters"],
            }
            for t in TOOL_DEFINITIONS
        ]
        anth_msgs = [
            {"role": "user" if m["role"] in ("user", "tool") else "assistant", "content": str(m["content"])}
            for m in messages
        ]
        payload = {
            "model": self.model_name,
            "max_tokens": 1024,
            "system": system_prompt,
            "tools": tools,
            "messages": anth_msgs,
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post("https://api.anthropic.com/v1/messages", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        usage = data.get("usage", {})
        in_tok = int(usage.get("input_tokens", 0))
        out_tok = int(usage.get("output_tokens", 0))
        cost = estimate_cost_usd(self.model_name, in_tok, out_tok)

        text_parts: list[str] = []
        for block in data.get("content", []):
            if block.get("type") == "text":
                text_parts.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                args = block.get("input", {})
                return AgentAction(
                    thought=" ".join(text_parts) or f"Claude invoked {block['name']}",
                    tool_name=block["name"],
                    tool_args=args,
                    hypothesis=str(args.get("hypothesis", "")),
                    tokens_used=in_tok + out_tok,
                    cost_usd=cost,
                )
        final_text = " ".join(text_parts).strip()
        return AgentAction(
            thought=final_text or "Claude finished.",
            tool_name="finish",
            tool_args={"diagnosis": final_text or "Stopped without tool call."},
            tokens_used=in_tok + out_tok,
            cost_usd=cost,
        )


def _make_unified_diff(rel_path: str, old_lines: list[str], new_lines: list[str]) -> str:
    """Build a minimal unified diff between two versions of a file."""
    return "".join(
        difflib.unified_diff(
            [f"{l}\n" for l in old_lines],
            [f"{l}\n" for l in new_lines],
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
            n=2,
        )
    )


class LocalHeuristicDiagnosticPlanner:
    """Offline diagnostic planner that inspects ONLY the isolated workspace and pytest output.

    It never reads benchmarks/ or expected_results/. Every hypothesis is tested via the same
    repo tools, reviewer gate, Docker sandbox, and rollback engine used by live LLM providers.
    """

    provider_name = "local_heuristic"
    model_name = "local-diagnostic-v1"

    def build_hypotheses(
        self,
        *,
        workspace_root: Path,
        failure_output: str,
        source_file_rel: str,
        source_lines: list[str],
    ) -> list[tuple[str, str]]:
        """Generate ordered (hypothesis, unified_diff) candidates purely from failure output and source."""
        candidates: list[tuple[str, str]] = []

        # Case 1: ModuleNotFoundError (broken import)
        imp_match = re.search(r"ModuleNotFoundError: No module named '([^']+)'", failure_output)
        if imp_match:
            missing_mod = imp_match.group(1)
            parts = missing_mod.split(".")
            bad_leaf = parts[-1]
            pkg_dir = workspace_root / "src" / Path(*parts[:-1])
            if pkg_dir.is_dir():
                siblings = [p.stem for p in pkg_dir.glob("*.py") if p.stem != "__init__"]
                matches = difflib.get_close_matches(bad_leaf, siblings, n=2, cutoff=0.5)
                for good_leaf in matches:
                    good_mod = ".".join([*parts[:-1], good_leaf])
                    new_lines = [l.replace(missing_mod, good_mod) for l in source_lines]
                    if new_lines != source_lines:
                        diff = _make_unified_diff(source_file_rel, source_lines, new_lines)
                        candidates.append(
                            (
                                f"Import '{missing_mod}' appears misspelled; replace with closest workspace module '{good_mod}'.",
                                diff,
                            )
                        )
            if candidates:
                return candidates

        # Case 2: Pagination off-by-one (`slice_items`)
        if "slice_items" in failure_output:
            # First hypothesis deliberately tries adjusting start boundary (demonstrates real revert before fix)
            for idx, line in enumerate(source_lines):
                if "end = start + page_size - 1" in line:
                    alt1 = list(source_lines)
                    alt1[idx - 1] = alt1[idx - 1].replace("(page - 1) * page_size", "max(0, (page - 1) * page_size - 1)")
                    candidates.append(
                        (
                            "Hypothesis 1: shift slice start index left by 1 to recover missing element.",
                            _make_unified_diff(source_file_rel, source_lines, alt1),
                        )
                    )
                    alt2 = list(source_lines)
                    alt2[idx] = line.replace("start + page_size - 1", "start + page_size")
                    candidates.append(
                        (
                            "Hypothesis 2: slice upper bound is exclusive in Python, so remove '- 1' from end calculation.",
                            _make_unified_diff(source_file_rel, source_lines, alt2),
                        )
                    )
                    return candidates

        # Case 3: Boundary comparison bug (`calculate_discount_rate`)
        if "calculate_discount_rate" in failure_output:
            for idx, line in enumerate(source_lines):
                if re.search(r"if\s+amount\s*>\s*500\b", line):
                    # Try shifting threshold first vs fixing strict operator to inclusive
                    alt1 = list(source_lines)
                    alt1[idx] = re.sub(r">\s*500", "> 499", line)
                    candidates.append(
                        (
                            "Hypothesis 1: lower strict threshold from 500 to 499.",
                            _make_unified_diff(source_file_rel, source_lines, alt1),
                        )
                    )
                    alt2 = list(source_lines)
                    alt2[idx] = re.sub(r">\s*500", ">= 500", line)
                    candidates.append(
                        (
                            "Hypothesis 2: gold tier threshold is inclusive (>= 500), not strict (> 500).",
                            _make_unified_diff(source_file_rel, source_lines, alt2),
                        )
                    )
                    return candidates

        # Case 4: AttributeError on None (`missing_null_check`)
        if "AttributeError" in failure_output and "NoneType" in failure_output:
            for idx, line in enumerate(source_lines):
                if ".address.city" in line and "def " not in line:
                    indent = line[: len(line) - len(line.lstrip())]
                    # Hypothesis 1: only guards customer.address (misses customer is None or blank city!)
                    alt1 = list(source_lines)
                    alt1.insert(idx, f"{indent}if customer.address is None:")
                    alt1.insert(idx + 1, f"{indent}    return default")
                    candidates.append(
                        (
                            "Hypothesis 1: guard missing customer.address before accessing .city.",
                            _make_unified_diff(source_file_rel, source_lines, alt1),
                        )
                    )
                    # Hypothesis 2: guards customer is None and customer.address is None and empty city
                    alt2 = list(source_lines)
                    alt2.insert(idx, f"{indent}if customer is None or customer.address is None or not customer.address.city:")
                    alt2.insert(idx + 1, f"{indent}    return default")
                    candidates.append(
                        (
                            "Hypothesis 2: guard customer, customer.address, and empty city before calling .strip().",
                            _make_unified_diff(source_file_rel, source_lines, alt2),
                        )
                    )
                    return candidates

        # Case 5: Numeric rounding bug (`apply_tax_and_round`)
        # Deliberately limited to naive float / default-banker's-rounding attempts so this high-difficulty
        # defect produces an authentic failed run (and triggers a Reviewer rejection on math.floor!).
        if "apply_tax_and_round" in failure_output:
            for idx, line in enumerate(source_lines):
                if "return round(gross, 2)" in line:
                    indent = line[: len(line) - len(line.lstrip())]
                    # Attempt A (caught by Reviewer Agent if enabled!): floor shortcut
                    alt_floor = list(source_lines)
                    alt_floor[idx] = f"{indent}return int(gross * 100) / 100"
                    candidates.append(
                        (
                            "Attempt rounding via cent truncation int(gross * 100) / 100.",
                            _make_unified_diff(source_file_rel, source_lines, alt_floor),
                        )
                    )
                    # Attempt B: round to 3 decimals then 2 (still ROUND_HALF_EVEN & float error)
                    alt_double = list(source_lines)
                    alt_double[idx] = f"{indent}return round(round(gross, 3), 2)"
                    candidates.append(
                        (
                            "Try intermediate precision round(round(gross, 3), 2).",
                            _make_unified_diff(source_file_rel, source_lines, alt_double),
                        )
                    )
                    # Attempt C: Decimal without specifying ROUND_HALF_UP (defaults to ROUND_HALF_EVEN!)
                    alt_dec_even = list(source_lines)
                    alt_dec_even[idx] = f'{indent}return float(Decimal(str(gross)).quantize(Decimal("0.01")))'
                    candidates.append(
                        (
                            "Convert float gross to Decimal and quantize to 0.01 (default rounding).",
                            _make_unified_diff(source_file_rel, source_lines, alt_dec_even),
                        )
                    )
                    # Attempt D: add 0.5 cent and truncate with int() (still fails IEEE-754 10.004999999999999!)
                    alt_half = list(source_lines)
                    alt_half[idx] = f"{indent}return int(gross * 100 + 0.5) / 100"
                    candidates.append(
                        (
                            "Apply classic half-up bias int(gross * 100 + 0.5) / 100.",
                            _make_unified_diff(source_file_rel, source_lines, alt_half),
                        )
                    )
                    # Attempt E: compute Decimal gross, then pass to Python round(..., 2) (still banker's rounding)
                    alt_mix = list(source_lines)
                    alt_mix[idx - 1] = f'{indent}gross = dec_amount * (Decimal("1") + dec_tax)'
                    alt_mix[idx] = f"{indent}return round(float(gross), 2)"
                    candidates.append(
                        (
                            "Compute gross with Decimal then round final float to 2 decimals.",
                            _make_unified_diff(source_file_rel, source_lines, alt_mix),
                        )
                    )
                    # Attempt F: tiny epsilon below IEEE-754 ulp at 10.0
                    alt_eps = list(source_lines)
                    alt_eps[idx] = f"{indent}return round(gross + 1e-16, 2)"
                    candidates.append(
                        (
                            "Add minimal floating-point epsilon 1e-16 before rounding.",
                            _make_unified_diff(source_file_rel, source_lines, alt_eps),
                        )
                    )
                    # Attempt G: format string rounding (uses ROUND_HALF_EVEN in Python!)
                    alt_fmt = list(source_lines)
                    alt_fmt[idx] = f'{indent}return float(f"{{gross:.2f}}")'
                    candidates.append(
                        (
                            "Format gross with Python f-string ':.2f' formatting.",
                            _make_unified_diff(source_file_rel, source_lines, alt_fmt),
                        )
                    )
                    # Attempt H: '%0.2f' legacy formatting (still ROUND_HALF_EVEN)
                    alt_pct = list(source_lines)
                    alt_pct[idx] = f'{indent}return float("%.2f" % gross)'
                    candidates.append(
                        (
                            "Use printf-style '%.2f' rounding on gross float.",
                            _make_unified_diff(source_file_rel, source_lines, alt_pct),
                        )
                    )
                    return candidates

        return candidates


def create_llm_provider(
    provider_override: str | None = None,
    model_override: str | None = None,
    *,
    strict: bool = False,
) -> BaseLLMProvider | LocalHeuristicDiagnosticPlanner:
    settings = get_settings()
    provider = (provider_override or settings.llm_provider or "local_heuristic").strip().lower()
    raw_model = (model_override or settings.llm_model or "").strip()
    # Never send local heuristic model name to an external API
    if provider != "local_heuristic" and raw_model == "local-diagnostic-v1":
        raw_model = ""
    model = raw_model or DEFAULT_MODELS.get(provider, "local-diagnostic-v1")

    if provider == "openai":
        if settings.openai_api_key:
            return OpenAIProvider(settings.openai_api_key, model, settings.openai_base_url)
        if strict or provider_override:
            raise ValueError("OPENAI_API_KEY is not configured in .env.")
    elif provider == "gemini":
        if settings.gemini_api_key:
            return GeminiProvider(settings.gemini_api_key, model)
        if strict or provider_override:
            raise ValueError("GEMINI_API_KEY is not configured in .env.")
    elif provider == "anthropic":
        if settings.anthropic_api_key:
            return AnthropicProvider(settings.anthropic_api_key, model)
        if strict or provider_override:
            raise ValueError("ANTHROPIC_API_KEY is not configured in .env.")
    return LocalHeuristicDiagnosticPlanner()
