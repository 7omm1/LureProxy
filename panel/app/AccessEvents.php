<?php

namespace App;

use Illuminate\Http\Request;
use PDO;
use PDOException;
use PDOStatement;
use Symfony\Component\HttpFoundation\Response;

final class AccessEvents
{
    private const WINDOWS = ['5' => 300, '15' => 900, '60' => 3600];
    private const PAGE_SIZE = 100;
    private const EXPORT_LIMIT = 10000;
    private const GROUP_INPUT_LIMIT = 50000;

    public function __invoke(Request $request): Response
    {
        $filters = [];
        foreach (['day', 'site', 'path', 'ip', 'rule', 'action', 'window'] as $field) {
            $value = $request->query->all()[$field] ?? '';
            if (!is_string($value) || strlen($value) > 512) {
                return response(__('Filtro inválido.'), 400);
            }
            $filters[$field] = $value;
        }
        $window = self::WINDOWS[$filters['window']] ?? null;
        if ($filters['window'] !== '' && $window === null) {
            return response(__('Ventana inválida.'), 400);
        }
        if ($window !== null && $filters['day'] === '') {
            $filters['day'] = gmdate('Y-m-d');
        }
        $export = $request->query->all()['export'] ?? '';
        if (!in_array($export, ['', 'csv', 'json'], true)) {
            return response(__('Formato de exportación inválido.'), 400);
        }
        $pageValue = $request->query->all()['page'] ?? '1';
        if (!is_string($pageValue) || !preg_match('/\A[1-9][0-9]{0,5}\z/', $pageValue)) {
            return response(__('Página inválida.'), 400);
        }
        $page = (int) $pageValue;

        $conditions = [];
        $values = [];
        foreach (['site' => 'site', 'ip' => 'client_ip', 'rule' => 'rule_id'] as $filter => $column) {
            if ($filters[$filter] !== '') {
                $conditions[] = "$column = ?";
                $ip = $filter === 'ip' ? filter_var($filters[$filter], FILTER_VALIDATE_IP) : false;
                $values[] = $ip ? inet_ntop(inet_pton($ip)) : $filters[$filter];
            }
        }
        if ($filters['day'] !== '') {
            if (!preg_match('/\A(\d{4})-(\d{2})-(\d{2})\z/', $filters['day'], $date)
                || !checkdate((int) $date[2], (int) $date[3], (int) $date[1])) {
                return response(__('Fecha inválida.'), 400);
            }
            $conditions[] = 'occurred_at BETWEEN ? AND ?';
            $values[] = $filters['day'].'T00:00:00.000000000Z';
            $values[] = $filters['day'].'T23:59:59.999999999Z';
        }
        if ($filters['path'] !== '') {
            $conditions[] = 'instr(path, ?) > 0';
            $values[] = $filters['path'];
        }
        $blocked = 'status IN (403, 429) AND rule_id IS NOT NULL';
        switch ($filters['action']) {
            case 'blocked':
                $conditions[] = $blocked;
                break;
            case 'other':
                $conditions[] = "NOT ($blocked)";
                break;
            case '':
                break;
            default:
                return response(__('Acción inválida.'), 400);
        }

        $path = config('panel.database');
        if (!is_string($path) || !str_starts_with($path, '/') || !is_file($path)) {
            return response(__('La base de eventos aún no está disponible.'), 503);
        }
        try {
            $database = new PDO('sqlite:'.$path, options: [
                \Pdo\Sqlite::ATTR_OPEN_FLAGS => \Pdo\Sqlite::OPEN_READONLY,
                PDO::ATTR_TIMEOUT => 2,
            ]);
            $where = $conditions ? ' WHERE '.implode(' AND ', $conditions) : '';
            $limit = $export === '' ? self::PAGE_SIZE : self::EXPORT_LIMIT;
            $offset = $export === '' ? ($page - 1) * self::PAGE_SIZE : 0;
            $slice = ' LIMIT '.($limit + 1).' OFFSET '.$offset;
            $eventOrder = 'occurred_at DESC, event_key DESC';
            $sql = 'SELECT occurred_at, site, client_ip, method, path, status, rule_id '
                ."FROM access_events$where ORDER BY $eventOrder$slice";
            if ($window !== null) {
                $inputLimit = self::GROUP_INPUT_LIMIT;
                $groupOrder = 'window_start DESC, accesses DESC, site, client_ip';
                // Limit the events before bucketing and grouping them.
                $sql = "WITH filtered AS MATERIALIZED (
                    SELECT occurred_at, site, client_ip, status, rule_id
                    FROM access_events$where ORDER BY $eventOrder LIMIT $inputLimit
                ), bucketed AS (
                    SELECT site, client_ip, status, rule_id,
                           unixepoch(substr(occurred_at, 1, 19)) AS second
                    FROM filtered
                ), results AS (
                    SELECT site, client_ip,
                           second - ((second % $window + $window) % $window) AS window_start,
                           COUNT(*) AS accesses,
                           SUM(CASE WHEN $blocked THEN 1 ELSE 0 END) AS blocks
                    FROM bucketed
                    GROUP BY site, client_ip, window_start
                    ORDER BY $groupOrder$slice
                )
                SELECT results.*, metadata.input_limited
                FROM (SELECT COUNT(*) = $inputLimit AS input_limited FROM filtered) AS metadata
                LEFT JOIN results ON 1
                ORDER BY $groupOrder";
            }
            $query = $database->prepare($sql);
            $query->execute($values);
            $row = $query->fetch(PDO::FETCH_ASSOC);
            $groupLimited = $window !== null && (bool) $row['input_limited'];
            if ($window !== null && $row['accesses'] === null) {
                $row = false;
            }
            if ($export !== '') {
                return $this->export($query, $row, $export, $window, $groupLimited);
            }
            $events = $row === false ? [] : [$row, ...$query->fetchAll(PDO::FETCH_ASSOC)];
            $query->closeCursor();
            $services = $this->serviceStatus($database, $filters['site']);
        } catch (PDOException) {
            return response(__('La base de eventos aún no está disponible.'), 503);
        }

