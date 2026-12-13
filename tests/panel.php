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
    $request = static function (string $url, ?string $credential = null, string $address = '127.0.0.1') use ($kernel) {
        $server = ['REMOTE_ADDR' => $address];
        if ($credential !== null) {
            $server['HTTP_AUTHORIZATION'] = 'Basic '.base64_encode('lureproxy:'.$credential);
        }
        return $kernel->handle(Request::create($url, 'GET', server: $server));
    };

    expect($request('/')->getStatusCode() === 401, 'Missing credentials were accepted');
    expect($request('/', 'incorrect')->getStatusCode() === 401, 'Invalid credentials were accepted');
    expect($request('http://example.invalid/', $password)->getStatusCode() === 403, 'An external host was accepted');
    expect($request('/', $password, '192.0.2.10')->getStatusCode() === 403, 'An external client was accepted');
    expect($request('/?day=2026-02-31', $password)->getStatusCode() === 400, 'An invalid date was accepted');
    expect($request('/?path%5B%5D=one', $password)->getStatusCode() === 400, 'An array filter was accepted');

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

    $app['config']->set('panel.database', $file.'.missing');
    expect($request('/', $password)->getStatusCode() === 503, 'The missing database did not fail closed');
    expect(!file_exists($file.'.missing'), 'The panel created an event database');
    echo "Panel tests passed.\n";
} finally {
    unlink($file);
}
