"""
LangGraph agent for the finance advisor.
Uses the official Azure OpenAI client SDK (openai.AzureOpenAI) from env vars.
Supports both openai.azure.com and cognitiveservices.azure.com endpoints.
"""
import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from openai import AzureOpenAI
from langgraph.constants import END
from langgraph.graph import StateGraph
from langgraph.graph.message import MessagesState

from agent_tools import TOOL_DEFINITIONS, invoke_tool

logger = logging.getLogger(__name__)

# Load .env from project root so Azure env vars are available (create from .env.example)
load_dotenv(Path(__file__).resolve().parent / ".env.example")


def _get_azure_client() -> AzureOpenAI | None:
    """Instantiate Azure OpenAI client SDK from env. Returns None if key or endpoint is missing."""
    api_key = os.getenv("AZURE_OPENAI_API_KEY")
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    if not api_key or not endpoint:
        return None
    api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview")
    return AzureOpenAI(
        api_version=api_version,
        azure_endpoint=endpoint.rstrip("/"),
        api_key=api_key,
    )


def _tools_for_api() -> list[dict]:
    """Convert TOOL_DEFINITIONS to OpenAI API tools format."""
    return [
        {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}}
        for t in TOOL_DEFINITIONS
    ]


def _langchain_messages_to_openai(messages: list[BaseMessage]) -> list[dict]:
    """Convert LangChain messages to OpenAI API message format."""
    out = []
    for m in messages:
        if isinstance(m, HumanMessage):
            out.append({"role": "user", "content": m.content or ""})
        elif isinstance(m, AIMessage):
            msg = {"role": "assistant", "content": (m.content or "") if m.content else ""}
            if getattr(m, "tool_calls", None):
                msg["tool_calls"] = [
                    {
                        "id": tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", ""),
                        "type": "function",
                        "function": {
                            "name": tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", ""),
                            "arguments": json.dumps(tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {}) or {}),
                        },
                    }
                    for tc in m.tool_calls
                ]
            out.append(msg)
        elif isinstance(m, ToolMessage):
            out.append({"role": "tool", "content": m.content or "", "tool_call_id": m.tool_call_id})
        else:
            # SystemMessage or other
            role = getattr(m, "type", "user")
            if role == "system":
                out.append({"role": "system", "content": (m.content or "") if hasattr(m, "content") else str(m)})
            else:
                out.append({"role": "user", "content": (m.content or "") if hasattr(m, "content") else str(m)})
    return out


def _openai_message_to_aimessage(msg) -> AIMessage:
    """Convert OpenAI API response message to LangChain AIMessage (with tool_calls if present)."""
    content = getattr(msg, "content", None) or ""
    tool_calls_raw = getattr(msg, "tool_calls", None) or []
    tool_calls = []
    for tc in tool_calls_raw:
        fn = getattr(tc, "function", None) or (tc.get("function") if isinstance(tc, dict) else None)
        if fn:
            name = getattr(fn, "name", None) or (fn.get("name") if isinstance(fn, dict) else "")
            args_str = getattr(fn, "arguments", None) or (fn.get("arguments", "{}") if isinstance(fn, dict) else "{}")
            try:
                args = json.loads(args_str) if isinstance(args_str, str) else (args_str or {})
            except json.JSONDecodeError:
                args = {}
            tc_id = getattr(tc, "id", None) or (tc.get("id") if isinstance(tc, dict) else "")
            tool_calls.append({"id": tc_id, "name": name, "args": args})
    return AIMessage(content=content or None, tool_calls=tool_calls or [])


