// Optional offline asset. No fetch, system voice, audio service, storage or autoplay.
// The host supplies OFFLINE_RECORDINGS (bare MP3 base64 keyed by exact card ID).
const cardNarrator=(()=>{
  const supported=typeof window.Audio==="function"&&
    !!document.createElement("audio").canPlayType?.("audio/mpeg");
  const speeds=[1,1.25,1.5,2,.75];
  let playing=null,speed=1,loudness=null;
  function label(button,state){
    const active=state!=="audio";
    button.dataset.mode=state;
    button.setAttribute("aria-pressed",String(active));
    button.setAttribute("aria-expanded",String(active));
    button.setAttribute("aria-busy",String(state==="loading"));
  }
  function stop(restore=false){
    if(!playing)return;
    const {audio,icon,pill,timer}=playing;
    playing=null;
    clearTimeout(timer);
    audio.onerror=audio.onended=audio.onplaying=audio.onpause=audio.ontimeupdate=audio.onloadedmetadata=null;
    audio.pause();audio.removeAttribute("src");audio.load();
    const refocus=restore&&pill.contains(document.activeElement);
    pill.remove();label(icon,"audio");
    if(refocus&&icon.isConnected)icon.focus({preventScroll:true});
  }
  function bind(card,face){
    if(!supported||!Object.prototype.hasOwnProperty.call(OFFLINE_RECORDINGS,card.id)||!OFFLINE_RECORDINGS[card.id])return;
    const icon=btn("",open,"cc-speaker","speak",t("播报「"+card.title+"」","Play · "+card.title));
    label(icon,"audio");
    face.insertBefore(icon,face.querySelector(".cc-question"));
    function open(){
      if(playing?.icon===icon){stop(true);return}
      stop();
      let audio;
      try{audio=new Audio()}catch{finishView.announce(t("当前窗口无法播放，请在浏览器打开离线版","Playback unavailable. Open the offline file in a browser."));return}
      const pill=node("div","cc-capsule");
      if(prefersReducedMotion())pill.dataset.quiet="";
      pill.setAttribute("role","group");ariaLabel(pill,t("播报「"+card.title+"」","Play · "+card.title));
      const session=playing={audio,icon,pill,timer:0,attempt:0};
      const play=btn("",toggle,"cc-listen");
      const track=node("span","cc-track"),line=node("span","cc-line"),clock=node("span","cc-clock","0:00");
      track.append(line,clock);
      const rate=btn("",cycle,"cc-speed");
      const close=btn("",()=>stop(true),"cc-dismiss","",t("停止并收起播报","Stop and close player"));
      const active=()=>playing===session;
      function fail(){
        if(!active())return;
        stop(true);finishView.announce(t("当前窗口无法播放，请在浏览器打开离线版","Playback unavailable. Open the offline file in a browser."));
      }
      function state(mode){
        label(icon,mode);
        const paused=mode==="paused";
        play.dataset.paused=String(paused);
        ariaLabel(play,paused?t("继续播报","Resume"):t("暂停播报","Pause"));
        pill.setAttribute("aria-busy",String(mode==="loading"));
      }
      function progress(){
        if(!active())return;
        const n=Math.floor(audio.currentTime||0);
        const elapsed=Math.floor(n/60)+":"+String(n%60).padStart(2,"0");
        if(clock.textContent!==elapsed)clock.textContent=elapsed;
        line.style.setProperty("--played",Math.min(100,audio.currentTime*100/audio.duration||0).toFixed(2)+"%");
      }
      function resume(){
        const id=++session.attempt;
        state("loading");
        clearTimeout(session.timer);
        session.timer=setTimeout(fail,5500);
        try{audio.play()?.catch(()=>{if(session.attempt===id)fail()})}catch{fail()}
      }
      function toggle(){
        if(!active())return;
        if(icon.dataset.mode==="paused"){resume();return}
        ++session.attempt;clearTimeout(session.timer);
        audio.pause();state("paused");
      }
      function setRate(value){
        try{
          audio.playbackRate=value;
          if("defaultPlaybackRate" in audio)audio.defaultPlaybackRate=value;
          if(!Number.isFinite(audio.playbackRate)||Math.abs(audio.playbackRate-value)>.001)throw Error();
          speed=value;
        }catch{
          speed=1;rate.hidden=true;
          if(value!==1)finishView.announce(t("此窗口仅支持原速播放","Only normal speed is available here."));
        }
        rate.textContent=speed+"×";
        ariaLabel(rate,t("当前 "+speed+" 倍速，点按切换","Playback speed "+speed+"×. Tap to change."));
      }
      function cycle(){setRate(speeds[(speeds.indexOf(speed)+1)%speeds.length])}
      function volumeControl(){
        // Probe only this paused element. Fixed-volume hosts simply keep their side buttons.
        let before;
        try{
          before=audio.volume;
          if(!Number.isFinite(before))return;
          const probe=before===.5 ? .25 : .5;
          audio.volume=probe;
          if(Math.abs(audio.volume-probe)>.001||!Number.isFinite(audio.volume))return;
          audio.volume=loudness??before;
        }catch{try{if(Number.isFinite(before))audio.volume=before}catch{}return}
        const volume=btn("",switchMode,"cc-volume","speak",t("调节播报音量","Adjust volume"));
        const slider=node("input","cc-level");
        slider.type="range";slider.min="0";slider.max="100";slider.step="1";
        slider.value=String(Math.round(100*audio.volume));slider.hidden=true;
        ariaLabel(slider,t("播报音量","Playback volume"));
        volume.setAttribute("aria-pressed","false");
        function paint(){
          volume.dataset.silent=String(audio.volume===0);
          slider.setAttribute("aria-valuetext",slider.value+"%");
        }
        function switchMode(){
          slider.hidden=!slider.hidden;track.hidden=!slider.hidden;
          volume.setAttribute("aria-pressed",String(!slider.hidden));
          ariaLabel(volume,slider.hidden?t("调节播报音量","Adjust volume"):t("显示播放进度","Show playback progress"));
        }
        slider.oninput=()=>{
          try{
            audio.volume=Number(slider.value)/100;
            loudness=audio.volume;paint();
          }catch{slider.remove();volume.remove();track.hidden=false}
        };
        paint();track.after(slider);pill.append(volume);
      }
      pill.append(play,track,rate);volumeControl();pill.append(close);
      pill.addEventListener("pointerdown",e=>e.stopPropagation());
      pill.addEventListener("click",e=>e.stopPropagation());
      pill.addEventListener("keydown",e=>{
        if(e.key==="Escape"){e.preventDefault();e.stopPropagation();stop(true)}
        else if(e.key.startsWith("Arrow"))e.stopPropagation();
      });
      face.append(pill);
      state("loading");
      audio.onloadedmetadata=audio.ontimeupdate=progress;
      audio.onerror=fail;
      audio.onended=()=>{if(active())stop(true)};
      audio.onpause=()=>{
        if(active()&&!audio.ended&&audio.paused){
          ++session.attempt;clearTimeout(session.timer);state("paused");
        }
      };
      audio.onplaying=()=>{
        if(!active()||audio.paused)return;
        clearTimeout(session.timer);state("playing");
      };
      audio.src="data:audio/mpeg;base64,"+OFFLINE_RECORDINGS[card.id];
      if("preservesPitch" in audio)audio.preservesPitch=true;
      setRate(speed);
      resume();
      if(active())play.focus({preventScroll:true});
    }
  }
  window.addEventListener("pagehide",()=>stop());
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stop()});
  sheet.addEventListener("focusin",e=>{
    if(e.target.matches("textarea,input,select")&&!e.target.closest(".cc-capsule"))stop();
  });
  return {bind,stop};
})();
