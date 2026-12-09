import os
from mcp.server.fastmcp import FastMCP
from lookup import lookup, quote, search_drivers, part_id, BASE

mcp = FastMCP('FitCheck Parts Lookup', host='0.0.0.0', port=int(os.getenv('PORT','8000')), stateless_http=True, json_response=True, streamable_http_path='/mcp')

@mcp.tool()
def get_part_specs(part_number: str) -> dict:
    """Look up a numeric Pololu product ID. Source status and provenance are returned; no arbitrary URLs."""
    return lookup(part_number)

@mcp.tool()
def get_part_price(part_number: str, quantity: int = 1) -> dict:
    """Get a verified public USD tier price if available. Historical prices are separately labeled. No checkout."""
    return quote(part_number,quantity)

@mcp.tool()
def search_parts(voltage_v: float, continuous_a: float, peak_a: float, motor_count: int) -> dict:
    """Screen a small curated motor-driver catalog locally. This is not market-wide search or final approval."""
    return search_drivers(voltage_v,continuous_a,peak_a,motor_count)

@mcp.tool()
def get_datasheet_link(part_number: str) -> dict:
    """Return the manufacturer's resources page for a numeric Pololu product ID; does not download or analyze PDFs."""
    pid=part_id(part_number)
    return {'status':'link_only_unverified','resource_page':f'{BASE}/product/{pid}/resources','warning':'PDF not retrieved; verify actual datasheet and revision.'}

import httpx
import math
from urllib.parse import urlparse
from typing import Literal

@mcp.tool()
def search_web_parts(
    category: Literal[
        "dc_motor", "geared_motor", "stepper_motor",
        "servo_motor", "motor_driver", "bearing",
        "bolt", "nut", "sensor", "battery",
        "coupling", "gear", "linear_guide", "encoder"
    ],
    voltage_v: float = 0,
    current_a: float = 0,
    rpm: float = 0,
    diameter_mm: float = 0
) -> dict:
    """Discover new engineering parts from approved web sources."""

    if os.getenv("FITCHECK_WEB_ENABLED") != "1":
        return {"status": "web_search_disabled"}

    key = os.getenv("TAVILY_API_KEY", "").strip()
    if not key:
        return {"status": "api_key_missing"}

    values = [voltage_v, current_a, rpm, diameter_mm]
    if any(not math.isfinite(v) or v < 0 or v > 100000
           for v in values):
        return {"status": "invalid_input"}

    domains = [
        "pololu.com", "dfrobot.com",
        "digikey.com", "mouser.com",
        "skf.com", "misumi-ec.com",
        "nmbtc.com", "omron.com",
        "ti.com", "orientalmotor.com"
    ]

    query = category.replace("_", " ")
    if voltage_v:
        query += f" {voltage_v:g}V"
    if current_a:
        query += f" {current_a:g}A"
    if rpm:
        query += f" {rpm:g}rpm"
    if diameter_mm:
        query += f" {diameter_mm:g}mm"

    query += " product specifications datasheet price"

    try:
        response = httpx.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "query": query,
                "search_depth": "basic",
                "max_results": 5,
                "include_domains": domains,
                "include_answer": False,
                "include_raw_content": False,
                "auto_parameters": False
            },
            timeout=25,
            follow_redirects=False
        )
        response.raise_for_status()
        results = []

        for item in response.json().get("results", []):
            url = item.get("url", "")
            parsed = urlparse(url)
            host = parsed.hostname or ""

            if parsed.scheme != "https":
                continue
            if not any(host == d or host.endswith("." + d)
                       for d in domains):
                continue

            results.append({
                "title": item.get("title"),
                "url": url,
                "content": item.get("content", "")[:4000]
            })

        return {
            "status": "web_search_completed",
            "results": results,
            "warning": "Search evidence only. Verify ratings, price and stock before purchase."
        }

    except httpx.HTTPStatusError as e:
        return {
            "status": "search_failed",
            "http_status": e.response.status_code
        }
    except Exception:
        return {"status": "search_failed"}
        
if __name__=='__main__':
    mcp.run(transport='streamable-http')
