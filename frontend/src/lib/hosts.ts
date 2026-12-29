import { api, type Host, type HostInput, type HostSaved } from './api';
import { reportApply } from './nodes';
import { toasts } from './toast.svelte';
import { t } from './i18n';

/** Tabs der Host-Seite */
export type HostTab = 'general' | 'access' | 'security' | 'stats' | 'history';

/** Host ein- oder ausschalten (sonst unverändert); gibt den gespeicherten Host zurück */
export async function setEnabled(h: Host, enabled: boolean): Promise<Host | null> {
  try {
    const r = await api.put<HostSaved>(`/hosts/${h.id}`, {
      ...toInput(h),
      enabled,
      comment: enabled ? t('Aktiviert') : t('Deaktiviert')
    });
    reportApply(r.apply, `${r.host.domain} (${enabled ? 'aktiviert' : 'deaktiviert'})`, r.dns);
    return r.host;
  } catch (e) {
    toasts.show('bad', e instanceof Error ? e.message : String(e));
    return null;
  }
}

/** Adresse des Dienstes im Browser – Entwürfe, abgeschaltete Hosts und Wildcards haben keine */
export function openUrl(h: Pick<Host, 'domain' | 'enabled' | 'draft'>): string | null {
  return h.draft || !h.enabled || h.domain.startsWith('*.') ? null : `https://${h.domain}`;
}

export function emptyHost(nodeId = 0): HostInput {
  return {
    domain: '',
    node_id: nodeId,
    upstream_scheme: 'http',
    upstream_host: '',
    upstream_port: 80,
    upstream_insecure: false,
    websockets: true,
    force_https: true,
    compression: false,
    access: 'public',
    no_cert_action: 'reject',
    waf_mode: null,
    waf_paranoia: null,
    waf_exclusions: [],
    ip_mode: 'off',
    ip_entries: [],
    ip_list_ids: [],
    authelia: false,
    login: false,
    login_hours: 12,
    login_password_required: true,
    login_factor: 'none',
    login_passkey_hardware: false,
    tls_challenge: 'http',
    internal: false,
    internal_no_cert: false,
    allow_controller: false,
    monitor: true,
    monitor_windows: [],
    monitor_grace: 0,
    status_public: false,
    status_name: '',
    robots: null,
    robots_paths: [],
    robots_sitemap: '',
    robots_text: '',
    bot_protection: false,
    bot_paths: [],
    bot_exempt: [],
    custom_cert_id: null,
    areas: [],
    networks: [],
    net_rules_enabled: false,
    net_rules: [],
    paths: [],
    grant_group_ids: [],
    grant_person_ids: [],
    enabled: true,
    draft: false,
    dns_type: null,
    dns_target: '',
    dns_proxied: false
  };
}

export function toInput(h: Host): HostInput {
  return {
    domain: h.domain,
    node_id: h.node.id,
    upstream_scheme: h.upstream_scheme,
    upstream_host: h.upstream_host,
    upstream_port: h.upstream_port,
    upstream_insecure: h.upstream_insecure,
    websockets: h.websockets,
    force_https: h.force_https,
    compression: h.compression,
    access: h.access,
    no_cert_action: h.no_cert_action,
    waf_mode: h.waf_mode,
    waf_paranoia: h.waf_paranoia,
    waf_exclusions: [...h.waf_exclusions],
    ip_mode: h.ip_mode,
    ip_entries: [...h.ip_entries],
    ip_list_ids: [...h.ip_list_ids],
    authelia: h.authelia,
    login: h.login,
    login_hours: h.login_hours,
    login_password_required: h.login_password_required,
    login_factor: h.login_factor,
    login_passkey_hardware: h.login_passkey_hardware,
    tls_challenge: h.tls_challenge,
    internal: h.internal,
    internal_no_cert: h.internal_no_cert,
    allow_controller: h.allow_controller,
    monitor: h.monitor,
    monitor_windows: (h.monitor_windows ?? []).map((w) => ({ ...w, days: [...w.days] })),
    monitor_grace: h.monitor_grace ?? 0,
    status_public: h.status_public,
    status_name: h.status_name,
    robots: h.robots,
    robots_paths: [...h.robots_paths],
    robots_sitemap: h.robots_sitemap,
    robots_text: h.robots_text,
    bot_protection: h.bot_protection,
    bot_paths: [...h.bot_paths],
    bot_exempt: [...h.bot_exempt],
    custom_cert_id: h.custom_cert_id,
    areas: h.areas.map(({ id: _id, ...a }) => structuredClone(a)),
    networks: h.networks.map((n) => ({ ...n, entries: [...n.entries] })),
    net_rules_enabled: h.net_rules_enabled,
    net_rules: h.net_rules.map(({ id: _id, name: _name, ...r }) => JSON.parse(JSON.stringify(r))),
    paths: [...h.paths],
    grant_group_ids: h.grants.filter((g) => g.kind === 'group').map((g) => g.id),
    grant_person_ids: h.grants.filter((g) => g.kind === 'person').map((g) => g.id),
    enabled: h.enabled,
    draft: h.draft,
    dns_type: h.dns_type,
    dns_target: h.dns_target,
    dns_proxied: h.dns_proxied
  };
}

export function upstreamLabel(h: Pick<Host, 'upstream_scheme' | 'upstream_host' | 'upstream_port'>) {
  const host = h.upstream_host.includes(':') ? `[${h.upstream_host}]` : h.upstream_host;
  return `${h.upstream_scheme}://${host}:${h.upstream_port}`;
}

export function hostStatus(h: Host): { tone: 'ok' | 'warn' | 'neutral'; label: string } {
  if (h.draft) return { tone: 'warn', label: t('Entwurf') };
  if (!h.enabled) return { tone: 'neutral', label: t('deaktiviert') };
  return { tone: 'ok', label: t('aktiv') };
}

/** Schutz-Kurzfassung für Listen, z. B. „WAF“ oder „WAF (Log)“ */
export function protectionLabel(h: Host): string {
  const parts: string[] = [];
  if (h.internal) parts.push(t('Intern'));
  if (h.ip_mode !== 'off') parts.push('IP');
  if (h.waf_mode === 'block') parts.push('WAF');
  if (h.waf_mode === 'detect') parts.push(t('WAF (Log)'));
  if (h.authelia) parts.push('Authelia');
  if (h.login) parts.push(t('Anmeldung'));
  return parts.join(' · ') || '–';
}

/** Kurzbeschreibung des Zugriffs für Listen */
export function accessLabel(h: Host): string {
  const lan = h.internal_no_cert ? t(' · intern ohne Zertifikat') : '';
  if (h.access === 'mtls') {
    const base = t('{0} Personen · {1} Geräte', h.granted_persons, h.allowed_devices);
    return (h.paths.length ? t('{0} · {1} Pfad(e) öffentlich', base, h.paths.length) : base) + lan;
  }
  return h.paths.length ? t('{0} Pfad(e) nur mit Zertifikat{1}', h.paths.length, lan) : t('Öffentlich');
}
