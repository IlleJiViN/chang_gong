#pragma once

const char IMU_PAGE[] PROGMEM = R"html(<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>실시간 IMU 3D</title>
<style>
:root{color-scheme:light;--ink:#182639;--muted:#58687b;--line:#dbe3eb;--accent:#087e8b}
*{box-sizing:border-box}body{font:15px/1.5 system-ui,sans-serif;max-width:1080px;margin:24px auto;padding:0 16px;color:var(--ink);background:#f1f5f9}
h1{font-size:1.8rem;margin-bottom:8px}h2{font-size:1.1rem;margin:0 0 10px}section{background:#fff;padding:18px;margin:16px 0;border:1px solid var(--line);border-radius:14px}
.meta{color:var(--muted);font-size:.86rem}.health{font-weight:600}.toolbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.toolbar .meta{margin-left:auto}
button{font:inherit;padding:8px 12px;border:1px solid #acbac9;border-radius:8px;background:#fff;color:var(--ink);cursor:pointer}button:hover{background:#e9f5f6}button:disabled{opacity:.5;cursor:default}
#connection{padding:10px 13px;background:#e2eef7;border-radius:9px}a{color:#075a84}code{overflow-wrap:anywhere}
.viewport{height:360px;position:relative;overflow:hidden;border-radius:10px;background:radial-gradient(ellipse at 50% 45%,#23364d,#0a1525 85%);perspective:800px;margin-top:14px}
.camera{position:absolute;inset:0;transform-style:preserve-3d;transform:rotateX(48deg) rotateZ(-25deg)}
.floor{position:absolute;left:50%;top:50%;width:600px;height:600px;background-image:linear-gradient(#7496b325 1px,transparent 1px),linear-gradient(90deg,#7496b325 1px,transparent 1px);background-size:40px 40px;transform:translate(-50%,-50%) translateZ(-70px);border:1px solid #7496b33b}
#board{position:absolute;width:260px;height:160px;left:50%;top:50%;margin:-80px 0 0 -130px;transform-style:preserve-3d;will-change:transform}
.face{position:absolute;left:50%;top:50%;backface-visibility:hidden;border:1px solid #8ae6d4}
.top,.bottom{width:260px;height:160px;border-radius:7px;background:#087c79;transform:translate(-50%,-50%) translateZ(8px)}
.top{background:repeating-linear-gradient(90deg,transparent 0 31px,#56c7ad36 32px 33px),#087c79;box-shadow:inset 0 0 0 7px #25a594}
.bottom{transform:translate(-50%,-50%) rotateY(180deg) translateZ(8px);background:#075851}
.side-x{width:16px;height:160px;background:#064f4d;transform:translate(-50%,-50%) rotateY(90deg) translateZ(130px)}
.side-x.other{transform:translate(-50%,-50%) rotateY(-90deg) translateZ(130px)}
.side-y{width:260px;height:16px;background:#095b58;transform:translate(-50%,-50%) rotateX(90deg) translateZ(80px)}
.side-y.other{transform:translate(-50%,-50%) rotateX(-90deg) translateZ(80px)}
.chip{position:absolute;width:70px;height:70px;left:95px;top:45px;background:#1a2431;border:5px solid #657482;box-shadow:3px 4px 0 #052e32;display:grid;place-content:center;color:#d9f4f1;text-align:center;font:700 13px/1.3 system-ui}
.pins{position:absolute;left:34px;bottom:13px;width:192px;height:12px;background:repeating-linear-gradient(90deg,#e8c768 0 10px,transparent 10px 20px)}
.hole{position:absolute;width:13px;height:13px;border:3px solid #a7d1b8;border-radius:50%;background:#102333}.h1{left:10px;top:10px}.h2{right:10px;top:10px}.h3{left:10px;bottom:10px}.h4{right:10px;bottom:10px}
.axis{position:absolute;display:block;color:#fff;font:bold 13px system-ui;text-shadow:0 1px 3px #000}.axis-x{right:20px;top:74px;color:#ffacac}.axis-y{left:120px;top:15px;color:#c3ffb3}.axis-z{left:124px;top:72px;color:#abdcff;transform:translateZ(48px)}
.legend{position:absolute;bottom:10px;left:14px;color:#bed0e5;font-size:.8rem;pointer-events:none}.legend span{margin-right:16px}#view-state{position:absolute;right:12px;top:10px;padding:5px 8px;border-radius:6px;background:#071626b5;color:#d5e6f8;font-size:.8rem}
.angles{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:14px}.angle{background:#edf4f8;padding:12px;border-radius:10px}.angle span{display:block;color:var(--muted);font-size:.8rem}.angle strong{font:600 30px/1.4 ui-monospace,monospace}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{padding:8px;text-align:right;border-bottom:1px solid #e8ecf1}th:first-child,td:first-child{text-align:left}td{font-family:ui-monospace,monospace}
@media(max-width:550px){.viewport{height:280px}.angle strong{font-size:23px}section{padding:12px}th,td{padding:7px 3px;font-size:.85rem}.toolbar .meta{margin-left:0;width:100%}}
</style></head><body>
<h1>실시간 IMU 3D</h1>
<p id="connection" role="status">ESP32에 연결 중…</p><p class="meta" id="device">측정값 수신 대기</p>
<section><h2>센서 움직임 · 3D 자세</h2>
<div class="toolbar"><button id="center" type="button">현재 자세를 기준으로</button><button id="calibrate" type="button">자이로 영점 다시 맞추기</button><span class="meta" id="rate">수신 속도 측정 중</span></div>
<div class="viewport" role="img" aria-label="센서의 기울기와 회전을 따라 움직이는 3D 보드">
<div class="camera"><div class="floor"></div><div id="board">
<div class="face top"><i class="hole h1"></i><i class="hole h2"></i><i class="hole h3"></i><i class="hole h4"></i><div class="chip">IMU<br>3D</div><div class="pins"></div><span class="axis axis-x">X →</span><span class="axis axis-y">Y ↑</span></div>
<div class="face bottom"></div><div class="face side-x"></div><div class="face side-x other"></div><div class="face side-y"></div><div class="face side-y other"></div><span class="axis axis-z">Z</span>
</div></div><span id="view-state">센서 데이터 대기</span><div class="legend"><span style="color:#ffacac">X 좌우</span><span style="color:#c3ffb3">Y 앞뒤</span><span style="color:#abdcff">Z 위아래</span></div></div>
<div class="angles"><div class="angle"><span>Roll · 좌우 기울기</span><strong data-value id="roll">—</strong>°</div><div class="angle"><span>Pitch · 앞뒤 기울기</span><strong data-value id="pitch">—</strong>°</div><div class="angle"><span>Yaw · 상대 회전</span><strong data-value id="yaw">—</strong>°</div></div>
<p class="meta" id="calibration">처음 약 2초간 센서를 가만히 놓아 자이로 영점을 맞춰 주세요.</p>
<p class="meta">3D 자세는 가속도·자이로를 조합합니다. Yaw는 시작 방향 기준의 상대 회전이며, 나침반의 절대 방위각과는 다릅니다. 아래 수치는 보정 전 센서 환산값입니다.</p>
</section>
<section><h2>가속도·자이로 <span id="imu-health" class="health">—</span></h2><p class="meta" id="imu-meta">주소 0x68 · 식별값 확인 대기</p>
<table><thead><tr><th scope="col">측정값</th><th scope="col">X</th><th scope="col">Y</th><th scope="col">Z</th></tr></thead><tbody>
<tr><th scope="row">가속도 원시값</th><td data-value id="ar0">—</td><td data-value id="ar1">—</td><td data-value id="ar2">—</td></tr>
<tr><th scope="row">가속도 (g)</th><td data-value id="ag0">—</td><td data-value id="ag1">—</td><td data-value id="ag2">—</td></tr>
<tr><th scope="row">자이로 원시값</th><td data-value id="gr0">—</td><td data-value id="gr1">—</td><td data-value id="gr2">—</td></tr>
<tr><th scope="row">각속도 (°/s)</th><td data-value id="gd0">—</td><td data-value id="gd1">—</td><td data-value id="gd2">—</td></tr>
</tbody></table><p class="meta">가속도 합성: <span data-value id="norm">—</span> g · 정지 상태에서 약 1g</p></section>
<section><h2>지자기 <span id="mag-health" class="health">—</span></h2><p class="meta" id="mag-meta">주소 0x0C · 식별값 확인 대기</p>
<table><thead><tr><th scope="col">측정값</th><th scope="col">X</th><th scope="col">Y</th><th scope="col">Z</th></tr></thead><tbody>
<tr><th scope="row">지자기 원시값</th><td data-value id="mr0">—</td><td data-value id="mr1">—</td><td data-value id="mr2">—</td></tr>
<tr><th scope="row">자기장 (µT)</th><td data-value id="mu0">—</td><td data-value id="mu1">—</td><td data-value id="mu2">—</td></tr>
</tbody></table><p class="meta">센서를 돌려 값의 변화를 확인하세요. 주변 금속과 모터 자석은 지자기 값에 영향을 줍니다.</p></section>
<section><h2>확인 방법</h2><p>처음 2초는 정지한 뒤 기울이거나 돌려 보세요. 3D 보드와 숫자가 함께 반응합니다. 화면의 기준을 바꾸려면 ‘현재 자세를 기준으로’를 누릅니다.</p>
<p>응답이 없으면 전원을 끄고 3.3V·GND·SDA(GPIO21)·SCL(GPIO22), NCS→3.3V, AD0·FSYNC→GND를 확인합니다.</p><p>모터 드라이버는 정지 상태로 유지됩니다. <a href="/api/imu">JSON 측정값 보기</a></p></section>
<script src="/pose.js"></script><script>
'use strict';
const labels={ok:'정상 수신',not_initialized:'초기화 대기',i2c_begin_failed:'I²C 시작 실패',not_found:'센서 응답 없음',wrong_identity:'센서 식별값 불일치',init_failed:'초기화 실패',mpu_unavailable:'MPU 응답 대기',waiting_data:'새 데이터 대기',read_error:'I²C 읽기 실패',overflow:'자기장 측정 범위 초과',stale:'데이터 갱신 지연'};
const pose=new IMU3D.Pose();
let shown=[1,0,0,0],lastPacket=-Infinity,lastAnimation=performance.now(),rateStart=lastAnimation,received=0,rendered=0,firstSample=null,hasAnimated=false;
let stream=null,lastStreamPacket=-Infinity,lastDeviceUptime=null;
function text(id,value){const el=document.getElementById(id);if(el.textContent!==value)el.textContent=value;}
function vector(prefix,values,digits){for(let i=0;i<3;i++)text(prefix+i,values&&Number.isFinite(values[i])?values[i].toFixed(digits):'—');}
function info(id,s){text(id+'-health',labels[s.status]||s.status);const who=s.who_am_i===null?'미확인':'0x'+s.who_am_i.toString(16).toUpperCase();text(id+'-meta',`주소 ${s.address} · 식별값 ${who} · 샘플 ${s.sample_count}개 · 마지막 측정 ${s.age_ms===null?'없음':s.age_ms+' ms 전'}`);}
function drawBoard(q){document.getElementById('board').style.transform='matrix3d('+IMU3D.matrix(q).join(',')+')';rendered++;}
function viewState(live){text('view-state',live?pose.calibrating?'영점 수집 중 · 움직임 표시 중':'실시간 자세 표시':'데이터 대기 · 3D 정지');}
document.getElementById('center').addEventListener('click',()=>{pose.center();shown=[1,0,0,0];});
document.getElementById('calibrate').addEventListener('click',()=>pose.calibrate());
function update(data){
 if(data.firmware!=='imu_test')throw new Error('다른 펌웨어 응답');
 if(lastDeviceUptime!==null&&data.uptime_ms<lastDeviceUptime){
  if(lastDeviceUptime-data.uptime_ms<1000)return;
  pose.lastMs=null;firstSample=null;
 }
 lastDeviceUptime=data.uptime_ms;
 lastPacket=performance.now();received++;
 if(!firstSample)firstSample={count:data.imu.sample_count,uptime:data.uptime_ms};
 text('connection',data.imu.model_matches_expected===false?'연결됨 · 센서 식별값이 예상 모델과 다릅니다. 측정값은 아래에서 확인하세요':data.imu.valid&&data.mag.valid?'연결됨 · 9축 데이터 수신 중':'ESP32 연결됨 · 센서별 상태를 확인하세요');
 text('device',`센서 ${data.imu.model||'MPU-9250'} · IP ${data.ip} · 신호 ${data.rssi_dbm} dBm · 가동 ${Math.floor(data.uptime_ms/1000)}초 · 목표 측정 ${Math.round(1000/data.sample_period_ms)} Hz`);
 info('imu',data.imu);info('mag',data.mag);
 vector('ar',data.imu.valid?data.imu.accel_raw:null,0);vector('ag',data.imu.valid?data.imu.accel_g:null,4);vector('gr',data.imu.valid?data.imu.gyro_raw:null,0);vector('gd',data.imu.valid?data.imu.gyro_dps:null,3);
 vector('mr',data.mag.valid?data.mag.raw:null,0);vector('mu',data.mag.valid?data.mag.ut:null,3);text('norm',data.imu.valid?Math.hypot(...data.imu.accel_g).toFixed(3):'—');
 const valid=pose.update(data.imu);
 if(valid){
  const target=pose.relative(),angles=IMU3D.angles(target);['roll','pitch','yaw'].forEach((id,i)=>text(id,angles[i].toFixed(1)));
  // Some embedded/offscreen browsers pause animation frames while timers run.
  if(!hasAnimated||lastPacket-lastAnimation>100){shown=target;drawBoard(shown);viewState(true);}
 }else {['roll','pitch','yaw'].forEach(id=>text(id,'—'));viewState(false);}
 text('calibration',pose.calibrating?`자이로 영점 수집 ${Math.round(pose.calibrationProgress*100)}% · 약 2초간 가만히 놓아주세요`:`영점 보정 완료 · 자이로 오프셋 ${pose.bias.map(v=>v.toFixed(2)).join(' / ')} °/s`);
 if(lastPacket-rateStart>=1000){
  const elapsed=(lastPacket-rateStart)/1000,deviceElapsed=(data.uptime_ms-firstSample.uptime)/1000;
  const hz=deviceElapsed>0?Math.max(0,Math.round((data.imu.sample_count-firstSample.count)/deviceElapsed)):0;
  text('rate',`센서 ${hz} Hz · 수신 ${Math.round(received/elapsed)} Hz · 화면 ${Math.round(rendered/elapsed)} fps`);
  rateStart=lastPacket;received=rendered=0;firstSample={count:data.imu.sample_count,uptime:data.uptime_ms};
 }
}
async function refresh(){
 if(document.hidden){setTimeout(refresh,250);return;}
 if(performance.now()-lastStreamPacket<250){setTimeout(refresh,50);return;}
 const started=performance.now(),controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),1000);
 try{const response=await fetch('/api/imu',{cache:'no-store',signal:controller.signal});if(!response.ok)throw new Error('HTTP '+response.status);update(await response.json());}
 catch(error){pose.invalidate();viewState(false);text('connection','ESP32 수신 중단 · Wi-Fi와 외부 전원을 확인하세요');text('imu-health','수신 중단');text('mag-health','수신 중단');document.querySelectorAll('[data-value]').forEach(el=>el.textContent='—');}
 finally{clearTimeout(timeout);setTimeout(refresh,Math.max(0,50-(performance.now()-started)));}
}
function connectStream(){
 if(typeof EventSource!=='function')return;
 stream=new EventSource('/events');
 stream.onmessage=event=>{try{update(JSON.parse(event.data));lastStreamPacket=performance.now();}catch(error){stream.close();}};
 // EventSource reconnects automatically; polling covers the interruption.
 stream.onerror=()=>{};
}
function animate(now){
 const dt=Math.max(0,Math.min(.1,(now-lastAnimation)/1000));lastAnimation=now;hasAnimated=true;
 const live=pose.valid&&now-lastPacket<500;
 if(live)shown=IMU3D.slerp(shown,pose.relative(),1-Math.exp(-dt/.035));
 drawBoard(shown);viewState(live);
 requestAnimationFrame(animate);
}
connectStream();
requestAnimationFrame(animate);refresh();
</script></body></html>)html";
