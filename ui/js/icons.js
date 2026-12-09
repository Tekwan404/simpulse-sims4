// Original SimPulse SVG assets: Twilight City Wallpaper, Glossy App Icons, Nav Glyphs, Stylized Avatars
window.SimPulseIcons = (function () {
  const esc = x => String(x == null ? '' : x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const colorOf = (x, fallback) => /^#[0-9a-f]{3}([0-9a-f]{3})?$/i.test(x || '') ? x : fallback;
  document.addEventListener('load', e => { if (e.target.matches && e.target.matches('img.sim-portrait')) e.target.style.opacity = '1'; }, true);
  document.addEventListener('error', e => { if (e.target.matches && e.target.matches('img.sim-portrait')) e.target.remove(); }, true);
  function twilightWallpaper(theme, gameHour) {
    const h = (typeof gameHour === 'number') ? gameHour : 20;
    let resolved = theme || 'auto';
    if (resolved === 'auto') {
      if (h >= 5 && h < 9) resolved = 'dawn';
      else if (h >= 9 && h < 17) resolved = 'day';
      else if (h >= 17 && h < 20) resolved = 'sunset';
      else if (h >= 20 && h < 23) resolved = 'midnight';
      else resolved = 'night';
    }
    const palettes = {
      dawn:     { sky1: '#1e2b58', sky2: '#6b4c7a', sky3: '#e88d72', glow: '#ffd699', b1: '#1b1e36', b2: '#2d2d4e', win: '#ffebb3', stars: 0.25, sun: true,  sunY: 165, winOp: 0.45 },
      day:      { sky1: '#1d5fa7', sky2: '#4d9de0', sky3: '#9ad0f5', glow: '#fff6cc', b1: '#1b3b5c', b2: '#2a567d', win: '#e0f2fe', stars: 0.0,  sun: true,  sunY: 82,  winOp: 0.22 },
      sunset:   { sky1: '#1a153a', sky2: '#4e2a66', sky3: '#c85a64', glow: '#ffb36b', b1: '#16112b', b2: '#26183d', win: '#ffe0a3', stars: 0.35, sun: true,  sunY: 220, winOp: 0.72 },
      midnight: { sky1: '#0a1430', sky2: '#162b5c', sky3: '#2c4175', glow: '#f6a856', b1: '#0c1630', b2: '#122142', win: '#ffd584', stars: 0.72, sun: false, sunY: 64,  winOp: 0.88 },
      night:    { sky1: '#050917', sky2: '#0b1633', sky3: '#16254a', glow: '#7aa2f7', b1: '#060c1d', b2: '#0c152d', win: '#ffe099', stars: 0.92, sun: false, sunY: 58,  winOp: 0.92 },
      aurora:   { sky1: '#071b2e', sky2: '#0f3d56', sky3: '#1f6c78', glow: '#5eead4', b1: '#091a28', b2: '#0e283b', win: '#a7f3d0', stars: 0.75, sun: false, sunY: 64,  winOp: 0.85 },
      slate:    { sky1: '#0e1320', sky2: '#1e293b', sky3: '#334155', glow: '#93c5fd', b1: '#0b101b', b2: '#151e30', win: '#dbeafe', stars: 0.55, sun: false, sunY: 64,  winOp: 0.78 },
    };
    const p = palettes[resolved] || palettes.midnight;
    const celestial = p.sun
      ? `<circle cx="236" cy="${p.sunY}" r="20" fill="#fff3c4" opacity="0.9"/><circle cx="236" cy="${p.sunY}" r="36" fill="${p.glow}" opacity="0.28"/>`
      : `<path d="M248 ${p.sunY} A13 13 0 1 0 262 ${p.sunY + 15} A10 10 0 1 1 248 ${p.sunY} Z" fill="#fef3c7" opacity="0.86"/>`;
    return `
      <svg viewBox="0 0 300 540" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <linearGradient id="spSky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${p.sky1}"/>
            <stop offset="52%" stop-color="${p.sky2}"/>
            <stop offset="86%" stop-color="${p.sky3}"/>
            <stop offset="100%" stop-color="${p.b1}"/>
          </linearGradient>
          <radialGradient id="spHorizonGlow" cx="52%" cy="76%" r="52%">
            <stop offset="0%" stop-color="${p.glow}" stop-opacity="0.48"/>
            <stop offset="60%" stop-color="${p.glow}" stop-opacity="0.14"/>
            <stop offset="100%" stop-color="${p.glow}" stop-opacity="0"/>
          </radialGradient>
        </defs>
        <rect width="300" height="540" fill="url(#spSky)"/>
        <rect width="300" height="540" fill="url(#spHorizonGlow)"/>
        <!-- Twinkling stars in upper sky -->
        <g fill="#ffffff" opacity="${p.stars}" class="wp-stars">
          <circle cx="42" cy="48" r="1.1"/><circle cx="88" cy="34" r="0.9"/><circle cx="242" cy="54" r="1.2"/>
          <circle cx="268" cy="88" r="0.9"/><circle cx="30" cy="112" r="0.8"/><circle cx="195" cy="42" r="1"/>
          <circle cx="122" cy="78" r="0.8"/><circle cx="220" cy="118" r="0.9"/><circle cx="158" cy="56" r="1"/>
        </g>
        ${celestial}
        <!-- Distant misty hills -->
        <path d="M0 398 Q75 362 155 384 T300 374 L300 540 L0 540 Z" fill="${p.b2}" opacity="0.72"/>
        <!-- City skyline silhouettes -->
        <g fill="${p.b1}">
          <rect x="6" y="388" width="32" height="152" rx="2"/>
          <rect x="42" y="360" width="38" height="180" rx="2"/>
          <rect x="86" y="378" width="28" height="162" rx="2"/>
          <rect x="120" y="346" width="44" height="194" rx="3"/>
          <rect x="170" y="370" width="34" height="170" rx="2"/>
          <rect x="210" y="354" width="42" height="186" rx="2"/>
          <rect x="256" y="384" width="38" height="156" rx="2"/>
        </g>
        <!-- Warm glowing apartment windows -->
        <g fill="${p.win}" opacity="${p.winOp}" class="wp-windows">
          <rect x="50" y="374" width="6" height="9" rx="1"/><rect x="62" y="374" width="6" height="9" rx="1"/>
          <rect x="50" y="392" width="6" height="9" rx="1"/><rect x="62" y="408" width="6" height="9" rx="1"/>
          <rect x="129" y="360" width="7" height="10" rx="1"/><rect x="142" y="360" width="7" height="10" rx="1"/>
          <rect x="129" y="378" width="7" height="10" rx="1"/><rect x="142" y="396" width="7" height="10" rx="1"/>
          <rect x="135" y="416" width="8" height="10" rx="1"/>
          <rect x="179" y="384" width="6" height="8" rx="1"/><rect x="191" y="398" width="6" height="8" rx="1"/>
          <rect x="219" y="368" width="7" height="9" rx="1"/><rect x="232" y="384" width="7" height="9" rx="1"/>
          <rect x="219" y="402" width="7" height="9" rx="1"/><rect x="266" y="400" width="6" height="8" rx="1"/>
        </g>
        <!-- Foreground cypress / pine tree silhouettes -->
        <g fill="#070d1c">
          <path d="M-8 540 L18 446 L44 540 Z"/>
          <path d="M24 540 L48 468 L72 540 Z"/>
          <path d="M236 540 L262 454 L288 540 Z"/>
          <path d="M266 540 L292 472 L314 540 Z"/>
          <ellipse cx="150" cy="532" rx="175" ry="26"/>
        </g>
      </svg>`;
  }

  function glossyIcon(id, c1, c2, glyphSvg) {
    return `
      <svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <linearGradient id="g_${id}" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="${c1}"/>
            <stop offset="100%" stop-color="${c2}"/>
          </linearGradient>
          <linearGradient id="s_${id}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#ffffff" stop-opacity="0.38"/>
            <stop offset="48%" stop-color="#ffffff" stop-opacity="0.04"/>
            <stop offset="100%" stop-color="#000000" stop-opacity="0.12"/>
          </linearGradient>
        </defs>
        <rect width="64" height="64" rx="16" fill="url(#g_${id})"/>
        <rect width="64" height="64" rx="16" fill="url(#s_${id})"/>
        <g fill="#ffffff" stroke="#ffffff" stroke-linecap="round" stroke-linejoin="round">${glyphSvg}</g>
      </svg>`;
  }

  const APP_ICONS = {
    messages: glossyIcon('msg', '#34d399', '#059669', '<path stroke="none" d="M32 15c-10.5 0-19 7.2-19 16 0 4.6 2.3 8.7 6 11.6L16 50l9.2-3.4c2.1.6 4.4.9 6.8.9 10.5 0 19-7.2 19-16S42.5 15 32 15z"/>'),
    contacts: glossyIcon('cnt', '#60a5fa', '#2563eb', '<circle cx="32" cy="24" r="8" stroke="none"/><path stroke="none" d="M17 48c0-7.5 6.7-12 15-12s15 4.5 15 12v2H17v-2z"/>'),
    camera:   glossyIcon('cam', '#64748b', '#1e293b', '<path stroke="none" d="M23 19l3-4h12l3 4h6a5 5 0 0 1 5 5v20a5 5 0 0 1-5 5H17a5 5 0 0 1-5-5V24a5 5 0 0 1 5-5h6z"/><circle cx="32" cy="34" r="9" fill="#38bdf8" stroke="#fff" stroke-width="2.5"/>'),
    photos:   glossyIcon('pho', '#fb7185', '#f59e0b', '<rect x="14" y="16" width="36" height="32" rx="6" fill="none" stroke-width="3.2"/><circle cx="25" cy="26" r="3.5" stroke="none"/><path stroke="none" d="M16 44l10-11 8 8 6-6 8 9z"/>'),
    feed:     glossyIcon('fed', '#a855f7', '#6366f1', '<circle cx="32" cy="32" r="16" fill="none" stroke-width="3"/><path fill="none" stroke-width="2.6" d="M16 32h32M32 16c5 5 5 27 0 32M32 16c-5 5-5 27 0 32"/>'),
    bank:     glossyIcon('bnk', '#10b981', '#0f766e', '<path stroke="none" d="M32 14L14 24v3h36v-3L32 14zM18 30h5v14h-5zM29.5 30h5v14h-5zM41 30h5v14h-5zM14 46h36v4H14z"/>'),
    social:   glossyIcon('soc', '#f472b6', '#db2777', '<circle cx="24" cy="26" r="6" stroke="none"/><circle cx="41" cy="28" r="5" stroke="none"/><path stroke="none" d="M13 46c0-5.5 5-9 11-9s11 3.5 11 9v2H13v-2zm22 2c.5-4.5 3.6-7.5 8-7.5 4.2 0 7.5 2.7 8 7.5H35z"/>'),
    business: glossyIcon('biz', '#38bdf8', '#0284c7', '<rect x="15" y="23" width="34" height="24" rx="4" fill="none" stroke-width="3.2"/><path fill="none" stroke-width="3" d="M25 23v-4a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v4M15 33h34"/>'),
    travel:   glossyIcon('trv', '#2dd4bf', '#0d9488', '<path stroke="none" d="M32 14l5 16 13 4-13 4-3 12-4-12-14-4 14-4z"/>'),
    home:     glossyIcon('hom', '#fbbf24', '#ea580c', '<path stroke="none" d="M32 15L14 30h5v18h10V37h6v11h10V30h5L32 15z"/>'),
    fun:      glossyIcon('fun', '#c084fc', '#9333ea', '<rect x="14" y="22" width="36" height="22" rx="10" fill="none" stroke-width="3.2"/><path fill="none" stroke-width="3" d="M24 29v8M20 33h8"/><circle cx="40" cy="31" r="2.2" stroke="none"/><circle cx="44" cy="35" r="2.2" stroke="none"/>'),
    map:      glossyIcon('map', '#4ade80', '#16a34a', '<path stroke="none" d="M32 14c-7.7 0-14 6.1-14 13.7C18 38 32 50 32 50s14-12 14-22.3C46 20.1 39.7 14 32 14zm0 18.5a5 5 0 1 1 0-10 5 5 0 0 1 0 10z"/>'),
    calendar: glossyIcon('cal', '#f87171', '#dc2626', '<rect x="15" y="18" width="34" height="31" rx="5" fill="none" stroke-width="3"/><path fill="none" stroke-width="3" d="M15 27h34M24 14v7M40 14v7"/><rect x="23" y="33" width="6" height="6" rx="1" stroke="none"/><rect x="35" y="33" width="6" height="6" rx="1" stroke="none"/>'),
    rooms:    glossyIcon('rms', '#818cf8', '#4f46e5', '<rect x="14" y="18" width="22" height="16" rx="4" fill="none" stroke-width="2.8"/><rect x="28" y="30" width="22" height="16" rx="4" fill="none" stroke-width="2.8"/>'),
    timers:   glossyIcon('tmr', '#fb923c', '#c2410c', '<circle cx="32" cy="34" r="14" fill="none" stroke-width="3.2"/><path fill="none" stroke-width="3" d="M32 27v7l5 3M26 15h12"/>'),
    classic:  glossyIcon('cls', '#94a3b8', '#475569', '<rect x="21" y="13" width="22" height="38" rx="5" fill="none" stroke-width="3"/><circle cx="32" cy="44" r="2" stroke="none"/>'),
    settings: glossyIcon('set', '#7c8ea6', '#334155', '<circle cx="32" cy="32" r="7" fill="none" stroke-width="3.2"/><path fill="none" stroke-width="3.2" d="M32 15v5M32 44v5M15 32h5M44 32h5M20 20l3.5 3.5M40.5 40.5L44 44M44 20l-3.5 3.5M23.5 40.5L20 44"/>'),
    more:     glossyIcon('mor', '#475569', '#1e293b', '<rect x="17" y="17" width="12" height="12" rx="3" stroke="none"/><rect x="35" y="17" width="12" height="12" rx="3" stroke="none"/><rect x="17" y="35" width="12" height="12" rx="3" stroke="none"/><rect x="35" y="35" width="12" height="12" rx="3" stroke="none"/>'),
  };

  function actionIcon(paths) {
    return '<svg aria-hidden="true" focusable="false" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + paths + '</svg>';
  }
  const NAV = {
    attach: actionIcon('<path d="M8 13.5l7-7a2.1 2.1 0 013 3l-8 8a3.7 3.7 0 01-5.2-5.2l8.4-8.4a5.2 5.2 0 017.4 7.4l-9.2 9.2"/>'),
    payment: actionIcon('<rect x="2.5" y="5" width="19" height="14" rx="3"/><path d="M3 9.5h18M6.5 15h4"/>'),
    smile: actionIcon('<circle cx="12" cy="12" r="9"/><path d="M8 14.5q4 4 8 0M8.8 9.3h.1m6.2 0h.1"/>'),
    back: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>',
    close: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M18 6L6 18M6 6l12 12"/></svg>',
    send: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z"/></svg>',
    plus: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    hudPhone: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#dceaff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2.5" width="12" height="19" rx="3.2" fill="rgba(91,155,255,0.22)"/><path d="M10.5 5.5h3"/><path d="M10 18.5h4"/></svg>',
    hudSettings: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#dceaff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3.4" fill="rgba(140,110,255,0.28)"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7"/></svg>',
  };

  function avatarSvg(name, accent, simId) {
    const color = colorOf(accent, '#5b8def');
    const cleanName = String(name || 'Сим').trim();
    const parts = cleanName.split(/\s+/).filter(Boolean);
    const initials = (parts.length >= 2
      ? (parts[0][0] + parts[1][0])
      : cleanName.slice(0, 2)
    ).toUpperCase() || 'S';

    const sidStr = (simId !== undefined && simId !== null) ? String(simId).trim() : '';
    const isRealId = sidStr.length > 0 && (/^\d{5,}$/.test(sidStr) || /^sim_\d+$/i.test(sidStr));
    const imgTag = isRealId
      ? `<img class="sim-portrait" src="/api/portrait/${encodeURIComponent(sidStr)}.jpg" alt="" loading="eager" decoding="async" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;border-radius:50%;opacity:0;transition:opacity 140ms ease;" />`
      : '';

    return `
      <div class="sim-avatar-wrap" data-sim-avatar="${esc(sidStr)}" style="position:relative;width:100%;height:100%;border-radius:50%;overflow:hidden;background:linear-gradient(135deg,${color},#19233d);display:flex;align-items:center;justify-content:center;">
        <span style="font-weight:700;font-size:42%;line-height:1;letter-spacing:0.03em;color:#f3f6ff;text-shadow:0 1px 3px rgba(0,0,0,0.45);user-select:none;">${esc(initials)}</span>
        ${imgTag}
      </div>`;
  }

  function photoCanvasSvg(photo) {
    if (photo && /^\/api\/(photo_file|portrait)\/[a-zA-Z0-9_.%/-]+$/.test(photo.imageUrl || '')) {
      return `<img src="${esc(photo.imageUrl)}" alt="" style="width:100%;height:100%;object-fit:cover;display:block;" />`;
    }
    photo = photo || {};
    const pal = ['#162447', '#1f4068', '#e43f5a', '#f6c90e'].map((fallback, i) => colorOf((photo.palette || [])[i], fallback));
    const photoId = String(photo.id || '').replace(/[^a-z0-9_-]/gi, '');
    return `
      <svg viewBox="0 0 320 200" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <linearGradient id="ph_${photoId}" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="${pal[0]}"/>
            <stop offset="55%" stop-color="${pal[1]}"/>
            <stop offset="100%" stop-color="${pal[2]}"/>
          </linearGradient>
        </defs>
        <rect width="320" height="200" fill="url(#ph_${photoId})"/>
        <circle cx="245" cy="52" r="24" fill="${pal[3] || '#ffd369'}" opacity="0.82"/>
        <path d="M0 155 Q70 112 150 140 T320 125 L320 200 L0 200 Z" fill="rgba(8,14,28,0.68)"/>
        <rect x="44" y="110" width="38" height="90" fill="rgba(6,10,22,0.82)"/>
        <rect x="92" y="92" width="46" height="108" fill="rgba(6,10,22,0.86)"/>
        <rect x="104" y="108" width="8" height="10" fill="#ffe29a" opacity="0.85"/>
        <rect x="120" y="122" width="8" height="10" fill="#ffe29a" opacity="0.85"/>
        <text x="14" y="186" fill="rgba(255,255,255,0.88)" font-size="11" font-family="Segoe UI, sans-serif">${esc(String(photo.lotName || '').slice(0, 32))}</text>
      </svg>`;
  }

  return { esc, twilightWallpaper, APP_ICONS, NAV, avatarSvg, photoCanvasSvg };
})();
