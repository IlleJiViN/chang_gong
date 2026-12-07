const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, '../page.h'), 'utf8');
const script = html.match(/<script>([\s\S]+)<\/script>/)[1];
const element = () => ({textContent:'', disabled:true, dataset:{}, style:{}, listeners:{},
    addEventListener(name, fn){this.listeners[name] = fn;},
    setAttribute(){}, setPointerCapture(){}});
const elements = new Map([...html.matchAll(/id="([^"]+)"/g)].map(match => [match[1], element()]));
const keys = [1,4,2,8].map(key => ({...element(), dataset:{key}}));
const requests = [];
let nextStatus = {
    firmware:'boat_web', ip:'127.0.0.1', rssi:-45, uptime_ms:1500, armed:false, fault:false,
    drive:{direction:0, percent:0, pwm:0, stby:false, reversing:false},
    servo:{position:0, pulse_us:0},
    limits:{min_percent:70,max_percent:100,left_us:1150,center_us:1500,right_us:1850}
};
const window = element();
const document = {...element(), hidden:false, hasFocus:()=>true,
    getElementById:id=>{assert(elements.has(id), id); return elements.get(id);}, querySelectorAll:()=>keys};
let stalled;
const browser = vm.createContext({window,document,AbortSignal,performance,setInterval:()=>{},
    fetch:async (url, options)=>{
        requests.push({url,...options});
        if (url === '/api/stop') return {ok:true,status:204};
        if (url === '/api/arm') return {ok:true,status:200,json:async()=>({token:'test'})};
        if (url === '/api/input' && stalled) await stalled.promise;
        return {ok:true,status:200,json:async()=>structuredClone(nextStatus)};
    }});
const settle = () => new Promise(resolve => setImmediate(resolve));
const key = (event, value, repeat = false) => window.listeners[event]({key:value,repeat,preventDefault(){}});

(async()=>{
    vm.runInContext(script,browser);
    await settle();
    assert.equal(elements.get('arm').disabled,false);
    nextStatus.armed = true;
    await elements.get('arm').listeners.click();
    await settle();
    assert.equal(requests.at(-1).body,'0');

    nextStatus.drive = {direction:1,percent:70,pwm:179,stby:true,reversing:false};
    key('keydown','ArrowUp');
    await settle();
    assert.equal(requests.at(-1).body,'1');
    assert.equal(elements.get('drive-limit').textContent,'최소 구동');
    assert.match(elements.get('drive-detail').textContent,/179 \/ 255/);
    const count = requests.length;
    key('keydown','ArrowUp',true);
    assert.equal(requests.length,count);

    nextStatus.drive = {...nextStatus.drive,percent:100,pwm:255};
    nextStatus.servo = {position:100,pulse_us:1850};
    keys[3].listeners.pointerdown({button:0,pointerId:8,preventDefault(){}});
    await settle();
    assert.equal(requests.at(-1).body,'9');
    assert.equal(elements.get('drive-limit').textContent,'최대 출력');
    assert.equal(elements.get('servo-limit').textContent,'오른쪽 끝');
    assert.match(elements.get('servo-detail').textContent,/1850µs/);
    keys[3].listeners.pointercancel({pointerId:8});
    await settle();
    assert.equal(requests.at(-1).body,'1');

    // Release while a request is in flight must send the newest (neutral) mask.
    stalled = {};
    stalled.promise = new Promise(resolve=>{stalled.resolve=resolve;});
    key('keydown','ArrowLeft');
    key('keyup','ArrowUp');
    key('keyup','ArrowLeft');
    assert.equal(requests.at(-1).body,'5');
    const unblock = stalled.resolve;
    stalled = null;
    unblock();
    await settle();
    assert.equal(requests.at(-1).body,'0');
    window.listeners.blur();
    assert.equal(requests.at(-1).url,'/api/stop');
    assert.equal(requests.at(-1).headers['X-Boat-Session'],'test');
    const stopped = requests.length;
    key('keydown','ArrowUp');
    assert.equal(requests.length,stopped);

    nextStatus.armed = false;
    await vm.runInContext('pollStatus()',browser);
    assert.equal(elements.get('arm').disabled,false);
    console.log('PASS: ready, key repeat, simultaneous steering, PWM/limit display, input release and focus-loss stop');
})().catch(error=>{console.error(error);process.exitCode=1;});
