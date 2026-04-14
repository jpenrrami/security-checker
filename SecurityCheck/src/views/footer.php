<?php
$current_view = security_checker_get_current_view();
?>
<div class="sc-footer">
  <?php if ($current_view !== 'home'): ?>
    <button onclick="window.location.href='<?php echo security_checker_admin_url('home'); ?>'">Menú principal</button>
  <?php endif; ?>

  <?php if ($current_view !== 'plugins_list'): ?>
    <button onclick="window.location.href='<?php echo security_checker_admin_url('plugins_list'); ?>'">Plugins actuales instalados</button>
  <?php endif; ?>

  <?php if ($current_view !== 'vulnerable_plugins'): ?>
    <button onclick="window.location.href='<?php echo security_checker_admin_url('vulnerable_plugins'); ?>'">Plugins vulnerables</button>
  <?php endif; ?>

  <?php if ($current_view !== 'vulnerabilities'): ?>
    <button onclick="window.location.href='<?php echo security_checker_admin_url('vulnerabilities'); ?>'">Vulnerabilidades de la versión</button>
  <?php endif; ?>

  <?php if ($current_view === 'plugin_view' && security_checker_get_plugin_slug() !== ''): ?>
    <button onclick="history.back()">Volver</button>
  <?php endif; ?>
</div>
