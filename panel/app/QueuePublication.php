<?php

namespace App;

use Illuminate\Http\Request;
use JsonException;
use Symfony\Component\HttpFoundation\Response;

final class QueuePublication
{
    public function __invoke(Request $request): Response
    {
        if ($request->headers->get('Origin') !== $request->getSchemeAndHttpHost()) {
            return response(__('Origen de la solicitud inválido.'), 403);
        }

        $state = config('panel.publish_state');
        if (!is_string($state) || !str_starts_with($state, '/') || !is_dir($state)) {
            return response(__('El estado del publicador aún no está disponible.'), 503);
        }
        $fields = $request->request->all();
        $base = $this->version($fields['base_version'] ?? null);
        $reason = $fields['reason'] ?? null;
        if ($base === false || !is_string($reason) || trim($reason) === ''
            || !mb_check_encoding($reason, 'UTF-8') || mb_strlen($reason, 'UTF-8') > 512) {
            return response(__('Indica una versión de partida y un motivo de hasta 512 caracteres.'), 422);
        }
        $current = @readlink($state.'/current');
        if ($current !== false && !preg_match('/\Av(\d+)-[a-zA-Z0-9_]+\z/', $current, $parts)) {
            return response(__('La versión confirmada no está disponible.'), 503);
        }
        if ($base !== ($current === false ? 0 : (int) $parts[1])) {
            return response(__('La versión confirmada cambió. Actualiza la vista y revisa la solicitud.'), 409);
        }

        $proposal = ['base_version' => $base, 'author' => $request->getUser(), 'reason' => $reason];
        $rollback = null;
        switch ($fields['operation'] ?? null) {
            case 'publish':
                $raw = $fields['rules'] ?? null;
                if (!is_string($raw) || strlen($raw) > 262144) {
                    return response(__('El JSON de reglas debe ocupar como máximo 256 KiB.'), 422);
                }
                try {
                    $rules = json_decode($raw, false, 64, JSON_THROW_ON_ERROR);
                } catch (JsonException) {
                    return response(__('El JSON de reglas es inválido.'), 422);
                }
                if (!is_array($rules)) {
                    return response(__('Las reglas deben ser un arreglo JSON.'), 422);
                }
                foreach ($rules as $rule) {
                    if (!is_object($rule) || array_diff(
                        ['id', 'path', 'ip', 'except_ips', 'expires_at'], array_keys(get_object_vars($rule))
                    ) || count(get_object_vars($rule)) !== 5
                        || !is_string($rule->id) || !is_string($rule->path) || !is_string($rule->ip)
                        || !is_int($rule->expires_at) || !is_array($rule->except_ips)
                        || array_filter($rule->except_ips, static fn ($item) => !is_string($item))) {
                        return response(__('Cada regla requiere id, path, ip, except_ips y expires_at.'), 422);
                    }
                }
                $proposal['rules'] = $rules;
                break;
            case 'rollback':
                $rollback = $this->version($fields['rollback_to'] ?? null);
                if ($current === false || $rollback === false || $rollback > $base) {
                    return response(__('Indica una versión confirmada para restaurar.'), 422);
                }
                break;
            default:
                return response(__('Operación inválida.'), 422);
        }

        $queue = $state.'/requests';
        if (is_link($queue) || (!is_dir($queue) && !@mkdir($queue, 0700) && !is_dir($queue))) {
            return response(__('No se pudo abrir la cola local.'), 503);
        }
        $id = bin2hex(random_bytes(16));
        $temporary = $queue.'/.'.$id;
        $contents = json_encode(['proposal' => $proposal, 'rollback_to' => $rollback],
            JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR)."\n";
        if (@file_put_contents($temporary, $contents) !== strlen($contents)
            || !@chmod($temporary, 0600) || !@rename($temporary, $queue.'/'.$id.'.json')) {
            @unlink($temporary);
            return response(__('No se pudo guardar la solicitud.'), 503);
        }

        return redirect('/reglas?solicitud='.$id, 303);
    }

    private function version(mixed $value): int|false
    {
        return is_string($value) ? filter_var($value, FILTER_VALIDATE_INT, ['options' => ['min_range' => 0]]) : false;
    }
}
