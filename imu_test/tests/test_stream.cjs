const assert = require('node:assert/strict');
const {setTimeout:sleep} = require('node:timers/promises');
const address = process.argv[2];
if (!address) { console.error('Usage: node test_stream.cjs ESP32_HOST_OR_IP'); process.exit(1); }
const base = 'http://' + address;
const controller = new AbortController();
const deadline = setTimeout(()=>controller.abort(),10000);
(async()=>{
    try {
        const response = await fetch(base+'/events',{signal:controller.signal});
        assert.equal(response.status,200);
        assert.match(response.headers.get('content-type'),/text\/event-stream/);
        const reader = response.body.getReader(),decoder=new TextDecoder();
        const frames=[],times=[];
        let buffer='';
        const readFrames=(async()=>{
            while(frames.length<60){
                const {value,done}=await reader.read();
                assert(!done,'Stream ended early');
                buffer+=decoder.decode(value,{stream:true});
                let boundary;
                while((boundary=buffer.indexOf('\n\n'))>=0){
                    const event=buffer.slice(0,boundary);buffer=buffer.slice(boundary+2);
                    const line=event.split('\n').find(s=>s.startsWith('data: '));
                    if(!line)continue;
                    const data=JSON.parse(line.slice(6));
                    assert.equal(data.firmware,'imu_test');
                    assert.equal(data.sample_period_ms,10);
                    assert(data.imu.valid&&data.mag.valid,'Stream must contain fresh 9-axis samples');
                    assert(data.imu.age_ms<=300&&data.mag.age_ms<=300,'Stale streamed sample');
                    frames.push(data);times.push(performance.now());
                }
            }
        })();
        // A retained event socket must not monopolize WebServer's request slot.
        const readRest=(async()=>{
            for(let i=0;i<3;i++){
                await sleep(250);
                const response=await fetch(base+'/api/imu',{signal:AbortSignal.timeout(2500)});
                assert.equal(response.status,200);
                assert.equal((await response.json()).firmware,'imu_test');
            }
        })();
        await Promise.all([readFrames,readRest]);
        const first=frames[0],last=frames.at(-1);
        assert(last.imu.sample_count>first.imu.sample_count,'Frozen sensor stream');
        const hz=(frames.length-1)*1000/(times.at(-1)-times[0]);
        const sensorHz=(last.imu.sample_count-first.imu.sample_count)*1000/(last.uptime_ms-first.uptime_ms);
        const gaps=times.slice(1).map((t,i)=>t-times[i]).sort((a,b)=>a-b);
        assert(hz>=10,`Stream too slow: ${hz.toFixed(1)} Hz`);
        console.log(JSON.stringify({stream_frames:frames.length,receive_hz:hz,sensor_hz:sensorHz,gap_p95_ms:gaps[Math.floor(gaps.length*.95)],rest_during_stream:'PASS'}));
        console.log('PASS: sustained streaming, fresh 9-axis values and concurrent REST diagnostics');
    } finally { clearTimeout(deadline);controller.abort(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
