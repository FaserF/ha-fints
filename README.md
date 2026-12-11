<p align="center">
  <img src="https://raw.githubusercontent.com/FaserF/ha-fints/main/custom_components/fints/brand/logo.png" alt="FinTS Banking Logo" width="360">
</p>

# FinTS Banking (Enhanced) for Home Assistant

[![GitHub Release](https://img.shields.io/github/release/FaserF/ha-fints.svg?style=flat-square)](https://github.com/FaserF/ha-fints/releases)
[![Downloads (Current release)](https://img.shields.io/github/downloads/FaserF/ha-fints/latest/fints.zip?label=Downloads%20(Current%20release)&style=flat-square)](https://github.com/FaserF/ha-fints/releases)
[![License](https://img.shields.io/github/license/FaserF/ha-fints.svg?style=flat-square)](LICENSE)
[![Home Assistant Marketplace](https://img.shields.io/badge/Home_Assistant-Marketplace-41BDF5.svg?style=flat-square&logo=homeassistant&logoColor=white)](https://www.home-assistant.io)
[![CI Orchestrator](https://github.com/FaserF/ha-fints/actions/workflows/ci-orchestrator.yml/badge.svg)](https://github.com/FaserF/ha-fints/actions/workflows/ci-orchestrator.yml)

A secure, privacy-focused Home Assistant integration for German and Austrian online banking using the native **FinTS 3.0 / HBCI** standard. Connect directly to your bank without intermediaries or cloud aggregators.

---

## 🧭 Quick Links

| | | | |
| :--- | :--- | :--- | :--- |
| [✨ Features](#-features) | [🏦 Supported Banks](#-supported-banks) | [📦 Installation](#-installation) | [⚙️ Configuration](#️-configuration) |
| [🛡️ Security](SECURITY.md) | [📊 Entities](#-entities) | [🧱 Services](#-services) | [🤖 Automations](#-automation-examples) |
| [❓ Troubleshooting](#️-troubleshooting) | [🧑‍💻 Development](AGENTS.md) | [💖 Sponsors](.github/FUNDING.yml) | [📄 License](LICENSE) |

---

## ✨ Features

- **Direct Bank Connection**: Communicates directly via HTTPS FinTS/HBCI endpoints. No third-party data aggregators (Plaid, Tink, Klarna) and no recurring fees.
- **Multi-Account Support**: Automatically detects and creates sensors for all SEPA accounts associated with your login (checking, savings, money market).
- **Accurate Balances**: Real-time monetary sensors with currency support (`EUR`) and `total` state class for long-term statistics and Energy/Finance dashboards.
- **Aggregated Total Balance**: Automatically tracks the cumulative balance across all accounts at a financial institution.
- **Transaction Tracking**: Dedicated sensors for recent booking activity, transaction amounts, applicant names, and purpose strings.
- **Connectivity & TAN Status**: Binary sensors indicate gateway health and alert when PSD2 Two-Factor (SCA / TAN) challenges arise.
- **On-Demand Synchronization**: Button entity and `fints.sync` service to refresh data outside scheduled intervals.
- **Privacy Masking**: IBANs are masked (`DE89 **** **** **** **12 34`) and credentials (PIN, login) are scrubbed from diagnostics and logs.
- **Multi-Broker Auto-Discovery**: Automatically discovers active `traderepublic` and `trading212` integrations in Home Assistant and merges cash, depots, positions, and exemption orders.
- **Persistent History & CSV Backfill**: Stores deduplicated transactions and daily net-worth snapshots in `.storage/`, with CSV/JSON import (`ing_csv`, `revolut_csv`, `generic_csv`, `json`) and manual external accounts (e.g., Revolut, cash, loans).
- **Cashflow & Portfolio Analytics**: Computes monthly income, expenses, balance, savings rate, internal-transfer deduplication, recurring subscription detection, monthly budgets, asset-class breakdowns (ETFs, Stocks, Crypto), and Top/Flop movers.
- **Asynchronous Architecture**: Fully non-blocking execution using Home Assistant's executor pool to safeguard the event loop.

---

## 🏦 Supported Banks

The integration supports all financial institutions offering standard FinTS 3.0 PIN/TAN access, including:

| Institution | BLZ Example | FinTS Server URL |
|---|---|---|
| **Sparkasse** | *Varies by city* | `https://banking-*.s-fints-pt-*.de/fints30` |
| **Deutsche Bank** | `10070000` | `https://fints.deutsche-bank.de/fints` |
| **Commerzbank** | `10040000` | `https://fints1.commerzbank.de/fints` |
| **DKB (Deutsche Kreditbank)** | `12030000` | `https://banking-dkb.s-fints-pt-dkb.de/fints30` |
| **ING-DiBa** | `50010517` | `https://fints.ing-diba.de/fints/` |
| **Volksbanken / Raiffeisenbanken** | *Varies by city* | `https://fints1.atruvia.de/cgi-bin/hbciservlet` |
| **GLS Bank** | `43060967` | `https://fints1.atruvia.de/cgi-bin/hbciservlet` |
| **Postbank** | `10010010` | `https://fints.postbank.de/fints/` |

---

## 📦 Installation

### Via HACS (Recommended)

1. Open **HACS** in your Home Assistant dashboard.
2. Select **Integrations** > **Custom Repositories**.
3. Add `https://github.com/FaserF/ha-fints` with category **Integration**.
4. Click **Download**, then restart Home Assistant.

### Manual Installation

1. Download `fints.zip` from the [Latest Release](https://github.com/FaserF/ha-fints/releases).
2. Extract the archive into your `custom_components/fints` directory:
   ```text
   config/
   └── custom_components/
       └── fints/
           ├── __init__.py
           ├── manifest.json
           └── ...
   ```
3. Restart Home Assistant.

---

## ⚙️ Configuration

1. In Home Assistant, navigate to **Settings** > **Devices & Services** > **Add Integration**.
2. Search for **FinTS Banking (Enhanced)**.
3. Fill in your bank details:
   - **Bank Code (BLZ)**: 8-digit German bank code.
   - **Login / Username**: Online banking username or Legitimations-ID.
   - **PIN**: Online banking password / PIN.
   - **FinTS Server URL**: HTTPS URL for your bank's FinTS endpoint.
   - **Customer ID**: Optional (leave blank unless your bank requires a separate customer ID).
   - **Product ID**: Optional (defaults to registered open-source identifier).

### Options Flow

Select **Configure** on the integration card to adjust:
- **Update Interval**: Polling frequency in seconds (default: `14400` / 4 hours, minimum `1800` / 30 minutes). *Note: Banks enforce strict rate limits to prevent automated credential abuse.*
- **TAN Medium**: Mobile device name for multi-device push TAN setups.
- **Auto-Discover Brokers**: Toggle automatic aggregation from `traderepublic` and `trading212`, and select which FinTS bank entries feed the central **Wealth & Portfolio Hub** device.
- **Inflation Rate**: Defaults to `auto` (fetched weekly from the official ECB Germany HICP API with local caching), or `manual` with a custom annual rate (%).
- **MariaDB Persistence**: Optional automatic sync to the Home Assistant `core_mariadb` addon (`fints_wealth` database) for long-term snapshots, transactions, positions, budgets, and rules.
- **Web UI & NGINX Auto-Discovery**: Automatically detects FaserF's NGINX Home Assistant Addon when `wealth_ui.enabled` is true and links the native HA **Visit** button on the **Wealth & Portfolio Hub** device to HA Ingress. Standalone Nginx is supported via a one-line installer:
  ```bash
  curl -fsSL https://raw.githubusercontent.com/FaserF/ha-fints/main/scripts/install_ui.sh | bash -s -- --install --db-host 127.0.0.1 --db-user fints --db-pass "SECRET" --ha-url "http://127.0.0.1:8123" --ha-token "YOUR_HA_TOKEN"
  ```
- **Granular Entities**: Optional per-position sensors (disabled by default).

---

## 📊 Entities

### Sensors

| Entity ID | Name | Description | Attributes |
|---|---|---|---|
| `sensor.total_bank_balance` | Total Bank Balance | Aggregated funds across cash accounts | `account_count`, `bank_code`, `bank_name`, `last_update` |
| `sensor.total_depot_value` | Total Depot Value | Aggregated valuation across investment depots | `depot_count`, `bank_name`, `last_update` |
| `sensor.bank_net_worth` | Bank Net Worth | Total net worth (liquid cash + securities) | `total_balance`, `total_holdings`, `bank_name` |
| `sensor.bank_name` | Bank Name | Financial institution title & identifier | `bank_code`, `active_tan_mechanism` |
| `sensor.active_tan_method` | Active TAN Method | Current two-factor authentication procedure | `available_tan_mechanisms` |
| `sensor.holdings_<depot>` | Depot `<depot>` | Investment portfolio value & positions | `<name> total`, `<name> pieces`, `<name> price`, `isin`, `profit_loss`, `holdings` |
| `sensor.balance_<masked_iban>` | Balance `<masked_iban>` | Account balance | `iban`, `bic`, `account_number`, `status`, `transaction_count` |
| `sensor.last_transaction_<masked_iban>` | Last Transaction `<masked_iban>` | Value of last booking | `iban`, `date`, `purpose`, `applicant_name` |
| `sensor.<bank>_aggregated_net_worth` | Aggregated Net Worth | Combined net worth across FinTS, discovered brokers & manual accounts | `by_broker`, `external_brokers`, `etfs_total`, `stocks_total`, `crypto_total`, `daily_history_30d` |
| `sensor.<bank>_aggregated_cash_total` | Total Cash & Savings | Combined liquid cash across all accounts | `external_brokers`, `manual_accounts` |
| `sensor.<bank>_aggregated_depot_value` | Aggregated Depot Value | Combined securities value across all depots | `by_broker`, `total_invested`, `unrealized_pnl`, `unrealized_pnl_percent` |
| `sensor.<bank>_etfs_total` / `stocks_total` / `crypto_total` | ETFs / Stocks / Crypto Total | Asset-class breakdown across all depots | `positions` |
| `sensor.<bank>_income_30d` / `expenses_30d` / `net_cashflow_30d` | Cashflow (30d) | Rolling 30-day cashflow (internal transfers & trades excluded) | `window`, `by_category`, `excluded_internal_transfers`, `recent_transactions` |
| `sensor.<bank>_savings_rate_30d` | Savings Rate (30d) | Rolling 30-day savings rate `%` | — |
| `sensor.<bank>_top_stock` / `flop_stock` | Top / Flop Stock | Best and worst performing stock (`Name (+X.XX%)`) | `name`, `isin`, `broker`, `market_value`, `top_5` / `flop_5` |

> [!NOTE]
> Niche analytics sensors (`inflation_adjusted_net_worth`, `budget_total_remaining`, `subscriptions_monthly_cost`, `aggregated_transaction_count`, and per-position entities) are **disabled by default** in the Home Assistant entity registry and can be enabled per entity in the UI.

### Binary Sensors

| Entity ID | Name | Device Class | Description |
|---|---|---|---|
| `binary_sensor.bank_connection` | Bank Connection | `connectivity` | `on` if FinTS connection is healthy. |
| `binary_sensor.tan_challenge_required` | TAN Challenge Required | `problem` | `on` when bank requires manual 2FA TAN confirmation. |

### Button

| Entity ID | Name | Description |
|---|---|---|
| `button.sync_bank_data` | Sync Bank Data | Triggers immediate synchronization with the bank. |

---

## 🧱 Services

### `fints.sync`

Triggers an immediate data refresh.

```yaml
action: fints.sync
data:
  entry_id: "01JABCDEF1234567" # Optional: omit to sync all accounts
```

### `fints.get_transactions`

Retrieves a structured list of bank transactions. Supports returning response data for automations and scripts.

```yaml
action: fints.get_transactions
data:
  iban: "DE89370501980000012345"
  start_date: "2026-01-01"
  end_date: "2026-01-31"
  limit: 20
response_variable: recent_bookings
```

### `fints.get_holdings`

Retrieves investment securities holdings for a depot account.

```yaml
action: fints.get_holdings
data:
  account: "1234567890" # Depot account number or IBAN
response_variable: portfolio
```

### `fints.import_transactions`

Imports historical transactions from CSV (`ing_csv`, `revolut_csv`, `generic_csv`) or `json` into persistent `.storage/` with automatic deduplication.

### `fints.upsert_manual_account`

Creates or updates a manual external account (e.g., Revolut, cash, private loan) so it is included in aggregated net worth and internal-transfer deduplication.

### `fints.set_category_rule`, `fints.set_budget`, `fints.set_asset_override`

Configure custom transaction categorization rules, monthly category budgets, and security asset-class overrides (`etf`, `stock`, `crypto`, `other`).

---

## 🔒 Security & Privacy

- **Zero Cloud Intermediaries**: All TLS sessions terminate directly between your local Home Assistant instance and your financial institution.
- **Credentials Protection**: Passwords and PINs are encrypted using Home Assistant's secure storage and are never exposed in state attributes or frontend interfaces.
- **Masked Diagnostics**: Integration diagnostic dumps automatically redact PINs, passwords, logins, and middle IBAN segments.

---

## 🤖 Automation Examples

### Alert on Large Expense

```yaml
alias: "FinTS: Alert on Large Outgoing Transaction"
trigger:
  - platform: numeric_state
    entity_id: sensor.last_transaction_de89_1234
    below: -200
action:
  - action: notify.persistent_notification
    data:
      title: "Bank Alert: Large Expense"
      message: >
        An expense of {{ states('sensor.last_transaction_de89_1234') }} EUR was booked.
        Applicant: {{ state_attr('sensor.last_transaction_de89_1234', 'applicant_name') }}
        Purpose: {{ state_attr('sensor.last_transaction_de89_1234', 'purpose') }}
```

### Alert when Two-Step TAN Confirmation is Required

```yaml
alias: "FinTS: TAN Challenge Pending"
trigger:
  - platform: state
    entity_id: binary_sensor.tan_challenge_required
    to: "on"
action:
  - action: notify.mobile_app_phone
    data:
      title: "Bank Approval Needed"
      message: "Your bank has requested two-factor TAN approval. Please open your banking app to authenticate."
```

---

## 🛠️ Troubleshooting

- **Rate Limiting / Account Lockout**: FinTS queries should not be run too frequently (never below 30 minutes). Banks automatically lock online access if polled too often.
- **SCA / 90-Day PSD2 Reauthorization**: Under European PSD2 regulations, banks require strong customer authentication (TAN challenge) at least once every 90 days. When this occurs, `binary_sensor.tan_challenge_required` turns `on`.
- **Diagnostics**: Export diagnostic logs via **Settings** > **Devices** > **FinTS** > **Download Diagnostics**. All sensitive credentials are automatically redacted.

---

## 🔌 Recommended Hardware & Ecosystem Links

| Device / Service | Integration Use Case | Link |
| :--- | :--- | :--- |
| **Trade Republic (Interest & Fee-free ETF Savings Plans)** | Compatible with Home Assistant portfolio & cashflow sensors | [Official Device Page →](https://fabiseitz.de/go/tr) |
| **Finanzfluss Copilot Dashboard** | Automated account, portfolio & tax-allowance synchronization | [Official Device Page →](https://fabiseitz.de/go/finanzfluss) |
