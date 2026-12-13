# this_file: src/clitwy/health/probes.py
"""Run account probes from the bundled catalog and retain only status and balance evidence."""

from __future__ import annotations

import json
import re
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

import httpx

from ..credentials import binding_variables
from ..mcp.probe import invoke, tool_failed
from ..openapi.state import header_args, valid_url


def failed(row: dict, reason: str, status: int | None = None) -> dict:
    row["reason"] = reason
    if status is not None:
        row.update(connectivity="reachable", http_status=status)
    if status == 401 or reason in ("authentication_required", "missing_credential"):
        row["authentication"] = "required"
    elif status == 402:
        row["reason"] = "payment_required"
    elif status == 403:
        row["authentication"] = "denied"
    elif reason in ("connection_refused", "connection_failed"):
        row["connectivity"] = "unreachable"
    return row


def proxy_server(row: dict, config: dict, deadline: float) -> dict:
    """Resolve the installed proxy group's readiness over its local management socket."""
    row.update(connectivity="unknown", gateway_connectivity="reachable", reason="proxy_discovery")
    socket = Path(config.get("config", "")).with_name("mcpproxy.sock")
    remaining = deadline - time.monotonic()
    if not socket.is_socket() or remaining <= 0:
        return row
    try:
        with httpx.Client(transport=httpx.HTTPTransport(uds=str(socket)), timeout=min(remaining, 3)) as client:
            response = client.get("http://localhost/api/v1/servers")
            response.raise_for_status()
            servers = response.json()["data"]["servers"]
        service = next((server for server in servers if server["name"] == config["server"]), {})
        health = service.get("health") or {}
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return row
    if health.get("status") == "sign_in_required":
        return failed(row, "authentication_required")
    if service.get("connected") is True and health.get("usable") is True:
        row.update(connectivity="reachable", reason="proxy_upstream_ready")
        if service.get("authenticated") is True and row["authentication"] != "not_required":
            row["authentication"] = "verified"
    return row


def value_at(data: object, path: str) -> object:
    if path == "":
        return data
    for part in path.split("."):
        if isinstance(data, dict):
            data = data.get(part)
        elif isinstance(data, list) and part.isdecimal() and int(part) < len(data):
            data = data[int(part)]
        else:
            return None
    return data


def balance(row: dict, plan: dict, data: object) -> dict:
    if "field" not in plan and "pattern" not in plan:
        return row
    mode = value_at(data, plan["billing_mode"]) if "billing_mode" in plan else None
    if mode == "POSTPAID":
        return dict(row, balance="not_applicable", billing_mode="postpaid")
    if "pattern" in plan:
        match = re.search(plan["pattern"], data) if isinstance(data, str) else None
        value = match[1].replace(",", "") if match else None
    else:
        value = value_at(data, plan["field"])
    if isinstance(value, bool):
        row["balance"] = "positive" if value else "empty"
        return row
    try:
        if not isinstance(value, (str, int, float, Decimal)) or len(str(value)) > 80:
            return dict(row, reason="unrecognized_balance")
        amount = Decimal(str(value))
        if "subtract" in plan:
            amount -= Decimal(str(value_at(data, plan["subtract"])))
        if "add" in plan and (extra := value_at(data, plan["add"])) is not None:
            amount += Decimal(str(extra))
    except (InvalidOperation, ValueError):
        return dict(row, reason="unrecognized_balance")
    if not amount.is_finite() or not -100 <= amount.adjusted() <= 100:
        return dict(row, reason="unrecognized_balance")
    if "invalid" in plan and amount == Decimal(str(plan["invalid"])):
        return dict(row, authentication="required", reason="invalid_credential")
    if "billing_mode" in plan and mode != "PREPAID" and amount <= 0:
        return dict(row, reason="unrecognized_balance")
    row["balance"] = "positive" if amount > 0 else "empty"
    if "unit" in plan:
        row.update(amount=str(amount), unit=plan["unit"])
    return row