        return response()->view(app()->getLocale() === 'es' ? 'access-events' : 'access-events-en', [
            'filters' => $filters,
            'events' => array_slice($events, 0, self::PAGE_SIZE),
            'limited' => count($events) > self::PAGE_SIZE,
            'groupLimited' => $groupLimited,
            'groupInputLimit' => self::GROUP_INPUT_LIMIT,
            'exportLimit' => self::EXPORT_LIMIT,
            'page' => $page,
            'services' => $services,
            'window' => $window,
        ]);
    }

    private function export(PDOStatement $query, array|false $row, string $format, ?int $window, bool $groupLimited): Response
    {
        $columns = $window === null
            ? ['occurred_at', 'site', 'client_ip', 'method', 'path', 'status', 'rule_id']
            : ['site', 'client_ip', 'window_start', 'accesses', 'blocks', 'window_minutes'];
        $csv = $format === 'csv';
        // Prepare the download before sending headers. Large bodies spill to a temporary file.
        $output = fopen('php://temp', 'w+b');
        try {
            if ($csv) {
                fputcsv($output, $columns, escape: '', eol: "\r\n");
            } else {
                fwrite($output, '[');
            }
            $separator = '';
            for ($written = 0; $row !== false && $written < self::EXPORT_LIMIT; $written++) {
                if ($window !== null) {
                    unset($row['input_limited']);
                    $row['window_start'] = gmdate('Y-m-d\TH:i:s\Z', $row['window_start']);
                    $row['window_minutes'] = intdiv($window, 60);
                }
                if ($csv) {
                    $cells = array_map(static fn ($value) =>
                        is_string($value) && preg_match('/\A(?:[\t\r\n]|[\h\v]*[=+\-@＝＋－＠])/u', $value)
                            ? "'".$value
                            : $value, $row);
                    fputcsv($output, $cells, escape: '', eol: "\r\n");
                } else {
                    fwrite($output, $separator.json_encode($row, JSON_INVALID_UTF8_SUBSTITUTE | JSON_THROW_ON_ERROR));
                    $separator = ",\n";
                }
                $row = $query->fetch(PDO::FETCH_ASSOC);
            }
            if (!$csv) {
                fwrite($output, "]\n");
            }
            rewind($output);
        } finally {
            $query->closeCursor();
        }

        $headers = [
            'Content-Type' => $csv ? 'text/csv; charset=UTF-8' : 'application/json',
        ];
        if ($row !== false || $groupLimited) {
            $headers['X-LureProxy-Truncated'] = '1';
        }
        return response()->streamDownload(static function () use ($output): void {
            try {
                fpassthru($output);
            } finally {
                fclose($output);
            }
        }, 'lureproxy-'.($window === null ? 'accesos' : 'grupos').'.'.$format, $headers);
    }

    private function serviceStatus(PDO $database, string $site): array
    {
        if (!$database->query("SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'collection_status'")->fetchColumn()) {
            return [];
        }
        $metrics = $database->query("SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'collection_metrics'")->fetchColumn();
        $http = $database->query("SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'collection_http_status'")->fetchColumn();
        $storage = $database->query("SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'collection_storage_status'")->fetchColumn();
        $query = $database->prepare(
            'SELECT status.*'.($metrics ? ', metrics.imported, metrics.duplicate, metrics.ignored, '
                .'metrics.invalid, metrics.pruned, metrics.expired' : '')
            .($http ? ', http.http_ok' : '')
            .($storage ? ', storage.min_free_mib, storage.database_free_bytes, storage.temporary_free_bytes' : '')
            .' FROM collection_status AS status'
            .($metrics ? ' LEFT JOIN collection_metrics AS metrics ON metrics.site = status.site '
                .'AND metrics.collected_at = status.last_success' : '')
            .($http ? ' LEFT JOIN collection_http_status AS http ON http.site = status.site '
                .'AND http.observed_at = status.observed_at' : '')
            .($storage ? ' LEFT JOIN collection_storage_status AS storage ON storage.site = status.site '
                .'AND storage.observed_at = status.observed_at' : '')
            .($site === '' ? '' : ' WHERE status.site = ?').' ORDER BY status.site'
        );
        $query->execute($site === '' ? [] : [$site]);
        $services = $query->fetchAll(PDO::FETCH_ASSOC);
        $now = time();
        foreach ($services as &$sample) {
            $interval = $sample['interval_seconds'];
            $stale = $interval !== null && $now - $sample['observed_at'] > 2 * $interval + 5;
            $sample['collector'] = match (true) {
                $stale => __('Sin lecturas recientes'),
                !$sample['collection_ok'] => __('Falló la última captura'),
                $interval === null => __('Última captura manual correcta'),
                default => __('Captura periódica al día'),
            };
            $sample['collector_warning'] = $stale || !$sample['collection_ok'];
        }
        return $services;
    }
}
