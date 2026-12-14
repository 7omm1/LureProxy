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
        @if ($submission)
            <p class="submission">Solicitud guardada para revisión. Identificador <code>{{ $submission['id'] }}</code></p>
            <section class="results" aria-labelledby="submission-title">
                <h2 class="summary" id="submission-title">Detalle de la solicitud</h2>
                <p class="empty">
                    @if ($submission['rollback_to'] === null)
                        Publicación desde v{{ $submission['base_version'] }}
                    @else
                        Reversión desde v{{ $submission['base_version'] }} a v{{ $submission['rollback_to'] }}
                    @endif
                    · {{ $submission['author'] }} · {{ $submission['reason'] }}
                </p>
                @if ($submission['rollback_to'] === null)
                    <details>
                        <summary class="summary">Conjunto de reglas propuesto</summary>
                        <pre class="empty table-scroll">{{ json_encode($submission['rules'], JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) }}</pre>
                    </details>
                @endif
            </section>
        @endif
        @if ($submission && $submission['rollback_to'] === null)
            <section class="results" aria-labelledby="simulation-title">
                <h2 class="summary" id="simulation-title">Simular propuesta</h2>
                <form class="proposal-form" action="/reglas" method="get">
                    <input type="hidden" name="solicitud" value="{{ $submission['id'] }}">
                    <label>Sitio de los eventos
                        <input name="simular_sitio" value="{{ $simulationSite }}" pattern="[a-zA-Z0-9_\-]{1,64}" maxlength="64" required>
                    </label>
                    <button type="submit">Simular</button>
                </form>
                @if (isset($simulation['error']))
                    <p class="empty" role="alert">{{ $simulation['error'] }}</p>
                @elseif ($simulation)
                    <p class="empty" role="status">{{ $simulation['totals']['matched'] }} coincidencias de {{ $simulation['totals']['events'] }} accesos guardados. {{ $simulation['totals']['previously_successful'] }} de las coincidencias tuvieron respuesta HTTP 2xx o 3xx.</p>
                    @if ($simulation['rules'])
                        <div class="table-scroll" tabindex="0" role="region" aria-label="Coincidencias por regla">
                            <table>
                                <thead><tr><th scope="col">Regla</th><th scope="col">Coincidencias</th><th scope="col">Respuestas 2xx o 3xx</th></tr></thead>
                                <tbody>
                                    @foreach ($simulation['rules'] as $id => $counts)
                                        <tr><td>{{ $id }}</td><td>{{ $counts['matched'] }}</td><td>{{ $counts['previously_successful'] }}</td></tr>
                                    @endforeach
                                </tbody>
                            </table>
                        </div>
                    @endif
                @endif
            </section>
        @endif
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
        @if ($available)
            <details class="results">
                <summary class="summary">Enviar una propuesta de reglas</summary>
                <form class="proposal-form" action="/reglas/solicitudes" method="post">
                    <input type="hidden" name="operation" value="publish">
                    <input type="hidden" name="base_version" value="{{ $confirmed['version'] ?? 0 }}">
                    <label>Motivo<input name="reason" maxlength="512" required></label>
                    <label>Conjunto completo de reglas (JSON)
                        <textarea name="rules" rows="7" required aria-describedby="rules-format"></textarea>
                    </label>
                    <p id="rules-format">Cada regla incluye <code>id</code>, <code>path</code>, <code>ip</code>, <code>except_ips</code> y <code>expires_at</code> en segundos Unix.</p>
                    <button type="submit">Enviar propuesta</button>
                </form>
            </details>
            @if ($confirmed)
                <details class="results">
                    <summary class="summary">Solicitar una reversión</summary>
                    <form class="proposal-form" action="/reglas/solicitudes" method="post">
                        <input type="hidden" name="operation" value="rollback">
                        <input type="hidden" name="base_version" value="{{ $confirmed['version'] }}">
                        <label>Versión a restaurar<input type="number" name="rollback_to" min="0" max="{{ $confirmed['version'] }}" required></label>
                        <label>Motivo<input name="reason" maxlength="512" required></label>
                        <button type="submit">Enviar solicitud</button>
                    </form>
                </details>
            @endif
        @endif
        @if ($available)
            <section class="results" aria-labelledby="submissions-title">
                <h2 class="summary" id="submissions-title">Solicitudes guardadas</h2>
                @if (!$submissions)
                    <p class="empty">Aún no hay solicitudes guardadas.</p>
                @else
                    <div class="table-scroll" tabindex="0" role="region" aria-label="Solicitudes guardadas">
                        <table>
                            <thead><tr>
                                <th scope="col">Hora UTC</th><th scope="col">Operación</th><th scope="col">Versión de partida</th>
                                <th scope="col">Autor</th><th scope="col">Motivo</th><th scope="col">Solicitud</th>
                            </tr></thead>
                            <tbody>
                                @foreach ($submissions as $entry)
                                    <tr>
                                        <td><time datetime="{{ gmdate('c', $entry['created']) }}">{{ gmdate('Y-m-d H:i:s', $entry['created']) }}</time></td>
                                        <td>{{ $entry['rollback_to'] === null ? 'Publicación' : 'Reversión a v'.$entry['rollback_to'] }}</td>
                                        <td>v{{ $entry['base_version'] }}</td><td>{{ $entry['author'] }}</td>
                                        <td class="path">{{ $entry['reason'] }}</td>
                                        <td><a class="mono" href="/reglas?solicitud={{ $entry['id'] }}">{{ $entry['id'] }}</a></td>
                                    </tr>
                                @endforeach
                            </tbody>
                        </table>
                    </div>
                @endif
            </section>
        @endif
        <section class="results" aria-labelledby="history-title">
            <h2 class="summary" id="history-title">Intentos recientes</h2>
            @if (!$attempts)
                <p class="empty">Aún no hay intentos de publicación registrados.</p>
            @else
                <div class="table-scroll" tabindex="0" role="region" aria-label="Historial de publicación">
                    <table>
                        <thead><tr>
                            <th scope="col">Hora UTC</th><th scope="col">Versión</th><th scope="col">Resultado</th>
                            <th scope="col">Autor</th><th scope="col">Motivo</th><th scope="col">Origen de reversión</th><th scope="col">Solicitud</th>
                        </tr></thead>
                        <tbody>
                            @foreach ($attempts as $attempt)
                                <tr>
                                    <td><time datetime="{{ gmdate('c', $attempt['created']) }}">{{ gmdate('Y-m-d H:i:s', $attempt['created']) }}</time></td>
                                    <td>v{{ $attempt['version'] }}</td><td>{{ $attempt['status'] }}</td>
                                    <td>{{ $attempt['proposal']['author'] ?? '—' }}</td><td class="path">{{ $attempt['proposal']['reason'] ?? '—' }}</td>
                                    <td>{{ isset($attempt['proposal']['rollback_to']) ? 'v'.$attempt['proposal']['rollback_to'] : '—' }}</td>
                                    @php($submissionId = $attempt['proposal']['submission_id'] ?? null)
                                    <td>
                                        @if (is_string($submissionId) && preg_match('/\A[a-f0-9]{32}\z/', $submissionId))
                                            <a class="mono" href="/reglas?solicitud={{ $submissionId }}">{{ $submissionId }}</a>
                                        @else
                                            —
                                        @endif
                                    </td>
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