def _agent_node(state: MessagesState) -> dict:
    """Agent node: call Azure OpenAI client SDK with tools; return assistant message(s). Falls back to stub if Azure not configured."""
    messages = state.get("messages", [])
    logger.debug("agent_node: messages_count=%d", len(messages))
    client = _get_azure_client()
    if client is None:
        logger.warning("agent_node: Azure OpenAI not configured, returning stub")
        return {
            "messages": [
                AIMessage(
                    content="Azure OpenAI is not configured. Set AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT (and optionally AZURE_OPENAI_DEPLOYMENT, AZURE_OPENAI_API_VERSION) in .env."
                )
            ]
        }
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
    endpoint = (os.getenv("AZURE_OPENAI_ENDPOINT") or "").rstrip("/")
    tools_schema = _tools_for_api()
    logger.info("agent_node: using deployment=%r endpoint=%s", deployment, endpoint)
    logger.debug("agent_node: calling API with %d messages, %d tools", len(messages), len(tools_schema))
    openai_messages = _langchain_messages_to_openai(messages)
    try:
        response = client.chat.completions.create(
            model=deployment,
            messages=openai_messages,
            tools=tools_schema if tools_schema else None,
            temperature=0,
        )
    except Exception as e:
        err_name = type(e).__name__
        logger.error(
            "agent_node: LLM call failed %s: %s | deployment=%r endpoint=%s",
            err_name,
            e,
            deployment,
            endpoint[:50] + "..." if len(endpoint) > 50 else endpoint,
        )
        if err_name == "NotFoundError" or "404" in str(e):
            return {
                "messages": [
                    AIMessage(
                        content="Azure returned 404 Resource not found. Check: (1) AZURE_OPENAI_DEPLOYMENT must match the deployment name in Azure Portal (Model deployments). (2) Endpoint: use either ...openai.azure.com or ...cognitiveservices.azure.com with no extra path."
                    )
                ]
            }
        raise
    choice = response.choices[0] if response.choices else None
    if not choice or not choice.message:
        return {"messages": [AIMessage(content="No response from model.")]}
    ai_msg = _openai_message_to_aimessage(choice.message)
    tool_calls = getattr(ai_msg, "tool_calls", None) or []
    if tool_calls:
        logger.info("agent_node: LLM returned %d tool_calls: %s", len(tool_calls), [t.get("name") for t in tool_calls])
    else:
        content = (ai_msg.content or "")[:500]
        logger.info("agent_node: LLM response content=%s", content + ("..." if len(str(ai_msg.content or "")) > 500 else ""))
    return {"messages": [ai_msg]}


def _tools_node(state: MessagesState) -> dict:
    """Run the invoker for each tool call in the last message and return ToolMessages."""
    messages = state["messages"]
    if not messages:
        return {"messages": []}
    last = messages[-1]
    if not isinstance(last, AIMessage) or not getattr(last, "tool_calls", None):
        return {"messages": []}
    results = []
    for tc in last.tool_calls:
        name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)
        args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {}) or {}
        tc_id = tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", "")
        logger.info("tools_node: invoking tool name=%s args=%s", name, args)
        out = invoke_tool(name, args)
        logger.debug("tools_node: tool %s result=%s", name, (out[:400] + "...") if len(out) > 400 else out)
        results.append(ToolMessage(content=out, tool_call_id=tc_id))
    return {"messages": results}


def _should_continue(state: MessagesState) -> str:
    """If the last message has tool_calls, go to tools; else end."""
    messages = state["messages"]
    if not messages:
        return END
    last = messages[-1]
    if isinstance(last, AIMessage) and getattr(last, "tool_calls", None):
        return "tools"
    return END


def build_graph() -> StateGraph:
    """Build and return the compiled StateGraph. No LLM dependency."""
    builder = StateGraph(MessagesState)
    builder.add_node("agent", _agent_node)
    builder.add_node("tools", _tools_node)
    builder.set_entry_point("agent")
    builder.add_conditional_edges("agent", _should_continue, {"tools": "tools", END: END})
    builder.add_edge("tools", "agent")
    return builder.compile()


def chat(user_message: str) -> str:
    """
    Run the graph with one user message and return the final assistant text.
    For a stub agent, this returns the fixed stub message.
    """
    logger.info("chat: starting graph for user message (len=%d)", len(user_message))
    graph = build_graph()
    initial = {"messages": [HumanMessage(content=user_message)]}
    result = graph.invoke(initial)
    messages = result.get("messages", [])
    logger.debug("chat: graph finished, total messages=%d", len(messages))
    for m in reversed(messages):
        if isinstance(m, AIMessage) and m.content:
            out = m.content if isinstance(m.content, str) else str(m.content)
            logger.info("chat: returning assistant reply (len=%d)", len(out))
            return out
    logger.warning("chat: no AIMessage content in result")
    return "No response."
