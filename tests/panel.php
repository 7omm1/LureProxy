<?php

use Illuminate\Contracts\Http\Kernel;
use Illuminate\Http\Request;

require __DIR__.'/../panel/vendor/autoload.php';

function expect(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

$file = tempnam(sys_get_temp_dir(), 'lureproxy-panel-');
$state = $file.'.publisher';
$password = bin2hex(random_bytes(24));
try {
    $db = new PDO('sqlite:'.$file);
    $db->exec('CREATE TABLE access_events (event_key TEXT PRIMARY KEY, occurred_at TEXT, '
        .'site TEXT, client_ip TEXT, method TEXT, path TEXT, status INTEGER, rule_id TEXT)');
    $insert = $db->prepare('INSERT INTO access_events VALUES (?, ?, ?, ?, ?, ?, ?, ?)');
    $insert->execute(['1', '2026-12-13T15:00:00.123456789Z', 'local', '::1', 'GET', '/admin-old', 403, 'test-rule']);
    $insert->execute(['2', '2026-12-13T16:00:00.123456789Z', 'local', '127.0.0.1', 'GET', '/<script>', 200, null]);
    $db = null;

    putenv('LUREPROXY_PANEL_DATABASE='.$file);
    putenv('LUREPROXY_PANEL_PASSWORD='.$password);
    $app = require __DIR__.'/../panel/bootstrap/app.php';
    $kernel = $app->make(Kernel::class);
    $request = static function (string $url, ?string $credential = null, string $address = '127.0.0.1', ?string $language = 'es') use ($kernel) {
        $server = ['REMOTE_ADDR' => $address];
        if ($credential !== null) {
            $server['HTTP_AUTHORIZATION'] = 'Basic '.base64_encode('lureproxy:'.$credential);
        }
        return $kernel->handle(Request::create($url, 'GET', cookies: $language === null ? [] : ['lureproxy_language' => $language], server: $server));
    };

    $english = $request('/', $password, language: null);
    expect(str_contains($english->getContent(), '<html lang="en">') && str_contains($english->getContent(), 'Recent access'), 'English must be the default');
    $spanish = $request('/?lang=es', $password, language: null);
    expect(str_contains($spanish->getContent(), '<html lang="es">') && str_contains($spanish->getContent(), 'Accesos recientes'), 'Spanish selection did not render');
    $cookies = $spanish->headers->getCookies();
    expect(count($cookies) === 1 && $cookies[0]->getName() === 'lureproxy_language' && $cookies[0]->getValue() === 'es', 'Language preference was not saved');
    expect($cookies[0]->isHttpOnly() && $cookies[0]->getSameSite() === 'strict', 'Language cookie protections are missing');
    expect(str_contains($request('/reglas', $password, language: 'es')->getContent(), 'Reglas de bloqueo'), 'Spanish preference did not persist on the rules page');
    expect(str_contains($request('/reglas', $password, language: 'en')->getContent(), 'Blocking rules'), 'English rules page did not render');
    $switchBack = $request('/reglas?lang=en', $password, language: 'es');
    expect(str_contains($switchBack->getContent(), 'Blocking rules') && $switchBack->headers->getCookies()[0]->getValue() === 'en', 'Switching back to English failed');
    $languageLinks = $request('/?site=local&path=admin&page=2&lang=es', $password)->getContent();
    expect(preg_match('/href="([^"]+)" lang="en"/', $languageLinks, $link) === 1, 'English language link is missing');
    parse_str((string) parse_url(html_entity_decode($link[1]), PHP_URL_QUERY), $languageQuery);
    expect($languageQuery === ['site' => 'local', 'path' => 'admin', 'page' => '2', 'lang' => 'en'], 'Switching languages lost the active filters or page');
    expect(str_contains($request('/?lang=xx', $password, language: null)->getContent(), '<html lang="en">'), 'Invalid language did not fall back to English');
    expect(str_contains($request('/?lang%5B%5D=es', $password, language: null)->getContent(), '<html lang="en">'), 'Array language did not fall back to English');
    expect(str_contains($request('/?day=2026-02-31', $password, language: null)->getContent(), 'Invalid date.'), 'English validation message did not render');

    expect($request('/')->getStatusCode() === 401, 'Missing credentials were accepted');
    expect($request('/', 'incorrect')->getStatusCode() === 401, 'Invalid credentials were accepted');
    expect($request('http://example.invalid/', $password)->getStatusCode() === 403, 'An external host was accepted');
    expect($request('/', $password, '192.0.2.10')->getStatusCode() === 403, 'An external client was accepted');
    expect($request('/?day=2026-02-31', $password)->getStatusCode() === 400, 'An invalid date was accepted');
    expect($request('/?path%5B%5D=one', $password)->getStatusCode() === 400, 'An array filter was accepted');
    foreach (['0', '-1', '01', '1000000', 'x', '%5B%5D'] as $page) {
        $parameter = $page === '%5B%5D' ? 'page%5B%5D=1' : 'page='.$page;
        expect($request('/?'.$parameter, $password)->getStatusCode() === 400, 'An invalid page was accepted');
    }

    $response = $request('/', $password);
    expect($response->getStatusCode() === 200, 'The events view did not render: '.$response->getStatusCode());
    expect($response->headers->hasCacheControlDirective('no-store'), 'The events response allows caching');
    expect(str_contains($response->getContent(), '/&lt;script&gt;'), 'The request path was not HTML-escaped');
    expect(str_contains($response->getContent(), '/admin-old'), 'The blocked event is missing');

    $filtered = $request('/?day=2026-12-13&action=blocked&rule=test-rule&site=local&ip=0%3A%3A1&path=admin', $password);
    expect($filtered->getStatusCode() === 200, 'The filtered view did not render');
    expect(str_contains($filtered->getContent(), '/admin-old'), 'Filters removed the matching event');
    expect(!str_contains($filtered->getContent(), '/&lt;script&gt;'), 'Filters retained an unrelated event');
    $empty = $request('/?day=2026-12-12', $password);
    expect(str_contains($empty->getContent(), 'No hay accesos'), 'The empty state is missing');
    expect(str_contains($empty->getContent(), 'Aún no hay observaciones'), 'The older database has no status fallback');

    $db = new PDO('sqlite:'.$file);
    $db->exec('CREATE TABLE collection_status (site TEXT PRIMARY KEY, observed_at INTEGER, last_success INTEGER, '
        .'interval_seconds INTEGER, collection_ok INTEGER, proxy_running INTEGER, origin_running INTEGER)');
    $insert = $db->prepare('INSERT INTO collection_status VALUES (?, ?, ?, ?, ?, ?, ?)');
    $now = time();
    $insert->execute(['local', $now, $now, 15, 1, 1, 0]);
    $insert->execute(['old-site', $now - 60, $now - 60, 15, 1, 1, 1]);
    $insert->execute(['failed-site', $now, $now - 4, 15, 0, null, null]);
    $db = null;
    $status = $request('/?site=local', $password)->getContent();
    expect(str_contains($status, 'Captura periódica al día'), 'A recent collection was not shown');
    expect(str_contains($status, 'En ejecución') && str_contains($status, 'Detenido'), 'Container state is missing');
    expect(!str_contains($status, 'old-site'), 'The site filter did not apply to service state');
    expect(str_contains($request('/?site=old-site', $password)->getContent(), 'Sin lecturas recientes'), 'Stale state was treated as recent');
    $failed = $request('/?site=failed-site', $password)->getContent();
    expect(str_contains($failed, 'Falló la última captura') && str_contains($failed, 'Desconocido'), 'A failed observation was not shown');
    expect(!str_contains($failed, 'Resultados de la última captura correcta'), 'An older database incorrectly showed metrics');
    $db = new PDO('sqlite:'.$file);
    $db->exec('CREATE TABLE collection_http_status (site TEXT PRIMARY KEY, observed_at INTEGER, http_ok INTEGER)');
    $httpInsert = $db->prepare('INSERT INTO collection_http_status VALUES (?, ?, ?)');
    $httpInsert->execute(['local', $now, 1]);
    $httpInsert->execute(['old-site', $now - 61, 0]);
    $httpInsert = null;
    $db->exec('CREATE TABLE collection_storage_status (site TEXT PRIMARY KEY, observed_at INTEGER, '
        .'min_free_mib INTEGER, database_free_bytes INTEGER, temporary_free_bytes INTEGER)');
    $storageInsert = $db->prepare('INSERT INTO collection_storage_status VALUES (?, ?, ?, ?, ?)');
    $storageInsert->execute(['local', $now, 100, 50 * 1048576, null]);
    $storageInsert->execute(['old-site', $now - 61, 100, 50 * 1048576, null]);
    $storageInsert = null;
    $storageView = $request('/?site=local', $password)->getContent();
    expect(str_contains($storageView, 'Espacio libre de la base de datos')
        && str_contains($storageView, '50 MiB') && str_contains($storageView, '100 MiB')
        && str_contains($storageView, 'Desconocido'), 'Storage status was not shown');
    expect(!str_contains($request('/?site=old-site', $password)->getContent(), 'Espacio libre de la base de datos'),
        'Outdated storage status was shown as current');
    expect(str_contains($request('/?site=local', $password)->getContent(), 'Comprobación HTTPS a través del proxy'),
        'The HTTPS check was not shown');
    expect(!str_contains($request('/?site=old-site', $password)->getContent(), 'Comprobación HTTPS a través del proxy'),
        'An outdated HTTPS check was shown as current');
    $db->exec('CREATE TABLE collection_metrics (site TEXT PRIMARY KEY, collected_at INTEGER, imported INTEGER, '
        .'duplicate INTEGER, ignored INTEGER, invalid INTEGER, pruned INTEGER, expired INTEGER)');
    $insert = $db->prepare('INSERT INTO collection_metrics VALUES (?, ?, ?, ?, ?, ?, ?, ?)');
    $insert->execute(['failed-site', $now - 4, 7, 2, 3, 1, 0, 4]);
    $insert->execute(['local', $now - 1, 9, 2, 3, 1, null, null]);
    $insert = $db = null;
    $failedWithMetrics = $request('/?site=failed-site', $password)->getContent();
    expect(str_contains($failedWithMetrics, 'Falló la última captura')
        && str_contains($failedWithMetrics, '<dt>Importados</dt><dd>7</dd>')
        && str_contains($failedWithMetrics, '<dt>Eventos omitidos por antigüedad</dt><dd>4</dd>'),
        'A failure hid or replaced metrics from the last successful capture');
    expect(!str_contains($request('/?site=local', $password)->getContent(), '<dt>Importados</dt>'),
        'The panel attributed metrics from an older capture to the latest one');

    $app['config']->set('panel.database', $file.'.missing');
    expect($request('/', $password)->getStatusCode() === 503, 'The missing database did not fail closed');
    expect(!file_exists($file.'.missing'), 'The panel created an event database');

    expect($request('/reglas')->getStatusCode() === 401, 'Publication history was visible without credentials');
    expect($request('/reglas', $password, '192.0.2.10')->getStatusCode() === 403, 'Publication history accepted an external client');
    $app['config']->set('panel.publish_state', $state);
    expect(str_contains($request('/reglas', $password)->getContent(), 'aún no está disponible'), 'Missing publisher state was not handled');
    mkdir($state, 0700);
    foreach (['v0-base', 'v2-confirmed', 'v3-failed', 'v3-pending'] as $name) {
        mkdir($state.'/'.$name, 0700);
    }
    $rules = [
        ['id' => 'live', 'path' => '/live-rule', 'ip' => '::1', 'except_ips' => ['::/128'], 'expires_at' => $now + 600],
        ['id' => 'expired', 'path' => '/expired-rule', 'ip' => '127.0.0.1', 'except_ips' => [], 'expires_at' => $now - 600],
    ];
    file_put_contents($state.'/v0-base/proposal.json', 'null');
    file_put_contents($state.'/v2-confirmed/proposal.json', json_encode([
        'base_version' => 1, 'author' => 'operator', 'reason' => 'Restore <known> rules', 'rules' => $rules, 'rollback_to' => 0,
    ]));
    file_put_contents($state.'/v2-confirmed/caddy.json', 'internal-configuration-secret');
    foreach (['v3-failed', 'v3-pending'] as $name) {
        file_put_contents($state.'/'.$name.'/proposal.json', '{"base_version":2,"author":"operator","reason":"New test","rules":[]}');
    }
    file_put_contents($state.'/v3-failed/result', "rolled back\n");
    symlink('v2-confirmed', $state.'/current');
    symlink('v3-pending', $state.'/pending');

    $history = $request('/reglas', $password);
    expect($history->getStatusCode() === 200, 'Publication history did not render');
    expect($history->headers->hasCacheControlDirective('no-store'), 'Publication history allows caching');
    $html = $history->getContent();
    foreach (['Versión confirmada  · v2', '/live-rule', 'Vigente', '/expired-rule', 'Vencida', 'Restore &lt;known&gt; rules', 'Revertida', 'Pendiente', 'v0'] as $value) {
        expect(str_contains($html, $value), 'History omitted '.$value);
    }
    expect(!str_contains($html, 'internal-configuration-secret'), 'History exposed the internal Caddy configuration');

    $submit = static function (array $fields, ?string $origin, ?string $credential) use ($kernel) {
        $server = ['REMOTE_ADDR' => '127.0.0.1'];
        if ($origin !== null) {
            $server['HTTP_ORIGIN'] = $origin;
        }
        if ($credential !== null) {
            $server['HTTP_AUTHORIZATION'] = 'Basic '.base64_encode('lureproxy:'.$credential);
        }
        return $kernel->handle(Request::create('http://localhost/reglas/solicitudes', 'POST', $fields, server: $server));
    };
    $rules = [['id' => 'preview-rule', 'path' => '/admin-old', 'ip' => '::1',
        'except_ips' => [], 'expires_at' => time() + 3600]];
    $fields = ['operation' => 'publish', 'base_version' => '2', 'reason' => 'Review <new> ruleset',
        'rules' => json_encode($rules, JSON_THROW_ON_ERROR)];
    expect($submit($fields, 'http://localhost', null)->getStatusCode() === 401, 'Unauthenticated submission was accepted');
    expect($submit($fields, null, $password)->getStatusCode() === 403, 'Submission without an Origin was accepted');
    expect($submit($fields, 'https://example.invalid', $password)->getStatusCode() === 403, 'Cross-origin submission was accepted');
    expect($submit(array_replace($fields, ['base_version' => '1']), 'http://localhost', $password)->getStatusCode() === 409, 'A stale submission was accepted');
    expect($submit(array_replace($fields, ['rules' => '{"id":"bad"}']), 'http://localhost', $password)->getStatusCode() === 422, 'A malformed ruleset was accepted');
    expect(!file_exists($state.'/requests'), 'A rejected request created a queue');

    $new = $submit($fields, 'http://localhost', $password);
    expect($new->getStatusCode() === 303, 'The proposal was not queued');
    $location = $new->headers->get('Location');
    expect(preg_match('/solicitud=([a-f0-9]{32})$/', $location, $id) === 1, 'The proposal has no queue identifier');
    $queued = json_decode(file_get_contents($state.'/requests/'.$id[1].'.json'), true);
    expect($queued === ['proposal' => ['base_version' => 2, 'author' => 'lureproxy', 'reason' => $fields['reason'], 'rules' => $rules], 'rollback_to' => null], 'The queued proposal is incorrect');
    $saved = $request($location, $password)->getContent();
    expect(str_contains($saved, 'Solicitud guardada para revisión') && str_contains($saved, 'preview-rule'),
        'The queue detail did not show the saved rules');
    expect(str_contains($saved, 'Review &lt;new&gt; ruleset') && !str_contains($saved, 'Review <new> ruleset'),
        'The submission reason was not HTML-escaped');
    file_put_contents($state.'/v3-failed/proposal.json', json_encode(
        $queued['proposal'] + ['submission_id' => $id[1]], JSON_THROW_ON_ERROR
    ));
    $list = $request('/reglas', $password)->getContent();
    expect(str_contains($list, 'Solicitudes guardadas') && substr_count($list, 'href="/reglas?solicitud='.$id[1].'"') === 2
        && str_contains($list, 'Review &lt;new&gt; ruleset'), 'The queue and attempt history did not link to the saved proposal');
    $app['config']->set('panel.database', $file);
    $preview = $request($location.'&simular_sitio=local', $password);
    expect($preview->getStatusCode() === 200 && str_contains($preview->getContent(), '1 coincidencias de 2 accesos guardados.'), 'The simulation did not show the site totals');
    expect(str_contains($preview->getContent(), '<td>preview-rule</td><td>1</td><td>0</td>'), 'The simulation did not show the rule result');
    expect($request($location.'&simular_sitio=local')->getStatusCode() === 401, 'Simulation without credentials was accepted');
    $invalidSite = $request($location.'&simular_sitio%5B%5D=local', $password);
    expect(str_contains($invalidSite->getContent(), 'El sitio debe tener entre 1 y 64'), 'Simulation accepted an invalid site');

    $reversal = $submit(['operation' => 'rollback', 'base_version' => '2', 'reason' => 'Restore base', 'rollback_to' => '0'], 'http://localhost', $password);
    expect($reversal->getStatusCode() === 303, 'The reversal was not queued');
    preg_match('/solicitud=([a-f0-9]{32})$/', $reversal->headers->get('Location'), $id);
    $queued = json_decode(file_get_contents($state.'/requests/'.$id[1].'.json'), true);
    expect($queued === ['proposal' => ['base_version' => 2, 'author' => 'lureproxy', 'reason' => 'Restore base'], 'rollback_to' => 0], 'The queued rollback is incorrect');
    $rollbackPreview = $request($reversal->headers->get('Location').'&simular_sitio=local', $password);
    expect(str_contains($rollbackPreview->getContent(), 'Reversión desde v2 a v0')
        && !str_contains($rollbackPreview->getContent(), 'Simular propuesta'),
        'The rollback detail showed publication controls or omitted the target version');
    $linkedId = str_repeat('a', 32);
    symlink($state.'/v2-confirmed/proposal.json', $state.'/requests/'.$linkedId.'.json');
    $brokenId = str_repeat('b', 32);
    file_put_contents($state.'/requests/'.$brokenId.'.json', 'invalid JSON');
    $invalidQueue = $request('/reglas', $password)->getContent();
    expect(!str_contains($invalidQueue, $linkedId) && !str_contains($invalidQueue, $brokenId),
        'The panel followed a symbolic link or listed malformed queue data');
    $selectedQueue = $request('/reglas?solicitud='.$linkedId, $password)->getContent();
    expect(preg_match('/href="([^"]+)" lang="en"/', $selectedQueue, $ruleLink) === 1, 'Rules language link is missing');
    parse_str((string) parse_url(html_entity_decode($ruleLink[1]), PHP_URL_QUERY), $ruleQuery);
    expect(($ruleQuery['solicitud'] ?? null) === $linkedId && ($ruleQuery['lang'] ?? null) === 'en', 'Switching languages lost the selected request');
    expect(readlink($state.'/current') === 'v2-confirmed' && readlink($state.'/pending') === 'v3-pending', 'Queuing mutated publisher state');

    $db = new PDO('sqlite:'.$file);
    $insert = $db->prepare('INSERT INTO access_events VALUES (?, ?, ?, ?, ?, ?, ?, ?)');
    $insert->execute(['3', '2026-12-13T15:04:59.999999999Z', 'local', '::1', 'GET', '/admin-old', 200, null]);
    $insert->execute(['4', '2026-12-13T15:05:00.000000000Z', 'local', '::1', 'GET', '/admin-old', 403, 'test-rule']);
    $insert->execute(['5', '2026-12-13T15:00:00.000000000Z', 'other', '::1', 'GET', '/admin-old', 403, 'test-rule']);
    $insert->execute(['6', '2026-12-13T15:00:01.000000000Z', 'pilot', '::1', 'GET', '/limited', 429, 'pilot-rate']);
    $insert->execute(['7', '2026-12-13T15:00:02.000000000Z', 'pilot', '::1', 'GET', '/upstream', 429, null]);
    $insert = $db = null;

    $groupsUrl = '/?day=2026-12-13&window=5&ip=%3A%3A1&path=admin';
    $groups = $request($groupsUrl, $password)->getContent();
    expect(str_contains($groups, '3 grupos'), 'Grouping merged windows or sites');
    expect(preg_match('/2026-12-13 15:00<\/time><\/td>\s*<td>local<\/td>\s*<td class="mono">::1<\/td>\s*<td>2<\/td><td>1<\/td>/', $groups) === 1,
        'Boundary event or blocked count is incorrect');
    $blockedGroups = $request($groupsUrl.'&site=local&action=blocked', $password)->getContent();
    expect(str_contains($blockedGroups, '2 grupos') && !str_contains($blockedGroups, '<td>other</td>'), 'Filters did not limit the groups');
    expect($request('/?window=30', $password)->getStatusCode() === 400, 'An unsupported window was accepted');
    expect(str_contains($request('/?window=15', $password)->getContent(), 'name="day" value="'.gmdate('Y-m-d').'"'), 'Grouping did not default to the UTC day');

    $download = static function ($response): string {
        ob_start();
        try {
            $response->sendContent();
            return ob_get_contents();
        } finally {
            ob_end_clean();
        }
    };
    expect($request('/?export=json')->getStatusCode() === 401, 'An unauthenticated export was allowed');
    expect($request('/?export=csv', $password, '192.0.2.10')->getStatusCode() === 403, 'A remote export was allowed');
    expect($request('/?export=xml', $password)->getStatusCode() === 400, 'An unsupported export format was accepted');
    $limited = $request('/?site=pilot&action=blocked&export=json', $password);
    $limitedRows = json_decode($download($limited), true, flags: JSON_THROW_ON_ERROR);
    expect(array_column($limitedRows, 'path') === ['/limited'], 'Only proxy 429s should count as blocks');

    $groupExport = $request($groupsUrl.'&site=local&export=json', $password);
    expect($groupExport->headers->hasCacheControlDirective('no-store'), 'The export allows caching');
    expect(str_contains($groupExport->headers->get('Content-Disposition'), 'lureproxy-grupos.json'), 'The download filename is missing');
    $groupRows = json_decode($download($groupExport), true, flags: JSON_THROW_ON_ERROR);
    expect(count($groupRows) === 2 && $groupRows[0]['window_start'] === '2026-12-13T15:05:00Z'
        && $groupRows[1]['accesses'] === 2 && $groupRows[1]['window_minutes'] === 5, 'Grouped export did not preserve the same filters or windows');

    $db = new PDO('sqlite:'.$file);
    $insert = $db->prepare('INSERT INTO access_events VALUES (?, ?, ?, ?, ?, ?, ?, ?)');
    for ($index = 0; $index < 105; $index++) {
        $insert->execute(['export-'.$index, '2026-12-13T15:00:00.000000000Z', '-local',
            '192.0.2.10', 'GET', '/test,"value"', 403, '-rule']);
        $insert->execute(['group-'.$index, '2026-12-13T15:00:00.000000000Z', 'groups',
            '192.0.2.'.($index + 1), 'GET', '/group', 200, null]);
    }
    $insert = $db = null;
    $firstPage = $request('/?site=-local', $password)->getContent();
    $secondPage = $request('/?site=-local&page=2', $password)->getContent();
    expect(str_contains($firstPage, '100 accesos') && str_contains($firstPage, 'Siguiente'), 'The first page is missing results or navigation');
    expect(str_contains($secondPage, '5 accesos') && str_contains($secondPage, 'Anterior')
        && !str_contains($secondPage, 'Siguiente') && str_contains($secondPage, 'site=-local'), 'The second page did not preserve filters or boundaries');
    expect(count(json_decode($download($request('/?site=-local&page=2&export=json', $password)), true, flags: JSON_THROW_ON_ERROR)) === 105,
        'Export incorrectly respected the page limit');
    $groupPage = $request('/?day=2026-12-13&site=groups&window=5&page=2', $password)->getContent();
    expect(str_contains($groupPage, '5 grupos') && str_contains($groupPage, 'Anterior')
        && !str_contains($groupPage, 'Siguiente') && str_contains($groupPage, 'window=5'), 'Grouped pagination failed');
    $csv = $download($request('/?site=-local&export=csv', $password));
    $csvRows = explode("\r\n", rtrim($csv, "\r\n"));
    expect(count($csvRows) === 106, 'CSV omitted rows beyond the panel display limit');
    $cells = str_getcsv($csvRows[1], escape: '');
    expect($cells[1] === "'-local" && $cells[4] === '/test,"value"' && $cells[6] === "'-rule",
        'CSV did not neutralize formulas or preserve quoting');

    $db = new PDO('sqlite:'.$file);
    $db->exec("WITH RECURSIVE fixture(n) AS (
        SELECT 1 UNION ALL SELECT n + 1 FROM fixture WHERE n < 10001
    )
    INSERT INTO access_events
    SELECT printf('limited-%05d', n), '2026-12-13T15:00:00.000000000Z', 'limited',
           printf('2001:db8::%04x', n), 'GET', printf('/row/%d', n), 200, NULL
    FROM fixture");
    foreach ([
        ['/row/1000', 3, false, '/row/10001'],
        ['/row', 10000, true, '/row/10001'],
    ] as [$path, $expectedCount, $truncated, $firstPath]) {
        $url = '/?site=limited&path='.rawurlencode($path).'&page=2';
        $csvExport = $request($url.'&export=csv', $password);
        $jsonExport = $request($url.'&export=json', $password);
        foreach ([$csvExport, $jsonExport] as $exportResponse) {
            expect($exportResponse->getStatusCode() === 200, 'Bounded export failed');
            $headers = $exportResponse->headers;
            expect($headers->hasCacheControlDirective('no-store')
                && $headers->get('X-Content-Type-Options') === 'nosniff'
                && $headers->get('Referrer-Policy') === 'no-referrer'
                && str_contains((string) $headers->get('Content-Security-Policy'), "frame-ancestors 'none'"),
                'Bounded export lost panel security headers');
            expect($exportResponse->headers->get('X-LureProxy-Truncated') === ($truncated ? '1' : null),
                'Export truncation was reported incorrectly');
        }
        $rows = json_decode($download($jsonExport), true, flags: JSON_THROW_ON_ERROR);
        $csvRows = explode("\r\n", rtrim($download($csvExport), "\r\n"));
        expect(array_shift($csvRows) === 'occurred_at,site,client_ip,method,path,status,rule_id',
            'Bounded CSV header is incorrect');
        expect(count($rows) === $expectedCount && count($csvRows) === $expectedCount,
            'Bounded exports returned the wrong number of rows');
        expect($rows[0]['path'] === $firstPath, 'Bounded export did not preserve event order');
        foreach ($csvRows as $index => $csvRow) {
            $cells = str_getcsv($csvRow, escape: '');
            expect(count($cells) === 7 && $cells[4] === $rows[$index]['path'],
                'Bounded CSV fields did not match JSON');
        }
    }
    $db->exec("DELETE FROM access_events WHERE event_key = 'limited-00001'");
    foreach (['csv', 'json'] as $format) {
        $exact = $request('/?site=limited&export='.$format, $password);
        expect(!$exact->headers->has('X-LureProxy-Truncated'), 'Exactly 10,000 rows were marked as truncated');
    }

    $db->exec("WITH RECURSIVE fixture(n) AS (
        SELECT 0 UNION ALL SELECT n + 1 FROM fixture WHERE n < 50000
    )
    INSERT INTO access_events
    SELECT 'input-' || n, CASE WHEN n = 0 THEN '2026-12-13T14:59:59.000000000Z'
                              ELSE '2026-12-13T15:00:00.000000000Z' END,
           'input', '192.0.2.1', 'GET', '/group', 403, 'test-rule'
    FROM fixture");
    $db = null;
    $inputUrl = '/?day=2026-12-13&site=input&window=5';
    expect(str_contains($request($inputUrl, $password)->getContent(), 'Los recuentos pueden estar incompletos'),
        'The Spanish view did not report the grouping input limit');
    expect(str_contains($request($inputUrl.'&page=2', $password, language: 'en')->getContent(), 'Counts may be incomplete'),
        'An empty grouped page did not report the input limit in English');
    $limitedGroup = $request($inputUrl.'&export=json', $password);
    $rows = json_decode($download($limitedGroup), true, flags: JSON_THROW_ON_ERROR);
    expect($limitedGroup->headers->get('X-LureProxy-Truncated') === '1'
        && $rows === [[
            'site' => 'input', 'client_ip' => '192.0.2.1', 'window_start' => '2026-12-13T15:00:00Z',
            'accesses' => 50000, 'blocks' => 50000, 'window_minutes' => 5,
        ]], 'Grouped JSON did not report or enforce the input limit');
    $limitedGroupCsv = $request($inputUrl.'&export=csv', $password);
    expect($limitedGroupCsv->headers->get('X-LureProxy-Truncated') === '1'
        && $download($limitedGroupCsv) === "site,client_ip,window_start,accesses,blocks,window_minutes\r\n"
            ."input,192.0.2.1,2026-12-13T15:00:00Z,50000,50000,5\r\n",
        'Grouped CSV did not report the input limit or preserve its columns');

    $emptyExport = $request('/?site=missing&export=json', $password);
    expect(trim($download($emptyExport)) === '[]', 'An empty JSON export did not return an array');
    echo "Panel tests passed.\n";
} finally {
    unlink($file);
    if (is_dir($state)) {
        foreach (new FilesystemIterator($state) as $entry) {
            if ($entry->isLink() || !$entry->isDir()) {
                unlink($entry->getPathname());
                continue;
            }
            foreach (new FilesystemIterator($entry->getPathname()) as $artifact) {
                unlink($artifact->getPathname());
            }
            rmdir($entry->getPathname());
        }
        rmdir($state);
    }
}
