<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

$configFile = __DIR__ . '/config.local.php';
$config = file_exists($configFile) ? require $configFile : [];

function json_response(array $payload, int $status = 200): never {
    http_response_code($status);
    echo json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function get_pdo(array $cfg): ?PDO {
    $host = $cfg['db_host'] ?? 'core-mariadb';
    $port = (int)($cfg['db_port'] ?? 3306);
    $name = $cfg['db_name'] ?? 'fints_wealth';
    $user = $cfg['db_user'] ?? 'fints';
    $pass = $cfg['db_pass'] ?? '';
    if (!$host || !$name || !$user) {
        return null;
    }
    try {
        $dsn = "mysql:host={$host};port={$port};dbname={$name};charset=utf8mb4";
        return new PDO($dsn, $user, $pass, [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        ]);
    } catch (Throwable $e) {
        return null;
    }
}

function ha_request(array $cfg, string $method, string $path, ?array $body = null): array {
    $token = getenv('SUPERVISOR_TOKEN') ?: ($cfg['ha_token'] ?? '');
    $cfgUrl = rtrim((string)($cfg['ha_url'] ?? 'http://127.0.0.1:8123'), '/');
    $baseUrl = getenv('SUPERVISOR_TOKEN')
        ? 'http://supervisor/core/api'
        : (str_starts_with($cfgUrl, 'http://supervisor') ? 'http://supervisor/core/api' : $cfgUrl . '/api');

    if (!$token) {
        return ['ok' => false, 'error' => 'missing_ha_token', 'data' => null];
    }

    $ch = curl_init($baseUrl . $path);
    $headers = [
        'Authorization: Bearer ' . $token,
        'Content-Type: application/json',
    ];
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CUSTOMREQUEST => $method,
        CURLOPT_HTTPHEADER => $headers,
        CURLOPT_TIMEOUT => 12,
    ]);
    if ($body !== null) {
        curl_setopt($ch, CURLOPT_POSTFIELDS, json_encode($body));
    }
    $raw = curl_exec($ch);
    $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $err = curl_error($ch);
    curl_close($ch);

    if ($raw === false || $code >= 400) {
        return ['ok' => false, 'status' => $code, 'error' => $err ?: "HTTP {$code}", 'data' => null];
    }
    $decoded = json_decode($raw, true);
    return ['ok' => true, 'status' => $code, 'data' => $decoded];
}

const HUB_ENTITIES = [
    'aggregated_net_worth' => ['id' => 'sensor.wealth_portfolio_hub_aggregated_net_worth', 'label' => 'Aggregated Net Worth', 'required' => true],
    'total_cash' => ['id' => 'sensor.wealth_portfolio_hub_total_cash_savings', 'label' => 'Total Cash & Savings', 'required' => true],
    'aggregated_depot' => ['id' => 'sensor.wealth_portfolio_hub_aggregated_depot_value', 'label' => 'Aggregated Depot Value', 'required' => true],
    'etfs_total' => ['id' => 'sensor.wealth_portfolio_hub_etfs_total_value', 'label' => 'ETFs Total Value', 'required' => true],
    'stocks_total' => ['id' => 'sensor.wealth_portfolio_hub_stocks_total_value', 'label' => 'Stocks Total Value', 'required' => true],
    'crypto_total' => ['id' => 'sensor.wealth_portfolio_hub_crypto_total_value', 'label' => 'Crypto Total Value', 'required' => true],
    'income_30d' => ['id' => 'sensor.wealth_portfolio_hub_income_30d', 'label' => 'Income (30d)', 'required' => true],
    'expenses_30d' => ['id' => 'sensor.wealth_portfolio_hub_expenses_30d', 'label' => 'Expenses (30d)', 'required' => true],
    'net_cashflow_30d' => ['id' => 'sensor.wealth_portfolio_hub_net_cashflow_30d', 'label' => 'Net Cashflow (30d)', 'required' => true],
    'savings_rate_30d' => ['id' => 'sensor.wealth_portfolio_hub_savings_rate_30d', 'label' => 'Savings Rate (30d)', 'required' => true],
    'top_stock' => ['id' => 'sensor.wealth_portfolio_hub_top_stock', 'label' => 'Top Stock', 'required' => true],
    'flop_stock' => ['id' => 'sensor.wealth_portfolio_hub_flop_stock', 'label' => 'Flop Stock', 'required' => true],
    'inflation_adjusted' => ['id' => 'sensor.wealth_portfolio_hub_inflation_adjusted_net_worth', 'label' => 'Inflation-Adjusted Net Worth', 'required' => false, 'unlocks' => 'Real (inflation-adjusted) net worth & ECB rate'],
    'budget_remaining' => ['id' => 'sensor.wealth_portfolio_hub_budget_remaining', 'label' => 'Budget Remaining', 'required' => false, 'unlocks' => 'Live HA budget limit & remaining tracking'],
    'subscriptions_cost' => ['id' => 'sensor.wealth_portfolio_hub_subscriptions_monthly_cost', 'label' => 'Subscriptions Monthly Cost', 'required' => false, 'unlocks' => 'Recurring subscription cost & cadence detection'],
    'tx_count' => ['id' => 'sensor.wealth_portfolio_hub_tracked_transactions_count', 'label' => 'Tracked Transactions Count', 'required' => false, 'unlocks' => 'Total tracked transaction count'],
];

