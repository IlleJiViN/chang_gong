#pragma once

const char IMU_POSE_JS[] PROGMEM = R"posejs((()=>{
'use strict';
const RAD=Math.PI/180, DEG=180/Math.PI;
const normalize=q=>{const n=Math.hypot(...q);return n>1e-9?q.map(v=>v/n):[1,0,0,0];};
const multiply=(a,b)=>[
 a[0]*b[0]-a[1]*b[1]-a[2]*b[2]-a[3]*b[3],
 a[0]*b[1]+a[1]*b[0]+a[2]*b[3]-a[3]*b[2],
 a[0]*b[2]-a[1]*b[3]+a[2]*b[0]+a[3]*b[1],
 a[0]*b[3]+a[1]*b[2]-a[2]*b[1]+a[3]*b[0]
];
const inverse=q=>[q[0],-q[1],-q[2],-q[3]];
function fromGravity(a){
 const n=Math.hypot(...a);if(n<1e-6)return [1,0,0,0];
 const [x,y,z]=a.map(v=>v/n);
 return z<-.999999?[0,1,0,0]:normalize([1+z,y,-x,0]);
}
function slerp(a,b,t){
 let dot=a.reduce((sum,v,i)=>sum+v*b[i],0);
 if(dot<0){b=b.map(v=>-v);dot=-dot;}
 if(dot>.9995)return normalize(a.map((v,i)=>v+t*(b[i]-v)));
 const theta=Math.acos(Math.min(1,dot)),denom=Math.sin(theta);
 const k0=Math.sin((1-t)*theta)/denom,k1=Math.sin(t*theta)/denom;
 return a.map((v,i)=>k0*v+k1*b[i]);
}
function angles(q){
 const [w,x,y,z]=q;
 return [Math.atan2(2*(w*x+y*z),1-2*(x*x+y*y))*DEG,
  Math.asin(Math.max(-1,Math.min(1,2*(w*y-z*x))))*DEG,
  Math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))*DEG];
}
function matrix(q){
 // Sensor +Y points up; CSS +Y points down. Change basis on both sides.
 const [w,x,y,z]=[q[0],-q[1],q[2],-q[3]];
 return [1-2*(y*y+z*z),2*(x*y+w*z),2*(x*z-w*y),0,
  2*(x*y-w*z),1-2*(x*x+z*z),2*(y*z+w*x),0,
  2*(x*z+w*y),2*(y*z-w*x),1-2*(x*x+y*y),0,0,0,0,1];
}
class Pose {
 constructor(){
  this.q=[1,0,0,0];this.reference=[1,0,0,0];this.bias=[0,0,0];
  this.lastMs=null;this.valid=false;this.calibrating=true;this.window=[];
  this.calibrationProgress=0;
 }
 center(){this.reference=this.q.slice();}
 calibrate(){this.window=[];this.calibrating=true;this.calibrationProgress=0;}
 invalidate(){this.valid=false;}
 update(imu){
  const a=imu.accel_g,g=imu.gyro_dps;
  if(!imu.valid||!a||!g||a.length!==3||g.length!==3||
    ![...a,...g].every(Number.isFinite)||!Number.isFinite(imu.sample_ms)){
   this.invalidate();return false;
  }
  const stamp=imu.sample_ms>>>0;
  if(this.lastMs===stamp)return this.valid;
  const dt=this.lastMs===null?0:((stamp-this.lastMs)>>>0)/1000;
  if(this.lastMs===null||dt>.25){this.q=fromGravity(a);this.center();}
  this.lastMs=stamp;this.valid=true;
  if(this.calibrating){
   // A two-second stationary window estimates constant gyro offset, not heading.
   const n=Math.hypot(...a);
   if(n<.92||n>1.08||Math.hypot(...g)>12){this.window=[];}
   else {
    this.window.push({a:a.slice(),g:g.slice(),stamp});
    while(this.window.length>1&&((stamp-this.window[0].stamp)>>>0)>2200)this.window.shift();
    const count=this.window.length;
    const mean=g.map((_,axis)=>this.window.reduce((sum,s)=>sum+s.g[axis],0)/count);
    const moving=[0,1,2].some(axis=>{
     const variance=this.window.reduce((sum,s)=>sum+(s.g[axis]-mean[axis])**2,0)/count;
     const values=this.window.map(s=>s.a[axis]);
     return variance>.16||Math.max(...values)-Math.min(...values)>.035;
    });
    if(moving)this.window=[{a:a.slice(),g:g.slice(),stamp}];
    else if(count>=10&&((stamp-this.window[0].stamp)>>>0)>=1900){
     this.bias=mean;this.calibrating=false;this.q=fromGravity(a);this.center();
    }
   }
   this.calibrationProgress=this.calibrating&&this.window.length?
    Math.min(1,((stamp-this.window[0].stamp)>>>0)/1900):this.calibrating?0:1;
  }
  if(dt>0&&dt<=.25){
   const omega=g.map((v,i)=>(v-this.bias[i])*RAD);
   const predicted=multiply(this.q,[0,...omega]);
   this.q=normalize(this.q.map((v,i)=>v+.5*predicted[i]*dt));
   const [w,x,y,z]=this.q,n=Math.hypot(...a);
   if(n>.8&&n<1.2){
    const [ax,ay,az]=a.map(v=>v/n);
    const vx=2*(x*z-w*y),vy=2*(w*x+y*z),vz=w*w-x*x-y*y+z*z;
    const correction=[2.5*(ay*vz-az*vy),2.5*(az*vx-ax*vz),2.5*(ax*vy-ay*vx)];
    const dq=multiply(this.q,[0,...correction]);
    this.q=normalize(this.q.map((v,i)=>v+.5*dq[i]*dt));
   }
  }
  return true;
 }
 relative(){return normalize(multiply(inverse(this.reference),this.q));}
}
globalThis.IMU3D={Pose,normalize,multiply,inverse,fromGravity,slerp,angles,matrix};
})();)posejs";
