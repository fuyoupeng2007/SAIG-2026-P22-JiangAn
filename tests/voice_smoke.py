"""本机语音识别自检。可选传入 16 kHz 单声道有符号 16 位 WAV，测试不会提交设计。"""
from pathlib import Path
import argparse,sys,wave
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'studio'))
import voice

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wav',nargs='*',type=Path,help='16 kHz、16 位单声道 PCM WAV')
    args=parser.parse_args()
    def block(event,values):
        if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','subprocess.Popen'):
            raise AssertionError('测试期间不允许网络或外部调用')
    sys.addaudithook(block)
    for data,expected in [(b'','太短'),(bytes(5001),'格式'),(bytes(voice.MAX_BYTES+2),'格式'),(bytes(32000),'没有听清')]:
        try:voice.transcribe(data)
        except voice.VoiceError as ex:
            if expected not in str(ex):raise
        else:raise AssertionError('不应通过无效音频')
    assert voice._model.s.get_providers()==['CPUExecutionProvider']
    assert voice.normalize('黄贺楼和黎黄皮路')=='黄鹤楼和黎黄陂路'
    assert voice.normalize('b款的帆布带和明信篇')=='B款的帆布袋和明信片'
    assert voice.normalize('八公房子和咸安方')=='巴公房子和咸安坊'
    print('通过 · 本地权重、CPU 加载、短录音、超限、格式、静音与地名')
    for path in args.wav:
        with wave.open(str(path),'rb') as f:
            if (f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getcomptype())!=(1,2,16000,'NONE') or f.getnframes()>voice.RATE*voice.MAX_SECONDS:
                raise ValueError('请提供 30 秒以内的 16000 Hz 单声道 16 位 PCM WAV。')
            print(path.name,voice.transcribe(f.readframes(f.getnframes())))
if __name__=='__main__':main()

