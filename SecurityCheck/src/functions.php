<?php
/**
 * Security helper functions.
 *
 * WARNING:
 * - Intended for authorized administrative review only.
 * - Do not treat this plugin as a substitute for patching, backups or monitoring.
 */

if (!defined('ABSPATH')) {
    exit;
}

function get_current_wp_version() {
    global $wp_version;
    return $wp_version;
}

function security_checker_allowed_views() {
    return [
        'home',
        'vulnerabilities',
        'plugins_list',
        'vulnerable_plugins',
        'plugin_view',
        'update_comparison',
    ];
}

function security_checker_get_current_view() {
    $view = isset($_GET['view']) ? sanitize_key(wp_unslash($_GET['view'])) : 'home';
    return in_array($view, security_checker_allowed_views(), true) ? $view : 'home';
}

function security_checker_get_plugin_slug() {
    $plugin = isset($_GET['plugin']) ? sanitize_text_field(wp_unslash($_GET['plugin'])) : '';
    $plugin = strtolower($plugin);
    return preg_match('/^[a-z0-9][a-z0-9_-]*$/', $plugin) ? $plugin : '';
}

function security_checker_get_target_version() {
    $version = isset($_GET['target_version']) ? sanitize_text_field(wp_unslash($_GET['target_version'])) : '';
    return preg_match('/^\d+(?:\.\d+){1,2}$/', $version) ? $version : '';
}

function security_checker_normalize_plugin_slug($name) {
    $normalized = strtolower(sanitize_text_field((string) $name));
    $normalized = preg_replace('/[^a-z0-9_-]+/', '-', $normalized);
    return trim((string) $normalized, '-');
}

function security_checker_admin_url($view = 'home', array $args = []) {
    $params = array_merge(
        [
            'page' => 'security_checker',
            'view' => $view,
        ],
        $args
    );

    return esc_url(add_query_arg($params, admin_url('admin.php')));
}

function security_checker_render_legal_notice() {
    $screen = function_exists('get_current_screen') ? get_current_screen() : null;
    if (!$screen || $screen->id !== 'toplevel_page_security_checker') {
        return;
    }

    echo '<div class="notice notice-warning"><p><strong>Uso autorizado únicamente.</strong> Esta herramienta muestra datos de terceros con fines informativos y administrativos. Valida los resultados antes de tomar decisiones y respeta las condiciones de WPScan y WordPress.org.</p></div>';
}
