<?php

namespace App;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

final class LocalPanelAccess
{
    public function handle(Request $request, Closure $next): Response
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
            return response(__('Acceso restringido a localhost.'), 403, $headers);
        }

        $password = config('panel.password');
        if (!is_string($password) || strlen($password) < 24) {
            return response(__('Configura la contraseña del panel.'), 503, $headers);
        }
        if ($request->getUser() !== 'lureproxy' || !hash_equals($password, $request->getPassword() ?? '')) {
            return response(__('Autenticación requerida.'), 401, $headers + [
                'WWW-Authenticate' => 'Basic realm="LureProxy", charset="UTF-8"',
            ]);
        }

        $response = $next($request);
        $response->headers->add($headers);
        return $response;
    }
}
