<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Access · LureProxy</title>
    <link rel="stylesheet" href="/panel.css">
</head>
<body>
    @include('panel-header')
    <main class="shell">
        <h1>Recent access</h1>
        <section class="services" aria-labelledby="services-title">
            <h2 id="services-title">Service status</h2>
            @forelse ($services as $sample)
                <div class="service-sample">
                    <h3>{{ $sample['site'] }}</h3>
                    <dl>
                        <div><dt>Caddy</dt><dd>{{ match ($sample['proxy_running']) { 1 => 'Running', 0 => 'Stopped', default => 'Unknown' } }}</dd></div>
                        <div><dt>Origin</dt><dd>{{ match ($sample['origin_running']) { 1 => 'Running', 0 => 'Stopped', default => 'Unknown' } }}</dd></div>
                        @isset($sample['http_ok'])
                            <div><dt>HTTPS check through proxy</dt><dd>{{ $sample['http_ok'] ? 'HTTP 200' : 'Failed' }}</dd></div>
                        @endisset
                        @isset($sample['min_free_mib'])
                            <div><dt>Database filesystem free</dt><dd @class(['warning' => $sample['database_free_bytes'] === null || $sample['database_free_bytes'] < $sample['min_free_mib'] * 1048576])>{{ $sample['database_free_bytes'] === null ? 'Unknown' : intdiv($sample['database_free_bytes'], 1048576).' MiB' }}</dd></div>
                            <div><dt>Temporary filesystem free</dt><dd @class(['warning' => $sample['temporary_free_bytes'] === null || $sample['temporary_free_bytes'] < $sample['min_free_mib'] * 1048576])>{{ $sample['temporary_free_bytes'] === null ? 'Unknown' : intdiv($sample['temporary_free_bytes'], 1048576).' MiB' }}</dd></div>
                            <div><dt>Free space warning threshold</dt><dd>{{ $sample['min_free_mib'] }} MiB</dd></div>
                        @endisset
                        <div><dt>Collector</dt><dd @class(['warning' => $sample['collector_warning']])>{{ $sample['collector'] }}</dd></div>
                        <div><dt>Last observation (UTC)</dt><dd><time datetime="{{ gmdate('c', $sample['observed_at']) }}">{{ gmdate('Y-m-d H:i:s', $sample['observed_at']) }}</time></dd></div>
                        @if ($sample['last_success'] !== null && $sample['last_success'] !== $sample['observed_at'])
                            <div><dt>Last successful collection (UTC)</dt><dd><time datetime="{{ gmdate('c', $sample['last_success']) }}">{{ gmdate('Y-m-d H:i:s', $sample['last_success']) }}</time></dd></div>
                        @endif
                    </dl>
                    @isset($sample['imported'])
                        <dl aria-label="Last successful collection results">
                            <div><dt>Imported</dt><dd>{{ $sample['imported'] }}</dd></div>
                            <div><dt>Duplicates</dt><dd>{{ $sample['duplicate'] }}</dd></div>
                            <div><dt>Ignored lines</dt><dd>{{ $sample['ignored'] }}</dd></div>
                            <div><dt>Invalid lines</dt><dd>{{ $sample['invalid'] }}</dd></div>
                            @isset($sample['pruned'])
                                <div><dt>Events deleted by retention</dt><dd>{{ $sample['pruned'] }}</dd></div>
                                <div><dt>Expired events skipped</dt><dd>{{ $sample['expired'] }}</dd></div>
                            @endisset
                        </dl>
                    @endisset
                </div>
            @empty
                <p class="empty-status">No collector observations for this view yet.</p>
            @endforelse
        </section>
        <form class="filters" action="/" method="get">
            <label>Day (UTC)<input type="date" name="day" value="{{ $filters['day'] }}"></label>
            <label>Site<input type="text" name="site" value="{{ $filters['site'] }}" maxlength="64"></label>
            <label>Path contains<input type="text" name="path" value="{{ $filters['path'] }}" maxlength="512"></label>
            <label>Connection IP<input type="text" name="ip" value="{{ $filters['ip'] }}" maxlength="64"></label>
            <label>Rule<input type="text" name="rule" value="{{ $filters['rule'] }}" maxlength="64"></label>
            <label>Action
                <select name="action">
                    <option value="" @selected($filters['action'] === '')>All</option>
                    <option value="blocked" @selected($filters['action'] === 'blocked')>Blocked</option>
                    <option value="other" @selected($filters['action'] === 'other')>Other access</option>
                </select>
            </label>
            <label>Group by IP and window (UTC)
                <select name="window">
                    <option value="" @selected($filters['window'] === '')>No grouping</option>
                    @foreach ([5, 15, 60] as $minutes)
                        <option value="{{ $minutes }}" @selected($filters['window'] === (string) $minutes)>{{ $minutes }} minutes</option>
                    @endforeach
                </select>
            </label>
            <div class="actions"><button type="submit">Filter</button><a href="/">Clear</a></div>
        </form>
        <p class="actions">
            <a href="/?{{ http_build_query($filters + ['export' => 'csv']) }}">Download CSV</a>
            <a href="/?{{ http_build_query($filters + ['export' => 'json']) }}">Download JSON</a>
        </p>
        <p>Downloads include up to {{ number_format($exportLimit) }} matching rows. Narrow the filters if you need a complete export of a larger result.</p>
        @if ($window)
            <section class="results" aria-label="Grouped access">
                @if ($groupLimited)
                    <p class="summary" role="status">Grouping reached the limit of {{ number_format($groupInputLimit) }} matching events. Counts may be incomplete. Narrow the filters by site, IP or path.</p>
                @endif
                <p class="summary">{{ count($events) }} groups</p>
                @if ($events)
                    <div class="table-scroll" tabindex="0" role="region" aria-label="Grouped access table">
                        <table>
                            <thead><tr>
                                <th scope="col">Window start (UTC)</th><th scope="col">Site</th><th scope="col">Connection IP</th>
                                <th scope="col">Access</th><th scope="col">Blocked</th>
                            </tr></thead>
                            <tbody>
                                @foreach ($events as $group)
                                    <tr>
                                        <td><time datetime="{{ gmdate('c', $group['window_start']) }}">{{ gmdate('Y-m-d H:i', $group['window_start']) }}</time></td>
                                        <td>{{ $group['site'] }}</td>
                                        <td class="mono">{{ $group['client_ip'] }}</td>
                                        <td>{{ $group['accesses'] }}</td><td>{{ $group['blocks'] }}</td>
                                    </tr>
                                @endforeach
                            </tbody>
                        </table>
                    </div>
                @else
                    <p class="empty">No access events match these filters.</p>
                @endif
            </section>
        @else
        <section class="results" aria-label="Access results">
            <p class="summary">{{ count($events) }} access events</p>
            @if ($events)
                <div class="table-scroll" tabindex="0" role="region" aria-label="Access table">
                    <table>
                        <thead><tr>
                            <th scope="col">UTC time</th><th scope="col">Site</th><th scope="col">Connection IP</th>
                            <th scope="col">Method</th><th scope="col">Path</th><th scope="col">Status</th><th scope="col">Rule</th>
                        </tr></thead>
                        <tbody>
                        @foreach ($events as $event)
                            <tr>
                                <td><time datetime="{{ $event['occurred_at'] }}">{{ str_replace('T', ' ', substr($event['occurred_at'], 0, 23)) }}</time></td>
                                <td>{{ $event['site'] }}</td>
                                <td class="mono">{{ $event['client_ip'] }}</td>
                                <td class="mono">{{ $event['method'] }}</td>
                                <td class="path mono">{{ $event['path'] }}</td>
                                <td><span @class(['status', 'level' => $event['status'] >= 400])>{{ $event['status'] }}</span></td>
                                <td>{{ $event['rule_id'] ?? '—' }}</td>
                            </tr>
                        @endforeach
                        </tbody>
                    </table>
                </div>
            @else
                <p class="empty">No access events match these filters.</p>
            @endif
        </section>
        @endif
        <nav class="actions" aria-label="Results pages">
            @if ($page > 1)
                <a href="/?{{ http_build_query($filters + ['page' => $page - 1]) }}">Previous</a>
            @endif
            <span>Page {{ $page }}</span>
            @if ($limited && $page < 999999)
                <a href="/?{{ http_build_query($filters + ['page' => $page + 1]) }}">Next</a>
            @endif
        </nav>
    </main>
</body>
</html>
