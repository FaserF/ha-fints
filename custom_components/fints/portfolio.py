"""Unified multi-broker portfolio, asset-class, and Top/Flop analytics."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

ETF_KEYWORDS = (
    "etf",
    "ucits",
    "msci",
    "ftse",
    "ishares",
    "isiv-",
    "ishs",
    "i.eb.",
    "vanguard",
    "xtrackers",
    "x(ie)-",
    "x(i)-",
    "amundi",
    "invesco",
    "spdr",
    "stoxx",
    "nasdaq 100",
    "s&p 500",
    "all-world",
    "wt-",
    "im2-",
    "glx-",
)

CRYPTO_KEYWORDS = (
    "bitcoin",
    "btc",
    "ethereum",
    "eth",
    "solana",
    "crypto",
    "coinshares",
    "21shares",
    "bitwise",
    "ripple",
    "xrp",
    "cardano",
)


def classify_asset(
    position: dict[str, Any],
    asset_overrides: dict[str, str] | None = None,
) -> str:
    """Classify a holding/position into etf, stock, crypto, or other."""
    overrides = asset_overrides or {}
    isin = str(position.get("isin") or "").strip().upper()
    ticker = str(position.get("ticker") or "").strip().upper()
    if isin and isin in overrides:
        return overrides[isin]
    if ticker and ticker in overrides:
        return overrides[ticker]

    inst_type = str(position.get("instrument_type") or "").lower()
    if "crypto" in inst_type:
        return "crypto"
    if ("etf" in inst_type and "stock" not in inst_type) or "fund" in inst_type:
        return "etf"

    name_lower = str(position.get("name") or "").lower()
    if any(kw in name_lower for kw in CRYPTO_KEYWORDS) or ticker in {"BTC", "ETH", "SOL", "XRP"}:
        return "crypto"
    if any(kw in name_lower for kw in ETF_KEYWORDS):
        return "etf"
    if "bond" in inst_type or "anleihe" in name_lower:
        return "other"
    return "stock"


def _normalize_fints_holdings(
    holdings_accounts: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Normalize FinTS depot holdings into the unified position format."""
    positions: list[dict[str, Any]] = []
    for depot in holdings_accounts.values():
        broker = str(depot.get("product_name") or "FinTS Depot")
        for h in depot.get("holdings", []):
            isin = str(h.get("isin") or "").strip()
            name = str(h.get("name") or isin or "Unknown").strip()
            pieces = float(h.get("pieces") or 0.0)
            unit_price = float(h.get("market_value") or 0.0)
            market_val = float(h.get("total_value") or (pieces * unit_price))
            acq_price = float(h.get("acquisition_price") or 0.0)
            invested = pieces * acq_price if (pieces > 0 and acq_price > 0) else market_val
            pnl = float(h.get("profit_loss") or (market_val - invested))
            pnl_pct = float(
                h.get("profit_loss_percent")
                or ((pnl / invested * 100.0) if invested > 0 else 0.0)
            )
            positions.append(
                {
                    "id": isin or name,
                    "isin": isin,
                    "ticker": "",
                    "name": name,
                    "broker": broker,
                    "quantity": round(pieces, 6),
                    "current_price": round(unit_price, 4),
                    "market_value": round(market_val, 2),
                    "invested": round(invested, 2),
                    "profit_loss": round(pnl, 2),
                    "profit_loss_percent": round(pnl_pct, 2),
                    "daily_pnl": 0.0,
                    "daily_pnl_percent": 0.0,
                    "instrument_type": "",
                    "currency": str(h.get("currency") or "EUR"),
                }
            )
    return positions


