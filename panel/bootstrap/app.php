<?php

use App\AccessEvents;
use App\LocalPanelAccess;
use App\PanelLanguage;
use App\PublicationHistory;
use App\QueuePublication;
use Illuminate\Foundation\Application;
use Illuminate\Support\Facades\Route;

return Application::configure(basePath: dirname(__DIR__))
    ->withRouting(using: static function (): void {
        Route::middleware([PanelLanguage::class, LocalPanelAccess::class])->group(static function (): void {
            Route::get('/', AccessEvents::class);
            Route::get('/reglas', PublicationHistory::class);
            Route::post('/reglas/solicitudes', QueuePublication::class);
        });
    })
    ->create();
