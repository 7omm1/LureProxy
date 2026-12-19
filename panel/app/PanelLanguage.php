<?php

namespace App;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Cookie;
use Symfony\Component\HttpFoundation\Response;

final class PanelLanguage
{
    public function handle(Request $request, Closure $next): Response
    {
        $chosen = $request->query->all()['lang'] ?? null;
        $saved = $request->cookies->get('lureproxy_language');
        $language = in_array($chosen, ['en', 'es'], true) ? $chosen
            : (in_array($saved, ['en', 'es'], true) ? $saved : 'en');
        app()->setLocale($language);
        $response = $next($request);
        if (in_array($chosen, ['en', 'es'], true)) {
            $response->headers->setCookie(Cookie::create('lureproxy_language', $language)
                ->withExpires(time() + 31536000)->withPath('/')->withHttpOnly(true)->withSameSite('strict'));
        }
        return $response;
    }
}
