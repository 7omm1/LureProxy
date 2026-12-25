<!doctype html>
<html lang="es">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Accesos · LureProxy</title>
    <link rel="stylesheet" href="/panel.css">
</head>
<body>
    @include('panel-header')
    <main class="shell">
        <h1>Accesos recientes</h1>
        <section class="services" aria-labelledby="services-title">
            <h2 id="services-title">Estado de los servicios</h2>
            @forelse ($services as $sample)
                <div class="service-sample">
                    <h3>{{ $sample['site'] }}</h3>
                    <dl>
                        <div><dt>Caddy</dt><dd>{{ match ($sample['proxy_running']) { 1 => 'En ejecución', 0 => 'Detenido', default => 'Desconocido' } }}</dd></div>
                        <div><dt>Origen</dt><dd>{{ match ($sample['origin_running']) { 1 => 'En ejecución', 0 => 'Detenido', default => 'Desconocido' } }}</dd></div>
                        @isset($sample['http_ok'])
                            <div><dt>Comprobación HTTPS a través del proxy</dt><dd>{{ $sample['http_ok'] ? 'HTTP 200' : 'Fallida' }}</dd></div>
                        @endisset
                        @isset($sample['min_free_mib'])
                            <div><dt>Espacio libre de la base de datos</dt><dd @class(['warning' => $sample['database_free_bytes'] === null || $sample['database_free_bytes'] < $sample['min_free_mib'] * 1048576])>{{ $sample['database_free_bytes'] === null ? 'Desconocido' : intdiv($sample['database_free_bytes'], 1048576).' MiB' }}</dd></div>
                            <div><dt>Espacio libre de archivos temporales</dt><dd @class(['warning' => $sample['temporary_free_bytes'] === null || $sample['temporary_free_bytes'] < $sample['min_free_mib'] * 1048576])>{{ $sample['temporary_free_bytes'] === null ? 'Desconocido' : intdiv($sample['temporary_free_bytes'], 1048576).' MiB' }}</dd></div>
                            <div><dt>Umbral de aviso de espacio libre</dt><dd>{{ $sample['min_free_mib'] }} MiB</dd></div>
                        @endisset
                        <div><dt>Recolector</dt><dd @class(['warning' => $sample['collector_warning']])>{{ $sample['collector'] }}</dd></div>
                        <div><dt>Última observación (UTC)</dt><dd><time datetime="{{ gmdate('c', $sample['observed_at']) }}">{{ gmdate('Y-m-d H:i:s', $sample['observed_at']) }}</time></dd></div>
                        @if ($sample['last_success'] !== null && $sample['last_success'] !== $sample['observed_at'])
                            <div><dt>Última captura correcta (UTC)</dt><dd><time datetime="{{ gmdate('c', $sample['last_success']) }}">{{ gmdate('Y-m-d H:i:s', $sample['last_success']) }}</time></dd></div>
                        @endif
                    </dl>
                    @isset($sample['imported'])
                        <dl aria-label="Resultados de la última captura correcta">
                            <div><dt>Importados</dt><dd>{{ $sample['imported'] }}</dd></div>
                            <div><dt>Duplicados</dt><dd>{{ $sample['duplicate'] }}</dd></div>
                            <div><dt>Líneas ignoradas</dt><dd>{{ $sample['ignored'] }}</dd></div>
                            <div><dt>Líneas inválidas</dt><dd>{{ $sample['invalid'] }}</dd></div>
                            @isset($sample['pruned'])
                                <div><dt>Eventos eliminados por retención</dt><dd>{{ $sample['pruned'] }}</dd></div>
                                <div><dt>Eventos omitidos por antigüedad</dt><dd>{{ $sample['expired'] }}</dd></div>
                            @endisset
                        </dl>
                    @endisset
                </div>
            @empty
                <p class="empty-status">Aún no hay observaciones del recolector para esta vista.</p>
            @endforelse
        </section>
        <form class="filters" action="/" method="get">
            <label>Día (UTC)<input type="date" name="day" value="{{ $filters['day'] }}"></label>
            <label>Sitio<input type="text" name="site" value="{{ $filters['site'] }}" maxlength="64"></label>
            <label>Ruta contiene<input type="text" name="path" value="{{ $filters['path'] }}" maxlength="512"></label>
            <label>IP de conexión<input type="text" name="ip" value="{{ $filters['ip'] }}" maxlength="64"></label>
            <label>Regla<input type="text" name="rule" value="{{ $filters['rule'] }}" maxlength="64"></label>
            <label>Acción
                <select name="action">
                    <option value="" @selected($filters['action'] === '')>Todas</option>
                    <option value="blocked" @selected($filters['action'] === 'blocked')>Bloqueado</option>
                    <option value="other" @selected($filters['action'] === 'other')>Otros accesos</option>
                </select>
            </label>
            <label>Agrupar por IP y ventana (UTC)
                <select name="window">
                    <option value="" @selected($filters['window'] === '')>Sin agrupar</option>
                    @foreach ([5, 15, 60] as $minutes)
                        <option value="{{ $minutes }}" @selected($filters['window'] === (string) $minutes)>{{ $minutes }} minutos</option>
                    @endforeach
                </select>
            </label>
            <div class="actions"><button type="submit">Filtrar</button><a href="/">Limpiar</a></div>
        </form>
        <p class="actions">
            <a href="/?{{ http_build_query($filters + ['export' => 'csv']) }}">Descargar CSV</a>
            <a href="/?{{ http_build_query($filters + ['export' => 'json']) }}">Descargar JSON</a>
        </p>
        <p>Las descargas incluyen hasta {{ number_format($exportLimit, 0, ',', '.') }} filas coincidentes. Acota los filtros si necesitas exportar todos los resultados de una consulta más amplia.</p>
        @if ($window)
            <section class="results" aria-label="Accesos agrupados">
                @if ($groupLimited)
                    <p class="summary" role="status">La agrupación alcanzó el límite de {{ number_format($groupInputLimit, 0, ',', '.') }} eventos coincidentes. Los recuentos pueden estar incompletos. Acota los filtros por sitio, IP o ruta.</p>
                @endif
                <p class="summary">{{ count($events) }} grupos</p>
                @if ($events)
                    <div class="table-scroll" tabindex="0" role="region" aria-label="Tabla de accesos agrupados">
                        <table>
                            <thead><tr>
                                <th scope="col">Inicio de ventana (UTC)</th><th scope="col">Sitio</th><th scope="col">IP de conexión</th>
                                <th scope="col">Accesos</th><th scope="col">Bloqueados</th>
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
                    <p class="empty">No hay accesos que coincidan con estos filtros.</p>
                @endif
            </section>
        @else
        <section class="results" aria-label="Resultados de acceso">
            <p class="summary">{{ count($events) }} accesos</p>
            @if ($events)
                <div class="table-scroll" tabindex="0" role="region" aria-label="Tabla de accesos">
                    <table>
                        <thead><tr>
                            <th scope="col">Hora UTC</th><th scope="col">Sitio</th><th scope="col">IP de conexión</th>
                            <th scope="col">Método</th><th scope="col">Ruta</th><th scope="col">Estado</th><th scope="col">Regla</th>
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
                <p class="empty">No hay accesos que coincidan con estos filtros.</p>
            @endif
        </section>
        @endif
        <nav class="actions" aria-label="Páginas de resultados">
            @if ($page > 1)
                <a href="/?{{ http_build_query($filters + ['page' => $page - 1]) }}">Anterior</a>
            @endif
            <span>Página {{ $page }}</span>
            @if ($limited && $page < 999999)
                <a href="/?{{ http_build_query($filters + ['page' => $page + 1]) }}">Siguiente</a>
            @endif
        </nav>
    </main>
</body>
</html>
