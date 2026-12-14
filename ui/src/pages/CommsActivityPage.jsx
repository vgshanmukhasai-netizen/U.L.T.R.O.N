import React, { useEffect, useState } from 'react';
import {
  CheckCheck,
  MessageCircle,
  PhoneCall,
  PhoneForwarded,
  PhoneIncoming,
  PhoneMissed,
  Plus,
  Send,
  Trash2,
} from 'lucide-react';
import { apiDelete, apiGet, apiPost } from '../api/client.js';

function formatTime(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export default function CommsActivityPage({ backendLive, commsActivity, onActivityUpdate }) {
  const [activity, setActivity] = useState(commsActivity || null);
  const [filter, setFilter] = useState('all');
  const [quickKind, setQuickKind] = useState('call');
  const [quickName, setQuickName] = useState('');
  const [quickPhone, setQuickPhone] = useState('');
  const [quickText, setQuickText] = useState('');
  const [busyNotice, setBusyNotice] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (commsActivity) setActivity(commsActivity);
  }, [commsActivity]);

  const loadActivity = async () => {
    if (!backendLive) return;
    try {
      const data = await apiGet('/api/comms/activity?limit=60');
      setActivity(data);
      if (onActivityUpdate) onActivityUpdate(data);
    } catch (err) {
      setBusyNotice(err.message);
    }
  };

  useEffect(() => {
    loadActivity();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [backendLive]);

  const handleMarkRead = async () => {
    if (!backendLive) return;
    const res = await apiPost('/api/comms/read', { kind: filter === 'all' ? null : filter }).catch(() => null);
    if (res?.activity) {
      setActivity(res.activity);
      if (onActivityUpdate) onActivityUpdate(res.activity);
    }
  };

  const handleQuickLog = async (e) => {
    e.preventDefault();
    if (!backendLive || !quickName.trim()) return;
    setBusy(true);
    try {
      const res =
        quickKind === 'whatsapp'
          ? await apiPost('/api/comms/whatsapp', {
              sender: quickName.trim(),
              phone: quickPhone.trim(),
              text: quickText.trim() || 'WhatsApp message',
              direction: 'incoming',
              source: 'pc',
            })
          : await apiPost('/api/comms/calls', {
              caller: quickName.trim(),
              phone: quickPhone.trim(),
              direction: 'incoming',
              status: 'missed',
              note: quickText.trim(),
              source: 'pc',
            });
      if (res?.activity) {
        setActivity(res.activity);
        if (onActivityUpdate) onActivityUpdate(res.activity);
      }
      setQuickName('');
      setQuickPhone('');
      setQuickText('');
      setBusyNotice(`Logged ${quickKind === 'whatsapp' ? 'WhatsApp' : 'call'} entry.`);
    } catch (err) {
      setBusyNotice(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleBusyCallback = async (item) => {
    if (!backendLive) return;
    setBusy(true);
    try {
      const res = await apiPost('/api/comms/busy-callback', {
        caller: item?.title || quickName.trim() || 'Caller',
        phone: item?.phone || quickPhone.trim(),
        send_twilio: true,
      });
      if (res?.activity) {
        setActivity(res.activity);
        if (onActivityUpdate) onActivityUpdate(res.activity);
      }
      if (res?.mode === 'twilio_voice_call') {
        setBusyNotice(`Twilio AI voice callback placed to ${item?.title || quickName}!`);
      } else if (res?.actions?.whatsapp_url) {
        setBusyNotice(`Busy callback message ready for ${item?.title || 'caller'}: "${res.spoken_message}"`);
      } else {
        setBusyNotice(`Busy response logged: "${res?.spoken_message}"`);
      }
    } catch (err) {
      setBusyNotice(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id) => {
    if (!backendLive) return;
    const res = await apiDelete(`/api/comms/${encodeURIComponent(id)}`).catch(() => null);
    if (res?.activity) {
      setActivity(res.activity);
      if (onActivityUpdate) onActivityUpdate(res.activity);
    }
  };

  const summary = activity?.summary || {
    unread_whatsapp: 0,
    missed_calls: 0,
    screened_calls: 0,
    total_whatsapp: 0,
    total_calls: 0,
    voicemail_count: 0,
    unread_voicemails: 0,
  };

  const items = (activity?.activities || []).filter((item) => {
    if (filter === 'all') return true;
    return item.kind === filter;
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%', overflowY: 'auto', paddingRight: 4 }}>
      {/* Header */}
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
              background: 'rgba(220, 48, 60, 0.14)',
              border: '1px solid rgba(255, 166, 43, 0.32)',
            }}
          >
            <PhoneCall size={18} color="#FFA62B" />
          </div>
          <div>
            <div style={{ fontSize: 15, fontWeight: 700, letterSpacing: '0.06em', color: '#F6E8D0' }}>
              WHATSAPP & CALL LOGS ACTIVITY HUB
            </div>
            <div style={{ fontSize: 12, color: '#9D9386' }}>
              Recent WhatsApp messages, phone calls, caller transcripts & on-command Busy Callbacks
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <span className="pill-badge mono" style={{ fontSize: 11, color: '#FFA62B' }}>
            WA Unread: {summary.unread_whatsapp}
          </span>
          <span className="pill-badge mono" style={{ fontSize: 11, color: '#FF4B57' }}>
            Missed Calls: {summary.missed_calls}
          </span>
          <span className="pill-badge mono" style={{ fontSize: 11, color: '#D7CCC0' }}>
            Screened: {summary.screened_calls}
          </span>
          <span className="pill-badge mono" style={{ fontSize: 11, color: '#7DF9AA' }}>
            Voicemails DB: {summary.voicemail_count || 0}
          </span>
          <button
            className="icon-btn"
            onClick={handleMarkRead}
            disabled={!backendLive}
            style={{ width: 'auto', padding: '6px 11px', fontSize: 11.5, gap: 5 }}
          >
            <CheckCheck size={13} color="#FFA62B" />
            <span>Mark Read</span>
          </button>
        </div>
      </div>

      {busyNotice && (
        <div className="glass-panel" style={{ padding: '9px 14px', borderRadius: 10, fontSize: 12, color: '#FFD27D' }}>
          {busyNotice}
        </div>
      )}

      {/* Filter Tabs + Quick Log / Busy Callback Bar */}
      <div className="glass-panel" style={{ padding: 14, borderRadius: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <div style={{ display: 'flex', gap: 6 }}>
            {[
              { id: 'all', label: `ALL (${(activity?.activities || []).length})` },
              { id: 'voicemail', label: `VOICEMAIL NOTES DB (${summary.voicemail_count || 0})` },
              { id: 'whatsapp', label: `WHATSAPP (${summary.total_whatsapp})` },
              { id: 'call', label: `CALL LOGS (${summary.total_calls})` },
            ].map((tab) => (
              <button
                key={tab.id}
                className={`side-tab-btn ${filter === tab.id ? 'active' : ''}`}
                onClick={() => setFilter(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>
          <div style={{ fontSize: 11, color: '#8F8578' }}>
            On-command call handling only — ULTRON never answers calls without your command.
          </div>
        </div>

        <form onSubmit={handleQuickLog} style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <select
            value={quickKind}
            onChange={(e) => setQuickKind(e.target.value)}
            className="glass-input"
            style={{ width: 120, padding: '7px 10px', fontSize: 12 }}
          >
            <option value="call">Call Log</option>
            <option value="whatsapp">WhatsApp</option>
          </select>
          <input
            value={quickName}
            onChange={(e) => setQuickName(e.target.value)}
            placeholder="Caller / Contact name"
            className="glass-input"
            style={{ flex: '1 1 150px', padding: '7px 10px', fontSize: 12 }}
          />
          <input
            value={quickPhone}
            onChange={(e) => setQuickPhone(e.target.value)}
            placeholder="Phone (e.g. +91...)"
            className="glass-input"
            style={{ flex: '1 1 130px', padding: '7px 10px', fontSize: 12 }}
          />
          <input
            value={quickText}
            onChange={(e) => setQuickText(e.target.value)}
            placeholder="Message or caller note..."
            className="glass-input"
            style={{ flex: '2 1 200px', padding: '7px 10px', fontSize: 12 }}
          />
          <button
            type="submit"
            className="gold-btn"
            disabled={busy || !backendLive || !quickName.trim()}
            style={{ display: 'flex', alignItems: 'center', gap: 5, padding: '7px 12px', fontSize: 12 }}
          >
            <Plus size={13} />
            Log
          </button>
          <button
            type="button"
            className="icon-btn"
            disabled={busy || !backendLive || (!quickName.trim() && !quickPhone.trim())}
            onClick={() => handleBusyCallback(null)}
            style={{ width: 'auto', padding: '7px 12px', fontSize: 12, gap: 5, borderColor: 'rgba(220, 48, 60, 0.45)' }}
          >
            <PhoneForwarded size={13} color="#FF4B57" />
            <span>Busy Callback</span>
          </button>
        </form>
      </div>

      {/* Unified Activity Feed */}
      <div className="glass-panel" style={{ padding: 14, borderRadius: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
        {items.length === 0 ? (
          <div style={{ textAlign: 'center', padding: 28, color: '#988F82', fontSize: 12.5 }}>
            No recent WhatsApp messages or call logs recorded yet. Log an entry above, relay a message from iPhone Shortcuts (<code style={{ color: '#FFA62B' }}>Log Call to ULTRON</code> / <code style={{ color: '#FFA62B' }}>Read Message with ULTRON</code>), or use on-command Call Screening on your iPhone 15.
          </div>
        ) : (
          items.map((item) => {
            const isWa = item.kind === 'whatsapp';
            const status = item.status || '';
            const CallIcon =
              status === 'missed'
                ? PhoneMissed
                : status === 'busy_replied'
                ? PhoneForwarded
                : PhoneIncoming;
            return (
              <div
                key={item.id}
                style={{
                  padding: '11px 14px',
                  borderRadius: 12,
                  background: item.read ? 'rgba(10, 10, 14, 0.55)' : 'rgba(255, 166, 43, 0.06)',
                  border: item.read
                    ? '1px solid rgba(255, 166, 43, 0.14)'
                    : '1px solid rgba(255, 166, 43, 0.36)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'flex-start',
                  gap: 12,
                }}
              >
                <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
                  <div
                    style={{
                      width: 32,
                      height: 32,
                      borderRadius: 8,
                      display: 'grid',
                      placeItems: 'center',
                      background: isWa ? 'rgba(255, 166, 43, 0.14)' : 'rgba(220, 48, 60, 0.16)',
                      flexShrink: 0,
                    }}
                  >
                    {isWa ? <MessageCircle size={15} color="#FFA62B" /> : <CallIcon size={15} color="#FF4B57" />}
                  </div>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <span style={{ fontSize: 13.5, fontWeight: 700, color: '#F6E8D0' }}>{item.title}</span>
                      {item.phone && (
                        <span className="mono" style={{ fontSize: 11, color: '#B2A79A' }}>
                          {item.phone}
                        </span>
                      )}
                      <span className="pill-badge mono" style={{ fontSize: 9.5, padding: '2px 6px' }}>
                        {isWa ? 'WHATSAPP' : item.kind === 'voicemail' ? 'VOICEMAIL NOTE' : status.toUpperCase()}
                      </span>
                    </div>
                    {item.body && (
                      <div style={{ fontSize: 12.5, color: '#E1D5C6', marginTop: 4 }}>{item.body}</div>
                    )}
                    <div className="mono" style={{ fontSize: 10, color: '#8F8578', marginTop: 4 }}>
                      {formatTime(item.timestamp)} · source: {item.source || 'iphone'}
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                  {item.phone && (
                    <button
                      className="icon-btn"
                      onClick={() => handleBusyCallback(item)}
                      title="Tell caller Shannu is busy"
                      style={{ width: 'auto', padding: '5px 9px', fontSize: 11, gap: 4 }}
                    >
                      <Send size={12} color="#FFA62B" />
                      <span>Busy Reply</span>
                    </button>
                  )}
                  <button
                    className="icon-btn"
                    onClick={() => handleDelete(item.id)}
                    title="Delete entry"
                    style={{ width: 28, height: 28 }}
                  >
                    <Trash2 size={13} color="#C82832" />
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
