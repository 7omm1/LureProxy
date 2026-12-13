<header class="masthead">
    <div class="shell">
        <span class="mark" aria-hidden="true"></span> LureProxy
        <nav aria-label="Panel">
            <a href="/" @if (request()->is('/')) aria-current="page" @endif>Accesos</a>
            <a href="/reglas" @if (request()->is('reglas')) aria-current="page" @endif>Reglas</a>
        </nav>
    </div>
</header>
