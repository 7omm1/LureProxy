<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Rules · LureProxy</title>
    <link rel="stylesheet" href="/panel.css">
</head>
<body>
    @include('panel-header')
    <main class="shell">
        <h1>Blocking rules</h1>
        @if ($submission)
            <p class="submission">Request saved for review. Identifier <code>{{ $submission['id'] }}</code></p>
            <section class="results" aria-labelledby="submission-title">
                <h2 class="summary" id="submission-title">Request details</h2>
                <p class="empty">
                    @if ($submission['rollback_to'] === null)
                        Publication from v{{ $submission['base_version'] }}
                    @else
                        Rollback from v{{ $submission['base_version'] }} to v{{ $submission['rollback_to'] }}
                    @endif
                    · {{ $submission['author'] }} · {{ $submission['reason'] }}
                </p>
                @if ($submission['rollback_to'] === null)
                    <details>
                        <summary class="summary">Proposed rule set</summary>
                        <pre class="empty table-scroll">{{ json_encode($submission['rules'], JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) }}</pre>
                    </details>
                @endif
            </section>
        @endif
        @if ($submission && $submission['rollback_to'] === null)
            <section class="results" aria-labelledby="simulation-title">
                <h2 class="summary" id="simulation-title">Simulate proposal</h2>
                <form class="proposal-form" action="/reglas" method="get">
                    <input type="hidden" name="solicitud" value="{{ $submission['id'] }}">
                    <label>Event site
                        <input name="simular_sitio" value="{{ $simulationSite }}" pattern="[a-zA-Z0-9_\-]{1,64}" maxlength="64" required>
                    </label>
                    <button type="submit">Simulate</button>
                </form>
                @if (isset($simulation['error']))
                    <p class="empty" role="alert">{{ $simulation['error'] }}</p>
                @elseif ($simulation)
                    <p class="empty" role="status">{{ $simulation['totals']['matched'] }} matches out of {{ $simulation['totals']['events'] }} stored access events. {{ $simulation['totals']['previously_successful'] }} matches had an HTTP 2xx or 3xx response.</p>
                    @if ($simulation['rules'])
                        <div class="table-scroll" tabindex="0" role="region" aria-label="Matches by rule">
                            <table>
                                <thead><tr><th scope="col">Rule</th><th scope="col">Matches</th><th scope="col">2xx or 3xx responses</th></tr></thead>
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
            <h2 class="summary" id="confirmed-title">Confirmed version @if ($confirmed) · v{{ $confirmed['version'] }} @endif</h2>
            @if (!$available)
                <p class="empty">Publisher state is not available yet. Start the panel with <code>LUREPROXY_PUBLISH_STATE</code>.</p>
            @elseif (!$confirmed)
                <p class="empty">There is no confirmed version yet.</p>
            @elseif (!$confirmed['proposal']['rules'])
                <p class="empty">This version has no rules.</p>
            @else
                <div class="table-scroll" tabindex="0" role="region" aria-label="Confirmed version rules">
                    <table>
                        <thead><tr>
                            <th scope="col">Rule</th><th scope="col">Path</th><th scope="col">Connection IP</th>
                            <th scope="col">Exceptions</th><th scope="col">Expires (UTC)</th><th scope="col">Validity</th>
                        </tr></thead>
                        <tbody>
                            @foreach ($confirmed['proposal']['rules'] as $rule)
                                <tr>
                                    <td>{{ $rule['id'] }}</td><td class="path mono">{{ $rule['path'] }}</td>
                                    <td class="mono">{{ $rule['ip'] }}</td>
                                    <td class="path mono">{{ implode(', ', $rule['except_ips']) ?: '—' }}</td>
                                    <td><time datetime="{{ gmdate('c', $rule['expires_at']) }}">{{ gmdate('Y-m-d H:i:s', $rule['expires_at']) }}</time></td>
                                    <td>{{ $rule['expires_at'] > $now ? 'Active' : 'Expired' }}</td>
                                </tr>
                            @endforeach
                        </tbody>
                    </table>
                </div>
            @endif
        </section>
        @if ($available)
            <details class="results">
                <summary class="summary">Submit a rule proposal</summary>
                <form class="proposal-form" action="/reglas/solicitudes" method="post">
                    <input type="hidden" name="operation" value="publish">
                    <input type="hidden" name="base_version" value="{{ $confirmed['version'] ?? 0 }}">
                    <label>Reason<input name="reason" maxlength="512" required></label>
                    <label>Complete rule set (JSON)
                        <textarea name="rules" rows="7" required aria-describedby="rules-format"></textarea>
                    </label>
                    <p id="rules-format">Each rule includes <code>id</code>, <code>path</code>, <code>ip</code>, <code>except_ips</code> and <code>expires_at</code> in Unix seconds.</p>
                    <button type="submit">Submit proposal</button>
                </form>
            </details>
            @if ($confirmed)
                <details class="results">
                    <summary class="summary">Request a rollback</summary>
                    <form class="proposal-form" action="/reglas/solicitudes" method="post">
                        <input type="hidden" name="operation" value="rollback">
                        <input type="hidden" name="base_version" value="{{ $confirmed['version'] }}">
                        <label>Version to restore<input type="number" name="rollback_to" min="0" max="{{ $confirmed['version'] }}" required></label>
                        <label>Reason<input name="reason" maxlength="512" required></label>
                        <button type="submit">Submit request</button>
                    </form>
                </details>
            @endif
        @endif
        @if ($available)
            <section class="results" aria-labelledby="submissions-title">
                <h2 class="summary" id="submissions-title">Saved requests</h2>
                @if (!$submissions)
                    <p class="empty">No saved requests yet.</p>
                @else
                    <div class="table-scroll" tabindex="0" role="region" aria-label="Saved requests">
                        <table>
                            <thead><tr>
                                <th scope="col">UTC time</th><th scope="col">Operation</th><th scope="col">Base version</th>
                                <th scope="col">Author</th><th scope="col">Reason</th><th scope="col">Request</th>
                            </tr></thead>
                            <tbody>
                                @foreach ($submissions as $entry)
                                    <tr>
                                        <td><time datetime="{{ gmdate('c', $entry['created']) }}">{{ gmdate('Y-m-d H:i:s', $entry['created']) }}</time></td>
                                        <td>{{ $entry['rollback_to'] === null ? 'Publication' : 'Rollback to v'.$entry['rollback_to'] }}</td>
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
            <h2 class="summary" id="history-title">Recent attempts</h2>
            @if (!$attempts)
                <p class="empty">No publication attempts recorded yet.</p>
            @else
                <div class="table-scroll" tabindex="0" role="region" aria-label="Publication history">
                    <table>
                        <thead><tr>
                            <th scope="col">UTC time</th><th scope="col">Version</th><th scope="col">Result</th>
                            <th scope="col">Author</th><th scope="col">Reason</th><th scope="col">Rollback source</th><th scope="col">Request</th>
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
