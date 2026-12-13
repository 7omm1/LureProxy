<!doctype html>
<html lang="es">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Reglas · LureProxy</title>
    <link rel="stylesheet" href="/panel.css">
</head>
<body>
    @include('panel-header')
    <main class="shell">
        <h1>Reglas de bloqueo</h1>
        <section class="results" aria-labelledby="confirmed-title">
            <h2 class="summary" id="confirmed-title">Versión confirmada @if ($confirmed) · v{{ $confirmed['version'] }} @endif</h2>
            @if (!$available)
                <p class="empty">El estado del publicador aún no está disponible. Inicia el panel con <code>LUREPROXY_PUBLISH_STATE</code>.</p>
            @elseif (!$confirmed)
                <p class="empty">Aún no hay una versión confirmada.</p>
            @elseif (!$confirmed['proposal']['rules'])
                <p class="empty">Esta versión no contiene reglas.</p>
            @else
                <div class="table-scroll" tabindex="0" role="region" aria-label="Reglas de la versión confirmada">
                    <table>
                        <thead><tr>
                            <th scope="col">Regla</th><th scope="col">Ruta</th><th scope="col">IP de conexión</th>
                            <th scope="col">Excepciones</th><th scope="col">Vence (UTC)</th><th scope="col">Vigencia</th>
                        </tr></thead>
                        <tbody>
                            @foreach ($confirmed['proposal']['rules'] as $rule)
                                <tr>
                                    <td>{{ $rule['id'] }}</td><td class="path mono">{{ $rule['path'] }}</td>
                                    <td class="mono">{{ $rule['ip'] }}</td>
                                    <td class="path mono">{{ implode(', ', $rule['except_ips']) ?: '—' }}</td>
                                    <td><time datetime="{{ gmdate('c', $rule['expires_at']) }}">{{ gmdate('Y-m-d H:i:s', $rule['expires_at']) }}</time></td>
                                    <td>{{ $rule['expires_at'] > $now ? 'Vigente' : 'Vencida' }}</td>
                                </tr>
                            @endforeach
                        </tbody>
                    </table>
                </div>
            @endif
        </section>
        <section class="results" aria-labelledby="history-title">
            <h2 class="summary" id="history-title">Intentos recientes</h2>
            @if (!$attempts)
                <p class="empty">Aún no hay intentos de publicación registrados.</p>
            @else
                <div class="table-scroll" tabindex="0" role="region" aria-label="Historial de publicación">
                    <table>
                        <thead><tr>
                            <th scope="col">Hora UTC</th><th scope="col">Versión</th><th scope="col">Resultado</th>
                            <th scope="col">Autor</th><th scope="col">Motivo</th><th scope="col">Origen de reversión</th>
                        </tr></thead>
                        <tbody>
                            @foreach ($attempts as $attempt)
                                <tr>
                                    <td><time datetime="{{ gmdate('c', $attempt['created']) }}">{{ gmdate('Y-m-d H:i:s', $attempt['created']) }}</time></td>
                                    <td>v{{ $attempt['version'] }}</td><td>{{ $attempt['status'] }}</td>
                                    <td>{{ $attempt['proposal']['author'] ?? '—' }}</td><td class="path">{{ $attempt['proposal']['reason'] ?? '—' }}</td>
                                    <td>{{ isset($attempt['proposal']['rollback_to']) ? 'v'.$attempt['proposal']['rollback_to'] : '—' }}</td>
                                </tr>
                            @endforeach
                        </tbody>
                    </table>
                </div>
            @endif
        </section>
    </main>
</body>
</html>