def _top_and_flop(
    positions: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute top/flop single mover and top-5/flop-5 lists by return %."""
    if not positions:
        return None, None, [], []
    ranked_desc = sorted(
        positions,
        key=lambda p: (float(p.get("profit_loss_percent") or 0.0), float(p.get("profit_loss") or 0.0)),
        reverse=True,
    )
    ranked_asc = list(reversed(ranked_desc))
    return ranked_desc[0], ranked_asc[0], ranked_desc[:5], ranked_asc[:5]


def compute_portfolio_analytics(
    *,
    fints_accounts: dict[str, dict[str, Any]],
    fints_holdings_accounts: dict[str, dict[str, Any]],
    external_data: dict[str, Any],
    manual_accounts: dict[str, dict[str, Any]],
    asset_overrides: dict[str, str] | None = None,
    inflation_rate: float = 2.2,
) -> dict[str, Any]:
    """Aggregate cash, depots, asset classes, and Top/Flop movers across all sources."""
    fints_cash = sum(float(a.get("balance") or 0.0) for a in fints_accounts.values())
    fints_depot = sum(float(d.get("total_value") or 0.0) for d in fints_holdings_accounts.values())

    cash_accounts: list[dict[str, Any]] = [
        {
            "name": str(a.get("product_name") or a.get("iban") or key),
            "broker": str(a.get("bank_name") or "FinTS"),
            "balance": round(float(a.get("balance") or 0.0), 2),
            "currency": str(a.get("currency") or "EUR"),
        }
        for key, a in fints_accounts.items()
    ]
    for ext_acc in external_data.get("accounts", []):
        if ext_acc.get("type") == "cash":
            cash_accounts.append(
                {
                    "name": str(ext_acc.get("name") or "External Cash"),
                    "broker": str(ext_acc.get("broker") or "External"),
                    "balance": round(float(ext_acc.get("balance") or 0.0), 2),
                    "currency": str(ext_acc.get("currency") or "EUR"),
                }
            )

    ext_cash = float(external_data.get("total_cash") or 0.0)
    manual_cash = 0.0
    manual_depot = 0.0
    manual_other = 0.0
    for acc in manual_accounts.values():
        bal = float(acc.get("balance") or 0.0)
        acc_type = str(acc.get("type") or "cash").lower()
        if acc_type == "depot":
            manual_depot += bal
        elif acc_type == "cash":
            manual_cash += bal
            cash_accounts.append(
                {
                    "name": str(acc.get("name") or acc.get("id") or "Manual"),
                    "broker": "Manual",
                    "balance": round(bal, 2),
                    "currency": str(acc.get("currency") or "EUR"),
                }
            )
        else:
            manual_other += bal

    positions = _normalize_fints_holdings(fints_holdings_accounts) + list(
        external_data.get("positions", [])
    )

    by_class: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_broker: dict[str, float] = defaultdict(float)
    total_invested = 0.0
    total_pnl = 0.0

    for pos in positions:
        asset_cls = classify_asset(pos, asset_overrides)
        pos["asset_class"] = asset_cls
        by_class[asset_cls].append(pos)
        by_broker[pos["broker"]] += float(pos.get("market_value") or 0.0)
        total_invested += float(pos.get("invested") or 0.0)
        total_pnl += float(pos.get("profit_loss") or 0.0)

    etfs_total = sum(float(p["market_value"]) for p in by_class["etf"])
    stocks_total = sum(float(p["market_value"]) for p in by_class["stock"])
    crypto_total = sum(float(p["market_value"]) for p in by_class["crypto"])
    other_total = sum(float(p["market_value"]) for p in by_class["other"])

    total_cash = fints_cash + ext_cash + manual_cash
    total_depot = fints_depot + float(external_data.get("total_depot") or 0.0) + manual_depot
    net_worth = total_cash + total_depot + manual_other
    inflation_adj = net_worth / (1.0 + max(inflation_rate, 0.0) / 100.0)

    top_stock, flop_stock, top_5_stocks, flop_5_stocks = _top_and_flop(by_class["stock"])
    top_etf, flop_etf, top_5_etfs, flop_5_etfs = _top_and_flop(by_class["etf"])
    top_crypto, flop_crypto, top_5_crypto, flop_5_crypto = _top_and_flop(by_class["crypto"])

    ex_limit = float(external_data.get("exemption_limit") or 0.0)
    ex_used = float(external_data.get("exemption_used") or 0.0)

    return {
        "total_net_worth": round(net_worth, 2),
        "inflation_adjusted_net_worth": round(inflation_adj, 2),
        "inflation_rate": round(inflation_rate, 2),
        "total_cash": round(total_cash, 2),
        "cash_accounts": cash_accounts,
        "total_depot": round(total_depot, 2),
        "total_invested": round(total_invested, 2),
        "unrealized_pnl": round(total_pnl, 2),
        "unrealized_pnl_percent": round(
            (total_pnl / total_invested * 100.0) if total_invested > 0 else 0.0, 2
        ),
        "etfs_total": round(etfs_total, 2),
        "stocks_total": round(stocks_total, 2),
        "crypto_total": round(crypto_total, 2),
        "other_total": round(other_total, 2),
        "positions_count": len(positions),
        "all_positions": positions,
        "by_broker": {k: round(v, 2) for k, v in by_broker.items()},
        "external_brokers": external_data.get("brokers", {}),
        "top_stock": top_stock,
        "flop_stock": flop_stock,
        "top_5_stocks": top_5_stocks,
        "flop_5_stocks": flop_5_stocks,
        "top_etf": top_etf,
        "flop_etf": flop_etf,
        "top_5_etfs": top_5_etfs,
        "flop_5_etfs": flop_5_etfs,
        "top_crypto": top_crypto,
        "flop_crypto": flop_crypto,
        "top_5_crypto": top_5_crypto,
        "flop_5_crypto": flop_5_crypto,
        "exemption_order_limit": round(ex_limit, 2),
        "exemption_order_used": round(ex_used, 2),
        "exemption_order_remaining": round(max(0.0, ex_limit - ex_used), 2),
    }
