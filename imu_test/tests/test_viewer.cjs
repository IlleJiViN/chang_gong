const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const poseHeader = fs.readFileSync(path.join(root, 'pose.h'), 'utf8');
const poseSource = poseHeader.match(/R"posejs\(([\s\S]*?)\)posejs"/)[1];
const math = vm.createContext({});
vm.runInContext(poseSource, math);
const {Pose, angles, slerp, matrix} = math.IMU3D;
const close = (actual, expected, tolerance = .2) => assert(Math.abs(actual-expected) < tolerance, `${actual} != ${expected}`);
const frame = (sample_ms, accel_g = [0,0,1], gyro_dps = [0,0,0]) => ({valid:true, sample_ms, accel_g, gyro_dps});
function calibrated(accel = [0,0,1], bias = [0,0,0]) {
    const pose = new Pose();
    for (let t=0;t<=2200;t+=50) pose.update(frame(t,accel,bias));
    assert.equal(pose.calibrating,false);
    pose.bias.forEach((v,i)=>close(v,bias[i],1e-8));
    return pose;
}
const upside = calibrated([0,0,-1],[-4.5,-3.3,1.3]);
for(let t=2250;t<=8000;t+=50) upside.update(frame(t,[0,0,-1],[-4.5,-3.3,1.3]));
angles(upside.relative()).forEach(v=>close(v,0,.01));
for (const axis of [0,1,2]) {
    const pose=calibrated();
    for(let i=1;i<=20;i++) {
        const theta=i*Math.PI/40;
        const accel=axis===0?[0,Math.sin(theta),Math.cos(theta)]:axis===1?[-Math.sin(theta),0,Math.cos(theta)]:[0,0,1];
        const gyro=[0,0,0];gyro[axis]=90;
        pose.update(frame(2200+i*50,accel,gyro));
        close(Math.hypot(...pose.q),1,1e-8);
    }
    close(angles(pose.relative())[axis],90,1);
    pose.center();angles(pose.relative()).forEach(v=>close(v,0,1e-6));
    const before=pose.q.slice();pose.update(frame(3200,[0,0,1],[0,0,90]));
    assert.deepEqual(Array.from(pose.q),Array.from(before),'Duplicate sample must not integrate twice');
    pose.update(frame(6000));angles(pose.relative()).forEach(v=>close(v,0,1e-6));
}
const wrap=new Pose();wrap.calibrating=false;
wrap.update(frame(0xfffffff0));wrap.update(frame(34,[0,0,1],[0,0,90]));
close(angles(wrap.relative())[2],4.5,.1);
assert.equal(wrap.update({...frame(35),valid:false}),false);
const halfAngle = degrees => [Math.cos(degrees*Math.PI/360),0,0,Math.sin(degrees*Math.PI/360)];
close(Math.abs(angles(slerp(halfAngle(179),halfAngle(-179),.5))[2]),180,.01);
const yawMatrix=matrix(halfAngle(90));close(yawMatrix[0],0,1e-8);close(yawMatrix[1],-1,1e-8);
const turn=calibrated();
for(let i=1;i<=200;i++){
    const theta=i*Math.PI/100;
    turn.update(frame(2200+i*20,[0,Math.sin(theta),Math.cos(theta)],[90,0,0]));
}
angles(turn.relative()).forEach(v=>close(v,0,1));
console.log('PASS: 3D pose calibration, inverted rest, roll/pitch/yaw, recenter, duplicates, gaps, clock wrap and shortest rotation');

