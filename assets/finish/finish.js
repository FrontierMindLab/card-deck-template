/**
 * A surface effect only. No decision, storage, clipboard, timer polling, network, or device identity.
 * The host passes pointer events after its own checks. Keep drag / selection in the host.
 */
function createWalletFinish({card,button,label,announce=()=>{},quiet=()=>false,blocked=()=>false,
  t=zh=>zh,bindCopy=(el,value)=>{el.textContent=value},
  ariaLabel=(el,value)=>el.setAttribute("aria-label",value),
  ignore=target=>!!target.closest("button,input,select,textarea,a"),options={}}){
  options={enabled:true,tilt:false,intensity:1,maxDegrees:3.1,sensorTimeout:3600,...options};
  const limit=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  const zero={x:.68,y:.34,k:0};
  let face=null,field=null,pressBox=null,source="off",hover=false,light=null;
  let frame=0,lastTime=0,present={...zero},goal=zero;
  let velocity,film,hot=null;
  function resetOptics(){velocity={x:0,y:0,k:0};film={...present}}
  resetOptics();
  let power=options.intensity,depth=options.maxDegrees;
  const mq=window.matchMedia?.("(prefers-reduced-motion: reduce)");
  const reduced=()=>quiet()||mq?.matches===true;
  const css=(key,value)=>card.style.setProperty("--wf-"+key,value);
  const rounded=n=>Math.round(n*100)/100;
  const attr=["x","y","glow","axis","scroll","fall","slant","lift","rotate","dx","dy","shadow-x","shadow-y","blur","power"];
  let entry=null;
  function draw(){
    if(!face)return;
    const {x,y,k}=present,u=(x-.5)*2,v=(y-.5)*2;
    const energy=limit(Math.hypot(velocity.x,velocity.y)*.085,0,1);
    const axis=rounded(114+(film.y-.4)*27+(x-film.x)*22)+"deg";
    // All headers inherit one light. No per-card motion loops, observers or listeners.
    if(field){
      field.style.setProperty("--wf-x",rounded(100*x)+"%");
      field.style.setProperty("--wf-y",rounded(100*y)+"%");
      field.style.setProperty("--wf-lift",rounded(k));
      field.style.setProperty("--wf-power",power);
      field.style.setProperty("--wf-axis",axis);
      field.style.setProperty("--wf-glow",rounded(energy));
      if(face===field)return;
    }
    const declination=Math.hypot(u,v);
    css("x",rounded(x*100)+"%");css("y",rounded(y*100)+"%");
    css("axis",axis);css("glow",rounded(energy));
    css("scroll",rounded((film.x-zero.x)*45)+"%");
    css("fall",rounded((film.y-zero.y)*27)+"%");
    css("slant",rounded((film.y-zero.y)*31+(x-zero.x)*10)+"deg");
    css("lift",Math.round(k*1000)/1000);
    css("rotate",declination>.001&&k>.005?
      rounded(-v)+" "+rounded(u)+" 0 "+rounded(Math.min(1,declination)*k*depth)+"deg":"0 1 0 0deg");
    css("dx",rounded(u*k*3.2)+"px");css("dy",rounded(v*k*2.1)+"px");
    css("shadow-x",rounded(-u*k*10)+"px");css("shadow-y",rounded(7+(7-v*6)*k)+"px");
    css("blur",rounded(17+k*11)+"px");
  }
  function stopFrame(){
    if(frame)cancelAnimationFrame(frame);
    frame=0;lastTime=0;
  }
  function step(now){
    frame=0;
    if(!face||reduced()||document.hidden){reset();return}
    const dt=lastTime?limit(now-lastTime,4,40):16;
    lastTime=now;
    // Critically damped near the finger, softer on release. Film trails the specular point.
    // Small bounded substeps keep the response consistent at 30 / 60 / 120 Hz.
    const w=pressBox?46:goal.k===0?17:hover?31:24;
    const count=Math.ceil(dt/8),h=dt/count/1000;
    const damping=goal.k===0 ? .78 : .93;
    let distance=0;
    for(const key of ["x","y","k"]){
      for(let i=0;i<count;i++){
        velocity[key]+=((goal[key]-present[key])*w*w-2*damping*w*velocity[key])*h;
        present[key]=limit(present[key]+h*velocity[key],0,1);
      }
      distance=Math.max(distance,Math.abs(goal[key]-present[key]),Math.abs(velocity[key])/w);
    }
    const follow=1-Math.exp(-dt/54);
    for(const key of ["x","y"]){
      film[key]+=(present[key]-film[key])*follow;
      distance=Math.max(distance,Math.abs(present[key]-film[key]));
    }
    if(distance>.0015)frame=requestAnimationFrame(step);
    else{present={...goal};resetOptics();lastTime=0}
    draw();
  }
  function aim(x,y,k){
    if(!face||reduced()||document.hidden)return;
    goal={x:limit(x,.025,.975),y:limit(y,.06,.94),k};
    if(!frame)frame=requestAnimationFrame(step);
  }
  function settle(){
    const pt=source==="on"&&light&&!blocked()?light:zero;
    aim(pt.x,pt.y,pt.k);
  }
  function pointerPoint(e,r){
    const x=(e.clientX-r.left)/Math.max(1,r.width);
    const y=(e.clientY-r.top)/Math.max(1,r.height);
    return [x,y];
  }
  function press(e){
    if(!face||face===field||reduced()||blocked())return;
    hover=false;entry?.cancel();
    pressBox=face.getBoundingClientRect();
    const [x,y]=pointerPoint(e,pressBox);aim(x,y,1);
  }
  function move(e){
    if(!pressBox)return;
    const [x,y]=pointerPoint(e,pressBox);aim(x,y,1);
  }
  function release(){
    if(!pressBox)return;
    pressBox=null;settle();
  }
  function hoverMove(e){
    if(e.pointerType!=="mouse"||e.buttons||pressBox||blocked()||reduced()||ignore(e.target))return;
    hover=true;entry?.cancel();
    const [x,y]=pointerPoint(e,face.getBoundingClientRect());aim(x,y,.8);
  }
  function highlight(target){
    const row=target?.closest?.("[data-wf-field] > *")||null;
    if(row===hot)return;
    if(hot)delete hot.dataset.wfNear;
    hot=row;
    if(hot)hot.dataset.wfNear="";
  }
  function fieldMove(e){
    if(pressBox||e.isPrimary===false||blocked()||reduced())return;
    hover=true;
    highlight(e.target);
    const [x,y]=pointerPoint(e,field.getBoundingClientRect());aim(x,y,.84);
  }
  function fieldScroll(){
    if(!field||face!==field||blocked()||reduced())return;
    highlight(null);
    // Content slides past the light during native scrolling. Do not intercept touch events.
    field.style.setProperty("--wf-pan",rounded(Math.sin(field.scrollTop/152)*11)+"%");
  }
  const fieldEvents={pointermove:fieldMove,pointerdown:fieldMove,pointerup:leave,
    pointercancel:leave,pointerleave:leave,scroll:fieldScroll};
  function leave(){
    highlight(null);
    if(!hover)return;
    hover=false;if(!pressBox)settle();
  }
  function reset(){
    stopFrame();entry?.cancel();entry=null;
    hover=false;pressBox=null;goal=zero;present={...zero};resetOptics();highlight(null);
    if(face)draw();
  }
  function unmount(swapping=false){
    if(!swapping&&source!=="off")stopSensor();
    reset();
    if(face&&face!==field){
      face.removeEventListener("pointermove",hoverMove);
      face.removeEventListener("pointerleave",leave);
      face.querySelector(".wf-finish")?.remove();
      delete face.dataset.wfCover;
      attr.forEach(k=>card.style.removeProperty("--wf-"+k));
      delete card.dataset.wfSurface;
    }
    if(field){
      for(const [type,fn] of Object.entries(fieldEvents))field.removeEventListener(type,fn);
      for(const key of ["x","y","lift","power","pan","glow","axis"])field.style.removeProperty("--wf-"+key);
      delete field.dataset.wfField;
    }
    face=field=null;
    if(button)button.hidden=true;
  }
  function mount(cover,arriving,group=null){
    if((!cover&&!group)||!options.enabled){unmount();return}
    if(face)unmount(true);
    face=cover||group;
    field=group;
    if(button)button.hidden=!options.tilt;
    if(field){
      field.dataset.wfField="";
      for(const [type,fn] of Object.entries(fieldEvents))field.addEventListener(type,fn,{passive:true});
    }
    if(source==="on"&&light&&!blocked()&&!reduced())present={...(goal=light)};
    resetOptics();draw();
    if(!cover){fieldScroll();return}
    card.dataset.wfSurface="";face.dataset.wfCover="";
    const layers=document.createElement("span");
    layers.className="wf-finish";layers.setAttribute("aria-hidden","true");
    for(const name of ["halo","film","dots","shine","shade","tip"]){
      const node=document.createElement("i");node.className="wf-"+name;layers.append(node);
    }
    face.prepend(layers);
    css("power",power);
    face.addEventListener("pointermove",hoverMove);
    face.addEventListener("pointerleave",leave);
    if(source==="on"&&light)return;
    if(!reduced()&&layers.animate&&!document.hidden){
      // One short pass as a new card settles. No looping animation or foreground overlay.
      const band=layers.querySelector(".wf-shine");
      entry=band.animate([
        {transform:"translate3d(-32%,6%,0) rotate(-6deg)",opacity:.1},
        {offset:.54,transform:"translate3d(-6%,0,0) rotate(1deg)",opacity:Math.min(.91,.77*power)},
        {offset:.81,transform:"translate3d(1.4%,0,0)",opacity:.47*power},
        {transform:"translate3d(0,0,0)",opacity:.37*power}
      ],{duration:arriving?425:720,easing:"cubic-bezier(.22,.61,.36,1)"});
    }
  }
  // The sensor contributes only a transient relative light position. Never persist angles.
  let timer=0,epoch=0,center=null;
  function show(s){
    source=s;
    if(!button)return;
    button.dataset.sensor=s;
    button.setAttribute("aria-pressed",String(s==="on"));
    button.setAttribute("aria-busy",String(s==="ask"||s==="wait"));
    const prompts={off:t("开启手机倾斜光影","Enable tilt lighting"),ask:t("取消授权等待","Cancel permission request"),wait:t("停止校准","Stop calibration"),on:t("关闭手机倾斜光影","Disable tilt lighting")};
    ariaLabel(button,prompts[s]);
    if(label)bindCopy(label,({off:t("倾斜","Tilt"),ask:t("等待","Wait"),wait:t("校准","Calibrate"),on:t("已开","On")})[s]);
  }
  function stopSensor(message){
    ++epoch;clearTimeout(timer);timer=0;
    window.removeEventListener("deviceorientation",orient);
    window.removeEventListener("orientationchange",recenter);
    window.screen?.orientation?.removeEventListener?.("change",recenter);
    center=null;light=null;show("off");
    if(!pressBox&&!hover)settle();
    if(message)announce(message);
  }
  function orientation(){
    const n=window.screen?.orientation?.angle??window.orientation??0;
    return Number.isFinite(n)?n:0;
  }
  function recenter(){center=null;light=null;if(!pressBox&&!hover)settle()}
  function orient(event){
    if(source!=="wait"&&source!=="on")return;
    if(document.hidden||reduced()){stopSensor();return}
    const b=event.beta,g=event.gamma,angle=orientation();
    if(!Number.isFinite(b)||!Number.isFinite(g)||Math.abs(b)>180||Math.abs(g)>90)return;
    if(!center||center.angle!==angle){
      center={b,g,angle};
      clearTimeout(timer);timer=0;
      if(source!=="on"){show("on");announce(t("倾斜光影已开启","Tilt lighting enabled"))}
    }
    const clampDelta=d=>Math.sign(d)*Math.max(0,Math.abs(d)-.45);
    const dx=clampDelta(((g-center.g+270)%180)-90);
    const dy=clampDelta(((b-center.b+540)%360)-180);
    const theta=angle*Math.PI/180,c=Math.cos(theta),s=Math.sin(theta);
    const u=dx*c+dy*s,v=dy*c-dx*s;
    const x=.57+.414*Math.tanh(u/15),y=.42+.38*Math.tanh(v/16);
    if(light&&Math.abs(x-light.x)+Math.abs(y-light.y)<.004)return;
    light={x,y,k:.83};
    if(!pressBox&&!hover&&face&&!blocked())settle();
  }
  async function toggle(){
    if(source!=="off"){stopSensor(t("已切回触摸光影","Touch lighting restored"));return}
    if(!options.tilt||!face||blocked())return;
    const unavailable=t("这里读不到手机方向，仍可触摸卡面","Orientation unavailable. Touch the card instead.");
    if(reduced()){announce(t("已减少动态效果，保留静态卡面","Reduced motion is on. Lighting stays still."));return}
    const turn=++epoch;
    try{
      const D=window.DeviceOrientationEvent;
      if(!window.isSecureContext||!D){stopSensor(unavailable);return}
      const policy=document.permissionsPolicy||document.featurePolicy;
      if(policy&&typeof policy.allowsFeature==="function"&&
        ["accelerometer","gyroscope"].some(k=>!policy.allowsFeature(k))){
        stopSensor(unavailable);return;
      }
      show("ask");
      // iOS must receive this call inside the user's click, not at startup or after a timer.
      if(typeof D.requestPermission==="function"){
        const grant=await D.requestPermission();
        if(turn!==epoch)return;
        if(grant!=="granted"){stopSensor(t("未获授权，仍可触摸卡面","Permission denied. Touch the card instead."));return}
      }
      if(turn!==epoch||document.hidden||reduced()){stopSensor();return}
      show("wait");announce(t("轻转手机，正在校准","Tilt your phone gently to calibrate."));
      window.addEventListener("deviceorientation",orient,{passive:true});
      window.addEventListener("orientationchange",recenter);
      window.screen?.orientation?.addEventListener?.("change",recenter);
      timer=setTimeout(()=>{if(turn===epoch&&source==="wait")stopSensor(unavailable)},options.sensorTimeout);
    }catch{if(turn===epoch)stopSensor(unavailable)}
  }
  function suspend(){stopSensor();reset()}
  function visibility(){if(document.hidden)suspend()}
  function changed(){if(reduced())suspend()}
  function tune(strength,degrees){
    power=limit(strength,.2,1.35);depth=limit(degrees,0,5);
    if(face&&face!==field)css("power",power);
    if(reduced())suspend();else if(face)draw();
  }
  function destroy(){
    suspend();unmount();
    button?.removeEventListener("click",toggle);
    document.removeEventListener("visibilitychange",visibility);
    window.removeEventListener("pagehide",suspend);
    window.removeEventListener("blur",reset);
    mq?.removeEventListener?.("change",changed);
  }
  show("off");
  button?.addEventListener("click",toggle);
  document.addEventListener("visibilitychange",visibility);
  window.addEventListener("pagehide",suspend);
  window.addEventListener("blur",reset);
  mq?.addEventListener?.("change",changed);
  return {mount,unmount,press,move,release,reset,tune,destroy};
}
