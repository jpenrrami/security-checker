<?php
/**
 * Neo4j connector.
 *
 * WARNING:
 * - Store credentials in environment variables, never in source control.
 * - Restrict database exposure to trusted hosts and admin-only contexts.
 */

namespace SecurityChecker;

use Laudis\Neo4j\ClientBuilder;
use RuntimeException;
use Throwable;

if (!defined('ABSPATH')) {
    exit;
}

class Neo4jConnector {
    private static $client = null;

    public static function getClient() {
        if (self::$client === null) {
            try {
                $uri = self::buildUriFromEnvironment();

                self::$client = ClientBuilder::create()
                    ->withDriver('bolt', $uri)
                    ->build();

                self::$client->run('RETURN 1 AS ok');
            } catch (Throwable $exception) {
                throw new RuntimeException(
                    'Unable to connect to Neo4j: ' . $exception->getMessage(),
                    0,
                    $exception
                );
            }
        }

        return self::$client;
    }

    private static function buildUriFromEnvironment() {
        $uri = self::envValue('SECURITY_CHECKER_NEO4J_URI', 'NEO4J_URI');
        $user = self::envValue('SECURITY_CHECKER_NEO4J_USER', 'NEO4J_USER');
        $password = self::envValue('SECURITY_CHECKER_NEO4J_PASSWORD', 'NEO4J_PASSWORD');

        if (is_string($uri) && $uri !== '') {
            return self::ensureAuthenticatedUri($uri, $user, $password);
        }

        $scheme = self::envValue('SECURITY_CHECKER_NEO4J_SCHEME', 'NEO4J_SCHEME') ?: 'bolt';
        $host = self::envValue('SECURITY_CHECKER_NEO4J_HOST', 'NEO4J_HOST') ?: 'neo4j';
        $port = self::envValue('SECURITY_CHECKER_NEO4J_PORT', 'NEO4J_PORT') ?: '7687';

        if (!is_string($user) || $user === '' || !is_string($password) || $password === '') {
            throw new RuntimeException(
                'Neo4j credentials are not configured. Set SECURITY_CHECKER_NEO4J_URI or SECURITY_CHECKER_NEO4J_USER and SECURITY_CHECKER_NEO4J_PASSWORD.'
            );
        }

        return sprintf(
            '%s://%s:%s@%s:%s',
            rawurlencode($scheme),
            rawurlencode($user),
            rawurlencode($password),
            $host,
            $port
        );
    }

    private static function envValue(string ...$keys): ?string {
        foreach ($keys as $key) {
            if (defined($key)) {
                $value = constant($key);
                if (is_string($value) && $value !== '') {
                    return $value;
                }
            }

            $value = getenv($key);
            if (is_string($value) && $value !== '') {
                return $value;
            }
        }

        return null;
    }

    private static function ensureAuthenticatedUri(string $uri, ?string $user, ?string $password): string {
        $parts = parse_url($uri);
        if (!is_array($parts)) {
            throw new RuntimeException('Invalid Neo4j URI configured.');
        }

        if (!empty($parts['user']) && array_key_exists('pass', $parts)) {
            return $uri;
        }

        if (!is_string($user) || $user === '' || !is_string($password) || $password === '') {
            throw new RuntimeException('Neo4j URI is missing credentials and no fallback credentials were provided.');
        }

        $scheme = $parts['scheme'] ?? 'bolt';
        $host = $parts['host'] ?? 'neo4j';
        $port = $parts['port'] ?? 7687;

        return sprintf(
            '%s://%s:%s@%s:%s',
            rawurlencode($scheme),
            rawurlencode($user),
            rawurlencode($password),
            $host,
            $port
        );
    }
}