const page=fs.readFileSync(path.join(root,'page.h'),'utf8');
const script=page.match(/<script>([\s\S]*?)<\/script>/)[1].replace(/requestAnimationFrame\(animate\);refresh\(\);\s*$/, '');
const elements=new Map([...page.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],{textContent:'',style:{},events:{},addEventListener(name,fn){this.events[name]=fn;}}]));
const values=[...page.matchAll(/data-value id="([^"]+)"/g)].map(m=>elements.get(m[1]));
let clock=0,reply,offline=false,fetchCount=0;
const streams=[];
class EventSourceMock {
    constructor(url){assert.equal(url,'/events');streams.push(this);}
    close(){this.closed=true;}
}
const browser=vm.createContext({
    IMU3D:math.IMU3D,performance:{now:()=>clock},AbortController,EventSource:EventSourceMock,
    setTimeout:()=>1,clearTimeout:()=>{},requestAnimationFrame:()=>{},
    document:{hidden:false,getElementById:id=>{assert(elements.has(id),`Missing DOM ID: ${id}`);return elements.get(id);},querySelectorAll:()=>values},
    fetch:async()=>{fetchCount++;if(offline)throw new Error('offline');return {ok:true,json:async()=>reply};}
});
vm.runInContext(script,browser);
const healthy={firmware:'imu_test',ip:'127.0.0.1',rssi_dbm:-40,uptime_ms:3000,sample_period_ms:10,
    imu:{...frame(3000),status:'ok',model:'MPU-6500',model_matches_expected:false,address:'0x68',who_am_i:112,sample_count:300,age_ms:0,accel_raw:[0,0,16384],gyro_raw:[0,0,0]},
    mag:{status:'ok',valid:true,address:'0x0C',who_am_i:72,sample_count:300,age_ms:0,raw:[100,0,-100],ut:[15,0,-15]}};
(async()=>{
    reply=structuredClone(healthy);
    await vm.runInContext('refresh()',browser);
    assert.match(elements.get('board').style.transform,/^matrix3d\(/,'3D must update even if animation frames are paused');
    vm.runInContext('animate(performance.now())',browser);
    assert.equal(elements.get('ar2').textContent,'16384');
    assert.equal(elements.get('mu2').textContent,'-15.000');
    assert.match(elements.get('connection').textContent,/식별값/);
    assert.match(elements.get('board').style.transform,/^matrix3d\(/);
    reply.mag={...reply.mag,valid:false,status:'not_found',raw:null,ut:null};clock+=50;reply.imu.sample_ms+=50;
    await vm.runInContext('refresh()',browser);
    assert.equal(elements.get('mu0').textContent,'—');assert.equal(elements.get('ag2').textContent,'1.0000');
    elements.get('center').events.click();elements.get('calibrate').events.click();
    offline=true;await vm.runInContext('refresh()',browser);vm.runInContext('animate(performance.now())',browser);
    assert(values.every(v=>v.textContent==='—'));assert.match(elements.get('view-state').textContent,/정지/);
    offline=false;reply=structuredClone(healthy);clock+=1000;reply.imu.sample_ms+=1000;reply.uptime_ms+=1000;
    await vm.runInContext('refresh()',browser);
    assert.equal(elements.get('ar2').textContent,'16384');
    assert.equal(streams.length,1);
    const beforeMatrix=elements.get('board').style.transform;
    clock+=50;reply.imu.sample_ms+=50;reply.uptime_ms+=50;reply.imu.gyro_dps=[0,0,90];
    streams[0].onmessage({data:JSON.stringify(reply)});
    assert(Number(elements.get('yaw').textContent)>4,'Streamed gyro motion must rotate the 3D pose');
    assert.notEqual(elements.get('board').style.transform,beforeMatrix);
    const requests=fetchCount;await vm.runInContext('refresh()',browser);
    assert.equal(fetchCount,requests,'Healthy stream must suppress duplicate HTTP polling');
    const older=structuredClone(reply);older.uptime_ms-=10;older.imu.accel_raw[2]=12345;
    streams[0].onmessage({data:JSON.stringify(older)});
    assert.equal(elements.get('ar2').textContent,'16384','Late HTTP/stream packets must not rewind the UI');
    clock+=300;reply.uptime_ms+=300;reply.imu.sample_ms+=300;
    await vm.runInContext('refresh()',browser);
    assert.equal(fetchCount,requests+1,'HTTP polling must resume after stream interruption');
    console.log('PASS: live 3D DOM, numeric values, model warning, partial sensor, buttons and disconnect/recovery');
    console.log('PASS: streamed pose updates, HTTP suppression/fallback and out-of-order packet rejection');
})().catch(error=>{console.error(error);process.exitCode=1;});
