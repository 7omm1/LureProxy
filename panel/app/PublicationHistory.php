<?php

namespace App;

use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Process\Exception\RuntimeException;
use Symfony\Component\Process\Process;

final class PublicationHistory
{
    public function __invoke(Request $request): Response
    {
        $state = config('panel.publish_state');
        $directory = is_string($state) && str_starts_with($state, '/') ? realpath($state) : false;
        $names = $directory && is_dir($directory) ? @scandir($directory, SCANDIR_SORT_NONE) : false;
        $confirmed = null;
        $attempts = [];
        if ($names !== false) {
            $current = @readlink($directory.'/current');
            $pending = @readlink($directory.'/pending');
            foreach ($names as $name) {
                if (!preg_match('/\Av(\d+)-[a-zA-Z0-9_]+\z/', $name, $parts)) {
                    continue;
                }
                $snapshot = $directory.'/'.$name;
                if (is_link($snapshot) || !is_dir($snapshot)) {
                    continue;
                }
                $proposal = $snapshot.'/proposal.json';
                $created = is_file($proposal) && !is_link($proposal) ? @filemtime($proposal) : false;
                if ($created === false) {
                    continue;
                }
                $entry = [
                    'name' => $name,
                    'version' => (int) $parts[1],
                    'created' => $created,
                    'current' => $name === $current,
                    'pending' => $name === $pending,
                ];
                if ($entry['current']) {
                    $confirmed = $this->readAttempt($directory, $entry);
                }
                $attempts[] = $entry;
            }
            usort($attempts, static fn ($a, $b) =>
                [$b['created'], $b['version'], $b['current'], $b['name']]
                <=> [$a['created'], $a['version'], $a['current'], $a['name']]);
            $attempts = array_values(array_filter(array_map(function ($entry) use ($directory, $confirmed) {
                return $entry['current'] ? $confirmed : $this->readAttempt($directory, $entry);
            }, array_slice($attempts, 0, 30))));
        }

        $queue = $names === false ? null : $directory.'/requests';
        $queue = $queue !== null && is_dir($queue) && !is_link($queue) ? $queue : null;
        $requestedId = $request->query->all()['solicitud'] ?? null;
        $submission = $queue !== null && is_string($requestedId) && preg_match('/\A[a-f0-9]{32}\z/', $requestedId)
            ? $this->readSubmission($queue, $requestedId)
            : null;
        $site = $request->query->all()['simular_sitio'] ?? null;
        $simulation = $submission !== null && $submission['rollback_to'] === null && $site !== null
            ? $this->simulate($directory, $submission['id'], $site)
            : null;
        return response()->view(app()->getLocale() === 'es' ? 'publication-history' : 'publication-history-en', [
            'available' => $names !== false,
            'confirmed' => $confirmed,
            'attempts' => $attempts,
            'now' => time(),
            'submission' => $submission,
            'submissions' => $queue === null ? [] : $this->recentSubmissions($queue),
            'simulation' => $simulation,
            'simulationSite' => is_string($site) ? $site : '',
        ]);
    }

    private function recentSubmissions(string $queue): array
    {
        $files = @scandir($queue, SCANDIR_SORT_NONE);
        $entries = [];
        foreach ($files === false ? [] : $files as $file) {
            if (preg_match('/\A([a-f0-9]{32})\.json\z/', $file, $parts)) {
                $path = $queue.'/'.$file;
                $created = is_file($path) && !is_link($path) ? @filemtime($path) : false;
                if ($created !== false) {
                    $entries[] = ['id' => $parts[1], 'created' => $created];
                }
            }
        }
        usort($entries, static fn ($a, $b) => [$b['created'], $b['id']] <=> [$a['created'], $a['id']]);
        $submissions = [];
        foreach ($entries as $entry) {
            $submission = $this->readSubmission($queue, $entry['id']);
            if ($submission !== null) {
                unset($submission['rules']);
                $submissions[] = $submission;
                if (count($submissions) === 30) {
                    break;
                }
            }
        }
        return $submissions;
    }

    private function readSubmission(string $queue, string $id): ?array
    {
        $path = $queue.'/'.$id.'.json';
        $created = is_file($path) && !is_link($path) ? @filemtime($path) : false;
        if ($created === false) {
            return null;
        }
        $contents = @file_get_contents($path, length: 300001);
        $value = is_string($contents) && strlen($contents) <= 300000 ? json_decode($contents, true) : null;
        $proposal = $value['proposal'] ?? null;
        if (!is_array($proposal) || !is_int($proposal['base_version'] ?? null)
            || !is_string($proposal['author'] ?? null) || !is_string($proposal['reason'] ?? null)
            || !array_key_exists('rollback_to', $value)) {
            return null;
        }
        $rollback = $value['rollback_to'];
        $rules = $proposal['rules'] ?? null;
        if ($rollback === null ? !is_array($rules) || !array_is_list($rules) : !is_int($rollback)) {
            return null;
        }
        return [
            'id' => $id, 'created' => $created, 'base_version' => $proposal['base_version'],
            'author' => $proposal['author'], 'reason' => $proposal['reason'],
            'rollback_to' => $rollback, 'rules' => $rules,
        ];
    }

    private function simulate(string $state, string $submission, mixed $site): array
    {
        if (!is_string($site) || !preg_match('/\A[a-zA-Z0-9_-]{1,64}\z/', $site)) {
            return ['error' => __('El sitio debe tener entre 1 y 64 letras ASCII, dígitos, guiones o guiones bajos.')];
        }
        $database = config('panel.database');
        if (!is_string($database) || !str_starts_with($database, '/') || !is_file($database)) {
            return ['error' => __('La base de eventos no está disponible.')];
        }
        $process = new Process([
            'python3', dirname(base_path()).'/proxy/simulate.py',
            '--database', $database, '--site', $site, '--submission', $submission,
        ], env: ['LUREPROXY_PUBLISH_STATE' => $state], timeout: 5);
        try {
            if ($process->run() === 0) {
                $report = json_decode($process->getOutput(), true);
                if (is_array($report)) {
                    return $report;
                }
            }
        } catch (RuntimeException) {
            return ['error' => __('No se pudo ejecutar la simulación.')];
        }
        return ['error' => __('No se pudo simular la solicitud. Comprueba que sea una propuesta de publicación vigente.')];
    }

    private function readAttempt(string $directory, array $entry): ?array
    {
        $snapshot = $directory.'/'.$entry['name'];
        if (is_link($snapshot) || is_link($snapshot.'/proposal.json')) {
            return null;
        }
        $json = @file_get_contents($snapshot.'/proposal.json');
        $proposal = $json === false ? false : json_decode($json, true);
        if ($entry['version'] === 0 && $json !== false && trim($json) === 'null') {
            $proposal = ['rules' => []];
        }
        if (!is_array($proposal) || !is_array($proposal['rules'] ?? null)) {
            return null;
        }

        $resultFile = $snapshot.'/result';
        $result = is_file($resultFile) && !is_link($resultFile) ? trim((string) @file_get_contents($resultFile)) : '';
        $status = match (true) {
            $entry['current'] => __('Confirmada actual'),
            $entry['pending'] => __('Pendiente'),
            $result === 'confirmed' => __('Confirmada'),
            $result === 'rolled back' => __('Revertida'),
            str_starts_with($result, 'recovered at version ') => __('Interrumpida y recuperada'),
            default => __('Sin confirmación'),
        };
        return $entry + ['proposal' => $proposal, 'status' => $status];
    }
}
