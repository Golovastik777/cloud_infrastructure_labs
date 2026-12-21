# GitLab NeoShop. Подключается через GITLAB_OMNIBUS_CONFIG в docker-compose.yml.

# --- Адреса: снаружи HTTPS, внутри HTTP ----------------------------------------
# TLS снимает внешний nginx. Встроенный nginx GitLab слушает обычный HTTP.
external_url 'https://gitlab.neoshop.test'
gitlab_rails['nginx']['listen_port']  = 80
gitlab_rails['nginx']['listen_https'] = false
# Настоящий адрес клиента берём из X-Forwarded-For, но верим только нашему nginx.
gitlab_rails['nginx']['real_ip_trusted_addresses'] = ['10.20.16.10']
gitlab_rails['nginx']['real_ip_header'] = 'X-Forwarded-For'
letsencrypt['enable'] = false

# --- Container registry ---------------------------------------------------------
registry_external_url 'https://registry.neoshop.test'
registry['nginx']['listen_port']  = 5050
registry['nginx']['listen_https'] = false
registry['nginx']['proxy_set_headers'] = {
  'X-Forwarded-Proto' => 'https',
  'X-Forwarded-Ssl'   => 'on'
}

# --- Единый вход через Keycloak (OIDC) ------------------------------------------
gitlab_rails['omniauth_enabled'] = true
gitlab_rails['omniauth_allow_single_sign_on'] = ['openid_connect'] # аккаунт создаётся при первом входе
gitlab_rails['omniauth_block_auto_created_users'] = false          # и сразу активен
gitlab_rails['omniauth_providers'] = [
  {
    name: 'openid_connect', # имя менять нельзя, так называется провайдер
    label: 'Keycloak',
    args: {
      name: 'openid_connect',
      scope: ['openid', 'profile', 'email'],
      response_type: 'code',
      issuer: 'https://auth.neoshop.test/realms/neoshop',
      discovery: true,      # адреса входа и ключи GitLab сам читает у Keycloak
      client_auth_method: 'basic',
      uid_field: 'preferred_username',
      pkce: true,
      client_options: {
        identifier: 'gitlab',
        secret: ENV['GITLAB_OIDC_SECRET'],
        redirect_uri: 'https://gitlab.neoshop.test/users/auth/openid_connect/callback'
      }
    }
  }
]

# --- Экономия памяти (стенд на ноутбуке) ----------------------------------------
puma['worker_processes'] = 0
sidekiq['concurrency']   = 5
gitlab_rails['env'] = { 'MALLOC_CONF' => 'dirty_decay_ms:1000,muzzy_decay_ms:1000' }
gitaly['env']       = { 'MALLOC_CONF' => 'dirty_decay_ms:1000,muzzy_decay_ms:1000' }
postgresql['shared_buffers'] = '128MB'
gitlab_kas['enable'] = false

# --- Метрики --------------------------------------------------------------------
# Свой Prometheus снаружи, встроенный выключен. Оставлены только источники метрик GitLab.
prometheus['enable']        = false
alertmanager['enable']      = false
node_exporter['enable']     = false
redis_exporter['enable']    = false
postgres_exporter['enable'] = false
gitlab_exporter['enable']         = true
gitlab_exporter['listen_address'] = '0.0.0.0'
sidekiq['metrics_enabled'] = true
sidekiq['listen_address']  = '0.0.0.0'
# /-/metrics отдаётся только самому GitLab и Prometheus.
gitlab_rails['monitoring_whitelist'] = ['127.0.0.0/8', '10.20.16.30']
