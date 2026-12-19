"""普通话语音输入。原始 PCM 只在内存中识别，识别器没有联网路径。"""
from pathlib import Path
import os,re,threading,hashlib
ROOT=Path(__file__).resolve().parent/'speech'
RATE=16000
MAX_SECONDS=30
MAX_BYTES=RATE*2*MAX_SECONDS
FILES={'model.int8.onnx':'3ef6c19369b912f7caf3cef8e545c5ccd1a33d9d7ec792a46668dc41c4b229ec',
       'tokens.txt':'4b2d964e18b9cf139b473003b6698fb2ed9a2a5ec55b93daa677b28f578897aa'}
_lock=threading.BoundedSemaphore(1)
_model=None
class VoiceError(ValueError):pass

def normalize(text):
    text=re.sub(r'\s+','',text).replace('@@','')
    # 只纠正本地地名与设计用词的常见同音字。保留用户原句和未命中的陌生题材。
    for pattern,replacement in (
        (r'[离黎李梨里]黄[陂皮坡杯披北碑]路','黎黄陂路'),
        (r'[八巴扒吧拔]公[房坊]子','巴公房子'),
        (r'[咸贤闲弦咸]安[房坊方芳]','咸安坊'),
        (r'黄[鹤贺褐赫][楼搂娄]','黄鹤楼'),
        (r'红[装庄](?=拱窗|建筑|老房|外墙|墙|洋房)','红砖'),
        (r'(?<=款)(?:的)?(?:配色)?换成电蓝色','换成靛蓝色'),
        (r'(?<=改成)电蓝色','靛蓝色'),
        (r'明信[篇偏]','明信片'),
        (r'冰箱[帖铁贴]','冰箱贴'),
        (r'帆布带(?=$|的|上|和|图|印|设)','帆布袋'),
        (r'水墨[话化]','水墨画'),
        (r'剪纸[封风]格','剪纸风格'),
        (r'文[创闯]设计','文创设计')):
        text=re.sub(pattern,replacement,text)
    return re.sub(r'(?<![a-zA-Z])[abc](?=款|版|方案)',lambda m:m.group(0).upper(),text)[:360]

class Recognizer:
    def __init__(self):
        try:
            import numpy as np
            import onnxruntime as ort
        except (ImportError,OSError):raise VoiceError('语音组件未就绪，仍可用文字输入。') from None
        self.np=np
        for name,digest in FILES.items():
            file=ROOT/name
            if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=digest:
                raise VoiceError('本机语音模型缺失或校验失败，文字输入仍然可用。')
        options=ort.SessionOptions()
        options.intra_op_num_threads=max(1,min(4,(os.cpu_count() or 2)//2))
        options.inter_op_num_threads=1
        options.log_severity_level=3
        self.s=ort.InferenceSession(str(ROOT/'model.int8.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
        meta=self.s.get_modelmeta().custom_metadata_map
        self.neg=np.fromstring(meta['neg_mean'],dtype=np.float32,sep=',')
        self.inv=np.fromstring(meta['inv_stddev'],dtype=np.float32,sep=',')
        self.tokens={int(i):t for t,i in [x.rsplit(' ',1) for x in (ROOT/'tokens.txt').read_text('utf8').splitlines()]}
        if self.neg.size!=560 or self.inv.size!=560 or len(self.tokens)!=8359:
            raise VoiceError('本机语音词表或特征参数不匹配。')
        self.window=np.hamming(400).astype(np.float32)
        def mel(f):return 1127*np.log1p(f/700)
        hz=mel(np.arange(257)*RATE/512)
        edge=np.linspace(mel(20),mel(8000),82)[:,None]
        self.filters=np.maximum(0,np.minimum((hz-edge[:-2])/(edge[1:-1]-edge[:-2]),(edge[2:]-hz)/(edge[2:]-edge[1:-1]))).T.astype(np.float32)
    def features(self,audio):
        np=self.np
        # 25 ms 汉明窗，10 ms 帧移。每六帧输出一组相邻的七帧，边缘复制。
        frame=np.lib.stride_tricks.sliding_window_view(audio,400)[::160]
        x=frame-frame.mean(axis=1,keepdims=True)
        y=np.empty_like(x);y[:,0]=.03*x[:,0];y[:,1:]=x[:,1:]-.97*x[:,:-1]
        spectrum=np.fft.rfft(y*self.window,512,axis=1)
        power=(spectrum.real**2+spectrum.imag**2).astype(np.float32)
        mel=np.log(np.maximum(power@self.filters,np.finfo(np.float32).eps))
        ids=np.arange(0,len(mel),6)[:,None]+np.arange(-3,4)
        lfr=mel[ids.clip(0,len(mel)-1)].reshape(-1,560)
        return (lfr+self.neg)*self.inv
    def decode(self,pcm):
        np=self.np
        audio=np.frombuffer(pcm,dtype='<i2').astype(np.float32)
        audio-=audio.mean()
        frames=audio[:len(audio)//320*320].reshape(-1,320)
        rms=np.sqrt((frames*frames).mean(1))
        top=float(rms.max())
        floor=float(np.percentile(rms,15))
        hits=np.flatnonzero(rms>max(42,min(top*.25,floor*2.5)))
        if top<130 or len(hits)<6 or (floor>0.82*top and top<12000):
            raise VoiceError('没有听清声音，请靠近麦克风再说一次。')
        start=max(0,int(hits[0])*320-4000);stop=min(len(audio),(int(hits[-1])+1)*320+5600)
        signal=audio[start:stop]
        if top<900:signal=signal*min(12,1600/top)
        signal=np.pad(signal,(1500,1800))
        v=self.features(signal)
        logits,lengths=self.s.run(None,{'speech':v[None,:,:],'speech_lengths':np.array([len(v)],dtype=np.int32)})
        n=min(max(int(lengths.reshape(-1)[0]),0),logits.shape[1])
        ids=np.argmax(logits[0,:n],axis=1)
        text=''.join(self.tokens.get(int(i),'') for i in ids if 3<int(i)<8358)
        text=normalize(text)
        if not text:raise VoiceError('没有听清这句话，请再说一次。')
        return text

def transcribe(pcm):
    global _model
    if len(pcm)>MAX_BYTES or len(pcm)%2:raise VoiceError('录音格式不正确，请重新录制。')
    if len(pcm)<RATE*.5:raise VoiceError('录音太短，请说完再点完成。')
    if not _lock.acquire(timeout=4):raise VoiceError('语音正在识别中，请稍后再试。')
    try:
        if _model is None:_model=Recognizer()
        return _model.decode(pcm)
    except VoiceError:raise
    except Exception:raise VoiceError('本机语音识别暂不可用，可直接输入文字。') from None
    finally:_lock.release()

