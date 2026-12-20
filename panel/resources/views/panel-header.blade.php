<header class="masthead">
    <div class="shell">
        <span class="mark" aria-hidden="true"></span> LureProxy
        <nav aria-label="Panel">
            <a href="/" @if (request()->is('/')) aria-current="page" @endif>{{ app()->getLocale() === 'es' ? 'Accesos' : 'Access' }}</a>
            <a href="/reglas" @if (request()->is('reglas')) aria-current="page" @endif>{{ app()->getLocale() === 'es' ? 'Reglas' : 'Rules' }}</a>
            <a href="{{ request()->fullUrlWithQuery(['lang' => 'en']) }}" lang="en" @if (app()->getLocale() === 'en') aria-current="true" @endif>English</a>
            <a href="{{ request()->fullUrlWithQuery(['lang' => 'es']) }}" lang="es" @if (app()->getLocale() === 'es') aria-current="true" @endif>Español</a>
        </nav>
    </div>
</header>