$action = $_GET['action'] ?? 'overview';
$pdo = get_pdo($config);

if ($action === 'health') {
    $ha = ha_request($config, 'GET', '/');
    json_response([
        'ok' => true,
        'mariadb_connected' => $pdo !== null,
        'ha_connected' => $ha['ok'],
        'ha_error' => $ha['error'] ?? null,
    ]);
}

if ($action === 'overview') {
    $statesResp = ha_request($config, 'GET', '/states');
    $byId = [];
    if ($statesResp['ok'] && is_array($statesResp['data'])) {
        foreach ($statesResp['data'] as $st) {
            if (isset($st['entity_id'])) {
                $byId[$st['entity_id']] = $st;
            }
        }
    }

    $entities = [];
    $disabledEntities = [];
    foreach (HUB_ENTITIES as $key => $meta) {
        $eid = $meta['id'];
        $stateObj = $byId[$eid] ?? null;
        $stateVal = $stateObj['state'] ?? null;
        $isMissing = $stateObj === null || $stateVal === 'unavailable' || $stateVal === 'unknown';
        $entities[$key] = [
            'entity_id' => $eid,
            'label' => $meta['label'],
            'state' => $stateVal,
            'attributes' => $stateObj['attributes'] ?? [],
            'enabled' => !$isMissing,
        ];
        if ($isMissing) {
            $disabledEntities[] = [
                'key' => $key,
                'entity_id' => $eid,
                'label' => $meta['label'],
                'required' => $meta['required'],
                'unlocks' => $meta['unlocks'] ?? 'Core portfolio/cashflow metric',
            ];
        }
    }

    $snapshots = [];
    $positions = [];
    $transactions = [];
    $budgets = [];
    $rules = [];
    $manualAccounts = [];

    if ($pdo !== null) {
        try {
            $snapshots = $pdo->query('SELECT snapshot_date, net_worth, total_cash, total_depot, etfs_total, stocks_total, crypto_total FROM fints_snapshots ORDER BY snapshot_date ASC LIMIT 365')->fetchAll();
            $positions = $pdo->query('SELECT position_id, isin, ticker, name, broker, asset_class, quantity, current_price, market_value, invested, profit_loss, profit_loss_percent FROM fints_positions ORDER BY market_value DESC')->fetchAll();
            $transactions = $pdo->query('SELECT tx_id, account_id, tx_date, amount, currency, purpose, applicant_name, category, is_internal FROM fints_transactions ORDER BY tx_date DESC LIMIT 200')->fetchAll();
            $budgets = $pdo->query('SELECT category, monthly_limit FROM fints_budgets ORDER BY category ASC')->fetchAll();
            $rules = $pdo->query('SELECT pattern, category FROM fints_category_rules ORDER BY pattern ASC')->fetchAll();
            $manualAccounts = $pdo->query('SELECT account_id, name, balance, account_type, currency, iban, updated_at FROM fints_manual_accounts ORDER BY name ASC')->fetchAll();
        } catch (Throwable $e) {
            // Tables may not be initialized yet before first ha-fints sync
        }
    }

    json_response([
        'ok' => true,
        'mariadb_connected' => $pdo !== null,
        'ha_connected' => $statesResp['ok'],
        'entities' => $entities,
        'disabled_entities' => $disabledEntities,
        'snapshots' => $snapshots,
        'positions' => $positions,
        'transactions' => $transactions,
        'budgets' => $budgets,
        'rules' => $rules,
        'manual_accounts' => $manualAccounts,
    ]);
}

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $rawBody = file_get_contents('php://input') ?: '{}';
    $input = json_decode($rawBody, true) ?: [];

    $serviceMap = [
        'upsert_manual_account' => 'upsert_manual_account',
        'set_budget' => 'set_budget',
        'set_category_rule' => 'set_category_rule',
        'set_asset_override' => 'set_asset_override',
        'import_transactions' => 'import_transactions',
    ];

    if (isset($serviceMap[$action])) {
        $resp = ha_request($config, 'POST', '/services/fints/' . $serviceMap[$action], $input);
        json_response(['ok' => $resp['ok'], 'error' => $resp['error'] ?? null, 'data' => $resp['data'] ?? null], $resp['ok'] ? 200 : 502);
    }
}

json_response(['ok' => false, 'error' => 'unknown_action'], 400);
