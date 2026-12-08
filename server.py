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

if __name__=='__main__':
    mcp.run(transport='streamable-http')
