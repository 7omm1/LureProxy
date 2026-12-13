<?php

use App\AccessEvents;
use Illuminate\Foundation\Application;
use Illuminate\Support\Facades\Route;

return Application::configure(basePath: dirname(__DIR__))
    ->withRouting(using: static function (): void {
        Route::get('/', AccessEvents::class);
    })
    ->create();
