<?php

namespace App;

use Illuminate\Http\Request;
use PDO;
use PDOException;
use Symfony\Component\HttpFoundation\Response;

final class AccessEvents
{
    public function __invoke(Request $request): Response
    {
        $headers = [
            'Cache-Control' => 'no-store',
            'Content-Security-Policy' => "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
            'Referrer-Policy' => 'no-referrer',
            'X-Content-Type-Options' => 'nosniff',
        ];

        $loopback = ['127.0.0.1', '::1', '[::1]'];
        if (!in_array($request->server('REMOTE_ADDR'), $loopback, true)
            || !in_array($request->getHost(), [...$loopback, 'localhost'], true)) {
            return response('Acceso restringido a localhost.', 403, $headers);
        }

        $password = config('panel.password');
        if (!is_string($password) || strlen($password) < 24) {
            return response('Configura la contraseña del panel.', 503, $headers);
        }
        if ($request->getUser() !== 'lureproxy' || !hash_equals($password, $request->getPassword() ?? '')) {
            return response('Autenticación requerida.', 401, $headers + [
                'WWW-Authenticate' => 'Basic realm="LureProxy", charset="UTF-8"',
            ]);
        }

        $filters = [];
        foreach (['day', 'site', 'path', 'ip', 'rule', 'action'] as $field) {
            $value = $request->query->all()[$field] ?? '';
            if (!is_string($value) || strlen($value) > 512) {
                return response('Filtro inválido.', 400, $headers);
            }
            $filters[$field] = $value;
        }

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
                return response('Fecha inválida.', 400, $headers);
            }
            $conditions[] = 'occurred_at BETWEEN ? AND ?';
            $values[] = $filters['day'].'T00:00:00.000000000Z';
            $values[] = $filters['day'].'T23:59:59.999999999Z';
        }
        if ($filters['path'] !== '') {
            $conditions[] = 'instr(path, ?) > 0';
            $values[] = $filters['path'];
        }
        $blocked = 'status = 403 AND rule_id IS NOT NULL';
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
                return response('Acción inválida.', 400, $headers);
        }

        $path = config('panel.database');
        if (!is_string($path) || !str_starts_with($path, '/') || !is_file($path)) {
            return response('La base de eventos aún no está disponible.', 503, $headers);
        }
        try {
            $database = new PDO('sqlite:'.$path, options: [
                \Pdo\Sqlite::ATTR_OPEN_FLAGS => \Pdo\Sqlite::OPEN_READONLY,
                PDO::ATTR_TIMEOUT => 2,
            ]);
            $where = $conditions ? ' WHERE '.implode(' AND ', $conditions) : '';
            $query = $database->prepare('SELECT occurred_at, site, client_ip, method, path, status, rule_id '
                .'FROM access_events'.$where.' ORDER BY occurred_at DESC, event_key DESC LIMIT 101');
            $query->execute($values);
            $events = $query->fetchAll(PDO::FETCH_ASSOC);
            $services = $this->serviceStatus($database, $filters['site']);
        } catch (PDOException) {
            return response('La base de eventos aún no está disponible.', 503, $headers);
        }

        return response()->view('access-events', [
            'filters' => $filters,
            'events' => array_slice($events, 0, 100),
            'limited' => count($events) > 100,
            'services' => $services,
        ], 200, $headers);
    }

    private function serviceStatus(PDO $database, string $site): array
    {
        if (!$database->query("SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'collection_status'")->fetchColumn()) {
            return [];
        }
        $query = $database->prepare('SELECT site, observed_at, last_success, interval_seconds, '
            .'collection_ok, proxy_running, origin_running FROM collection_status'
            .($site === '' ? '' : ' WHERE site = ?').' ORDER BY site');
        $query->execute($site === '' ? [] : [$site]);
        $services = $query->fetchAll(PDO::FETCH_ASSOC);
        $now = time();
        foreach ($services as &$sample) {
            $interval = $sample['interval_seconds'];
            $stale = $interval !== null && $now - $sample['observed_at'] > 2 * $interval + 5;
            $sample['collector'] = match (true) {
                $stale => 'Sin lecturas recientes',
                !$sample['collection_ok'] => 'Falló la última captura',
                $interval === null => 'Última captura manual correcta',
                default => 'Captura periódica al día',
            };
            $sample['collector_warning'] = $stale || !$sample['collection_ok'];
        }
        return $services;
    }
}
