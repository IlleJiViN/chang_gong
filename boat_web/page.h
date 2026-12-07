#pragma once

const char BOAT_PAGE[] PROGMEM = R"boatweb(<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>아틀란티스 조종 테스트</title>
<style>
:root{color-scheme:dark;--bg:#101924;--panel:#1a2736;--line:#344659;--ink:#eef5fc;--muted:#adc0d3;--cyan:#73dacc;--amber:#ffce7d;--red:#ff9d9d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:1060px;margin:0 auto;padding:26px 16px}header{display:flex;justify-content:space-between;align-items:start;gap:16px;flex-wrap:wrap;margin-bottom:20px}
h1{margin:0;font-size:clamp(1.6rem,4vw,2.25rem);letter-spacing:-.035em}h2{margin:0 0 14px;font-size:1.18rem}p{margin:6px 0}.muted{color:var(--muted)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:20px}.layout{display:grid;grid-template-columns:1fr 1.2fr;gap:16px}.outputs{display:grid;gap:16px}
.status,.tag{display:inline-block;border-radius:6px;padding:4px 9px;font-size:.9rem;font-weight:650;background:#2c3b4e;color:var(--muted)}
.status[data-kind="ok"],.tag[data-kind="ok"]{background:#153c39;color:var(--cyan)}.status[data-kind="warn"],.tag[data-kind="warn"]{background:#4a391f;color:var(--amber)}.status[data-kind="error"]{background:#512c31;color:var(--red)}
.actions{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}button{font:inherit;border:1px solid var(--line);border-radius:9px;background:#26374a;color:var(--ink);padding:10px 14px;cursor:pointer}
button:focus-visible{outline:3px solid var(--cyan);outline-offset:3px}button:disabled{opacity:.55;cursor:default}#arm{background:#21645d;border-color:#449d90}#stop{background:#713a40;border-color:#b46a70}
.keys{max-width:282px;display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:20px auto}.key{touch-action:none;user-select:none;padding:8px 3px;min-height:68px}.key b{display:block;font-size:1.5rem;line-height:1.2}.key[aria-pressed="true"]{background:#215d57;border-color:var(--cyan)}
.up{grid-column:2}.left{grid-column:1}.down{grid-column:2}.right{grid-column:3}
.readout{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}.value{font:700 clamp(1.7rem,5vw,2.4rem)/1.2 ui-monospace,monospace;font-variant-numeric:tabular-nums}
.track{position:relative;height:12px;border-radius:8px;background:#101b28;margin:16px 0 5px}.drive-fill{display:block;height:100%;border-radius:8px;background:var(--cyan);width:0}.tick{position:absolute;top:-3px;height:18px;width:2px;background:var(--amber)}
.steer-track:before{content:'';position:absolute;left:50%;top:0;height:100%;width:2px;background:var(--muted)}.knob{position:absolute;left:50%;top:50%;width:16px;height:16px;border:2px solid var(--bg);border-radius:50%;transform:translate(-50%,-50%);background:var(--cyan)}
.scale{display:flex;justify-content:space-between;gap:8px;color:var(--muted);font-size:.88rem}.scale span:last-child{text-align:right}.details{font-variant-numeric:tabular-nums;font-size:.92rem;margin-top:12px}.notes{margin:16px 0 0;font-size:.9rem}
@media(max-width:760px){.layout{grid-template-columns:1fr}.panel{padding:16px}.keys{margin:14px auto}.key{min-height:60px}}
</style>
</head>
<body><main>
<header><div><h1>아틀란티스 조종 테스트</h1><p class="muted" id="device">ESP32 연결 상태 확인 중</p></div><span class="status" id="connection" data-kind="warn" role="status">연결 확인 중</span></header>
<div class="layout">
<section class="panel" aria-labelledby="controls"><h2 id="controls">방향키 조종</h2>
<div class="actions"><button id="arm" type="button" disabled>조작 시작</button><button id="stop" type="button" disabled>정지 · Esc</button></div>
<p id="message" class="muted" role="status">ESP32 연결을 기다리는 중입니다.</p>
<div class="keys" aria-label="누르고 있는 동안 작동하는 방향 버튼">
<button type="button" class="key up" data-key="1" aria-pressed="false" disabled><b>↑</b>전진</button>
<button type="button" class="key left" data-key="4" aria-pressed="false" disabled><b>←</b>좌 조향</button>
<button type="button" class="key down" data-key="2" aria-pressed="false" disabled><b>↓</b>후진</button>
<button type="button" class="key right" data-key="8" aria-pressed="false" disabled><b>→</b>우 조향</button>
</div>
<p class="muted">키나 버튼을 길게 누릅니다. 동시에 조향할 수 있으며, 놓으면 추진은 멈추고 조향은 중앙으로 돌아옵니다.</p>
</section>
<div class="outputs">
<section class="panel" aria-labelledby="drive-title"><h2 id="drive-title">추진 · DRV8833 / DC 모터</h2>
<div class="readout"><strong class="value" id="power">—</strong><span class="tag" id="drive-limit">대기</span></div>
<div class="track" aria-hidden="true"><span class="drive-fill" id="drive-fill"></span><span class="tick" id="drive-min" style="left:70%"></span></div>
<div class="scale"><span>0% 정지</span><span id="min-label">70% 최소 구동</span><span id="max-label">100% 최대</span></div>
<p class="details muted" id="drive-detail">PWM — · STBY —</p>
</section>
<section class="panel" aria-labelledby="servo-title"><h2 id="servo-title">조향 · MG996R</h2>
<div class="readout"><strong class="value" id="steering">—</strong><span class="tag" id="servo-limit">대기</span></div>
<div class="track steer-track" aria-hidden="true"><span class="knob" id="servo-knob"></span></div>
<div class="scale"><span id="left-label">왼쪽 끝</span><span id="center-label">중앙</span><span id="right-label">오른쪽 끝</span></div>
<p class="details muted" id="servo-detail">서보 신호 대기</p>
</section>
</div></div>
<p class="notes muted">표시는 ESP32가 적용한 제어 신호입니다. 모터 회전과 서보 위치는 실물에서 함께 확인하세요.</p>
</main>
<script>
'use strict';
const el = id => document.getElementById(id);
const keys = [...document.querySelectorAll('[data-key]')];
const keyBits = {ArrowUp:1, ArrowDown:2, ArrowLeft:4, ArrowRight:8};
const keyboard = new Set();
const pointers = new Map();
const stopLabels = {timeout:'입력 신호 시간 초과', wifi_lost:'ESP32 Wi-Fi 연결 끊김', pwm_fault:'PWM 출력 오류', operator:'정지 요청', boot:'대기 중'};
let token = '', arming = false, inputBusy = false, inputPending = false, lastSent = 0, epoch = 0;
let connected = false, deviceState = null;
let message = '';

function setTag(id, label, kind = '') {
  el(id).textContent = label;
  el(id).dataset.kind = kind;
}

function heldMask() {
  let mask = 0;
  for (const bit of keyboard) mask |= bit;
  for (const bit of pointers.values()) mask |= bit;
  return mask;
}

function renderControls() {
  el('arm').disabled = !connected || arming || !!token || !!deviceState?.armed || !!deviceState?.fault;
  el('stop').disabled = !token && !arming;
  const mask = heldMask();
  for (const button of keys) {
    button.disabled = !token;
    button.setAttribute('aria-pressed', String(!!(mask & Number(button.dataset.key))));
  }
  const defaultMessage = !connected ? 'ESP32 연결을 기다리는 중입니다.' :
    token ? '조작 중 · 방향키나 화면 버튼을 누르세요' :
    deviceState?.armed ? '다른 화면에서 조작 중입니다.' :
    deviceState?.fault ? '출력 오류 · ESP32 로그를 확인하세요.' : '조작 시작을 누르면 서보가 중앙으로 맞춰집니다.';
  el('message').textContent = message || defaultMessage;
}

function renderStatus(data) {
  deviceState = data;
  connected = true;
  const seconds = Math.floor(data.uptime_ms / 1000);
  el('device').textContent = `ESP32 ${data.ip} · Wi-Fi ${data.rssi} dBm · 가동 ${seconds}초`;
  setTag('connection', data.fault ? '출력 오류' : 'ESP32 연결됨', data.fault ? 'error' : 'ok');
  const {drive, servo, limits} = data;
  const direction = drive.direction > 0 ? '전진' : drive.direction < 0 ? '후진' : '정지';
  el('power').textContent = `${drive.percent}%`;
  el('drive-detail').textContent = `${direction} · PWM ${drive.pwm} / 255 · STBY ${drive.stby ? 'ON' : 'OFF'}`;
  let driveLabel = '구동 중';
  if (drive.reversing) driveLabel = '방향 전환 중';
  else if (!drive.percent) driveLabel = drive.stby ? '구동 준비' : '정지';
  else if (drive.percent === limits.max_percent) driveLabel = '최대 출력';
  else if (drive.percent === limits.min_percent) driveLabel = '최소 구동';
  setTag('drive-limit', driveLabel, /전환|대기/.test(driveLabel) ? 'warn' : drive.percent ? 'ok' : '');
  el('drive-fill').style.width = `${drive.percent / limits.max_percent * 100}%`;
  el('drive-min').style.left = `${limits.min_percent / limits.max_percent * 100}%`;
  el('min-label').textContent = `${limits.min_percent}% 최소 구동`;
  el('max-label').textContent = `${limits.max_percent}% 최대`;
  const position = servo.position;
  el('steering').textContent = !servo.pulse_us ? '—' : position === 0 ? '0%' : `${position < 0 ? '좌' : '우'} ${Math.abs(position)}%`;
  const servoLabel = !servo.pulse_us ? '신호 꺼짐' : position <= -100 ? '왼쪽 끝' : position >= 100 ? '오른쪽 끝' : position === 0 ? '중앙' : '조향 중';
  setTag('servo-limit', servoLabel, servo.pulse_us ? 'ok' : '');
  el('servo-knob').style.left = `${(position + 100) / 2}%`;
  el('servo-knob').hidden = !servo.pulse_us;
  el('servo-detail').textContent = servo.pulse_us ? `서보 PWM ${servo.pulse_us}µs · 50Hz` : '서보 신호 대기';
  el('left-label').textContent = `${limits.left_us}µs 왼쪽 끝`;
  el('center-label').textContent = `${limits.center_us}µs 중앙`;
  el('right-label').textContent = `${limits.right_us}µs 오른쪽 끝`;
  if (token && !data.armed) releaseControl(stopLabels[data.stop_reason] || '조작이 종료됐습니다.');
  renderControls();
}

async function api(path, options = {}) {
  const response = await fetch(path, {cache:'no-store', signal:AbortSignal.timeout(400), ...options});
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  if (response.status !== 204) {
    const data = await response.json();
    if (path !== '/api/arm' && data.firmware !== 'boat_web') throw new Error('unexpected firmware');
    return data;
  }
}

function post(path, currentToken = '', body, keepalive = false) {
  const headers = {'X-Boat-Control':'1'};
  if (currentToken) headers['X-Boat-Session'] = currentToken;
  return api(path, {method:'POST', headers, body, keepalive});
}

function releaseControl(reason) {
  const oldToken = token;
  epoch++;
  token = '';
  arming = false;
  inputPending = false;
  keyboard.clear();
  pointers.clear();
  message = reason;
  renderControls();
  if (oldToken) post('/api/stop', oldToken, undefined, true).catch(() => {});
}

function showOffline() {
  connected = false;
  deviceState = null;
  setTag('connection', 'ESP32 연결 끊김', 'error');
  el('device').textContent = '같은 Wi-Fi와 ESP32 전원을 확인하세요.';
  el('power').textContent = el('steering').textContent = '—';
  el('drive-detail').textContent = 'PWM — · STBY —';
  el('servo-detail').textContent = '서보 신호 확인 불가';
  el('drive-fill').style.width = '0';
  el('servo-knob').hidden = true;
  setTag('drive-limit', '수신 중단', 'warn');
  setTag('servo-limit', '수신 중단', 'warn');
  renderControls();
}

async function sendInput() {
  if (!token || inputBusy) return;
  inputBusy = true;
  inputPending = false;
  lastSent = performance.now();
  const current = token;
  try {
    const status = await post('/api/input', current, heldMask().toString(16));
    if (token === current) renderStatus(status);
  } catch (error) {
    if (token === current) {
      releaseControl('입력 연결이 끊겼습니다. 연결 상태를 확인한 뒤 조작을 다시 시작하세요.');
      showOffline();
    }
  } finally {
    inputBusy = false;
    if (inputPending && token) sendInput();
  }
}

function keysChanged() {
  renderControls();
  inputPending = true;
  sendInput();
}

async function pollStatus() {
  if (token || arming || document.hidden) return;
  const currentEpoch = epoch;
  try {
    const data = await api('/api/status');
    if (epoch === currentEpoch && !token && !arming) renderStatus(data);
  } catch (error) {
    if (epoch === currentEpoch && !token && !arming) showOffline();
  }
}

el('arm').addEventListener('click', async () => {
  if (el('arm').disabled) return;
  const currentEpoch = ++epoch;
  arming = true;
  message = '조작권 연결 중';
  renderControls();
  try {
    const reply = await post('/api/arm');
    if (epoch !== currentEpoch || document.hidden || !document.hasFocus()) {
      await post('/api/stop', reply.token, undefined, true);
      if (epoch === currentEpoch) releaseControl('화면에 다시 초점을 맞춘 뒤 조작을 시작하세요.');
      return;
    }
    token = reply.token;
    message = '';
    arming = false;
    keysChanged();
  } catch (error) {
    if (epoch !== currentEpoch) return;
    arming = false;
    message = '조작을 시작할 수 없습니다. 다른 탭이나 ESP32 상태를 확인하세요.';
    renderControls();
    pollStatus();
  }
});
el('stop').addEventListener('click', () => releaseControl('정지를 요청했습니다.'));

window.addEventListener('keydown', event => {
  if (event.key === 'Escape' && (token || arming)) {
    event.preventDefault();
    releaseControl('정지를 요청했습니다.');
    return;
  }
  const bit = keyBits[event.key];
  if (!token || !bit || event.altKey || event.ctrlKey || event.metaKey) return;
  event.preventDefault();
  if (event.repeat || keyboard.has(bit)) return;
  keyboard.add(bit);
  keysChanged();
});
window.addEventListener('keyup', event => {
  if (!keyboard.delete(keyBits[event.key])) return;
  event.preventDefault();
  keysChanged();
});
for (const button of keys) {
  button.addEventListener('pointerdown', event => {
    if (!token || event.button !== 0) return;
    event.preventDefault();
    button.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, Number(button.dataset.key));
    keysChanged();
  });
  for (const type of ['pointerup','pointercancel','lostpointercapture']) {
    button.addEventListener(type, event => {
      if (pointers.delete(event.pointerId)) keysChanged();
    });
  }
}
function stopOnLeave() {
  if (token || arming) releaseControl('화면이 비활성화되어 조작을 정지했습니다.');
}
window.addEventListener('blur', stopOnLeave);
window.addEventListener('pagehide', stopOnLeave);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) stopOnLeave();
  else pollStatus();
});
setInterval(() => {
  if (token && performance.now() - lastSent >= 100) sendInput();
}, 20);
setInterval(pollStatus, 750);
pollStatus();
</script>
</body></html>)boatweb";
