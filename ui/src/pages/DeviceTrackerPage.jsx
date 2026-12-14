import React, { useEffect, useState } from 'react';
import {
  BatteryCharging,
  BellRing,
  Compass,
  ExternalLink,
  Laptop,
  LocateFixed,
  MapPin,
  Radar,
  RefreshCw,
  Smartphone,
  Wifi,
} from 'lucide-react';
import { apiGet, apiPost } from '../api/client.js';

function formatDistance(meters) {
  if (meters === null || meters === undefined || Number.isNaN(Number(meters))) {
    return 'Waiting for both GPS fixes';
  }
  const m = Number(meters);
  if (m < 1000) return `${Math.round(m)} m apart`;
  return `${(m / 1000).toFixed(2)} km apart`;
}

function formatLastSeen(iso) {
  if (!iso) return 'Never';
  try {
    const dt = new Date(iso);
    return dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch {
    return iso;
  }
}

function buildOsmEmbedUrl(lat, lon) {
  const delta = 0.012;
  const bbox = `${lon - delta},${lat - delta},${lon + delta},${lat + delta}`;
  return `https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(bbox)}&layer=mapnik&marker=${lat},${lon}`;
}

export default function DeviceTrackerPage({ backendLive, deviceRegistry, onRegistryUpdate }) {
  const [registry, setRegistry] = useState(deviceRegistry || null);
  const [selectedId, setSelectedId] = useState('primary_mobile');
  const [directInfo, setDirectInfo] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    if (deviceRegistry) {
      setRegistry(deviceRegistry);
    }
  }, [deviceRegistry]);

  const fetchRegistry = async (refreshLaptop = false) => {
    if (!backendLive) return;
    setBusy(true);
    try {
      const [res, dir] = await Promise.all([
        apiGet(`/api/devices/registry${refreshLaptop ? '?refresh=true' : ''}`),
        apiGet('/api/direct/info').catch(() => null),
      ]);
      setRegistry(res);
      if (dir) setDirectInfo(dir);
      if (onRegistryUpdate) onRegistryUpdate(res);
    } catch (err) {
      setNotice(err.message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    fetchRegistry(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [backendLive]);

  const handleRefreshLaptop = async () => {
    if (!backendLive) return;
    setBusy(true);
    setNotice('Scanning laptop Wi-Fi, battery & Windows location...');
    try {
      const res = await apiPost('/api/devices/refresh-laptop', {});
      if (res?.registry) {
        setRegistry(res.registry);
        if (onRegistryUpdate) onRegistryUpdate(res.registry);
      }
      setNotice('Windows laptop location & telemetry refreshed.');
    } catch (err) {
      setNotice(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRingDevice = async (targetId, label) => {
    if (!backendLive) return;
    setBusy(true);
    try {
      const res = await apiPost('/api/devices/ring', {
        target_device_id: targetId,
        message: `ULTRON locator ping to ${label}`,
      });
      if (res?.registry) {
        setRegistry(res.registry);
        if (onRegistryUpdate) onRegistryUpdate(res.registry);
      }
      setNotice(
        targetId === 'windows-laptop'
          ? 'Laptop beacon activated (chime + voice alert)!'
          : `Ping queued for ${label}. Your iPhone will chime & speak on next sync.`
      );
    } catch (err) {
      setNotice(err.message);
    } finally {
      setBusy(false);
    }
  };

  const laptop = registry?.laptop || null;
  const mobile = registry?.primary_mobile || null;
  const distanceMeters = registry?.distance_meters;
  const activeDevice =
    selectedId === 'windows-laptop'
      ? laptop
      : mobile || laptop;
  const hasCoords =
    activeDevice &&
    activeDevice.lat !== null &&
    activeDevice.lat !== undefined &&
    activeDevice.lon !== null &&
    activeDevice.lon !== undefined;

  const trail = (activeDevice?.device_id && registry?.trails?.[activeDevice.device_id]) || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', overflowY: 'auto', paddingRight: 4 }}>
      <div
        className="glass-panel"
        style={{
          padding: '14px 18px',
          borderRadius: 14,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 12,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div
            style={{
              width: 38,
              height: 38,
              borderRadius: 10,
              display: 'grid',
              placeItems: 'center',
              background: 'rgba(255, 166, 43, 0.12)',
              border: '1px solid rgba(255, 166, 43, 0.35)',
            }}
          >
            <Radar size={18} color="#FFA62B" />
          </div>
          <div>
            <div style={{ fontSize: 15, fontWeight: 700, letterSpacing: '0.06em', color: '#F6E8D0' }}>
              BIDIRECTIONAL DEVICE TRACKER
            </div>
            <div style={{ fontSize: 12, color: '#9D9386' }}>
              Live iPhone 15 ↔ Windows Laptop GPS, telemetry, distance & remote locator beacons
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span className="pill-badge mono" style={{ padding: '6px 10px', fontSize: 11, color: '#7DF9AA' }}>
            <Wifi size={12} style={{ marginRight: 5 }} />
            DIRECT LINK {directInfo?.connected_peers > 0 ? `LIVE (${directInfo.connected_peers})` : 'READY · 0-RELOAD'}
          </span>
          <span className="pill-badge mono" style={{ padding: '6px 10px', fontSize: 11, color: '#FFA62B' }}>
            <Compass size={12} style={{ marginRight: 5 }} />
            {formatDistance(distanceMeters)}
          </span>
          <button
            className="gold-btn"
            onClick={handleRefreshLaptop}
            disabled={busy || !backendLive}
            style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '7px 12px', fontSize: 12 }}
          >
            <RefreshCw size={13} />
            Locate Laptop Now
          </button>
        </div>
      </div>

      {(mobile || laptop) && (
        <div
          className="glass-panel"
          style={{
            padding: '10px 14px',
            borderRadius: 12,
            borderColor: 'rgba(125, 249, 170, 0.25)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 8,
            fontSize: 12,
          }}
        >
          <div style={{ color: '#F6E8D0' }}>
            <strong style={{ color: '#FFCA64' }}>Lost-Device Always-On Pin:</strong>{' '}
            {mobile
              ? `${mobile.name} last seen at ${mobile.address || 'GPS Locked'} (${formatLastSeen(mobile.last_seen)}, ${mobile.battery_percent ?? '?'}%)`
              : `${laptop?.name || 'Windows Laptop'} active at ${laptop?.address || 'Local'}`}
          </div>
          {mobile?.lat && mobile?.lon && (
            <a
              href={`https://maps.google.com/?q=${mobile.lat},${mobile.lon}`}
              target="_blank"
              rel="noreferrer"
              style={{ color: '#FFA62B', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 4 }}
            >
              Open Last Pin <ExternalLink size={12} />
            </a>
          )}
        </div>
      )}

      {notice && (
        <div
          className="glass-panel"
          style={{
            padding: '9px 14px',
            borderRadius: 10,
            borderColor: 'rgba(255, 166, 43, 0.35)',
            fontSize: 12,
            color: '#FFD27D',
          }}
        >
          {notice}
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 12 }}>
        {/* Windows Laptop Card */}
        <div
          className="glass-panel"
          onClick={() => setSelectedId('windows-laptop')}
          style={{
            padding: 16,
            borderRadius: 14,
            cursor: 'pointer',
            border: selectedId === 'windows-laptop' ? '1px solid rgba(255, 166, 43, 0.7)' : '1px solid rgba(255, 166, 43, 0.16)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
              <Laptop size={18} color="#FFA62B" />
              <div>
                <div style={{ fontSize: 14, fontWeight: 700, color: '#F7ECE0' }}>
                  {laptop?.name || 'Windows Laptop'}
                </div>
                <div style={{ fontSize: 11, color: '#988F82' }}>
                  {laptop?.platform || 'windows'} · {laptop?.local_ip || '127.0.0.1'}
                </div>
              </div>
            </div>
            <span className="pill-badge mono" style={{ fontSize: 10, color: '#5AE88F' }}>
              ONLINE
            </span>
          </div>

          <div style={{ fontSize: 12.5, color: '#DDD1C2', display: 'flex', flexDirection: 'column', gap: 5 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <MapPin size={13} color="#FFA62B" />
              <span>{laptop?.address || 'Local Workstation'}</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 14, fontSize: 11.5, color: '#B8ACA0' }}>
              <span>
                <BatteryCharging size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                {laptop?.battery_percent !== null && laptop?.battery_percent !== undefined ? `${laptop.battery_percent}%` : 'AC Power'}
                {laptop?.is_charging ? ' (Charging)' : ''}
              </span>
              <span>
                <Wifi size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                {laptop?.network_name || 'LAN'}
              </span>
            </div>
            <div className="mono" style={{ fontSize: 10.5, color: '#8F8578' }}>
              Last sync: {formatLastSeen(laptop?.last_seen)}
            </div>
          </div>

          <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
            <button
              className="icon-btn"
              onClick={(e) => {
                e.stopPropagation();
                handleRingDevice('windows-laptop', 'Windows Laptop');
              }}
              style={{ padding: '6px 11px', fontSize: 11.5, gap: 6, width: 'auto' }}
            >
              <BellRing size={13} color="#FFA62B" />
              <span>Test Ring Laptop</span>
            </button>
          </div>
        </div>

        {/* Paired iPhone 15 Card */}
        <div
          className="glass-panel"
          onClick={() => setSelectedId('primary_mobile')}
          style={{
            padding: 16,
            borderRadius: 14,
            cursor: 'pointer',
            border: selectedId === 'primary_mobile' ? '1px solid rgba(220, 48, 60, 0.7)' : '1px solid rgba(255, 166, 43, 0.16)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
              <Smartphone size={18} color="#FF4B57" />
              <div>
                <div style={{ fontSize: 14, fontWeight: 700, color: '#F7ECE0' }}>
                  {mobile?.name || "Shannu's iPhone 15"}
                </div>
                <div style={{ fontSize: 11, color: '#988F82' }}>
                  {mobile ? `${mobile.platform} · ${mobile.local_ip || 'LAN/5G'}` : 'Waiting for iPhone check-in'}
                </div>
              </div>
            </div>
            <span
              className="pill-badge mono"
              style={{ fontSize: 10, color: mobile ? '#5AE88F' : '#FFA62B' }}
            >
              {mobile ? 'LINKED' : 'STANDBY'}
            </span>
          </div>

          <div style={{ fontSize: 12.5, color: '#DDD1C2', display: 'flex', flexDirection: 'column', gap: 5 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <MapPin size={13} color="#FF4B57" />
              <span>
                {mobile?.address || 'Open ULTRON on iPhone 15 and tap Track -> Sync Now'}
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 14, fontSize: 11.5, color: '#B8ACA0' }}>
              <span>
                <BatteryCharging size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                {mobile?.battery_percent !== null && mobile?.battery_percent !== undefined ? `${mobile.battery_percent}%` : '--%'}
                {mobile?.is_charging ? ' (Charging)' : ''}
              </span>
              <span>
                <Wifi size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                {mobile?.network_name || 'Wi-Fi / 5G'}
              </span>
            </div>
            <div className="mono" style={{ fontSize: 10.5, color: '#8F8578' }}>
              Last sync: {formatLastSeen(mobile?.last_seen)}
            </div>
          </div>

          <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
            <button
              className="icon-btn"
              onClick={(e) => {
                e.stopPropagation();
                handleRingDevice(mobile?.device_id || 'iphone-15-shannu', mobile?.name || 'iPhone 15');
              }}
              style={{ padding: '6px 11px', fontSize: 11.5, gap: 6, width: 'auto', borderColor: 'rgba(220, 48, 60, 0.4)' }}
            >
              <BellRing size={13} color="#FF4B57" />
              <span>Ring / Ping iPhone</span>
            </button>
          </div>
        </div>
      </div>

      {/* Live Map Panel + History Trail */}
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(320px, 2fr) minmax(240px, 1fr)', gap: 12 }}>
        <div className="glass-panel" style={{ padding: 14, borderRadius: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div style={{ fontSize: 12.5, fontWeight: 700, color: '#FFA62B', letterSpacing: '0.06em' }}>
              LIVE RADAR MAP · {activeDevice?.name || 'NO DEVICE SELECTED'}
            </div>
            {hasCoords && (
              <a
                href={`https://www.google.com/maps?q=${activeDevice.lat},${activeDevice.lon}`}
                target="_blank"
                rel="noopener noreferrer"
                className="pill-badge"
                style={{ fontSize: 11, color: '#FFD27D', textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: 5 }}
              >
                <span>Open in Google Maps</span>
                <ExternalLink size={11} />
              </a>
            )}
          </div>

          {hasCoords ? (
            <iframe
              title="ULTRON Device Map"
              src={buildOsmEmbedUrl(Number(activeDevice.lat), Number(activeDevice.lon))}
              style={{
                width: '100%',
                height: 290,
                borderRadius: 10,
                border: '1px solid rgba(255, 166, 43, 0.2)',
                background: '#08080B',
              }}
            />
          ) : (
            <div
              style={{
                height: 260,
                borderRadius: 10,
                border: '1px dashed rgba(255, 166, 43, 0.25)',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 8,
                color: '#988F82',
                textAlign: 'center',
                padding: 20,
              }}
            >
              <LocateFixed size={28} color="#FFA62B" />
              <div style={{ fontSize: 13, color: '#E8DAC8', fontWeight: 600 }}>
                GPS Coordinates Pending
              </div>
              <div style={{ fontSize: 12, maxWidth: 360 }}>
                Click <strong>Locate Laptop Now</strong> for your PC location, or open ULTRON on your iPhone 15 and tap <strong>Track → Sync Now</strong>.
              </div>
            </div>
          )}
        </div>

        <div className="glass-panel" style={{ padding: 14, borderRadius: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ fontSize: 12.5, fontWeight: 700, color: '#FFA62B', letterSpacing: '0.06em' }}>
            LOCATION TRAIL ({trail.length})
          </div>
          {trail.length === 0 ? (
            <div style={{ fontSize: 12, color: '#8F8578', paddingTop: 12 }}>
              Movement checkpoints will appear here automatically as your iPhone or laptop reports coordinates.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 280, overflowY: 'auto' }}>
              {[...trail].reverse().map((pt, idx) => (
                <div
                  key={`${pt.timestamp}-${idx}`}
                  style={{
                    padding: '8px 10px',
                    borderRadius: 9,
                    background: 'rgba(8, 8, 12, 0.65)',
                    border: '1px solid rgba(255, 166, 43, 0.14)',
                    fontSize: 11.5,
                  }}
                >
                  <div style={{ color: '#F3E7D8', fontWeight: 600 }}>{pt.address || 'Tracked Checkpoint'}</div>
                  <div className="mono" style={{ fontSize: 10, color: '#9D9386', marginTop: 2 }}>
                    {Number(pt.lat).toFixed(4)}, {Number(pt.lon).toFixed(4)} · {formatLastSeen(pt.timestamp)}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
