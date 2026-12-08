# FitCheck Parts Lookup

MCP Streamable HTTP endpoint `/mcp`, default port 8000. The platform may require a different port; set PORT if supported.

## Security and scope
- Default is offline (`FITCHECK_LIVE_LOOKUP=0`). Five carrier board snapshots from official Pololu specification pages (2026-12-09); historical prices are not current quotes.
- Enable `FITCHECK_LIVE_LOOKUP=1` only after the platform operator confirms external access and manufacturer access terms are satisfied. Public HTML lookup then checks robots.txt, fails closed, uses HTTPS GET with fixed host and numeric product IDs only, rejects redirects, limits response size and rate, and caches successful results for an hour. Robots permission alone does not grant a content license.
- No arbitrary URLs, user chat, uploaded files, account data, purchase, payment, or API keys sent externally. Search requirements are evaluated locally. No persistent user-data storage. No stock inference. No PDF download; resource page links only.
- Manufacturer official API requires a key and has usage/licensing conditions: https://github.com/pololu/pololu-api . This package does not use it.
- Use platform-managed access controls; do not expose publicly without authorization. Actual platform network, authentication, costs, and deployment not verified.

## Tools
`get_part_specs`, `get_part_price`, `search_parts`, `get_datasheet_link`.

## Local checks
`python -m unittest test_lookup` after installing requirements. `python server.py` starts MCP. This package's core tests do not validate platform MCP connectivity.
