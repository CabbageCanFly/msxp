"""Bounded Helix account lookups for roster operations."""
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError

from .twitch_auth import AppTokens, AuthError, KEYS, credentials
from .twitch_probe import helix, rate_reset

LOGIN = re.compile(r'[a-z0-9_]{1,25}')
ACCOUNT_ID = re.compile(r'[1-9][0-9]{0,19}')
USERS_BATCH = 100


class TwitchUsers:
    def __init__(self, *, auth=None, fetch=None):
        self.auth = auth
        self.fetch = fetch or self._fetch
        self.retry_at = 0

    def _fetch(self, *args, **kwargs):
        def budget(headers):
            try:
                if int(headers.get('Ratelimit-Remaining', '11')) <= 10:
                    self.retry_at = rate_reset(headers)
            except (TypeError, ValueError):
                pass
        return helix(*args, **kwargs, on_headers=budget)

    def lookup(self, key, values):
        values = sorted(set(values))
        pattern = {'id': ACCOUNT_ID, 'login': LOGIN}[key]
        if any(not pattern.fullmatch(value) for value in values):
            raise ValueError('invalid Twitch account lookup')
        if not values:
            return {}
        if time.time() < self.retry_at:
            raise AuthError('rate_limited')
        if self.auth is None:
            local = credentials()
            server = Path('/etc/msxp/msxp.env')
            defaults = credentials(server, {}) if os.name != 'nt' else {}
            effective = {key: os.environ.get(key, next((value for value in (local[key], defaults.get(key,''))
                if value and not value.startswith('your_')), '')) for key in KEYS}
            self.auth = AppTokens(environ=effective)
        client, token = self.auth.get()
        result = {}
        renewed = False
        for offset in range(0, len(values), USERS_BATCH):
            if time.time() < self.retry_at:
                raise AuthError('rate_limited')
            batch = values[offset:offset + USERS_BATCH]
            try:
                try:
                    response = self.fetch('users', {key: batch}, client, token, timeout=3)
                except HTTPError as error:
                    if error.code != 401 or renewed:
                        raise
                    renewed = True
                    client, token = self.auth.get(rejected_token=token)
                    response = self.fetch('users', {key: batch}, client, token, timeout=3)
            except HTTPError as error:
                if error.code == 429:
                    self.retry_at = rate_reset(error.headers)
                    raise AuthError('rate_limited') from None
                if error.code == 401:
                    self.auth.reject(token)
                    raise AuthError('credentials_rejected') from None
                raise AuthError('api_error') from None
            except (OSError, ValueError):
                raise AuthError('api_unavailable') from None
            rows = response.get('data') if isinstance(response, dict) else None
            if not isinstance(rows, list) or len(rows) > len(batch):
                raise AuthError('invalid_users_response')
            for row in rows:
                login, account = (row.get('login'), row.get('id')) if isinstance(row, dict) else (None, None)
                if (not isinstance(login, str) or not LOGIN.fullmatch(login)
                        or not isinstance(account, str) or not ACCOUNT_ID.fullmatch(account)):
                    raise AuthError('invalid_users_response')
                value = account if key == 'id' else login
                if value not in batch or value in result:
                    raise AuthError('invalid_users_response')
                result[value] = {'id': account, 'login': login}
        if any(len({row[k] for row in result.values()}) != len(result) for k in ('id', 'login')):
            raise AuthError('invalid_users_response')
        return result
