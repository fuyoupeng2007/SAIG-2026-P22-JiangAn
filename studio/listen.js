// 本机语音输入。录制完成后填入编辑框，发送仍由使用者确认。
let voiceSession=null
const voiceLimit=30
const isRecording=()=>Boolean(voiceSession)
function voiceNotice(msg='',bad=false){
 const node=$('voiceNote')
 node.hidden=!msg
 node.classList.toggle('warning',bad)
 node.textContent=msg
}
function captureState(which){
 const active=which!=='idle'
 $('mic').dataset.state=which
 $('micLabel').textContent=({idle:'语音输入',start:'正在打开…',listen:'说完了',convert:'识别中…'})[which]
 $('mic').setAttribute('aria-pressed',which==='listen'?'true':'false')
 $('mic').disabled=busy||which==='start'||which==='convert'
 $('micCancel').hidden=!active
 $('micTime').hidden=which!=='listen'
 $('soundBar').hidden=which!=='listen'
 $('prompt').readOnly=active
 $('send').disabled=busy||active||!$('prompt').value.trim()
 $('inputTools').classList.toggle('recording',active)
 for(const control of document.querySelectorAll('#suggest button,#newDesign,.useExample,#myDesigns,.adjust,.variant,#voiceEdit'))control.disabled=active||busy
}
function releaseMic(r){
 clearInterval(r.timer);clearTimeout(r.limit);clearTimeout(r.watchdog)
 if(r.cleanup)return
 r.cleanup=true
 if(r.node)r.node.port.onmessage=null
 try{r.node?.disconnect();r.source?.disconnect()}catch{}
 r.stream?.getTracks().forEach(track=>track.stop())
 if(r.ctx&&r.ctx.state!=='closed')r.ctx.close().catch(()=>{})
}
function cancelVoice(msg='已取消录音。'){
 const r=voiceSession
 if(!r)return
 voiceSession=null
 r.abort?.abort()
 releaseMic(r)
 captureState('idle')
 voiceNotice(msg)
}
function voiceFail(r,msg){
 if(voiceSession!==r)return
 cancelVoice('')
 voiceNotice(msg,true)
}
async function toPCM(chunks,count,rate){
 if(!count||count<.25*rate)throw new Error('录音太短，请说完再点“说完了”。')
 count=Math.min(Math.round(voiceLimit*rate),count)
 const length=Math.min(voiceLimit*16000,Math.floor(count*16000/rate))
 const offline=new OfflineAudioContext(1,length,16000)
 const buf=offline.createBuffer(1,count,rate)
 const sig=buf.getChannelData(0)
 let n=0
 for(const chunk of chunks){
   const use=Math.min(count-n,chunk.length)
   if(use<=0)break
   sig.set(chunk.subarray(0,use),n)
   n+=use
 }
 const source=offline.createBufferSource()
 source.buffer=buf;source.connect(offline.destination);source.start()
 const out=(await offline.startRendering()).getChannelData(0)
 const data=new DataView(new ArrayBuffer(2*out.length))
 for(let i=0;i<out.length;i++)data.setInt16(2*i,Math.round(Math.max(-1,Math.min(1,out[i]))*32767),true)
 return data.buffer
}
async function recognizeVoice(r){
 if(voiceSession!==r||r.converting)return
 r.converting=true
 releaseMic(r)
 captureState('convert')
 voiceNotice('正在把声音转成文字…')
 try{
  const payload=await toPCM(r.chunks,r.count,r.rate)
  r.chunks.length=0
  if(voiceSession!==r)return
  r.abort=new AbortController()
  r.watchdog=setTimeout(()=>r.abort.abort(),25000)
  const res=await fetch('/speech',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/octet-stream','X-Session':sessionKey},body:payload,signal:r.abort.signal})
  clearTimeout(r.watchdog)
  if(res.status===403||res.status===401)throw new Error('连接已更新，请刷新后再试。')
  if(!res.headers.get('content-type')?.includes('application/json'))throw new Error('语音服务没有响应，请稍后再试。')
  const data=await res.json()
  if(!res.ok||!data.text)throw new Error(data.error||'没有听清，请再说一次。')
  if(voiceSession!==r)return
  const box=$('prompt')
  const val=r.old.slice(0,r.first)+data.text+r.old.slice(r.last)
  if(val.length>box.maxLength)throw new Error('这次说得有点长，原来的文字已保留。请分两次说。')
  box.value=val
  const pos=r.first+data.text.length
  box.setSelectionRange(pos,pos)
  box.scrollTop=box.scrollHeight
  voiceSession=null
  captureState('idle')
  voiceNotice('已转成文字。可以直接发送，也可以先改一改。')
  updateComposer()
 }catch(e){
  if(r.abort?.signal.aborted)voiceFail(r,'语音识别超时，原来的文字还在。')
  else voiceFail(r,e instanceof TypeError?'语音暂时无法连接，请再试一次。':e.message)
 }
}
function finishVoice(){
 const r=voiceSession
 if(!r||!r.node||r.finished)return
 r.finished=true
 clearTimeout(r.limit);clearInterval(r.timer)
 captureState('convert')
 voiceNotice('正在把声音转成文字…')
 r.node.port.postMessage('stop')
 r.watchdog=setTimeout(()=>recognizeVoice(r),450)
}
async function toggleVoice(){
 if(busy)return
 if(voiceSession){finishVoice();return}
 if(!window.isSecureContext||!navigator.mediaDevices?.getUserMedia){
  voiceNotice('请用 HTTPS 链接或本机工作室打开，再允许麦克风。',true);return
 }
 const box=$('prompt')
 const r=voiceSession={chunks:[],count:0,old:box.value,first:box.selectionStart??box.value.length,last:box.selectionEnd??box.value.length}
 captureState('start');voiceNotice('请允许浏览器使用麦克风。')
 try{
  const CTX=window.AudioContext||window.webkitAudioContext
  r.ctx=new CTX({latencyHint:'interactive'})
  if(!r.ctx.audioWorklet||!window.OfflineAudioContext)throw Object.assign(new Error(),{name:'NotSupportedError'})
  const ready=r.ctx.resume()
  ready.catch(()=>{})
  const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false})
  if(voiceSession!==r){stream.getTracks().forEach(t=>t.stop());return}
  r.stream=stream
  await Promise.all([ready,r.ctx.audioWorklet.addModule('/capture.js')])
  if(voiceSession!==r)return
  r.rate=r.ctx.sampleRate
  r.source=r.ctx.createMediaStreamSource(stream)
  r.node=new AudioWorkletNode(r.ctx,'jiangan-mic',{numberOfInputs:1,numberOfOutputs:1,outputChannelCount:[1]})
  r.node.port.onmessage=ev=>{
   if(voiceSession!==r)return
   if(ev.data==='done'){recognizeVoice(r);return}
   if(r.count>=r.rate*voiceLimit)return
   const packet=ev.data
   r.chunks.push(packet);r.count+=packet.length
   let level=0
   for(let i=0;i<packet.length;i+=5)level=Math.max(level,Math.abs(packet[i]))
   $('soundBar').style.setProperty('--volume',Math.min(1,.12+level*3.8).toFixed(2))
  }
  r.node.onprocessorerror=()=>voiceFail(r,'麦克风没有正常工作，请再试一次。')
  stream.getAudioTracks()[0].onended=()=>{if(!r.cleanup&&voiceSession===r)voiceFail(r,'录音已中断，请检查麦克风。')}
  r.source.connect(r.node);r.node.connect(r.ctx.destination)
  r.start=performance.now()
  const drawTime=()=>{
    const s=Math.min(voiceLimit,Math.floor((performance.now()-r.start)/1000))
    $('micTime').textContent='0:'+String(s).padStart(2,'0')
  }
  drawTime();r.timer=setInterval(drawTime,200)
  r.limit=setTimeout(finishVoice,voiceLimit*1000)
  captureState('listen')
  voiceNotice('正在听，最多 30 秒。说完点一下按钮。')
 }catch(e){
  if(voiceSession!==r)return
  const info={NotAllowedError:'麦克风权限未开启。请在浏览器中允许使用，或直接打字。',NotFoundError:'未找到麦克风，请接好设备或直接打字。',NotReadableError:'麦克风正被占用，关闭其他录音程序后再试。',NotSupportedError:'浏览器不支持本机录音，请用新版 Chrome、Edge 或 Safari。'}
  voiceFail(r,info[e.name]||'暂时无法使用麦克风，请检查权限或直接打字。')
 }
}
window.addEventListener('pagehide',()=>cancelVoice(''))
document.addEventListener('visibilitychange',()=>{if(document.hidden&&voiceSession&&!voiceSession.converting)cancelVoice('切到后台，录音已取消。')})
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&voiceSession)cancelVoice()})
