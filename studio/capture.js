// Only called by the record button. No device identifiers or raw sound are stored.
class JianGanMic extends AudioWorkletProcessor {
  constructor(){
    super()
    this.block=new Float32Array(2048)
    this.used=0
    this.finished=false
    this.port.onmessage=e=>{
      if(e.data==='stop'&&!this.finished){
        this.finished=true
        this.emit()
        this.port.postMessage('done')
      }
    }
  }
  emit(){
    if(!this.used)return
    const piece=this.block.slice(0,this.used)
    this.port.postMessage(piece,[piece.buffer])
    this.used=0
  }
  process(inputs){
    if(this.finished)return false
    const channels=inputs[0]
    if(!channels?.length)return true
    for(let i=0;i<channels[0].length;i++){
      let value=0
      for(const signal of channels)value+=signal[i]
      this.block[this.used++]=value/channels.length
      if(this.used===this.block.length)this.emit()
    }
    return true
  }
}
registerProcessor('jiangan-mic',JianGanMic)