def http(row: dict, plan: dict, auth: str, approved_variables: set[str], keys: dict, deadline: float) -> dict:
    """Use only the catalog's pinned account URL and its approved service credentials."""
    url = plan["url"]
    row["operation"] = plan.get("method", "GET") + " " + url
    auth = plan.get("auth", auth)
    query = plan.get("query_auth", {})
    variables = binding_variables(auth) | set(query.values())
    if not valid_url(url) or not variables <= approved_variables:
        return failed(row, "unmatched_probe_binding")
    if missing := variables - keys.keys():
        row["missing_variables"] = sorted(missing)
        return failed(row, "missing_credential")
    env = {key: keys[key] for key in variables}
    argv = header_args(auth, env)
    headers = dict(plan.get("headers", {}))
    for template in argv[1::2]:
        field, value = template.split(":", 1)
        headers[field] = env[value[4:]] if value.startswith("env:") else value
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return failed(row, "timeout")
    try:
        with httpx.stream(
            plan.get("method", "GET"),
            url,
            headers=headers,
            params={key: env[var] for key, var in query.items()} or None,
            json=plan.get("body"),
            follow_redirects=False,
            timeout=remaining,
        ) as response:
            row.update(connectivity="reachable", http_status=response.status_code)
            if not response.is_success:
                return failed(row, "read_failed", response.status_code)
            body = bytearray()
            for chunk in response.iter_bytes():
                if time.monotonic() > deadline:
                    return failed(row, "timeout")
                if len(body) + len(chunk) > 1024 * 1024:
                    return failed(row, "response_too_large")
                body.extend(chunk)
        data = json.loads(body, parse_float=Decimal)
    except httpx.TimeoutException:
        return failed(row, "timeout")
    except httpx.NetworkError:
        return failed(row, "connection_failed")
    except (httpx.HTTPError, ValueError):
        return failed(row, "invalid_account_response")
    if tool_failed(data) or isinstance(data, dict) and data.get("success") == 0:
        return failed(row, "account_error")
    if variables and data and not plan.get("public"):
        row["authentication"] = "verified"
    if "auth_field" in plan and value_at(data, plan["auth_field"]) is not None:
        row["authentication"] = "verified"
    row["reason"] = "account_read"
    return balance(row, plan, data)


def tool_data(payload: object) -> list:
    if not isinstance(payload, dict) or not isinstance(payload.get("content"), list):
        return []
    data = payload.get("structuredContent")
    if tool_failed(data):
        return []
    candidates = [data] if data is not None else []
    texts = [
        block["text"]
        for block in payload["content"]
        if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
    ]
    for text in texts:
        text = text.strip()
        if not text:
            continue
        if text.lower().startswith(("error:", "authentication required", "unauthorized")):
            return []
        try:
            data = json.loads(text, parse_float=Decimal)
        except ValueError:
            data = text
        if tool_failed(data):
            return []
        candidates.append(data)
    return candidates


def dependent_args(plan: dict, candidates: list) -> list[str] | None:
    args = []
    for arg in plan.get("next_args", []):
        if arg.startswith("@field:"):
            field = arg.removeprefix("@field:")
            value = next((value for data in candidates if (value := value_at(data, field)) is not None), None)
            if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}", value):
                return None
            arg = value
        args.append(arg)
    return args


def mcp_tool(
    row: dict, plan: dict, tools: list[str], command: list[str], env: dict, deadline: float, paid: bool
) -> dict:
    tool = plan["tool"]
    if tool not in tools:
        return failed(row, "account_tool_unavailable")
    row["operation"] = tool
    tool_status = plan.get("tool_error_code", False)
    payload, reason, status = invoke(
        command, ["--json", tool, *plan.get("args", [])], env, deadline, tool_status=tool_status
    )
    if reason:
        return failed(row, reason, status)
    candidates = tool_data(payload)
    if not candidates:
        return failed(row, "invalid_account_response")
    if (
        not plan.get("public")
        or "auth_field" in plan
        and any(value_at(data, plan["auth_field"]) is not None for data in candidates)
    ):
        row["authentication"] = "verified"
    row["reason"] = "account_read"
    if followup := plan.get("next_tool"):
        args = dependent_args(plan, candidates)
        if args is None or followup not in tools:
            return failed(row, "account_balance_tool_unavailable")
        # A reviewed account identifier is used only as a tool argument and is omitted from the report.
        row["operation"] = followup
        payload, reason, status = invoke(command, ["--json", followup, *args], env, deadline)
        if reason:
            return failed(row, reason, status)
        if not (candidates := tool_data(payload)):
            return failed(row, "invalid_account_response")
    for data in candidates:
        checked = balance(row, plan, data)
        if checked["reason"] != "unrecognized_balance":
            row = checked
            break
    else:
        row = checked
    if not (paid and row["balance"] == "unknown" and (tool := plan.get("funded_tool"))):
        return row
    if tool not in tools:
        return failed(row, "funding_tool_unavailable")
    row.update(operation=tool, paid_probe=True)
    payload, reason, status = invoke(
        command, ["--json", tool, *plan.get("funded_args", [])], env, deadline, tool_status=tool_status
    )
    if reason:
        # A first-party 403 can also indicate plan or permission restrictions.
        return dict(row, reason="funding_probe_" + reason, **({"http_status": status} if status else {}))
    if not tool_data(payload):
        return failed(row, "invalid_funding_response")
    return dict(row, balance="funded", reason="billable_read_succeeded")
