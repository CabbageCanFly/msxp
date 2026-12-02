"""Persisted names and old diagnostic URLs retained for existing installations.

Do not rename these values without a data migration. New runtime modules and
commands use current names; raw payload keys/policy versions also remain stable.
"""
CAPTURE_APPLICATION = 'multi_alpha_v1'
OWNERSHIP_SUFFIX = '.multi-alpha.json'
CAPTURE_LOG_ROOT = 'private/multi-alpha/runs'
CONFIG_DATABASE = 'private/multi-alpha/tracking.sqlite3'
DIAGNOSTIC_ROUTE_ALIASES = {
    '/dev/shadow': '/dev/log', '/dev/api/shadow': '/dev/api/log',
    '/static/shadow.js': '/static/diagnostics.js', '/static/shadow.css': '/static/diagnostics.css',
}
