<?php

namespace App;

use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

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

        $submission = $request->query->all()['solicitud'] ?? null;
        if (!is_string($submission) || !preg_match('/\A[a-f0-9]{32}\z/', $submission)
            || $names === false || !is_file($directory.'/requests/'.$submission.'.json')) {
            $submission = null;
        }
        return response()->view('publication-history', [
            'available' => $names !== false,
            'confirmed' => $confirmed,
            'attempts' => $attempts,
            'now' => time(),
            'submission' => $submission,
        ]);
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
            $entry['current'] => 'Confirmada actual',
            $entry['pending'] => 'Pendiente',
            $result === 'confirmed' => 'Confirmada',
            $result === 'rolled back' => 'Revertida',
            str_starts_with($result, 'recovered at version ') => 'Interrumpida y recuperada',
            default => 'Sin confirmación',
        };
        return $entry + ['proposal' => $proposal, 'status' => $status];
    }
}
